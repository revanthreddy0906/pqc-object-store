"""Key-establishment variants added for the journal revision (SoT v1.16).

They exist to answer reviewers' questions and are not modes for real use:

* the 2 x 2 x 2 factorial on ML-KEM-768 decapsulation (batches Q and R): foreign calls per
  operation (1 or 4), allocation of a KEM object (no or yes) and manifest size (normal, or
  padded by the 1,056 bytes that separate ML-KEM from X25519);
* other implementations of the same algorithms in the same language (batch U): ML-KEM-768 from
  OpenSSL through pyca, X25519 from libsodium through PyNaCl;
* other parameter sets (batch U): ML-KEM-512 and ML-KEM-1024 from liboqs, one call each.

Every path runs the interpreter-lock-releasing ctypes.CDLL or the library's own binding.
"""

from __future__ import annotations

import ctypes
import os
import sys
from functools import cache, lru_cache

from cryptography.hazmat.primitives.asymmetric import mlkem as openssl_mlkem

from pqcstore.crypto import mlkem
from pqcstore.crypto.chunked_aead import IntegrityError
from pqcstore.crypto.oqs_runtime import KEM_NAME, install_path, oqs

PAD_BYTES = mlkem.CIPHERTEXT_BYTES - 32   # what ML-KEM-768 adds to an X25519 ciphertext
SEED_BYTES = 64
SECRET_BYTES = 32

# name -> (public key, private key, ciphertext) in bytes
PARAMETER_SETS = {"ML-KEM-512": (800, 1632, 768), "ML-KEM-1024": (1568, 3168, 1568)}


# ---------------------------------------------------------------- factorial on decapsulation

@cache
def _shim():
    suffix = "dylib" if sys.platform == "darwin" else "so"
    path = install_path() / f"libpqcshim.{suffix}"
    if not path.is_file():
        raise RuntimeError(f"{path} is missing; run scripts/build_shim.sh")
    lib = ctypes.CDLL(str(path))
    lib.pqc_decaps_alloc.restype = ctypes.c_int
    lib.pqc_decaps_alloc.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p,
                                     ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t]
    lib.pqc_nop.restype = ctypes.c_int
    lib.pqc_nop.argtypes = []
    return lib


@cache
def _oqs_calls():
    """liboqs entry points for the variant that allocates across four separate calls."""
    lib, _ = mlkem._direct(False)
    lib.OQS_KEM_free.restype = None
    lib.OQS_KEM_free.argtypes = [ctypes.c_void_p]
    lib.OQS_MEM_cleanse.restype = None
    lib.OQS_MEM_cleanse.argtypes = [ctypes.c_char_p, ctypes.c_size_t]
    return lib


def decapsulate_factorial(private_key: bytes, kem_ciphertext: bytes, calls: int,
                          allocate: bool) -> bytes:
    """ML-KEM-768 decapsulation with `calls` foreign calls, allocating a KEM object or not.

    calls=1, allocate=False is mode H1. calls=4, allocate=True makes the binding's four calls
    without its Python object, so P1 minus this variant is the cost of that Python layer.
    """
    mlkem._check("private key", private_key, mlkem.PRIVATE_KEY_BYTES)
    mlkem._check("KEM ciphertext", kem_ciphertext, mlkem.CIPHERTEXT_BYTES)
    if calls not in (1, 4):
        raise ValueError("calls must be 1 or 4")
    secret = ctypes.create_string_buffer(SECRET_BYTES)
    # Every variant allocates and cleanses the same scratch size, so only the two factors differ.
    scratch = ctypes.create_string_buffer(SECRET_BYTES)
    name = KEM_NAME.encode()
    if calls == 1 and allocate:
        status = _shim().pqc_decaps_alloc(name, secret, kem_ciphertext, private_key, scratch,
                                          SECRET_BYTES)
    elif calls == 1:
        lib, handle = mlkem._direct(False)
        status = lib.OQS_KEM_decaps(handle, secret, kem_ciphertext, private_key)
    elif allocate:
        lib = _oqs_calls()
        handle = lib.OQS_KEM_new(name)
        status = lib.OQS_KEM_decaps(handle, secret, kem_ciphertext, private_key)
        lib.OQS_MEM_cleanse(scratch, SECRET_BYTES)
        lib.OQS_KEM_free(handle)
    else:
        lib, handle = mlkem._direct(False)
        nop = _shim().pqc_nop
        nop()
        status = lib.OQS_KEM_decaps(handle, secret, kem_ciphertext, private_key)
        nop()
        nop()
    if status != 0:
        raise RuntimeError("ML-KEM-768 decapsulation failed")
    return secret.raw


