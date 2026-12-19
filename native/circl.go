// The same algorithms from a second Go library, Cloudflare CIRCL (SoT v1.16, batch V). Reads the
// objects of modes B2 and P1; only the key-recovery call differs from the standard library path.
package main

import (
	"errors"

	"github.com/cloudflare/circl/dh/x25519"
	"github.com/cloudflare/circl/kem/mlkem/mlkem768"
)

type circlKeys struct {
	x25519 x25519.Key
	mlkem  *mlkem768.PrivateKey
}

func newCirclKeys(x25519SK, mlkemSeed []byte) (*circlKeys, error) {
	if len(x25519SK) != x25519.Size || len(mlkemSeed) != mlkem768.KeySeedSize {
		return nil, errors.New("bad key length")
	}
	k := &circlKeys{}
	copy(k.x25519[:], x25519SK)
	_, k.mlkem = mlkem768.NewKeyFromSeed(mlkemSeed)
	return k, nil
}

func (k *circlKeys) recover(mode string, keCT []byte) ([]byte, error) {
	secret := make([]byte, 32)
	switch mode {
	case "B2":
		if len(keCT) != x25519.Size {
			return nil, errors.New("bad X25519 public key length")
		}
		var public, shared x25519.Key
		copy(public[:], keCT)
		if !x25519.Shared(&shared, &k.x25519, &public) {
			return nil, errors.New("low-order X25519 point")
		}
		copy(secret, shared[:])
		return secret, nil
	case "P1":
		if len(keCT) != mlkem768.CiphertextSize {
			return nil, errors.New("bad ML-KEM ciphertext length")
		}
		k.mlkem.DecapsulateTo(secret, keCT)
		return secret, nil
	}
	return nil, errors.New("CIRCL path supports B2 and P1 only")
}
