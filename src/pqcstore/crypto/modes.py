"""Key-establishment modes compared by the benchmark (SoT §7.6, decisions D4/D5).

Every mode except B0 feeds its input keying material into the same HKDF +
chunked AES-256-GCM path, so differences in measured cost come from key
establishment alone.

    B0  none                  plaintext stored as-is (raw S3 + harness cost)
    B1  none                  pre-shared 32-byte master key -> HKDF per object
    R1  RSA-OAEP-4096-SHA256  random 32-byte secret wrapped per object
    B2  X25519                ephemeral-static ECDH per object
    P1  ML-KEM-768            encapsulation per object
    P2  X25519 + ML-KEM-768   study-specific hybrid: IKM = S_kem || S_ecdh, combined by HKDF
    P3  X-Wing                standards-track hybrid (draft-connolly-cfrg-xwing-kem, xwing.py)
    H1  ML-KEM-768, direct    binding control: one foreign call per operation, lock released
    G1  ML-KEM-768, direct    binding control: one foreign call per operation, lock held
    C2  X25519, padded        benchmark control: B2 with its ciphertext zero-padded to ML-KEM's
                              1,088 bytes, so the manifest is as large as P1's (SoT v1.11)
    N1  ML-KEM-768 session    one encapsulation per bounded session root (session.py)

Added for the journal revision (variants.py, SoT v1.16):
    F<c><a><m>                factorial control on ML-KEM-768 decapsulation: c = 1 or 4 foreign
                              calls, a = 0/1 allocation of a KEM object, m = 0/1 padded manifest
    O1  ML-KEM-768, OpenSSL   the same algorithm from another library (pyca)
    S2  X25519, libsodium     the same algorithm from another library (PyNaCl)
    K5, K10                   ML-KEM-512 and ML-KEM-1024 (liboqs, one call, as H1)
    R3  RSA-OAEP-3072-SHA256  as R1 with a 3072-bit key

Keys are carried as bytes so they can be passed to worker processes; parsed
key objects are cached per process.
"""

from __future__ import annotations

import base64
import hashlib
import os
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa, x25519

from pqcstore.crypto import mlkem, variants, xwing
from pqcstore.crypto.chunked_aead import IntegrityError

MASTER_KEY_BYTES = 32
RSA_BITS = 4096
X25519_BYTES = 32
_OAEP = padding.OAEP(mgf=padding.MGF1(algorithm=hashes.SHA256()), algorithm=hashes.SHA256(),
                     label=None)


@dataclass(frozen=True)
class RecipientPublic:
    mlkem: bytes | None = None       # ML-KEM-768 encapsulation key
    rsa: bytes | None = None         # RSA-4096 SubjectPublicKeyInfo (DER)
    x25519: bytes | None = None      # raw 32-byte public key
    master_key: bytes | None = None  # B1 is symmetric: the sender holds the key too
    xwing: bytes | None = None       # X-Wing encapsulation key (ML-KEM-768 ek || X25519 pk)
    mlkem512: bytes | None = None
    mlkem1024: bytes | None = None
    rsa3072: bytes | None = None     # SubjectPublicKeyInfo (DER)


@dataclass(frozen=True)
class RecipientPrivate:
    mlkem: bytes | None = None       # ML-KEM-768 decapsulation key
    rsa: bytes | None = None         # PKCS#8 (DER)
    x25519: bytes | None = None      # raw 32-byte private key
    master_key: bytes | None = None
    xwing: bytes | None = None       # X-Wing decapsulation key: the 32-byte seed
    mlkem_seed: bytes | None = None  # the 64-byte seed of `mlkem`, for libraries that take seeds
    mlkem512: bytes | None = None
    mlkem1024: bytes | None = None
    rsa3072: bytes | None = None     # PKCS#8 (DER)


def _rsa_public_der(key: rsa.RSAPrivateKey) -> bytes:
    return key.public_key().public_bytes(serialization.Encoding.DER,
                                         serialization.PublicFormat.SubjectPublicKeyInfo)


def _rsa_private_der(key: rsa.RSAPrivateKey) -> bytes:
    return key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption())


