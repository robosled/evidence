# Linux burn-in of Robosled 1.0.0

The 1.0.0 candidate (`C` in the [top README](../../README.md)) ran the burn-in kit in [`kit/`](kit/) on five Linux
machines on 2026-12-14. The kit checks, on a stock Ubuntu 24.04 machine with 4 vCPU and 16 GiB of memory, whether
Robosled's admission queue, its watchdog and the kernel's out-of-memory order behave as designed. It runs once
without swap and once with a 4 GiB swapfile. `kit/README.md` describes every step, what it runs and its pass rule.

This is a burn-in, not a measurement of how much Robosled helps. Each step runs three pairs or three trials, enough
to catch a machine where the tool misbehaves. The pass rules were fixed before these runs, and one of them was
amended afterwards. The amendment is disclosed below, with the verdicts under both wordings.

## Machines and binaries

Each record's machine, as its `meta.txt` (`uname`, `free -m`) and its kernel log's DMI line give it. Every
machine but the WSL2 PC has 4 vCPU and runs Ubuntu 24.04.

| Records | Machine | Kernel | Memory |
|---|---|---|---|
| `github/amd64-ABCF`, `amd64-CD-noswap`, `amd64-CD-swap`, `amd64-E-noswap` | GitHub-hosted `ubuntu-24.04`: Amazon EC2 m8id.xlarge, x86_64 | 7.0.0-1018-aws | 15701 MiB |
| `github/amd64-E-swap` | GitHub-hosted `ubuntu-24.04`: Microsoft Hyper-V virtual machine, x86_64 | 7.0.0-1020-azure | 15982 MiB |
| `github/arm64-*` (all five jobs) | GitHub-hosted `ubuntu-24.04-arm`: Microsoft Hyper-V virtual machine, arm64 | 7.0.0-1020-azure | 15941 MiB |
| `ec2-x86_64` | EC2 m7i.xlarge, x86_64 | 7.0.0-1021-aws | 15701 MiB |
| `ec2-arm64` | EC2 m8g.xlarge, arm64 | 7.0.0-1021-aws | 15665 MiB |
| `wsl-x86_64` | WSL2 on a Windows PC, the machine of [`../wsl-19/`](../wsl-19/): 12 CPUs, an 8 GiB swap partition, x86_64 | 6.18.58.1-microsoft-standard-WSL2 | 32098 MiB |

The same runner label gave GitHub's x86_64 jobs two kinds of machine: four ran on EC2 hardware with an AWS kernel
(`-aws`), and the E-with-swap job on a Hyper-V virtual machine with an Azure kernel (`-azure`), as did all five arm64
jobs. The x86_64 records ran the binary with sha256
`8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61`; the arm64 records, the one with
`12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb`. Every machine printed `robosled 1.0.0 (protocol formats: 8)`. The kit refuses a binary whose sha256 differs from the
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
- The hosts ran the kit's files before this repository's scrub, so the hashes in their `meta.txt` match no file
  here. These are all the differences between the files the hosts ran and `kit/` as of this README's commit:
  - **Renamed identifiers** that carried a private run number, with every reference to them: the environment
    variables `BURNIN`, `BURNIN_AGENT` and `BURNIN_TMP`, the agent mark prefix `set-`, the set runner's file name
    `setrun.py`, and the tsconfig file name `tsconfig.burnin.json`, which `setup-ubuntu.sh` writes and `checks.sh`
    reads.
  - **Comments and docstrings** that named private runs or machines, rewritten. One of them, at `setrun.py:12`, also
    named an older client release where it now says "the client".
  - **Three edits outside comments:**
    - `burnin.sh:202`: the event written when F is skipped ended in "; left to EC2", which was dropped. F ran on both
      EC2 hosts, so no record holds that event.
    - `test_verdict.py:101`: the test `test_setrun_counts_stops_of_its_name` was named after the set runner's old
      file name.
    - `verdict.py`'s amendment note named the rule differently. The records carry the reworded note too (see
      Records).

**WSL2.** One run, after the [wsl-19](../wsl-19/) run on the same boot, steps A to E with `--skip-swap --unshare`:
- There was no sudo. So the kit made no swapfile: D and E ran once each, with the machine's own 8 GiB swap
  partition. F, which needs sudo, did not run, and neither did D and E without swap. With `--unshare` the kit ran in
  a user and pid namespace of its own, so none of its signals could reach a process outside it.
- The kit's file hashes in `meta.txt` are those of the EC2 hosts' files, but for `setup-ubuntu.sh`, which built the
  stand of both WSL2 runs. It installs vscode's dependencies with `--ignore-scripts`, under a two-line comment saying
  why (see [`../wsl-19/`](../wsl-19/)). The differences from `kit/` are otherwise the EC2 list above.

