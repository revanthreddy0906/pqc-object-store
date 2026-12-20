# Pre-registration timestamps

Each pre-registration is an entry in the versioned project specification
(`docs/build_sot.py`, built into `docs/source-of-truth.pdf`). The times below are from GitHub's
repository activity log (`gh api repos/revanthreddy0906/pqc-object-store/activity`), which
records when each commit was pushed and which the authors cannot edit. Commit author dates are
not used, because an author can set them freely.

| Version | Content | Commit | Pushed (UTC) | First run of the data it governs (UTC) |
|---|---|---|---|---|
| v1.8 | Confirmatory campaign: primary family, TOST, Holm, repetitions, stall rule, queueing split, session grid, batches E–I | `33ea9ce` | 2026-10-10 16:19:00 | Batch E, first attempt: 2026-10-11 11:53:06 (discarded); second: 2026-10-11 17:09:50 |
| v1.11 | Batch J (padded-manifest control) with its decision rule; batch K (64 KiB PUT, 50 repetitions) | `7741ece` | 2026-10-13 05:16:05 | Batch J: 2026-10-13 05:31:22 |
| v1.12 | Batch L (binding controls H1, G1) with its decision rule; predictions for the CPU decomposition | `f0c6b77` | 2026-10-13 05:36:24 | Batch L: after batches J and K |
| v1.13 | Diagnostic batches M and MT (allocator hypothesis); disclosure of overlapping transfers | `a21babe` | 2026-10-13 (see activity log) | Batches M, MT: after batch L |
| v1.16 | Journal-revision experiments, batches Q–Z, with their decision rules | `8e4772d` | 2026-12-19 (see activity log) | Batch Q: 2026-12-19 17:32:37; T and V: 2026-12-19 21:36:17; R: 2026-12-20 09:02:43; S: 2026-12-20 10:02:32; Y: 2026-12-20 13:26:19 |
| v1.17 | Storage server changed to Ddsv6 for all of batches Q–Z (quota for LSv3 not granted); rules unchanged | `48be67d` | 2026-12-19 (see activity log) | As v1.16 |
| v1.18 | Batch KMS: remote key service compared with local RSA-3072, descriptive | `3cefd69` | 2026-12-19 (see activity log) | Batch KMS: 2026-12-20 01:01:01 |

The next commit splits the v1.16 entry over several table rows, because it was too long for one
row of the PDF. Its words are unchanged.

## Deviations of batches Q to Z

- **Commits not pushed before the runs.** Batches R and S ran from `5359d0b` and batch Y from
  `a8ad75c`. Both were local at that time. They differ from the pushed `faf5228` only in the Azure
  deployment scripts, `.gitignore` and the added trial configuration `config/trial-y.yaml`.
- **Trials.** Short trial runs (`trial-a`, `trial-b`, one repetition of the native batches, `trial-y`)
  preceded each part, as registered in v1.17. They are kept and supply no result.
- **Added measurements.** CPU, disk and network of the four storage nodes of batch Y were logged
  with `sar`; this was not registered and is descriptive.
- **Added comparisons.** K5/H1 and K10/H1 (same calling path) and the byte accounting of the
  1 Gbit/s condition were chosen during analysis.

## Limits of this evidence

- **The repository was private until 14 October 2026.** Entries up to v1.14 could not be observed
  by outsiders when they were pushed. v1.16 was pushed to the public repository.
- **v1.12 was pushed five minutes after batch J started.** It governs batch L, which had not
  started, and it fixes a prediction for batch J's ML-KEM/X25519 ratio. No batch J data had been
  downloaded or analysed at that point; only the request counts of its first two runs had been
  seen in the run log. This is stated in the v1.12 entry itself.
- **Analyses not pre-specified** are listed in the paper (Section VI-H) and are exploratory.
- GitHub's activity log is retained by the service, not by an independent registry such as OSF.
  It is third-party evidence, but not a formal registration.