def generate_recipient() -> tuple[RecipientPublic, RecipientPrivate]:
    """Key material for every mode. RSA-4096 generation takes ~0.3 s: never time it."""
    kem_seed = os.urandom(variants.SEED_BYTES)
    kem = variants.keypair_from_seed(kem_seed)
    kem512, kem1024 = variants.generate("ML-KEM-512"), variants.generate("ML-KEM-1024")
    rsa_key = rsa.generate_private_key(public_exponent=65537, key_size=RSA_BITS)
    rsa3072_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    x_key = x25519.X25519PrivateKey.generate()
    master = os.urandom(MASTER_KEY_BYTES)
    xwing_public, xwing_seed = xwing.generate_keypair()
    public = RecipientPublic(
        mlkem=kem.public_key,
        rsa=_rsa_public_der(rsa_key),
        x25519=x_key.public_key().public_bytes_raw(),
        master_key=master,
        xwing=xwing_public,
        mlkem512=kem512.public_key,
        mlkem1024=kem1024.public_key,
        rsa3072=_rsa_public_der(rsa3072_key),
    )
    private = RecipientPrivate(
        mlkem=kem.private_key,
        rsa=_rsa_private_der(rsa_key),
        x25519=x_key.private_bytes_raw(),
        master_key=master,
        xwing=xwing_seed,
        mlkem_seed=kem_seed,
        mlkem512=kem512.private_key,
        mlkem1024=kem1024.private_key,
        rsa3072=_rsa_private_der(rsa3072_key),
    )
    return public, private


def _require(value: bytes | None, what: str) -> bytes:
    if value is None:
        raise ValueError(f"recipient has no {what} key")
    return value


def _id(data: bytes) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii")


@lru_cache(maxsize=8)
def _rsa_public(der: bytes) -> rsa.RSAPublicKey:
    return serialization.load_der_public_key(der)


@lru_cache(maxsize=8)
def _rsa_private(der: bytes) -> rsa.RSAPrivateKey:
    return serialization.load_der_private_key(der, password=None)


@lru_cache(maxsize=8)
def _x_public(raw: bytes) -> x25519.X25519PublicKey:
    return x25519.X25519PublicKey.from_public_bytes(raw)


@lru_cache(maxsize=8)
def _x_private(raw: bytes) -> x25519.X25519PrivateKey:
    return x25519.X25519PrivateKey.from_private_bytes(raw)


def _ecdh_send(recipient_raw: bytes) -> tuple[bytes, bytes]:
    ephemeral = x25519.X25519PrivateKey.generate()
    secret = ephemeral.exchange(_x_public(recipient_raw))
    return ephemeral.public_key().public_bytes_raw(), secret


def _ecdh_receive(private_raw: bytes, ephemeral_raw: bytes) -> bytes:
    try:
        return _x_private(private_raw).exchange(x25519.X25519PublicKey.from_public_bytes(
            ephemeral_raw))
    except ValueError:  # malformed or low-order point
        raise IntegrityError("invalid X25519 ephemeral public key") from None


def _padded_ecdh_send(recipient_raw: bytes) -> tuple[bytes, bytes]:
    """Control mode C2: X25519 whose stored ciphertext has the size of an ML-KEM-768 one.

    The padding carries no information and is not checked on receipt (it is still bound to
    the object through the ciphertext hash in the context). Not a mode for real use: it
    exists to separate the cost of handling a large manifest from the cost of the KEM.
    """
    epk, secret = _ecdh_send(recipient_raw)
    return epk + bytes(mlkem.CIPHERTEXT_BYTES - X25519_BYTES), secret


def _padded_ecdh_receive(private_raw: bytes, ke_ct: bytes) -> bytes:
    return _ecdh_receive(private_raw, ke_ct[:X25519_BYTES])


def _rsa_send(der: bytes) -> tuple[bytes, bytes]:
    secret = os.urandom(32)
    return _rsa_public(der).encrypt(secret, _OAEP), secret


def _rsa_receive(der: bytes, wrapped: bytes) -> bytes:
    try:
        return _rsa_private(der).decrypt(wrapped, _OAEP)
    except ValueError:  # OAEP decoding failure is explicit, unlike ML-KEM
        raise IntegrityError("RSA-OAEP unwrap failed") from None


def _hybrid_send(pub: RecipientPublic) -> tuple[bytes, bytes]:
    kem_ct, kem_secret = mlkem.encapsulate(_require(pub.mlkem, "ML-KEM"))
    epk, ecdh_secret = _ecdh_send(_require(pub.x25519, "X25519"))
    return kem_ct + epk, kem_secret + ecdh_secret


