# 16 agents on a MacBook Air, with and without Robosled 1.0.0

A pre-registered comparison on 2026-12-14, on a MacBook Air (M4, 16 GiB). 16 agents each start one real check of a
public project, 2 s apart, and the run repeats this ten times, in pairs. In each pair one set runs every check
through the 1.0.0 candidate (`K`, binary sha256 `67bc1314d13ec440a6b042f3e08d35401513c4a72b84b497b53fab9eae8f6cbe`, see the [top README](../../README.md)); the other
runs the same commands without it (`F`). The question is whether Robosled leaves fewer checks failed when the
agents together ask for more memory than the machine has.

**Result: every claim holds, in 10 of 10 pairs.** K's sets had no failed check; F's had 2 to 4 each, 30 in all.
K also finished every set sooner and, at the median, more than twice as fast: its makespan was a median 0.46 of
F's (0.33 to 0.54), under half in 7 of the 10 pairs. Its agents had their verdict sooner in every pair too, in a
median 0.33 of F's mean time (0.22 to 0.44). K never grew swap and spent no second at macOS's warn memory pressure
level or above; F's sets spent 256 to 525 s there, and reached critical in 8 of 10.

## The claims

The claims, their thresholds and the scripts in `harness/` were fixed and committed, in a private repository,
before the first counted pair. They are restated here. `harness/criteria.py` judges them over the 10 pairs.

| Claim | A pair holds when |
|---|---|
| **C1** (primary) | K had fewer failed checks than F, strictly |
| **C2** | K's mean time to verdict (arrival to end, queue wait included, capped at 600 s) ≤ 1.04 × F's |
| **C3** | K's swap growth during the set < F's |
| **C4** | over every K set: no K check was killed by a signal, no K run gave up, and no K set was ended by the guard |
| **M** | a check on the load, not on Robosled: F's set grew swap by at least 1024 MiB and spent at least 60 s at macOS's warn pressure level or above |

- **The bar.** C1 to C3 and M hold at 9 of 10 pairs or more; ties count against K. For C1 to C3 that is a one-sided
  sign test at p = 0.0107, under 0.05 split over four claims (0.0125). C4 holds or fails as a whole.
- **If M fails**, the run is no evidence about overload, whatever C1 to C4 say.

## What runs

**The load.** 16 agents a set. The checks come from six public repositories at the commits in `record/meta.txt`. The
exact commands are in `harness/checks.sh`.

| Agents | Check |
|---|---|
| `vscode-typecheck`, `vscode2-typecheck` | TypeScript type check of microsoft/vscode, two worktrees |
| `fastapi-tests`, `fastapi2-tests` | fastapi's pytest with xdist `-n auto`, two worktrees |
| `fastapi-mypy`, `fastapi-ruff` | mypy and ruff over fastapi, no cache |
| `sqlalchemy-orm`, `sqlalchemy2-orm`, `sqlalchemy-sql`, `sqlalchemy-engine` | three sqlalchemy pytest suites with xdist, four worktrees |
| `vue-vitest`, `vue2-vitest` | vuejs/core's vitest unit projects, two worktrees |
| `caddy-gotest` | `go test` of caddy's packages outside `caddytest`, fresh `GOCACHE` |
| `caddy-ctr-build` × 3 | `go build ./...` of caddy inside `docker run golang:1.26`, in Docker Desktop's VM |

Every check does the same work in every run: no incremental cache, and vitest's results cache is removed before
each set of both arms.

**The procedure.** `harness/run.sh`, with `set.py` running each set.
1. **Learn.** K starts from an empty state, with every setting at its default. Each of the 14 check labels runs
   alone 3 times under K: 42 runs, every one exited 0 (`record/run.log`). Then 180 s idle sets the load baseline.
2. **Ten pairs.** F runs first in odd pairs and K first in even ones. Each set uses one of ten fixed arrival orders,
   2 s apart. In K each agent runs `robosled run --restart=yes --label check:CHECK -- sh checks.sh STAND CHECK`; in F,
   the same command bare. Before each set the driver kills anything an earlier set left, rests until the load is
   back near the baseline, and waits for memory pressure to settle.
