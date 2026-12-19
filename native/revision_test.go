package main

import (
	"crypto/rand"
	"crypto/sha256"
	"encoding/json"
	"os"
	"runtime"
	"testing"
)

func loadVectors(t *testing.T) (vectorFile, *Keys) {
	raw, err := os.ReadFile("testdata/vectors.json")
	if err != nil {
		t.Fatal(err)
	}
	var f vectorFile
	if err := json.Unmarshal(raw, &f); err != nil {
		t.Fatal(err)
	}
	keys, err := NewKeys(unhex(t, f.X25519SK), unhex(t, f.MLKEMSeed), unhex(t, f.XwingSeed))
	if err != nil {
		t.Fatal(err)
	}
	return f, keys
}

// CIRCL must open the same Python-written objects as the standard library.
func TestCirclOpensPythonObjects(t *testing.T) {
	f, keys := loadVectors(t)
	var err error
	if keys.Circl, err = newCirclKeys(unhex(t, f.X25519SK), unhex(t, f.MLKEMSeed)); err != nil {
		t.Fatal(err)
	}
	opened := 0
	for _, v := range f.Vectors {
		if v.Mode != "B2" && v.Mode != "P1" {
			continue
		}
		data := unhex(t, v.Ciphertext)
		sum, n, err := keys.Open(v.Mode, unhex(t, v.Manifest), data)
		if err != nil || n != v.Size || sum != [32]byte(unhex(t, v.SHA256)) {
			t.Fatalf("%s size %d: %v", v.Mode, v.Size, err)
		}
		data[len(data)-1] ^= 1
		if _, _, err := keys.Open(v.Mode, unhex(t, v.Manifest), data); err == nil {
			t.Fatalf("%s: modified ciphertext accepted", v.Mode)
		}
		opened++
	}
	if opened < 6 {
		t.Fatalf("only %d vectors opened", opened)
	}
}

func TestHPKEObjects(t *testing.T) {
	_, keys := loadVectors(t)
	const chunk = 1024
	for mode := range hpkeModes {
		for _, size := range []int{0, 5, chunk, 3*chunk + 7} {
			plain := make([]byte, size)
			rand.Read(plain)
			manifest, data, err := SealHPKE(mode, keys.HPKE[mode].PublicKey(),
				map[string]string{"object_key": "a"}, plain, chunk)
			if err != nil {
				t.Fatal(err)
			}
			sum, n, err := keys.Open(mode, manifest, data)
			if err != nil || n != size || sum != sha256.Sum256(plain) {
				t.Fatalf("%s size %d: %v", mode, size, err)
			}
			reject := func(what, as string, m, d []byte) {
				if _, _, err := keys.Open(as, m, d); err == nil {
					t.Fatalf("%s size %d: %s accepted", mode, size, what)
				}
			}
			flipped := append([]byte(nil), data...)
			flipped[0] ^= 1
			reject("modified ciphertext", mode, manifest, flipped)
			reject("truncation", mode, manifest, data[:len(data)-1])
			reject("extension", mode, manifest, append(append([]byte(nil), data...), 0))
			reject("wrong mode", hpkeModes[mode], manifest, data)
			if size > 2*chunk { // swap two full chunks
				step := chunk + tagBytes
				swapped := append(append(append([]byte(nil), data[step:2*step]...), data[:step]...), data[2*step:]...)
				reject("reordered chunks", mode, manifest, swapped)
			}
			other, _, _ := SealHPKE(mode, keys.HPKE[mode].PublicKey(),
				map[string]string{"object_key": "b"}, plain, chunk)
			reject("another object's manifest", mode, other, data)
		}
	}
}

var sink []byte // a package variable, so the allocations below reach the heap

func TestRuntimeStatistics(t *testing.T) {
	a := readRuntime()
	for i := 0; i < 2000; i++ {
		sink = make([]byte, 1<<16)
	}
	runtime.GC()
	out := map[string]any{}
	readRuntime().since(a, 1, 10, out)
	if out["alloc_bytes_per_req"].(float64) <= 0 || out["gc_cycles"].(uint64) == 0 {
		t.Fatalf("no allocation recorded: %v", out)
	}
}
