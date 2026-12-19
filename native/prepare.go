package main

import (
	"bytes"
	"context"
	"crypto/rand"
	"encoding/json"
	"fmt"
	"net/http"
	"os"

	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
)

func newClient(endpoint string, transport http.RoundTripper) (*minio.Client, error) {
	return minio.New(endpoint, &minio.Options{
		Creds:     credentials.NewStaticV4(os.Getenv("MINIO_ROOT_USER"), os.Getenv("MINIO_ROOT_PASSWORD"), ""),
		Secure:    false,
		Transport: transport,
		Region:    "us-east-1",
	})
}

// prepareHPKE writes objects for the HPKE modes (the Python client does not write them) and adds
// them to the fixture file, data first and manifest last, as the commit protocol requires.
func prepareHPKE(path string, keys *Keys, fx *fixture, count int) error {
	client, err := newClient(fx.Endpoint, nil)
	if err != nil {
		return err
	}
	for mode := range hpkeModes {
		fx.Objects[mode] = nil
		for i := 0; i < count; i++ {
			plaintext := make([]byte, fx.Size)
			rand.Read(plaintext)
			name := fmt.Sprintf("native/%s/get-%d", mode, i)
			manifest, stored, err := SealHPKE(mode, keys.HPKE[mode].PublicKey(),
				map[string]string{"tenant": "research", "bucket": fx.Bucket, "object_key": name,
					"object_version": rand.Text()}, plaintext, 4*1024*1024)
			if err != nil {
				return err
			}
			entry := fixtureObject{Manifest: name + ".pqcs/manifest.json", Data: name + ".pqcs/data.enc"}
			for _, o := range []struct {
				key  string
				body []byte
			}{{entry.Data, stored}, {entry.Manifest, manifest}} {
				if _, err := client.PutObject(context.Background(), fx.Bucket, o.key,
					bytes.NewReader(o.body), int64(len(o.body)), minio.PutObjectOptions{}); err != nil {
					return err
				}
			}
			fx.Objects[mode] = append(fx.Objects[mode], entry)
		}
	}
	out, err := json.Marshal(fx)
	if err != nil {
		return err
	}
	return os.WriteFile(path, out, 0o600)
}
