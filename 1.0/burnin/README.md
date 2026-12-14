# Linux burn-in of Robosled 1.0.0

The 1.0.0 candidate (`C` in the [top README](../../README.md)) ran the burn-in kit in [`kit/`](kit/) on four Linux
machines on 2026-12-14. The kit checks, on a stock Ubuntu 24.04 machine with 4 vCPU and 16 GiB of memory, whether
Robosled's admission queue, its watchdog and the kernel's out-of-memory order behave as designed. It runs once
without swap and once with a 4 GiB swapfile. `kit/README.md` describes every step, what it runs and its pass rule.

This is a burn-in, not a measurement of how much Robosled helps. Each step runs three pairs or three trials, enough
to catch a machine where the tool misbehaves. The pass rules were fixed before these runs, and one of them was
amended afterwards. The amendment is disclosed below, with the verdicts under both wordings.

## Machines and binaries

| Machine | CPU, memory | Kernel | Binary sha256 |
|---|---|---|---|
| GitHub-hosted runner `ubuntu-24.04` | x86_64, 4 vCPU, 15.3 GiB | 7.0.0-1018-aws | `8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61` |
| GitHub-hosted runner `ubuntu-24.04-arm` | arm64, 4 vCPU, 15.6 GiB | 7.0.0-1020-azure | `12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb` |
| EC2 m7i.xlarge, Ubuntu 24.04 | x86_64, 4 vCPU, 15.3 GiB | 7.0.0-1021-aws | `8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61` |
| EC2 m8g.xlarge, Ubuntu 24.04 | arm64, 4 vCPU, 15.3 GiB | 7.0.0-1021-aws | `12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb` |

Every machine printed `robosled 1.0.0 (protocol formats: 8)`. The kit refuses a binary whose sha256 differs from the
one it is given; each record's `meta.txt` holds the hash it checked.