def pad(ciphertext: bytes) -> bytes:
    return ciphertext + bytes(PAD_BYTES)


def unpad(stored: bytes) -> bytes:
    return stored[:-PAD_BYTES]


# ---------------------------------------------------------------- ML-KEM-768 from OpenSSL

def keypair_from_seed(seed: bytes) -> mlkem.KEMKeyPair:
    """liboqs key pair for a 64-byte FIPS 203 seed, so that OpenSSL and Go hold the same key."""
    with oqs().KeyEncapsulation(KEM_NAME) as kem:
        public_key = kem.generate_keypair_seed(seed)
        return mlkem.KEMKeyPair(public_key, kem.export_secret_key())


@lru_cache(maxsize=8)
def _openssl_public(raw: bytes):
    return openssl_mlkem.MLKEM768PublicKey.from_public_bytes(raw)


@lru_cache(maxsize=8)
def _openssl_private(seed: bytes):
    return openssl_mlkem.MLKEM768PrivateKey.from_seed_bytes(seed)


def openssl_encapsulate(public_key: bytes) -> tuple[bytes, bytes]:
    secret, ciphertext = _openssl_public(public_key).encapsulate()
    return ciphertext, secret


def openssl_decapsulate(seed: bytes, ciphertext: bytes) -> bytes:
    return _openssl_private(seed).decapsulate(ciphertext)


# ---------------------------------------------------------------- X25519 from libsodium

def sodium_send(recipient_raw: bytes) -> tuple[bytes, bytes]:
    from nacl import bindings

    private = os.urandom(32)
    return (bindings.crypto_scalarmult_base(private),
            bindings.crypto_scalarmult(private, recipient_raw))


def sodium_receive(private_raw: bytes, ephemeral_raw: bytes) -> bytes:
    from nacl import bindings, exceptions

    try:
        return bindings.crypto_scalarmult(private_raw, ephemeral_raw)
    except (exceptions.CryptoError, ValueError):  # low-order point
        raise IntegrityError("invalid X25519 ephemeral public key") from None


# ---------------------------------------------------------------- ML-KEM-512 and ML-KEM-1024

@cache
def _handle(name: str):
    lib, _ = mlkem._direct(False)
    handle = lib.OQS_KEM_new(name.encode())
    if not handle:
        raise RuntimeError(f"{name} is not enabled in this liboqs build")
    return lib, handle


def generate(name: str) -> mlkem.KEMKeyPair:
    with oqs().KeyEncapsulation(name) as kem:
        return mlkem.KEMKeyPair(kem.generate_keypair(), kem.export_secret_key())


def encapsulate(name: str, public_key: bytes) -> tuple[bytes, bytes]:
    pk_bytes, _, ct_bytes = PARAMETER_SETS[name]
    mlkem._check("public key", public_key, pk_bytes)
    lib, handle = _handle(name)
    ciphertext = ctypes.create_string_buffer(ct_bytes)
    secret = ctypes.create_string_buffer(SECRET_BYTES)
    if lib.OQS_KEM_encaps(handle, ciphertext, secret, public_key) != 0:
        raise RuntimeError(f"{name} encapsulation failed")
    return ciphertext.raw, secret.raw


def decapsulate(name: str, private_key: bytes, ciphertext: bytes) -> bytes:
    _, sk_bytes, ct_bytes = PARAMETER_SETS[name]
    mlkem._check("private key", private_key, sk_bytes)
    mlkem._check("KEM ciphertext", ciphertext, ct_bytes)
    lib, handle = _handle(name)
    secret = ctypes.create_string_buffer(SECRET_BYTES)
    if lib.OQS_KEM_decaps(handle, secret, ciphertext, private_key) != 0:
        raise RuntimeError(f"{name} decapsulation failed")
    return secret.raw
