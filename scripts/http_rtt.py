"""Round-trip time of small requests on one open connection: http_rtt.py SERVER_IP COUNT"""
import http.client
import json
import sys
import time

connection = http.client.HTTPConnection(sys.argv[1], 9000, timeout=30)
times = []
for _ in range(int(sys.argv[2])):
    start = time.perf_counter()
    connection.request("GET", "/minio/health/live")
    connection.getresponse().read()
    times.append((time.perf_counter() - start) * 1e3)
times.sort()
print(json.dumps({"http_rtt_ms": {"p50": round(times[len(times) // 2], 3),
                                  "p99": round(times[int(len(times) * 0.99)], 3),
                                  "max": round(times[-1], 3)}}))
