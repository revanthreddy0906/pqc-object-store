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
| v1.16 | Journal-revision experiments, batches Q–Z, with their decision rules | `8e4772d` | 2026-12-19 (see activity log) | None yet |
| v1.17 | Storage server changed to Ddsv6 for all of batches Q–Z (quota for LSv3 not granted); rules unchanged | `48be67d` | 2026-12-19 (see activity log) | None yet |
| v1.18 | Batch KMS: remote key service compared with local RSA-3072, descriptive | `3cefd69` | 2026-12-19 (see activity log) | None yet |

The next commit splits the v1.16 entry over several table rows, because it was too long for one
row of the PDF. Its words are unchanged.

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
