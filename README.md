# Robosled evidence

Records of the acceptance runs of [Robosled](https://github.com/robosled/robosled), formerly `coreslot-evidence`.
Each directory holds the raw records, the harness that produced them and, from 1.0 on, the scripts that compute the
verdicts and a README. A README says what was run, on which machine, the criteria fixed beforehand, and the
verdicts.

| Directory | What it holds |
|---|---|
| [`1.0/burnin/`](1.0/burnin/) | The Linux burn-in of the 1.0.0 candidate: two GitHub-hosted runners (x86_64, arm64) and two EC2 instances (m7i.xlarge, m8g.xlarge), with the kit that ran it |
| [`air-v04/`](air-v04/) | The records of coreslot 0.4's three acceptance runs, 2026-11-02 and 2026-11-03 (see below) |

## The 1.0.0 candidate and release

The 1.0 runs tested a release candidate, `C`. The release, `R`, is tagged from a commit whose build inputs are the
same as `C`'s.

- **Candidate `C`:** `db1b9580883e820a50bc05c462899d8b599ea4c5` on `robosled/robosled`. It was built by the release
  workflow on 2026-12-14, without publishing. The archives' checksums and build attestations were verified before
  any run.

  | Target | Archive sha256 | Binary sha256 |
  |---|---|---|
  | darwin arm64 | `707f6687a1f02872b37ce89406833d48db3a20832a698f21e62bb2e2039e42d0` | `67bc1314d13ec440a6b042f3e08d35401513c4a72b84b497b53fab9eae8f6cbe` |
  | linux amd64 | `75766b6adc0740a7ac0d7a531b908ab0ed2a36b55d0fb060d85f42dabfab1a7f` | `8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61` |
  | linux arm64 | `d529bdc7bf66f703ca3bafe76479f7e700750e70f78b476baeb9ceb7fa5d1a8f` | `12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb` |

- **Release `R`:** filled after the tag.
- **The build-input diff from `C` to `R`, and the released binaries' sha256 compared with `C`'s:** filled after the tag.

## air-v04

`air-v04/record/`, `record-2/` and `record-3/` are the records of coreslot 0.4's acceptance runs. The pre-registered
criteria, the scripts that compute the results and the write-ups are in the main repository, under
[`evidence/air-v04`](https://github.com/robosled/robosled/tree/main/evidence/air-v04).

| Directory | Run | Criteria |
|---|---|---|
| `air-v04/record/` | first run, 2026-11-02, coreslot 0.4.0 | `criterion.md` |
| `air-v04/record-2/` | second run, 2026-11-02, coreslot 0.4.0 | `criterion-2.md` |
| `air-v04/record-3/` | third run, 2026-11-03, coreslot 0.4.1 | `criterion-3.md` |

The first two records were first committed in the main repository, up to commit `f63c23f`, and are copied here byte
for byte; `record-3/` was never merged there. In every record the machine's paths are replaced by placeholders:
- `<repo>` for the checkout;
- `<stand>` for the stand;
- `<bin>` for the directory of the coreslot binary;
- `~` for the home directory.

To recompute a result, check out both repositories and point the main repository's scripts at a record:

```bash
python3 evidence/air-v04/analyse.py ../evidence/air-v04/record
python3 evidence/air-v04/criteria3.py ../evidence/air-v04/record-3
```

MIT License, as the main repository.
