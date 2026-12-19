"""Journal-revision variants agree with the implementations they are compared against (v1.16)."""

import os

import pytest

from pqcstore.crypto import mlkem, variants
from pqcstore.crypto.envelope import decrypt_bytes, encrypt_bytes
from pqcstore.crypto.modes import MODES, generate_recipient


@pytest.fixture(scope="module")
def keys():
    return generate_recipient()


@pytest.mark.parametrize("calls", [1, 4])
@pytest.mark.parametrize("allocate", [False, True])
def test_factorial_paths_return_the_same_secret(keys, calls, allocate):
    ciphertext, secret = mlkem.encapsulate(keys[0].mlkem)
    assert variants.decapsulate_factorial(keys[1].mlkem, ciphertext, calls, allocate) == secret
    assert mlkem.decapsulate(keys[1].mlkem, ciphertext) == secret


def test_factorial_rejects_other_call_counts(keys):
    ciphertext, _ = mlkem.encapsulate(keys[0].mlkem)
    with pytest.raises(ValueError):
        variants.decapsulate_factorial(keys[1].mlkem, ciphertext, 2, False)


def test_openssl_and_liboqs_interoperate(keys):
    public, private = keys
    ciphertext, secret = mlkem.encapsulate(public.mlkem)
    assert variants.openssl_decapsulate(private.mlkem_seed, ciphertext) == secret
    ciphertext, secret = variants.openssl_encapsulate(public.mlkem)
    assert mlkem.decapsulate(private.mlkem, ciphertext) == secret


def test_libraries_read_each_others_secrets(keys, identity):
    """S2 and B2, and O1 and P1, differ only in the library, so each recovers the other's key."""
    public, private = keys
    for writer, reader in (("S2", "B2"), ("B2", "S2"), ("O1", "P1"), ("P1", "O1")):
        ciphertext, secret = MODES[writer].establish(public)
        assert MODES[reader].recover(private, ciphertext) == secret


def test_padding_equals_the_x25519_to_mlkem_step(keys, identity):
    sizes = {m: len(encrypt_bytes(keys[0], identity, b"x", 1024, m, None)[0])
             for m in ("F100", "F101", "P1", "B2", "C2")}
    assert variants.PAD_BYTES == 1056
    # JSON carries the ciphertext in base64, so 1,056 bytes become 1,408 characters.
    assert sizes["F101"] - sizes["F100"] == 1408


def test_round_trip_under_threads(keys, identity):
    """The benchmark calls these from many threads at once."""
    from concurrent.futures import ThreadPoolExecutor

    public, private = keys
    modes = [m for m in MODES if m.startswith(("F", "K")) or m in ("O1", "S2")]

    def once(i):
        mode, data = modes[i % len(modes)], os.urandom(2000)
        manifest, stored = encrypt_bytes(public, identity, data, 1024, mode, None)
        return decrypt_bytes(private, manifest, stored, identity, mode=mode) == data

    with ThreadPoolExecutor(16) as pool:
        assert all(pool.map(once, range(400)))
