# Literature search log (related work, Section III of the paper)

Date of search: 13 October 2026. Purpose: to check whether a measurement of per-object ML-KEM
(or Kyber) key establishment in an S3-compatible object store under concurrent load has been
published.

## Scope and limits

- Searched: arXiv, dblp and Semantic Scholar through a web search engine restricted to those
  three sites, plus two unrestricted open-web queries.
- IEEE Xplore and the ACM Digital Library were added on 21 December 2026 (last section).
- Not searched: IACR ePrint, Google Scholar. The paper words its novelty statement "to our
  knowledge" for this reason.
- This is a keyword search, not a systematic review: there was no second screener and no
  citation chasing beyond the works already cited.

## Inclusion criterion

A work is relevant if it measures post-quantum key establishment in a storage data path, or
measures S3 / object-store performance with client-side encryption.

## Queries and outcome

| # | Restriction | Query | Relevant hits |
|---|---|---|---|
| 1 | open web | ML-KEM OR Kyber "object storage" OR S3 client-side encryption benchmark concurrency per-object post-quantum | None. Vendor tutorials and primitive benchmarks only. |
| 2 | open web | post-quantum envelope encryption cloud storage performance evaluation MinIO ML-KEM-768 throughput | arXiv 2608.13138 (already cited as `prikutse2026`). No MinIO or S3 measurement. |
| 3 | arXiv, dblp, Semantic Scholar | ML-KEM object storage S3 client-side encryption performance concurrency | arXiv 2608.26777 (new, added as `junaid2026`); arXiv 2508.01694 (already cited as `rodriguez2025`). |
| 4 | arXiv, dblp, Semantic Scholar | Kyber envelope encryption cloud storage benchmark per-object key encapsulation throughput | arXiv 2503.12952 and 2508.01694 (both already cited). Primitive benchmarks only. |
| 5 | arXiv, dblp, Semantic Scholar | post-quantum cryptography MinIO OR Ceph OR "object store" evaluation KEM data at rest | arXiv 2608.13138 (already cited). Otherwise patents and general surveys. |
| 6 | arXiv, dblp, Semantic Scholar | post-quantum hybrid KEM X-Wing performance storage encryption measurement | None for storage. Hybrid-KEM measurements found were for TLS and the Noise protocol. |

## Result

No work found measures per-object ML-KEM in an S3-compatible store under concurrent clients.
The closest are two 2026 preprints on hybrid post-quantum cloud-storage designs:

- arXiv 2608.13138 (Prikutse et al.): signature amortization over file batches.
- arXiv 2608.26777 (Junaid): a client-side hybrid encryption architecture with self-hosted key
  management; per its abstract it reports per-operation latency on a microcontroller and a
  server, not an object-store workload, concurrent clients or queueing.

Both are described in the paper from their abstracts only.

## Extension of 21 December 2026: IEEE Xplore and ACM Digital Library

IEEE Xplore was queried through its own search form (metadata search, all years and types).

| # | Query | Records | Relevant |
|---|---|---|---|
| 7 | ("ML-KEM" OR "Kyber") AND ("object storage" OR "cloud storage" OR "S3") | 37 | None |
| 8 | ("post-quantum") AND ("envelope encryption" OR "client-side encryption" OR "object storage" OR "object store") | 2 | None |
| 9 | ("ML-KEM" OR "Kyber" OR "X-Wing") AND ("MinIO" OR "object storage" OR "envelope encryption") | 0 | None |

All titles were read, and the opening of the abstract where title or abstract mentioned storage, S3,
throughput or envelope encryption. The records propose security architectures (several with
blockchain or federated learning), survey post-quantum cryptography, accelerate Kyber in hardware or
on ARM NEON, or benchmark the algorithm alone. One record is marked as retracted.

The ACM Digital Library's own search page refused automated access, so it was searched through a
general web search engine restricted to dl.acm.org:

| # | Query | Records shown | Relevant |
|---|---|---|---|
| 10 | post-quantum key encapsulation ML-KEM cloud object storage encryption at rest performance | 10 | None |

They are ML-KEM implementations and accelerators, TLS and smart-grid studies, and RFC 9936 (ML-KEM
in CMS). This is weaker than a search of the library itself; an author with access can repeat query 7
there.
