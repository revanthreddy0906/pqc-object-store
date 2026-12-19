"""Batch KMS (SoT v1.18): unwrapping one 32-byte secret locally and in a remote key service.

Runs on an Azure machine whose identity may use the key. Three operations, in random order
within each repetition, one at a time on one open TLS connection:
  local   RSA-OAEP-256 with a 3072-bit key in this process (OpenSSL, as mode R3)
  remote  the same operation with a key that stays in Azure Key Vault
  api     reading the public key from the vault: its request cost without an RSA operation
    kms_latency.py VAULT KEY OUTPUT.jsonl [REPETITIONS] [OPERATIONS]
"""
import base64
import http.client
import json
import os
import random
import sys
import time
import urllib.request

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

VERSION = "7.4"
OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def machine_token() -> str:
    url = ("http://169.254.169.254/metadata/identity/oauth2/token"
           "?api-version=2018-02-01&resource=https://vault.azure.net")
    request = urllib.request.Request(url, headers={"Metadata": "true"})
    return json.load(urllib.request.urlopen(request, timeout=10))["access_token"]


class Vault:
    def __init__(self, name: str, key: str) -> None:
        self.connection = http.client.HTTPSConnection(f"{name}.vault.azure.net", timeout=30)
        self.headers = {"Authorization": f"Bearer {machine_token()}", "Content-Type": "application/json"}
        self.path = f"/keys/{key}"
        status, body = self.call("GET", self.path)
        if status != 200:
            raise SystemExit(f"cannot read the key: HTTP {status}")
        self.jwk = json.loads(body)["key"]
        self.path = "/keys/" + self.jwk["kid"].split("/keys/")[1]   # key and version

    def call(self, method: str, path: str, body: str | None = None) -> tuple[int, bytes]:
        self.connection.request(method, f"{path}?api-version={VERSION}", body, self.headers)
        response = self.connection.getresponse()
        return response.status, response.read()


def main() -> None:
    name, key, output = sys.argv[1:4]
    repetitions = int(sys.argv[4]) if len(sys.argv) > 4 else 10
    operations = int(sys.argv[5]) if len(sys.argv) > 5 else 200
    vault = Vault(name, key)
    remote_key = rsa.RSAPublicNumbers(int.from_bytes(unb64(vault.jwk["e"])),
                                      int.from_bytes(unb64(vault.jwk["n"]))).public_key()
    if remote_key.key_size != 3072:
        raise SystemExit(f"expected a 3072-bit key, got {remote_key.key_size}")
    local_key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    order = random.Random(20261280)

    def local() -> bool:
        return local_key.decrypt(local_wrapped, OAEP) == secret

    def remote() -> bool:
        status, body = vault.call("POST", vault.path + "/unwrapkey", remote_body)
        return status == 200 and unb64(json.loads(body)["value"]) == secret

    def api() -> bool:
        return vault.call("GET", vault.path)[0] == 200

    with open(output, "w") as out:
        for repetition in range(1, repetitions + 1):
            for operation in order.sample([local, remote, api], 3):
                times, failures = [], 0
                for index in range(operations + 10):   # the first ten warm up
                    secret = os.urandom(32)
                    local_wrapped = local_key.public_key().encrypt(secret, OAEP)
                    remote_body = json.dumps({"alg": "RSA-OAEP-256",
                                              "value": b64(remote_key.encrypt(secret, OAEP))})
                    start = time.perf_counter_ns()
                    ok = operation()
                    elapsed = time.perf_counter_ns() - start
                    if index >= 10:
                        times.append(elapsed)
                        failures += not ok
                out.write(json.dumps({"repetition": repetition, "operation": operation.__name__,
                                      "failures": failures, "latency_ns": times}) + "\n")
                print(f"rep {repetition} {operation.__name__}: median "
                      f"{sorted(times)[len(times) // 2] / 1e6:.3f} ms, {failures} failed", flush=True)


if __name__ == "__main__":
    main()