def _hybrid_receive(priv: RecipientPrivate, ke_ct: bytes) -> bytes:
    kem_ct, epk = ke_ct[:mlkem.CIPHERTEXT_BYTES], ke_ct[mlkem.CIPHERTEXT_BYTES:]
    return (mlkem.decapsulate(_require(priv.mlkem, "ML-KEM"), kem_ct)
            + _ecdh_receive(_require(priv.x25519, "X25519"), epk))


def _needs_session(pub: RecipientPublic) -> tuple[bytes, bytes]:
    raise ValueError("mode N1 needs a SenderSession (pass session= to seal/put)")


@dataclass(frozen=True)
class Mode:
    name: str
    ke: str
    ke_ct_bytes: int
    kdf: str
    aead: str
    key_id: Callable[[RecipientPublic], str]
    establish: Callable[[RecipientPublic], tuple[bytes, bytes]]  # -> (ke_ct, ikm)
    recover: Callable[[RecipientPrivate, bytes], bytes]           # -> ikm

    @property
    def encrypts(self) -> bool:
        return self.aead != "none"


HKDF, AEAD = "HKDF-SHA256", "AES-256-GCM"


def _factorial(calls: int, allocate: bool, padded: bool) -> Mode:
    """One cell of the 2 x 2 x 2 control on ML-KEM-768 decapsulation (variants.py)."""
    def establish(pub: RecipientPublic) -> tuple[bytes, bytes]:
        ct, secret = mlkem.encapsulate_direct(_require(pub.mlkem, "ML-KEM"), False)
        return (variants.pad(ct) if padded else ct), secret

    def recover(priv: RecipientPrivate, ct: bytes) -> bytes:
        return variants.decapsulate_factorial(_require(priv.mlkem, "ML-KEM"),
                                              variants.unpad(ct) if padded else ct, calls,
                                              allocate)

    return Mode(f"F{calls}{int(allocate)}{int(padded)}", "ML-KEM-768",
                mlkem.CIPHERTEXT_BYTES + (variants.PAD_BYTES if padded else 0), HKDF, AEAD,
                key_id=lambda pub: _id(_require(pub.mlkem, "ML-KEM")),
                establish=establish, recover=recover)


def _parameter_set(mode: str, name: str, field: str) -> Mode:
    return Mode(mode, name, variants.PARAMETER_SETS[name][2], HKDF, AEAD,
                key_id=lambda pub: _id(_require(getattr(pub, field), name)),
                establish=lambda pub: variants.encapsulate(name, _require(getattr(pub, field),
                                                                          name)),
                recover=lambda priv, ct: variants.decapsulate(
                    name, _require(getattr(priv, field), name), ct))