**Settings.** Every client state the kit creates holds a `config.toml` with `[telemetry] enabled = true` and
nothing else (`kit/burnin.sh:86` and `:176`). Every other setting is 1.0's default.

**The preflight.** Before any step the kit runs `robosled run --mem 64M -- true` and refuses to go on if the client
reports that it cannot budget. The call passes no `--restart`, which robosled 1.0.0 requires unless stdin is a
terminal. On the EC2 hosts the kit ran in a terminal, under ssh, and the preflight ran (`state/log/runs.jsonl`'s
first line). On the GitHub runners and the WSL2 PC it had none: the call ended with robosled's usage error
(`preflight.err`), so the preflight checked nothing there. Every later client call in the kit passes `--restart`, and the K sets were
admitted and queued on every machine.

**The kit's own scope.** On every machine but the WSL2 PC the kit ran in its own systemd scope with
`OOMPolicy=continue`. On the WSL2 PC it ran outside any systemd unit (`meta.txt`: cgroup `/non-systemd`), so no unit
could be stopped. systemd's
default, `OOMPolicy=stop`, stops a whole unit when the kernel kills any process in it for memory. That would end
the run at the first kill the test provokes:
- On a GitHub runner, the job lives in the runner agent's service.
- On EC2, tmux can place its panes in a user scope with that default.

The kit now refuses to start in a unit with `OOMPolicy=stop`. The scope does not change which process the kernel
kills; it only decides whether systemd stops everything else in the unit afterwards.

## Verdicts

| Step | GitHub x86_64 | GitHub arm64 | EC2 x86_64 | EC2 arm64 | WSL2 x86_64 |
|---|---|---|---|---|---|
| A smoke | PASS | PASS | PASS | PASS | PASS |
| B PSI baseline (no client) | FAIL | FAIL | not run | not run | PASS |
| C learning | 8 of 8 | 8 of 8 | 8 of 8 | 8 of 8 | 8 of 8 |
| D admission, no swap | PASS | PASS | PASS | PASS | not run |
| D admission, swap | PASS | PASS | PASS | PASS | PASS |
| E watchdog, no swap | PASS | PASS | PASS | PASS | not run |
| E watchdog, swap (amended rule) | PASS | PASS | PASS | PASS | PASS |
| E watchdog, swap (original wording) | PASS | FAIL | FAIL | FAIL | PASS |
| F cgroup | PASS | PASS | PASS | PASS | not run |

In the GitHub x86_64 column, the E-with-swap rows come from the Hyper-V machine and the other rows from EC2 m8id.xlarge
machines (see the machine table). The facts behind each cell are in the records' `verdict.md` files. In brief:

- **D.** In all 27 pairs the set run with Robosled (K) failed no check, timed out no check and had no kernel OOM
  kill. What the set run without it (F) showed differs by machine, and each is the overload the rule asks of F:
  - **GitHub:** the workflow's guard (`--f-guard 2048,5`, see `kit/README.md`) ended all 12 F sets early, once
    `MemAvailable` had stayed under 2048 MiB for 5 s, and killed the 7 to 9 checks still running. Those kills are
    the only failures in GitHub's F sets: no check failed by itself and the kernel killed nothing. The load stopped
    there: F's swap grew by 1 to 392 MiB where it grew at all, and memory PSI `some` was at most 2.4 s a set. On
    GitHub, D shows that K ran every check to its end under a load that brought F to the guard, not what F's checks
    would have done past it.
  - **EC2 without swap:** the kernel killed 2 processes in every F set, and 2 to 4 checks failed. The guard never
    fired.
  - **EC2 with swap:** F's swap grew by 4030 to 4095 MiB, memory PSI `some` reached 146 to 482 s per set, and 4 to 7
    checks failed. The kit's 128 MiB guard ended 4 of the 6 sets, and 4 to 6 of the failures in each of those were
    its kills.
  - **WSL2, with its swap partition:** the kit's 128 MiB guard ended all 3 F sets and killed the 13 checks still
    running in each; the other 2 had exited 0. When it fired, memory PSI `some` stood at 60.9, 61.3 and 62.6 s. The
    sets' totals, 69.8 to 153.3 s, and their swap growth of 8098 to 8117 MiB include the 7.9 to 92.3 s its kills took
    to finish. Those kills are all of F's failures there: no check failed by itself and the kernel killed nothing.
