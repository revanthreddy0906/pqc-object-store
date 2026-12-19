// What the Go runtime itself costs during the measured window (SoT v1.16, batch T): garbage
// collection CPU and the time runnable goroutines wait for a processor. Reading these counters
// happens only at the two ends of the window.
package main

import (
	"math"
	"runtime/metrics"
)

const (
	metricGC      = "/cpu/classes/gc/total:cpu-seconds"
	metricCycles  = "/gc/cycles/total:gc-cycles"
	metricAlloc   = "/gc/heap/allocs:bytes"
	metricLatency = "/sched/latencies:seconds"
)

type runtimeStats struct {
	gcSeconds, allocBytes float64
	cycles                uint64
	waits                 *metrics.Float64Histogram
}

func readRuntime() runtimeStats {
	samples := []metrics.Sample{{Name: metricGC}, {Name: metricCycles}, {Name: metricAlloc}, {Name: metricLatency}}
	metrics.Read(samples)
	h := samples[3].Value.Float64Histogram()
	// Read reuses histogram memory between calls only for the same sample slice; copy to be safe.
	waits := &metrics.Float64Histogram{Counts: append([]uint64(nil), h.Counts...),
		Buckets: append([]float64(nil), h.Buckets...)}
	return runtimeStats{samples[0].Value.Float64(), float64(samples[2].Value.Uint64()),
		samples[1].Value.Uint64(), waits}
}

// since adds the differences to the run's output.
func (b runtimeStats) since(a runtimeStats, window float64, requests int, out map[string]any) {
	out["gc_cores"] = (b.gcSeconds - a.gcSeconds) / window
	out["gc_cycles"] = b.cycles - a.cycles
	var n, sum float64
	for i, c := range b.waits.Counts {
		delta := float64(c - a.waits.Counts[i])
		low, high := b.waits.Buckets[i], b.waits.Buckets[i+1]
		if math.IsInf(low, -1) {
			low = 0
		}
		if math.IsInf(high, 1) {
			high = low
		}
		n += delta
		sum += delta * (low + high) / 2
	}
	if n > 0 {
		out["sched_wait_mean_us"] = sum / n * 1e6
	}
	if requests > 0 {
		out["alloc_bytes_per_req"] = (b.allocBytes - a.allocBytes) / float64(requests)
		out["sched_wait_us_per_req"] = sum * 1e6 / float64(requests)
	}
}