MODES: dict[str, Mode] = {m.name: m for m in [
    Mode("B0", "none", 0, "none", "none",
         key_id=lambda pub: "none",
         establish=lambda pub: (b"", b""),
         recover=lambda priv, ct: b""),
    Mode("B1", "none", 0, HKDF, AEAD,
         key_id=lambda pub: _id(b"pqcs-b1-key-id\x00" + _require(pub.master_key, "master")),
         establish=lambda pub: (b"", _require(pub.master_key, "master")),
         recover=lambda priv, ct: _require(priv.master_key, "master")),
    Mode("R1", "RSA-OAEP-4096-SHA256", RSA_BITS // 8, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.rsa, "RSA")),
         establish=lambda pub: _rsa_send(_require(pub.rsa, "RSA")),
         recover=lambda priv, ct: _rsa_receive(_require(priv.rsa, "RSA"), ct)),
    Mode("B2", "X25519", X25519_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.x25519, "X25519")),
         establish=lambda pub: _ecdh_send(_require(pub.x25519, "X25519")),
         recover=lambda priv, ct: _ecdh_receive(_require(priv.x25519, "X25519"), ct)),
    # "X25519-PAD" has the length of "ML-KEM-768", so C2 and P1 manifests are equally long.
    Mode("C2", "X25519-PAD", mlkem.CIPHERTEXT_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.x25519, "X25519")),
         establish=lambda pub: _padded_ecdh_send(_require(pub.x25519, "X25519")),
         recover=lambda priv, ct: _padded_ecdh_receive(_require(priv.x25519, "X25519"), ct)),
    Mode("P1", "ML-KEM-768", mlkem.CIPHERTEXT_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.mlkem, "ML-KEM")),
         establish=lambda pub: mlkem.encapsulate(_require(pub.mlkem, "ML-KEM")),
         recover=lambda priv, ct: mlkem.decapsulate(_require(priv.mlkem, "ML-KEM"), ct)),
    # Binding controls (SoT v1.12): the same ML-KEM-768 and the same manifest as P1, with one
    # foreign call per operation; H1 releases the interpreter lock around it, G1 holds it.
    Mode("H1", "ML-KEM-768", mlkem.CIPHERTEXT_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.mlkem, "ML-KEM")),
         establish=lambda pub: mlkem.encapsulate_direct(_require(pub.mlkem, "ML-KEM"), False),
         recover=lambda priv, ct: mlkem.decapsulate_direct(_require(priv.mlkem, "ML-KEM"), ct,
                                                           False)),
    Mode("G1", "ML-KEM-768", mlkem.CIPHERTEXT_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.mlkem, "ML-KEM")),
         establish=lambda pub: mlkem.encapsulate_direct(_require(pub.mlkem, "ML-KEM"), True),
         recover=lambda priv, ct: mlkem.decapsulate_direct(_require(priv.mlkem, "ML-KEM"), ct,
                                                           True)),
    Mode("P2", "X25519+ML-KEM-768", mlkem.CIPHERTEXT_BYTES + X25519_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.mlkem, "ML-KEM") + _require(pub.x25519, "X25519")),
         establish=_hybrid_send,
         recover=_hybrid_receive),
    Mode("P3", "X-Wing", xwing.CIPHERTEXT_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.xwing, "X-Wing")),
         establish=lambda pub: xwing.encapsulate(_require(pub.xwing, "X-Wing")),
         recover=lambda priv, ct: xwing.decapsulate(_require(priv.xwing, "X-Wing"), ct)),
    # N1: one ML-KEM-768 root per bounded session (crypto/session.py); the envelope
    # obtains keys from a SenderSession / ReceiverSessionCache instead.
    Mode("N1", "ML-KEM-768-session", mlkem.CIPHERTEXT_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.mlkem, "ML-KEM")),
         establish=_needs_session,
         recover=lambda priv, ct: mlkem.decapsulate(_require(priv.mlkem, "ML-KEM"), ct)),
    # Journal revision (SoT v1.16): see variants.py.
    *(_factorial(calls, allocate, padded)
      for calls in (1, 4) for allocate in (False, True) for padded in (False, True)),
    Mode("O1", "ML-KEM-768", mlkem.CIPHERTEXT_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.mlkem, "ML-KEM")),
         establish=lambda pub: variants.openssl_encapsulate(_require(pub.mlkem, "ML-KEM")),
         recover=lambda priv, ct: variants.openssl_decapsulate(
             _require(priv.mlkem_seed, "ML-KEM seed"), ct)),
    Mode("S2", "X25519", X25519_BYTES, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.x25519, "X25519")),
         establish=lambda pub: variants.sodium_send(_require(pub.x25519, "X25519")),
         recover=lambda priv, ct: variants.sodium_receive(_require(priv.x25519, "X25519"), ct)),
    _parameter_set("K5", "ML-KEM-512", "mlkem512"),
    _parameter_set("K10", "ML-KEM-1024", "mlkem1024"),
    Mode("R3", "RSA-OAEP-3072-SHA256", 3072 // 8, HKDF, AEAD,
         key_id=lambda pub: _id(_require(pub.rsa3072, "RSA-3072")),
         establish=lambda pub: _rsa_send(_require(pub.rsa3072, "RSA-3072")),
         recover=lambda priv, ct: _rsa_receive(_require(priv.rsa3072, "RSA-3072"), ct)),
]}


def as_public(value: RecipientPublic | bytes) -> RecipientPublic:
    """Bare bytes mean an ML-KEM-768 public key (the P1-only API used before Phase 5)."""
    return value if isinstance(value, RecipientPublic) else RecipientPublic(mlkem=value)


def as_private(value: RecipientPrivate | bytes) -> RecipientPrivate:
    return value if isinstance(value, RecipientPrivate) else RecipientPrivate(mlkem=value)
