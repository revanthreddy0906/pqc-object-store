"""Several client hosts agree on one start time per run (SoT v1.16)."""

import threading

import pytest

from pqcstore.benchmark.peers import Peers
from pqcstore.settings import Settings


class Memory:
    def __init__(self):
        self.data, self.lock = {}, threading.Lock()

    def write(self, key, data):
        with self.lock:
            self.data[key] = data

    def read(self, key):
        with self.lock:
            return self.data.get(key)


def test_all_hosts_get_the_same_start():
    store, starts = Memory(), {}

    def host(i):
        starts[i] = Peers(3, i, "t").agree_start(store, "run-1", lead_s=i, poll_s=0.01)

    threads = [threading.Thread(target=host, args=(i,)) for i in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(set(starts.values())) == 1
    assert starts[0] == max(float(v) for v in store.data.values())  # the slowest host decides


def test_a_missing_host_is_reported():
    with pytest.raises(TimeoutError, match=r"\[1\]"):
        Peers(2, 0, "t").agree_start(Memory(), "run-1", timeout_s=0.05, poll_s=0.01)


def test_peers_from_environment(monkeypatch):
    monkeypatch.delenv("PQC_PEERS", raising=False)
    assert Peers.from_env() is None
    for name, value in (("PQC_PEERS", "2"), ("PQC_PEER_ID", "1"), ("PQC_PEER_TOKEN", "x")):
        monkeypatch.setenv(name, value)
    assert Peers.from_env() == Peers(2, 1, "x")
    monkeypatch.setenv("PQC_PEER_ID", "2")
    with pytest.raises(ValueError):
        Peers.from_env()


def test_workers_spread_over_nodes(monkeypatch):
    base = Settings("one:9000", "u", "p", False, "b")
    monkeypatch.delenv("PQC_S3_ENDPOINTS", raising=False)
    assert base.for_worker(3) is base
    monkeypatch.setenv("PQC_S3_ENDPOINTS", "a:9000, b:9000,c:9000")
    assert [base.for_worker(i).s3_endpoint for i in range(4)] == ["a:9000", "b:9000", "c:9000",
                                                                 "a:9000"]