**GitHub.** Run [49223584787](https://github.com/robosled/evidence/actions/runs/49223584787) of
`.github/workflows/burnin.yml`, at commit `b5e29ef` of this repository.
- Five jobs per architecture, each on a fresh machine: steps A, B, C and F; C, then D without swap; C, then D with
  swap; E without swap; E with swap.
- The kit's file hashes in each `meta.txt` match the files at `b5e29ef`.
- The binary was the release workflow's build of `C`, downloaded as an artifact with its sha256 pinned in
  `kit/binary.env`.

**EC2.** One run per instance, started from an ssh login, steps A, C, D, E and F (B was skipped), without swap at
boot and then with the kit's swapfile.
- The hosts ran the kit before this repository's renames. The hashes in their `meta.txt` are of those files, under
  their earlier names.
- After the renames that code equals `kit/` at commit `69f43dc`, except in two places:
  - `setup-ubuntu.sh` still ran vscode's install scripts;
  - `verdict.py`'s amendment note named the rule differently.

**The kit's own scope.** On every machine the kit ran in its own systemd scope with `OOMPolicy=continue`. systemd's
default, `OOMPolicy=stop`, stops a whole unit when the kernel kills any process in it for memory. That would end
the run at the first kill the test provokes:
- On a GitHub runner, the job lives in the runner agent's service.
- On EC2, tmux can place its panes in a user scope with that default. An earlier EC2 attempt, on the previous release, ended
  this way at its first kernel OOM kill.

The kit now refuses to start in a unit with `OOMPolicy=stop`. The scope does not change which process the kernel
kills; it only decides whether systemd stops everything else in the unit afterwards.

## Verdicts

| Step | GitHub x86_64 | GitHub arm64 | EC2 x86_64 | EC2 arm64 |
|---|---|---|---|---|
| A smoke | PASS | PASS | PASS | PASS |
| B PSI baseline (no client) | FAIL | FAIL | not run | not run |
| C learning | 8 of 8 | 8 of 8 | 8 of 8 | 8 of 8 |
| D admission, no swap | PASS | PASS | PASS | PASS |
| D admission, swap | PASS | PASS | PASS | PASS |
| E watchdog, no swap | PASS | PASS | PASS | PASS |
| E watchdog, swap (amended rule) | PASS | PASS | PASS | PASS |
| E watchdog, swap (original wording) | PASS | FAIL | FAIL | FAIL |
| F cgroup | PASS | PASS | PASS | PASS |

The facts behind each cell are in the records' `verdict.md` files. In brief:

- **D.** In all 24 pairs the set run with Robosled (K) failed no check, timed out no check and had no kernel OOM
  kill. The set run without it (F) overloaded every pair:
  - **GitHub:** the 2048 MiB guard ended every F set, with 7 to 9 checks failed.
  - **EC2 without swap:** the kernel killed 2 processes in every F set, and 2 to 4 checks failed.
  - **EC2 with swap:** F's swap grew by 4030 to 4095 MiB, memory PSI `some` reached 146 to 482 s per set, and 4 to 7
    checks failed.
- **E without swap.** Each of the 12 trials had exactly one kernel OOM victim, always a hog: a `python3` whose
  `oom_score_adj` is 500, the score Robosled gives a command run with `--restart=yes`. No sshd process was lost, and
  sshd's banner came within 0.09 s throughout.
  - **sshd's score is the kit's doing, not Robosled's.** Before any step the kit sets every sshd process's
    `oom_score_adj` to -900, and adds `OOMScoreAdjust=-900` to `ssh.service`, so that the machine stays reachable.
  - On the GitHub runners the workflow likewise sets -1000 on the runner's own processes.
  - So these trials show the kernel picking the hog that Robosled marked, among processes whose scores the kit set.
    They do not show what happens to an sshd left at its default score.
- **E with swap.** In every trial all three hogs exited 0. The watchdog's stops differed by machine:
  - GitHub x86_64: hogs 2 and 3 were each stopped once and rerun, in every trial (`[1, 2, 2]` attempts).
  - The other three machines: only hog 3, the youngest, was stopped and rerun (`[1, 1, 2]`). That one stop left
    enough memory for hogs 1 and 2 to finish.
- **F.** Inside a scope with `MemoryMax=8G`, Robosled's `headroom_mib` stayed within 244 to 8184 MiB, never above
  `memory.max` (8192). `memory.current` peaked at 7130 to 7947 MiB. No check failed, and a queue of up to 4
  formed.

### The amended rule for E with swap

On 2026-12-14 at 05:15 UTC, before the counted runs, the rule was changed:
- **Original:** "hog 1 runs once, hogs 2 and 3 are stopped and rerun, all exit 0, 3 of 3".
- **Amended:** "hog 1 runs once, at least one of hogs 2 and 3 is stopped and rerun, every stopped hog is younger
  than every unstopped one, all exit 0, 3 of 3".

The original wording misstated the rule registered before any of these runs, which asks for at least one stop and
for hog 1 never to be stopped. It also misstated Robosled's documented behaviour, which is to stop the youngest
command first and only as many as needed. Rehearsals on the previous release, 0.19.0, had shown
single stops before the change, so the change came after data. Every swap `verdict.md` therefore reports both verdicts, per trial and per
step. The table above gives both.

### B, a baseline of the host

B runs without Robosled. It measures the machine, not the tool, and it is not part of the 1.0 release gates. Its
rule counts any 2 s period in which the kernel's memory PSI `some` counter moved, however little. It passes if at
least 95 % of periods show no movement. Both runners fail it as written:

| | idle | busy loops | ripgrep's `cargo test` |
|---|---|---|---|
| x86_64: periods at 0 | 299 of 299 | 299 of 299 | 8 of 299 |
| x86_64: total stall, non-zero periods, median and max per period | 0 | 0 | 11,226 µs; 291; 4 µs; 4,846 µs |
| arm64: periods at 0 | 299 of 299 | 299 of 299 | 75 of 299 |
| arm64: total stall, non-zero periods, median and max per period | 0 | 0 | 24,435 µs; 224; 1 µs; 6,492 µs |

The totals are the ones `verdict.md` rounds to 0.011 s and 0.024 s. The per-period figures come from
`samples.jsonl`'s `psi_some_us` over the phase's window in `events.jsonl`. Read this way, a compile and test loop
causes stalls of a few microseconds that the kernel accounts as memory pressure. The rule counts any non-zero tick.

## Records

- `records/github/<arch>-<part>/` holds one job's record. `records/github/SUMMARY.md` tabulates the ten jobs, with the
  binary sha256 each printed, checked against `C`'s.
- `records/ec2-x86_64/` and `records/ec2-arm64/` hold one host's record each.

Every record is the kit's output tarball, extracted, then put through one scripted pass. The table gives each
replacement and how many times it was made:

| Replaced | By | Count |
|---|---|---|
| the user's home directory, on every machine | `$HOME` | 781 |
| the EC2 hosts' names | `ec2-m7i-xlarge`, `ec2-m8g-xlarge` | 2 |
| the set runner's earlier file name, in `meta.txt` | `setrun` | 2 |
| the earlier wording of the amendment note | "the pre-registered rule" | 2 |

The GitHub records' `verdict.md` is the file the runner uploaded, byte for byte. It is followed by a footer that
gives that file's sha256 and its job. The E-without-swap files also carry a one-line label above it, added after
the run, stating the scope the kit ran in.

To recompute a verdict, run `verdict.py` on a copy of a record. It writes `verdict.md` into the directory it is given:

```bash
cp -R 1.0/burnin/records/ec2-arm64 /tmp/r && python3 1.0/burnin/kit/verdict.py /tmp/r
```

For every record of this run, the output matches the published table byte for byte. The EC2 output differs in its
title, which names the output directory.