- **E without swap.** Each of the 12 trials had exactly one kernel OOM victim, always a hog: a `python3` whose
  `oom_score_adj` is 500, the score Robosled gives a command run with `--restart=yes`. No sshd process was lost, and
  sshd's banner came within 0.09 s throughout.
  - **sshd's score is the kit's doing, not Robosled's.** Before any step the kit sets every sshd process's
    `oom_score_adj` to -900, and adds `OOMScoreAdjust=-900` to `ssh.service`, so that the machine stays reachable.
  - On the GitHub runners the workflow likewise sets -1000 on the runner's own processes.
  - So these trials show the kernel picking the hog that Robosled marked, among processes whose scores the kit set.
    They do not show what happens to an sshd left at its default score.
- **E with swap.** In every trial all three hogs exited 0. The watchdog's stops differed by machine:
  - GitHub's x86_64 job, on its Hyper-V machine, and the WSL2 PC: hogs 2 and 3 were each stopped once and rerun,
    in every trial (`[1, 2, 2]` attempts). These two are the machines where the original wording also passes.
  - The other three: only hog 3, the youngest, was stopped and rerun (`[1, 1, 2]`). That one stop left
    enough memory for hogs 1 and 2 to finish.
  - The rule for E with swap reads neither the kernel log nor the ssh probe. On the WSL2 PC, `events.jsonl`
    records 0 out-of-memory kills in each trial. Its `dmesg.txt` files do hold one kill, from the wsl-19 run about
    two hours before the first trial on the same boot.
  - The WSL2 PC's ssh probe reads 61 throughout, which the kit writes when a connection fails. It took 20 readings
    in each trial of 101 to 105 s, one every 5 s, so each attempt failed at once: nothing answered on port 22 of
    127.0.0.1 inside the kit. sshd was not slow there; the probe measured nothing.
- **F.** Inside a scope with `MemoryMax=8G`, Robosled's `headroom_mib` stayed within 244 to 8184 MiB, never above
  `memory.max` (8192). `memory.current` peaked at 7130 to 7947 MiB. No check failed, and a queue of up to 4
  formed.

### The amended rule for E with swap

On 2026-12-14 at 05:15 UTC, before the counted runs, the rule was changed:
- **Original:** "hog 1 runs once, hogs 2 and 3 are stopped and rerun, all exit 0, 3 of 3".
- **Amended:** "hog 1 runs once, at least one of hogs 2 and 3 is stopped and rerun, every stopped hog is younger
  than every unstopped one, all exit 0, 3 of 3".

The original wording misstated the rule registered before any of these runs, the [watchdog demo](../demo/)'s claim
D, which asks for at least one stop and for hog 1 never to be stopped. It also misstated Robosled's documented behaviour, which is to stop the youngest
command first and only as many as needed. The change came after data: rehearsals of the kit on the
previous release, which are not published here, had shown single stops. Every swap `verdict.md` therefore reports both verdicts, per trial and per
step. The table above gives both.

### B, a baseline of the host

B runs without Robosled. It measures the machine, not the tool, and it is not part of the 1.0 release gates. Its
rule counts any 2 s period in which the kernel's memory PSI `some` counter moved, however little. It passes if at
least 95 % of periods show no movement. The WSL2 PC passes it, with 891 of 897 periods at 0. Both GitHub runners
fail it as written:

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
- `records/wsl-x86_64/` holds the WSL2 PC's record.

Every record is the kit's output directory, from its tarball where the kit made one, put through one scripted
pass: one for GitHub's and the EC2 hosts' records, a second for the WSL2 PC's. The table gives each
replacement and how many times it was made:

| Replaced | By | Count |
|---|---|---|
| the user's home directory, on every machine | `$HOME` | 825 |
| the kit's directory on the WSL2 PC | `$HOME/burnin-1.0`, as on the EC2 hosts | 15 |
| the EC2 hosts' names | `ec2-m7i-xlarge`, `ec2-m8g-xlarge` | 2 |
| the WSL2 PC's host name, in `meta.txt` | `wsl-pc` | 2 |
| the WSL2 PC's account name, in `meta.txt`'s copy of `wsl.conf` | `<user>` | 1 |
| the set runner's earlier file name, in `meta.txt` | `setrun` | 3 |
| the earlier wording of the amendment note | "the pre-registered rule" | 3 |
| network interfaces' MAC addresses, in the kernel log | `<mac>` | 21 |

The GitHub records' `verdict.md` is the file the runner uploaded, byte for byte. It is followed by a footer that
gives that file's sha256 and its job. The E-without-swap files also carry a one-line label above it, added after
the run, stating the scope the kit ran in.

To recompute a verdict, run `verdict.py` on a copy of a record. It writes `verdict.md` into the directory it is given:

```bash
cp -R 1.0/burnin/records/ec2-arm64 /tmp/r && python3 1.0/burnin/kit/verdict.py /tmp/r
```

For every record of this run, the output matches the published table byte for byte. The EC2 and WSL2 outputs
differ in their title, which names the output directory.
