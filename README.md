# Robosled evidence

Records of the acceptance runs of [Robosled](https://github.com/robosled/robosled), formerly `coreslot-evidence`.
Each directory holds the raw records, the harness that produced them and, from 1.0 on, the scripts that compute the
verdicts and a README. A README says what was run, on which machine, the criteria fixed beforehand, and the
verdicts.

| Directory | What it holds |
|---|---|
| [`1.0/burnin/`](1.0/burnin/) | The Linux burn-in of the 1.0.0 candidate: ten jobs on GitHub-hosted runners (`ubuntu-24.04` and `ubuntu-24.04-arm`; the machine of each job is in its README) and two EC2 instances (m7i.xlarge, m8g.xlarge), with the kit that ran it |
| [`1.0/wsl-19/`](1.0/wsl-19/) | 19 agents running real checks on WSL2 Linux (12 CPUs, 32 GiB, 8 GiB swap), with and without the 1.0.0 candidate: ten pre-registered pairs |
| [`1.0/air-16/`](1.0/air-16/) | 16 agents running real checks on a MacBook Air (M4, 16 GiB), with and without the 1.0.0 candidate: ten pre-registered pairs |
| [`1.0/demo/`](1.0/demo/) | The watchdog demo on the same MacBook Air: three 6 GiB programs under one label, three times |
| [`1.0/cost/`](1.0/cost/) | The watchdog's own CPU cost on the same MacBook Air, for 1, 4 and 8 concurrent runs |
| [`air-v04/`](air-v04/) | coreslot 0.4's three acceptance runs, 2026-11-02 and 2026-11-03: the records, the harness, the criteria and the write-up (see below) |
| [`session-memory/`](session-memory/) | The memory of one Claude Code or Codex session on a MacBook Pro (M4 Pro, 48 GB), without the commands it runs, 2026-12-25: exploratory, no criteria fixed beforehand |

## The 1.0.0 candidate and release

The 1.0 runs tested a release candidate, `C`. The release, `R`, was tagged from a commit whose build inputs are the
same as `C`'s.

- **Candidate `C`:** `db1b9580883e820a50bc05c462899d8b599ea4c5` on `robosled/robosled`, built on 2026-12-14 by the
  release workflow without publishing:
  [run 49221327530](https://github.com/robosled/robosled/actions/runs/49221327530).
  - Its `attest` job made a build-provenance attestation for the three archives. That job checked the archives
    against the run's `checksums.txt` first, and the `publish` job verified the attestations before skipping the
    release itself.
  - The archive sha256 values below are the attestation's subjects: `gh attestation verify <archive> --repo
    robosled/robosled` checks an archive against them.
  - The binary sha256 values are of the `robosled` binary inside each archive. The run's artifacts hold the
    archives until 2027-03-14. The two Linux values are also in every burn-in record's `meta.txt`.

  | Target | Archive sha256 | Binary sha256 |
  |---|---|---|
  | darwin arm64 | `707f6687a1f02872b37ce89406833d48db3a20832a698f21e62bb2e2039e42d0` | `67bc1314d13ec440a6b042f3e08d35401513c4a72b84b497b53fab9eae8f6cbe` |
  | linux amd64 | `75766b6adc0740a7ac0d7a531b908ab0ed2a36b55d0fb060d85f42dabfab1a7f` | `8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61` |
  | linux arm64 | `d529bdc7bf66f703ca3bafe76479f7e700750e70f78b476baeb9ceb7fa5d1a8f` | `12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb` |

- **Release `R`:** [v1.0.0](https://github.com/robosled/robosled/releases/tag/v1.0.0), the annotated tag
  `5561f78fa4e0ee402f5ea7e3e9c0ddd5e9442078` on `cd757143edb84a4943e19ef13b1565ef74d5110d`, the merge of the
  release branch into `main`. It was built and published on 2026-12-14 by
  [run 49290889386](https://github.com/robosled/robosled/actions/runs/49290889386) of the same release workflow,
  whose `attest` job made the archives' build-provenance attestation.
- **The build inputs from `C` to `R` did not change.** `git diff --stat db1b9580 cd757143` lists 16 files.
  - One is under `crates/`: `crates/robosled/tests/agents_snippet.rs`, a new integration test, which `cargo build
    --release` does not compile into the binary.
  - `Cargo.toml`, `Cargo.lock`, `rust-toolchain.toml` and `.github/workflows/release.yml` are unchanged.
  - The other 15 are documents (the README, `CHANGELOG.md`, `SECURITY.md`, files under `docs/`, `calibration/`
    and `evidence/`, the agent skill and an integration's README), two images removed and one added,
    and a new workflow, `.github/workflows/smoke.yml`, which the release workflow does not run.
- **The released binaries are byte for byte the ones measured.** The `robosled` binary in each of the three
  archives has the sha256 of `C`'s in the table above. The other files in each archive, the three shell
  completions, `LICENSE`, `PROTOCOL.md` and `THIRD_PARTY_LICENSES.md`, are unchanged from `C` to `R` too. Only
  `README.md` and `CHANGELOG.md` changed, and the release workflow copies both into every archive. The archives'
  own sha256 values would differ from `C`'s in any case: the workflow does not build archives reproducibly (its
  `cp` and `tar` keep no fixed times, order or owners), so two runs give different archive hashes even from
  identical files. The binaries inside are what is identical. The release's `checksums.txt` gives the archives:

  | Target | Archive sha256 | Binary sha256 |
  |---|---|---|
  | darwin arm64 | `6f4bbc795da1a8a2e070516da83e0cde2ad79f463fa8180e64d9f4903e59a638` | `67bc1314d13ec440a6b042f3e08d35401513c4a72b84b497b53fab9eae8f6cbe`, as `C`'s |
  | linux amd64 | `e455b47f98bc41e0a8b3d79a0767f42fad29a5d8c2bf4895aa02735f3c57f9c1` | `8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61`, as `C`'s |
  | linux arm64 | `ecac02c051497a7a78bda64e0ded39a6c0e0349d9c25dae2dbe4037fbd127ab0` | `12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb`, as `C`'s |

## air-v04

`air-v04/record/`, `record-2/` and `record-3/` are the records of coreslot 0.4's acceptance runs. The pre-registered
criteria, the harness, the scripts that compute the results and the write-up ([`air-v04/README.md`](air-v04/README.md))
sit beside them. They were moved here byte for byte from the main repository's `evidence/air-v04` at commit `ee3d209`;
their own README still describes them from there, and its build command (`./cmd/coreslot`)
names a Go tree the main repository no longer has.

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

To recompute a result, from this repository's root:

```bash
python3 air-v04/analyse.py air-v04/record
python3 air-v04/criteria3.py air-v04/record-3
```

MIT License, as the main repository.
