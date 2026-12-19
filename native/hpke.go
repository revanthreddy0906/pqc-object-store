// HPKE objects (SoT v1.16): the standard construction (RFC 9180, with the ML-KEM-768 and
// X25519+ML-KEM-768 KEMs) in place of the study's own key derivation and nonce scheme.
//
// HPKE base mode, HKDF-SHA256, AES-256-GCM. The object context is the HPKE info; every chunk is
// one HPKE message, so nonces come from HPKE's sequence number, and the chunk index, length and
// final flag stay in the associated data because HPKE leaves truncation to the application.
package main

import (
	"crypto/ecdh"
	"crypto/hpke"
	"crypto/sha256"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"errors"
	"fmt"
)

const hpkeDomain = "pqc-s3-hpke-v1"

// HPKE modes and the mode of the study's own envelope that uses the same KEM.
var hpkeModes = map[string]string{"HB2": "B2", "HP1": "P1", "HP3": "P3"}

type hpkeManifest struct {
	Context json.RawMessage `json:"context"`
	Enc     string          `json:"enc"`
}

func hpkeKEM(mode string) (hpke.KEM, error) {
	switch mode {
	case "HB2":
		return hpke.DHKEM(ecdh.X25519()), nil
	case "HP1":
		return hpke.MLKEM768(), nil
	case "HP3":
		return hpke.MLKEM768X25519(), nil
	}
	return nil, fmt.Errorf("not an HPKE mode: %q", mode)
}

func newHPKEKeys(x25519SK, mlkemSeed, xwingSeed []byte) (map[string]hpke.PrivateKey, error) {
	keys := map[string]hpke.PrivateKey{}
	for mode, raw := range map[string][]byte{"HB2": x25519SK, "HP1": mlkemSeed, "HP3": xwingSeed} {
		kem, err := hpkeKEM(mode)
		if err != nil {
			return nil, err
		}
		if keys[mode], err = kem.NewPrivateKey(raw); err != nil {
			return nil, fmt.Errorf("%s: %w", mode, err)
		}
	}
	return keys, nil
}

func hpkeInfo(context []byte) []byte {
	return append(append([]byte(hpkeDomain), 0), context...)
}

func chunkAAD(context []byte) []byte {
	aad := make([]byte, len(context)+13)
	copy(aad, context)
	return aad
}

func setChunk(aad []byte, index, length int, final bool) {
	n := len(aad) - 13
	binary.BigEndian.PutUint64(aad[n:], uint64(index))
	binary.BigEndian.PutUint32(aad[n+8:], uint32(length))
	aad[n+12] = 0
	if final {
		aad[n+12] = 1
	}
}

// SealHPKE returns the manifest and the stored ciphertext of one object.
func SealHPKE(mode string, pk hpke.PublicKey, identity map[string]string, plaintext []byte,
	chunkSize int) ([]byte, []byte, error) {
	count := max(1, (len(plaintext)+chunkSize-1)/chunkSize)
	fields := map[string]any{"mode": mode, "chunk_size": chunkSize, "chunk_count": count,
		"plaintext_size": len(plaintext), "aead": "AES-256-GCM", "kdf": "HPKE-HKDF-SHA256"}
	for k, v := range identity {
		fields[k] = v
	}
	context, err := json.Marshal(fields) // map keys are sorted: a canonical form
	if err != nil {
		return nil, nil, err
	}
	enc, sender, err := hpke.NewSender(pk, hpke.HKDFSHA256(), hpke.AES256GCM(), hpkeInfo(context))
	if err != nil {
		return nil, nil, err
	}
	aad := chunkAAD(context)
	var stored []byte
	for i := 0; i < count; i++ {
		part := plaintext[i*chunkSize : min(len(plaintext), (i+1)*chunkSize)]
		setChunk(aad, i, len(part), i == count-1)
		sealed, err := sender.Seal(aad, part)
		if err != nil {
			return nil, nil, err
		}
		stored = append(stored, sealed...)
	}
	manifest, err := json.Marshal(hpkeManifest{context, base64.StdEncoding.EncodeToString(enc)})
	return manifest, stored, err
}

func (k *Keys) openHPKE(mode string, manifestBytes, data []byte) ([32]byte, int, error) {
	var none [32]byte
	var m hpkeManifest
	if err := json.Unmarshal(manifestBytes, &m); err != nil {
		return none, 0, err
	}
	var ctx objectContext
	if err := json.Unmarshal(m.Context, &ctx); err != nil {
		return none, 0, err
	}
	if ctx.Mode != mode {
		return none, 0, fmt.Errorf("mode mismatch: manifest %q, expected %q", ctx.Mode, mode)
	}
	if ctx.ChunkCount < 1 || ctx.ChunkSize < 1 {
		return none, 0, errors.New("invalid chunk layout")
	}
	enc, err := base64.StdEncoding.DecodeString(m.Enc)
	if err != nil {
		return none, 0, err
	}
	recipient, err := hpke.NewRecipient(enc, k.HPKE[mode], hpke.HKDFSHA256(), hpke.AES256GCM(),
		hpkeInfo(m.Context))
	if err != nil {
		return none, 0, err
	}
	hash := sha256.New()
	aad := chunkAAD(m.Context)
	total, offset := 0, 0
	for i := 0; i < ctx.ChunkCount; i++ {
		length, final := ctx.ChunkSize, i == ctx.ChunkCount-1
		if final {
			length = ctx.PlaintextSize - ctx.ChunkSize*(ctx.ChunkCount-1)
		}
		end := offset + length + tagBytes
		if length < 0 || end > len(data) {
			return none, 0, errors.New("ciphertext truncated")
		}
		setChunk(aad, i, length, final)
		plain, err := recipient.Open(aad, data[offset:end])
		if err != nil {
			return none, 0, fmt.Errorf("chunk %d: %w", i, err)
		}
		hash.Write(plain)
		total += len(plain)
		offset = end
	}
	if offset != len(data) {
		return none, 0, errors.New("trailing data after the final chunk")
	}
	var sum [32]byte
	copy(sum[:], hash.Sum(nil))
	return sum, total, nil
}
