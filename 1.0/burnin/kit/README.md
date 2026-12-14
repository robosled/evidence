# Linux burn-in

A burn-in of [robosled](https://github.com/robosled/robosled) on native Linux: whether its admission queue, its
watchdog and the kernel's OOM order behave as the design says on a stock Ubuntu 24.04 machine with 4 vCPU and
16 GiB of memory, with no swap and with a 4 GiB swapfile. It is a burn-in, not a pre-registered claim: three pairs
and three trials per step, enough to catch a machine on which the tool misbehaves, not to put a number on how much
it helps.

The workflow `.github/workflows/burnin.yml` runs it on GitHub-hosted runners (`ubuntu-24.04` and
`ubuntu-24.04-arm`), in five jobs per architecture, each on a fresh machine: steps A, B, C, F; C then D, swapless and
with a 4 GiB swapfile the workflow makes; E, the same two ways (`--skip-swap`, so each job runs on the swap its machine
was given). Every job uploads its record as an artifact. The job log also carries the kernel's messages, the system
journal and `MemAvailable` every 5 s as they happen, so a job whose runner is shut down still shows its last
minutes. The binary is a release archive, its checksum checked against the release's
`checksums.txt`, or a URL with the sha256 of the file it serves (`binary.env`, or the workflow's inputs).

## Run it by hand

On an Ubuntu 24.04 machine you own (nothing else runs there; sudo without a password for the swap and the cgroup
steps):

```
./setup-ubuntu.sh --install-tools     # once: six public projects and their toolchains, all under ~/burnin
./burnin.sh --bin PATH --sha256 HEX --name robosled [--steps A-F] [--skip-swap] [--out DIR] [--quick] [--f-guard MIB,S]
```

It ends in `~/burnin/out/<name>.tar.gz` (the whole record) and `<name>/verdict.md`. It refuses a binary with
another sha256, or whose `version` does not start with `--name`. A stopped run resumes with `--out DIR`: finished
steps are skipped and a rerun set replaces its earlier line. `--quick` (60 s B phases, one D pair, one E trial)
checks the kit, not Linux. `rm -rf ~/burnin` removes everything it fetched.

## Steps and pass rules (`verdict.py`)

| Step | What runs | Pass |
|---|---|---|
| A smoke | `version`, `doctor`, `status --json` (parses), `run --restart=yes --mem 64M -- true`; `cat /proc/self/oom_score_adj` under `--restart=yes` and `no` | every exit 0; 500 under yes; the shell's own score under no |
| B PSI baseline | 10 min idle, 10 min of `nproc` busy loops, 10 min of ripgrep's `cargo test` in a loop, no client running | memory PSI `some` unchanged in ≥ 95 % of 2 s periods |
| C learning | each of the eight checks alone under the client, from an empty state | none: reports how many exited 0 and how many labels learned a normal (a `tick_share`) |
| D admission | a 16 GiB mix of real checks (vscode's typecheck, vue's vitest, prometheus's `go test`, sqlalchemy's and fastapi's pytest, fastapi's mypy), typechecks added until the peaks of the checks run alone sum to ~2 × memory + swap; arrivals 3 s apart, 600 s limit; 3 pairs, with the client (K) and without (F), F first in odd pairs | per pair: K has no kernel OOM kill, no guard, no failure but a timeout, and no timeout with > 5 s of PSI `some`; F overloads (an OOM kill, the guard, a failure, or ≥ 1 GiB of swap growth); a queue forms in some K set; `doctor` exits 0 after |
| E watchdog | 3 trials, each from a fresh state: the label `burnin:hog` taught a 256 MiB normal (up to 3 teaching runs), then three hogs of 40 % of `MemAvailable + SwapFree` each, 1 s apart, `--restart=yes`, held hot 60 s | with swap: hog 1 runs once, at least one of hogs 2 and 3 is stopped and rerun, every stopped hog is younger than every unstopped one, all exit 0, 3 of 3 (amended, see below). Without swap: every kernel OOM victim in `dmesg` is a hog (`python3`, score 500), at least one; no sshd process lost; sshd's banner within 60 s all trial; 3 of 3 |
| F cgroup | one K set of a smaller mix inside `sudo systemd-run --scope -p MemoryMax=8G` | `headroom_mib` never above `memory.max`; no OOM kill in the scope's `memory.events`; no failure; a queue forms |

**E with swap, criterion amended 2026-12-14 05:15 UTC.** The original wording was "hog 1 runs once, hogs 2 and 3 are
stopped and rerun, all exit 0, 3 of 3". It misstated the pre-registered rule (at least one stop, hog 1 never stopped)
and the client's documented behaviour (stop the youngest first, only as many as needed). `verdict.md` gives both
verdicts for every swap trial.

Without `--skip-swap` the machine must start with no swap: D and E run swapless, then again with a 4 GiB swapfile
the kit makes with sudo and removes at the end. With `--skip-swap` they run once, on the swap the machine has.

## Safety

- The kit refuses to start while any `robosled` or `coreslot` process runs, and inside a systemd unit with
  `OOMPolicy=stop` (a service, or a tmux pane's user scope). systemd stops such a unit, the kit with it, at the first
  kernel OOM kill. Start it as `sudo systemd-run --scope -p OOMPolicy=continue -- sudo -u "$USER" -H ./burnin.sh ...`.
- With sudo, the kit sets every sshd process's `oom_score_adj` to -900, and adds `OOMScoreAdjust=-900` to
  `ssh.service` for a restarted one, so that the kernel spares sshd and the machine stays reachable. E's sshd checks
  depend on this score, which is the kit's, not Robosled's.
- An emergency guard in every D and F set ends the set when `MemAvailable` stays under 128 MiB for 60 s; E has the
  same rule plus a 900 s cap per trial.
- On a GitHub-hosted runner the job's processes live in the runner agent's systemd service, which systemd stops, and
  the job with it, when the kernel kills any process in it for memory. The workflow runs the kit in its own scope with
  `OOMPolicy=continue`, as logind gives a login session. The platform also shuts down a runner whose memory thrashes
  for about a minute, so the workflow ends D's F sets (no client) when `MemAvailable` stays under 2048 MiB for 5 s
  (`--f-guard 2048,5`); the guard firing counts as the overload F must show. Both kill only processes marked by the kit's environment (`killtree.py`).
- With sudo: `oom_score_adj` -900 on every running sshd and an `OOMScoreAdjust=-900` drop-in on `ssh.service`,
  removed at the end with the swapfile. On the runners the workflow also sets the runner's own processes to -1000,
  so a swapless step cannot end the job; the kit itself runs at 0, as from a login shell.

## What is collected

`meta.txt` (`uname -a`, `/proc/cmdline`, page size, swap, MGLRU, zswap, systemd-oomd, the cgroup, `doctor`, the
sha256 of the binary and of every kit file), `samples.jsonl` (`sampler.py`, every 2 s: meminfo, vmstat incl.
`pswpin`/`oom_kill`/`workingset_refault_*`, PSI memory and cpu, the cgroup's `memory.current`/`memory.max`, the
queue and `headroom_mib`), `events.jsonl`, `sets.jsonl` and `sets/` (each check's output), the E trial directories
(hog logs, client output, `dmesg.txt`, sshd probe), `F/samples.jsonl`, the client's state (run log, telemetry),
`dmesg-end.txt`, `burnin.log`, `verdict.md`.

## Files

`burnin.sh` (the one entry point), `setup-ubuntu.sh`, `checks.sh` (the eight checks), `setrun.py` (one set: K or F,
the time limit, the guard), `killtree.py`, `sampler.py`, `hog.py`, `verdict.py` (`python3 -I test_verdict.py`
tests it), `binary.env` (the binary a push runs on).