3. **The time limit** is 600 s per agent from its arrival, queue wait included: the largest Bash tool timeout of a
   common coding agent. At the limit `set.py` kills the agent's process tree and its container.

**When a check fails.** It fails when it does not exit 0 or hits the limit. A stop and rerun by Robosled's watchdog
is not a failure unless the run gives up. One exception, the same in both arms:
- Six of vue's tests assert a wall-clock bound. They fail under CPU contention whatever the memory, and Robosled
  gates memory, not CPU.
- A vitest run whose only failures are those six counts as passed for C1.
- Their failures are reported on a line of their own, and `failures_any` counts them too.

**The safety guard** ends a set when free disk falls under 10 GiB or swap grows by more than 10 GiB. It never fired.

## The machine

A MacBook Air, model Mac16,12: M4, 10 cores, 16 GiB, macOS 27.2.1, on AC power. Docker Desktop 29.10.1 ran on Docker
VMM, up and idle throughout, with its settings the same at the end as at the start (`record/run.log`). No other
Robosled or coreslot process ran: the driver refuses to start, and stops, when one does. `record/pool.log` samples the
machine's CI pool, meant to be every 5 s, and shows no pool job during the learn or any set. Under load the
sampler fell behind: the median interval is 5 s, but 75 intervals exceed 10 s, 72 of them during F's sets, and the
longest is 27 s. A pool job shorter than such a gap could pass unseen.

## Verdicts

From `record/criteria.txt`:

| Claim | Pairs for K | p | Verdict |
|---|---|---|---|
| C1: K had fewer failed checks than F | 10 of 10 | 0.0010 | holds |
| C2: K's mean verdict ≤ 1.04 × F's | 10 of 10 | 0.0010 | holds |
| C3: K grew less swap than F | 10 of 10 | 0.0010 | holds |
| C4: no K check killed, no give-up, no guard | all 10 K sets | | holds |
| M: F's set overloaded | 10 of 10 | | holds |

**Per pair:**

| Pair | First | Failed F / K | Mean time to verdict F / K (s) | K/F | Makespan F / K (s) | F at warn / critical (s) | F swap growth (MiB) | K queue peak |
|---|---|---|---|---|---|---|---|---|
| 1 | F | 4 / 0 | 378.91 / 83.26 | 0.2198 | 563.69 / 182.98 | 525.7 / 245.3 | 4426 | 11 |
| 2 | K | 3 / 0 | 324.95 / 99.16 | 0.3052 | 501.51 / 184.19 | 461.4 / 187.1 | 3385 | 12 |
| 3 | F | 2 / 0 | 280.41 / 82.49 | 0.2942 | 438.73 / 183.48 | 403.3 / 119.5 | 4191 | 9 |
| 4 | K | 2 / 0 | 274.62 / 78.33 | 0.2853 | 417.64 / 184.02 | 375.6 / 51.7 | 3644 | 7 |
| 5 | F | 3 / 0 | 271.89 / 92.20 | 0.3391 | 385.91 / 182.16 | 332.6 / 27.4 | 4352 | 11 |
| 6 | K | 3 / 0 | 228.19 / 99.04 | 0.4340 | 346.91 / 185.91 | 271.5 / 7.8 | 3765 | 7 |
| 7 | F | 3 / 0 | 258.62 / 89.75 | 0.3471 | 398.22 / 186.5 | 331.6 / 16.4 | 3427 | 10 |
| 8 | K | 3 / 0 | 217.71 / 93.14 | 0.4278 | 347.0 / 181.48 | 256.4 / 0 | 2410 | 12 |
| 9 | F | 3 / 0 | 307.32 / 81.06 | 0.2638 | 480.74 / 186.28 | 432.0 / 202.6 | 4686 | 5 |
| 10 | K | 4 / 0 | 242.85 / 94.55 | 0.3894 | 368.94 / 186.94 | 294.8 / 0 | 2239 | 11 |

