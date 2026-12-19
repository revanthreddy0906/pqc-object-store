"""Start barrier for runs measured by several client hosts at once (SoT v1.16, batch Y).

Every host executes the same configuration, so run k is the same cell everywhere. Before each
run a host stores the earliest start it can meet under a key shared by all hosts, waits until
every peer has done so, and starts at the latest of these times. The store under test carries
the few bytes this needs, before the timed window. Host clocks must be synchronized (chrony);
an error of a few milliseconds is negligible against a 20 s window.

    PQC_PEERS=2  PQC_PEER_ID=0|1  PQC_PEER_TOKEN=<same on all hosts, new for every launch>
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Protocol


class ByteStore(Protocol):
    def write(self, key: str, data: bytes) -> None: ...
    def read(self, key: str) -> bytes | None: ...


@dataclass(frozen=True)
class Peers:
    count: int
    peer_id: int
    token: str

    @classmethod
    def from_env(cls) -> Peers | None:
        count = int(os.environ.get("PQC_PEERS", "1"))
        if count <= 1:
            return None
        peer_id, token = int(os.environ["PQC_PEER_ID"]), os.environ["PQC_PEER_TOKEN"]
        if not 0 <= peer_id < count or not token:
            raise ValueError("PQC_PEER_ID must be below PQC_PEERS and PQC_PEER_TOKEN set")
        return cls(count, peer_id, token)

    def agree_start(self, store: ByteStore, run_id: str, lead_s: float = 2.0,
                    timeout_s: float = 600.0, poll_s: float = 0.1) -> float:
        """Return the common start time of this run, as a Unix timestamp."""
        prefix = f"barrier/{self.token}/{run_id}/"
        store.write(f"{prefix}{self.peer_id}", repr(time.time() + lead_s).encode())
        deadline = time.monotonic() + timeout_s
        proposals: dict[int, float] = {}
        while len(proposals) < self.count:
            for peer in range(self.count):
                if peer not in proposals:
                    data = store.read(f"{prefix}{peer}")
                    if data is not None:
                        proposals[peer] = float(data)
            if len(proposals) < self.count:
                if time.monotonic() > deadline:
                    missing = sorted(set(range(self.count)) - set(proposals))
                    raise TimeoutError(f"peers {missing} did not reach run {run_id}")
                time.sleep(poll_s)
        return max(proposals.values())


class MinioByteStore:
    """The barrier's objects, kept in the benchmark bucket."""

    def __init__(self, bucket: str) -> None:
        from pqcstore.settings import Settings
        from pqcstore.storage.minio_store import MinioStore

        self._client = MinioStore(Settings.from_env()).client
        self._bucket = bucket

    def write(self, key: str, data: bytes) -> None:
        import io

        self._client.put_object(self._bucket, key, io.BytesIO(data), len(data))

    def read(self, key: str) -> bytes | None:
        from minio.error import S3Error

        response = None
        try:
            response = self._client.get_object(self._bucket, key)
            return response.read()
        except S3Error as error:
            if error.code in ("NoSuchKey", "NoSuchObject"):
                return None
            raise
        finally:
            if response is not None:
                response.close()
                response.release_conn()
