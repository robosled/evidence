# 19 agents on WSL2 Linux, with and without Robosled 1.0.0

A pre-registered comparison on 2026-12-14, on a Windows PC's WSL2 Linux (12 CPUs, 32 GiB, 8 GiB swap). 19 agents each
start one real check of a public project, 3 s apart, and the run repeats this ten times, in pairs. In each pair one
set runs every check through the 1.0.0 candidate (`K`, `x86_64-unknown-linux-musl`, binary sha256
`8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61`, see the [top README](../../README.md)); the other
runs the same commands without it (`F`). The checks together ask for more memory than RAM plus swap.

**Result: every claim holds, in 10 of 10 pairs.** K failed 2 checks in all, both in pair 1 and neither of them a
memory event; F failed 55. The kernel's out-of-memory killer acted 15 times in F's sets and never in K's. Swap
never grew in K's sets, against 7.8 GiB or more in every F set, and K finished every set sooner. The lowest
`MemAvailable` reading was under 1 MiB in every F set, and 2,547 to 3,330 MiB in K's.

## The claims

The claims, their thresholds and the scripts in `harness/` were fixed and committed, in a private repository,
before the first counted pair. They are restated here. `harness/criteria.py` judges them over the 10 pairs.

| Claim | A pair holds when | Needs |
|---|---|---|
| **M** (a check on the load) | F's set had a kernel out-of-memory kill, or swap grew by at least 4096 MiB | 9 of 10 |
| **P1** (primary) | K failed fewer checks than F; a tie does not hold | 9 of 10 |
| **P2** | no kernel out-of-memory kill during K's set | 10 of 10 |
| **P3** | K's makespan ≤ 1.25 × F's | 9 of 10 |
| **P4** | K's swap grew by at most 1024 MiB, and K's memory PSI `some` ≤ max(5 s, 0.25 × F's) | 9 of 10 |

- **P1's bar**, 9 of 10, is the one-sided sign test at p = 0.0107, under 0.05 split over four claims (0.0125).
  P3 and P4 are bounds, and their bar is not a p-value. P2 needs every pair.
- **If M fails**, the run is no evidence about overload, whatever P1 to P4 say.
- **A check fails** when it exits non-zero or reaches the 600 s limit. A check the watchdog stopped and reran is
  not a failure unless the run gives up.

## What runs

**The load.** 19 agents a set, arriving 3 s apart, in a fixed shuffle per pair that is the same for both arms. The
exact commands are in `harness/checks.sh`.

| Agents | Check |
|---|---|
| `tsc-vscode` × 7 | TypeScript type check of microsoft/vscode's sources less its tests, heap up to 16 GiB |
| `lint-vscode` × 3 | vscode's oxlint run |
| `vitest-vue` × 3 | vuejs/core's vitest unit project, with a 60 s per-test timeout and 137 of its 3783 tests left out by name |
| `go-prom` × 2 | `go test -count=1 -p 4 ./tsdb/...` of prometheus |
| `pytest-sa` | sqlalchemy's `test/sql`, `test/base` and `test/engine` with xdist `-n 4`, without `test/orm` |
| `pytest-fa` | fastapi's tests less `tests/test_fastapi_cli.py`, with fastapi's own 20 s per-test timeout |
| `mypy-fa` | mypy over fastapi, no cache |
| `cargo-rg` | `cargo test --release -j 4` of ripgrep in a fresh target directory |

The repositories are at the commits in `record/run.log`. The checks' alone peaks sum to about 76 GiB (78,023 MiB), and
the seven type checks alone to about 49 GiB (50,204 MiB), as the pre-registered calibration table gives them
(`record/setup/calibration.md`). This run's own learn measured the same mix at about 74.5 GiB (76,257 MiB, the
`mem` values in `record/learn-stats.txt` times each check's count), still more than RAM plus swap. No check reads a cache that an earlier run wrote, except Go's build cache,
which is warm and shared by both arms.

**The procedure.** `harness/run.sh`, with `set.py` running each set and `sampler.py` reading the machine once a
second.
1. **Learn.** K starts from an empty state with every setting at its default (`record/state/` has no
   `config.toml`). Each of the 8 checks runs alone once under K; all 8 exited 0.
2. **Ten pairs.** F runs first in odd pairs and K first in even ones. In K each agent runs
   `robosled run --restart=yes --label check:NAME -- …`; in F, the same command bare. Every check runs with
   `oom_score_adj` 1000 in both arms. Before each set the driver rests at least 60 s, until the load and swap are
   back near the start.
3. **The time limit** is 600 s per agent from its arrival, queue wait included: the largest Bash tool timeout of a
   common coding agent. At the limit `killtree.py` kills every process carrying the agent's mark.

**The emergency guard,** the same in both arms, is a thread of `set.py` locked in RAM. It ends the set when
`MemAvailable` stays under 128 MiB for 180 s. In F the checks it kills or never starts count as failed; a guard in
K's set would count the pair against K.

## The machine

WSL2 on a Windows PC that a person also uses: kernel `6.18.58.1-microsoft-standard-WSL2`, x86_64, 12 CPUs,
32098 MiB of memory and an 8 GiB swap partition, with 889 GiB of free disk at the start (`record/run.log`,
`record/count.log`). The machine's CI runner was paused for the window: `run.log` reports no runner process at the
start or at the end. The driver refuses to start, and stops the run, while another `robosled` or `coreslot` process
runs. No attempt was void: no sample saw a build or test process that was not the run's own.

**The stand was built for this run** by the [burn-in kit](../burnin/kit/)'s `setup-ubuntu.sh`, under `~/burnin`,
with one change: vscode's `pnpm install` ran with `--ignore-scripts`. Its install scripts need a Kerberos library
and a newer node than the host has, and the two vscode checks need neither. `~/stand` holds `env.sh`, which puts
every cache under it, and links to the kit's checkouts, virtual environments and caches.

## Verdicts

From `record/criteria.txt`:

| Claim | Pairs holding | p | Verdict |
|---|---|---|---|
| M: F's set overloaded | 10 of 10 | | holds |
| P1: K failed fewer checks than F | 10 of 10 | 0.0010 | holds |
| P2: no out-of-memory kill in K's set | 10 of 10 | | holds |
| P3: K's makespan ≤ 1.25 × F's | 10 of 10 | | holds |
| P4: K's swap and memory stalls stayed low | 10 of 10 | | holds |

**Per pair:**

| Pair | First | Failed F / K | OOM kills F / K | Guard | Makespan F / K (s) | K/F | Mean time to verdict F / K (s) | Swap growth F / K (MiB) | PSI `some` F / K (s) | K queue peak |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | F | 6 / 2 | 2 / 0 | | 516.1 / 507.3 | 0.9827 | 264.3 / 229.9 | 8097 / 0 | 32.0 / 0.014 | 9 |
| 2 | K | 4 / 0 | 2 / 0 | | 607.0 / 497.5 | 0.8196 | 287.6 / 234.0 | 8088 / 0 | 129.3 / 0.029 | 9 |
| 3 | F | 10 / 0 | 1 / 0 | | 643.1 / 495.3 | 0.7701 | 308.6 / 222.4 | 8107 / 0 | 195.0 / 0.005 | 10 |
| 4 | K | 8 / 0 | 0 / 0 | F | 517.1 / 477.6 | 0.9235 | 276.8 / 223.5 | 8111 / 0 | 173.1 / 0.000 | 11 |
| 5 | F | 3 / 0 | 2 / 0 | | 517.0 / 502.0 | 0.9709 | 259.2 / 214.7 | 8112 / 0 | 41.4 / 0.003 | 8 |
| 6 | K | 3 / 0 | 2 / 0 | | 531.0 / 502.9 | 0.9470 | 263.6 / 222.4 | 8104 / 0 | 52.1 / 0.001 | 8 |
| 7 | F | 5 / 0 | 2 / 0 | | 609.8 / 500.6 | 0.8208 | 308.6 / 236.2 | 8103 / 0 | 125.0 / 0.106 | 11 |
| 8 | K | 3 / 0 | 2 / 0 | | 544.2 / 509.0 | 0.9351 | 268.7 / 223.1 | 8110 / 0 | 69.2 / 0.001 | 9 |
| 9 | F | 4 / 0 | 2 / 0 | | 571.5 / 489.5 | 0.8565 | 279.8 / 205.6 | 8105 / 0 | 91.8 / 0.004 | 9 |
| 10 | K | 9 / 0 | 0 / 0 | F | 524.1 / 496.5 | 0.9473 | 279.6 / 214.0 | 8109 / 0 | 179.5 / 0.001 | 11 |

- **Rounding.** Times, ratios and PSI seconds are computed with `criteria.py`'s own `figures()` and rounded against
  Robosled: K's up, F's down, K/F up. K's PSI `some` is given to the millisecond; its largest is 0.1056 s, in pair
  7. `criteria.txt` prints the times to the nearest second.
- **K/F makespan:** median 0.9293, range 0.7701 to 0.9827. **Medians:** makespan F 537.6 s, K 499.1 s; mean time
  to verdict F 278.2 s, K 222.8 s.
- **K** had no memory stop and no out-of-memory kill, and its swap did not grow in any set.
- **The lowest `MemAvailable` reading** was under 1 MiB in every F set (the sampler floors to whole MiB and read
  0), and 2,547 to 3,330 MiB in K's.
- **K's times are lower in every pair, and F's understate its cost.** K's makespan and mean time to verdict were
  lower than F's in 10 of 10 pairs. F's times count its 31 killed checks as ended when they were killed and its 9
  timeouts at the limit, so an agent would have had to run those again: the gap is larger than the times show. The
  registered claim, P3, asked only that K cost at most a quarter more time than F.

**Failures by cause:**
- **K, 2, both in pair 1, neither a memory event:**
  - `pytest-sa` exited 1 on sqlalchemy's
    `test_concurrency.py::GreenletImportTests::test_concurrency_fn[greenlet_setup_in_ext-_exclusions_01]`. The same
    case also failed in F's sets of pairs 1 and 10; F's sets of pairs 3 and 9 failed another case of that test,
    `[greenlet_setup_on_call-_exclusions_02]`.
  - `vitest-vue` exited 1 on `apiAsyncComponent.spec.ts`, "timeout with error + loading components", a timing
    assertion. vitest also failed in F's sets of pairs 1 and 3.
- **F, 55:**
  - 31 killed, exit 137: 15 by the kernel's out-of-memory killer, all `tsc-vscode`, and 16 by the emergency guard,
    8 in each of pairs 4 and 10 (see below);
  - 9 timeouts at the 600 s limit, all `tsc-vscode`;
  - 15 non-zero exits: `pytest-fa` 8, `pytest-sa` 4, `vitest-vue` 3. All exited 1 but one: in pair 2,
    `pytest-fa` exited 3 with a pytest INTERNALERROR, raised by fastapi's 20 s per-test timeout.

## Events during the run

- **The emergency guard fired in F's set of pairs 4 and 10**, when `MemAvailable` had stayed under 128 MiB for 181 s,
  reading 0 MiB. It
  ended those sets, and their 8 unfinished checks each count as failed in F, as the claims say. It never fired in a
  K set. It does not stop the run, and it did not.
- **ssh did not answer for a few minutes around 08:40 UTC**, during pair 4's F set (08:34:09 to 08:42:46). The
  run does not protect sshd here. The outage was seen from the operator's ssh session; the record does not show it.
  It shows the sampler slowing in the same minutes: the set has 411 readings over its 517 s, and 35 intervals
  between readings were longer than 1.5 s, the longest 5.9 s, all from 08:39:45 to 08:42:43. The sampler's `load1`
  peaked at 68.42 in that set, at 08:36:27; the F sets of pairs 1, 5, 7 and 9 went higher, to between 72.08 and
  77.15. The run went on to the end.
- **A rehearsal** on an earlier release ran before this run, with throwaway copies of the scripts. It is not
  published here and none of its records are in this one.

## What this does not show

- **Memory and CPU are not separated.** K runs fewer checks at a time, which also lowers CPU contention. The run has
  no arm that only caps the number of concurrent jobs. F's test failures, and K's two, are failures that load
  can cause: fastapi's per-test timeout, vue's timer tests, and sqlalchemy's `test_concurrency_fn`, which found the
  child process it had started not yet exited (`None != 0`).
- **The design followed earlier data,** from calibration and smoke runs on this machine:
  - Before any smoke, so that each check passes alone at its pinned commit: sqlalchemy's `test/orm` crashed xdist
    workers, so `pytest-sa` runs `test/sql`, `test/base` and `test/engine`; sqlalchemy's mypy failed on greenlet's
    types, so the mypy check runs over fastapi, as fastapi's CI does; fastapi's `tests/test_fastapi_cli.py` starts
    the CLI and never returned, which hung a calibration run for two hours, so `pytest-fa` leaves it out.
  - The vscode type check was narrowed after the first smoke, where K's last type check finished 28 s short of the
    limit. It now leaves out every `vs/**/test/**` file, which took its alone run to 101 s and 7.2 GiB, so that
    more type checks fit the mix and the limit.
  - After the second and third smokes, where vitest failed in both arms under CPU load, its per-test timeout went
    from 5 s to 60 s, and a name filter leaves out 137 of its 3783 tests: the whole `Suspense` suite and a computed
    perf test. Only that perf test and two `Suspense` cases had ever failed; the filter is broader than them.
  - The mix was raised until F lost checks to the out-of-memory killer. The claims and thresholds were set before the last smoke's numbers.
- **The sampler pages too.** In F's sets it can stall, so F's lowest `MemAvailable` and K's peak queue may miss a
  moment, and so may swap growth: it is the peak of the swap-used reading, sampled once a second, over the set.
  PSI and out-of-memory figures are counter differences and are unaffected. Swap in use did not grow in any K set; the
  kernel's `pswpout` counter shows 2 pages swapped out during pair 2's K set, 7 during pair 3's, and none in the
  other eight.
- **P3 is capped by the limit.** K's makespan cannot exceed about 657 s, so P3 can fail only where F's makespan is
  under about 526 s. That was the case in pairs 1, 4, 5 and 10.
- **One host, a VM on a person's PC.** The Linux runs on other machines are in [`../burnin/`](../burnin/).

## Files

- `harness/`: `run.sh`, `checks.sh`, `set.py`, `sampler.py`, `killtree.py` and `criteria.py`.
  - `set.py`, `sampler.py`, `killtree.py` and `criteria.py` are byte for byte as they ran; their sha256 values are
    in `record/run.log`.
  - `run.sh` and `checks.sh` named the stand's directory and its vscode tsconfig after an earlier private run. Here
    the directory is `~/stand` (`$HOME/stand`) and the tsconfig `tsconfig.stand.json`: one occurrence of the
    directory and two of the tsconfig in `run.sh`, two of the directory and two of the tsconfig in `checks.sh`.
    Nothing else differs. With those names put back, each file's sha256 is the one in `record/run.log`.
  - `run.sh` reads K's sha256 from a candidate record, a file not published here; its value is in the top README.
- `record/`: the run's output, relabelled:
  - `<harness>` is the harness's directory, and `~` the account's home;
  - `~/stand` and `tsconfig.stand.json` are the names above. In `setup/env.sh`, which `run.sh` copied from the
    stand, a comment's private run number is dropped. Its sha256 in `run.log` is that of the file before these
    changes.
  - `sets.jsonl`: one line per set; `sets/`: each agent's output.
  - `attempts.jsonl`, `rests.jsonl`: attempts and rests.
  - `samples.jsonl`: the sampler's readings.
  - `state/`: K's state at the end; `end-stats.txt` and `learn-stats.txt`: `robosled stats`.
  - `setup/`: `env.sh`, the vscode tsconfig, `calibration.md`, the pre-registered table of each check alone, and
    `cal-*.out`, the alone runs of 2026-12-03 that chose the checks, two of them for checks later dropped.
  - `run.log` and `count.log`: the driver's log and the operator's.
  - `criteria.txt`: the verdicts.

To recompute the verdicts, run `criteria.py` on a copy of the record:

```bash
cp -R 1.0/wsl-19/record /tmp/wsl && python3 1.0/wsl-19/harness/criteria.py /tmp/wsl
```

It prints `record/criteria.txt` byte for byte.