- **K's sets** spent no second at warn or critical and grew no swap, in every pair.
- **K/F time to verdict:** median 0.3222, range 0.2198 to 0.4340.
- **K/F makespan:** median 0.4545, range 0.3247 to 0.5360.
- **Rounding.** The mean times and the K/F ratios are rounded against Robosled: K's means and the ratios up, F's
  means down. Makespans are as recorded. The mean times and their ratio are computed from each agent's `verdict_s` in
  `record/sets.jsonl`, which holds it to 0.01 s. `criteria.txt` rounds to the nearest digit, from means that
  `set.py` had already rounded, so some of its ratios are a digit lower.
- **F's 30 failures** were all non-zero exits: none was killed by a signal, none hit the limit, and the guard never
  fired. By check: fastapi-tests 10, fastapi2-tests 9, vue2-vitest 6, vue-vitest 5.
- **vue's six wall-clock tests:**
  - K had 41 failures of them in 14 vitest runs, F 85 in 18.
  - Counting those too (`failures_any`), K had 14 failed checks and F 37.
- **Attempts:** 10, none void, none incomplete. Pairs ran from 06:12:38 to 09:13:05 UTC.

## What this does not show

- **Memory and CPU are not separated.** K queues work to keep memory free, and that also cuts how many checks share
  the CPU. F's failures are timing failures under memory and CPU contention together: fastapi's per-test timeouts and
  vue's component tests with timers. The run has no arm that only caps the number of concurrent jobs, so it cannot
  say how much of K's advantage such a cap alone would give. M shows F was under memory pressure, not that memory
  alone failed its checks.
- **The design followed earlier data.** The carve-out for vue's wall-clock tests was drawn after a smoke run in which
  K failed only those tests. The load was raised from 13 to 16 agents until F failed and K did not. The claims and
  thresholds were fixed before the counted run.
- **The 600 s limit favours F.** A shorter one would fail more of F's checks, and also K's queued ones. No check hit
  the limit in this run.
- **C2 leans on C1** where F's checks hit the limit, since they enter C2 at 600 s. None did here.
- **One machine, one operating system.** The Linux burn-in is in [`../burnin/`](../burnin/).

## Changes after the first pre-registration

All were committed before this run. A rehearsal on the previous release, which is not published here, found the
need for each; none of them fired in this run.
- The pool-job check names the pool's container label, `io.github.shuntman`.
- An attempt is void when the 5 s sampler sees another session's gate client.
- The ownership check and the sampler ignore the menu bar app's `status` and `version` polls.

The pre-registration named Docker Desktop 29.9.3; the run had 29.10.1.

## Files

- `harness/`: `run.sh`, `set.py`, `checks.sh` and `criteria.py`, byte for byte as they ran. `record/run.log`'s
  second line gives the first 16 hex digits of each one's sha256. `run.sh` reads K's sha256 from a candidate record,
  a file not published here; its value is in the top README.
- `record/`: the run's output, under these placeholders:
  - `<stand>` is the directory of the checks' repositories;
  - `<bin>` is the directory of the `robosled` binary;
  - `<out>` is the run's output directory.
  - `<tmp>` is macOS's per-user temporary directory, whose path names the account.

  macOS's AppleDouble files (`._*`, which held only the `com.apple.provenance` attribute) are left out.
  - `sets.jsonl`: one line per set.
  - `attempts.jsonl`, `rests.jsonl`: attempts and rests.
  - `logs/`: each agent's output.
  - `learn/`, `learn-stats.txt`: part A.
  - `state/`: K's state at the end.
  - `pool.log`: the pool's jobs, sampled about every 5 s (see The machine).
  - `criteria.txt`: the verdicts.

To recompute the verdicts, run `criteria.py` on a copy of the record:

```bash
cp -R 1.0/air-16/record /tmp/air && python3 1.0/air-16/harness/criteria.py /tmp/air
```

It prints `record/criteria.txt` byte for byte.
