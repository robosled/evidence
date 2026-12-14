# Burn-in verdict: kit

| Step | Verdict | Facts |
|---|---|---|
| A smoke | PASS | exits {'version': 0, 'doctor': 0, 'status --json': 0, 'status-json-parses': 0, 'run-true': 0}<br>oom_score_adj under yes 500, under no 0, shell 0 |
| B PSI baseline | PASS | idle: memory PSI some 0 in 293 of 299 periods, 0.001 s in all<br>cpu-loops: memory PSI some 0 in 299 of 299 periods, 0.000 s in all<br>cargo-rg: memory PSI some 0 in 299 of 299 periods, 0.000 s in all<br>all: 891 of 897 periods at 0 (99.3 %; pass at >= 95 %) |
| C learning | INFO | 8 of 8 checks exited 0 alone<br>8 of 8 labels learned a normal (a tick_share): ['check:cargo-rg', 'check:go-prom', 'check:lint-vscode', 'check:mypy-fa', 'check:pytest-fa', 'check:pytest-sa', 'check:tsc-vscode', 'check:vitest-vue'] |
| D admission, noswap | NOT RUN |  |
| D admission, swap | PASS | D-swap-pair-1 K/F: failed 0/13, timeouts 0/0, oom kills 0/0, swap+ MiB 0/8117, PSI some s 0.0/69.9, K peak waiting 6, F guard: MemAvailable 19 MiB under 128 MiB for 61 s<br>D-swap-pair-2 K/F: failed 0/13, timeouts 0/0, oom kills 0/0, swap+ MiB 0/8098, PSI some s 0.0/153.3, K peak waiting 7, F guard: MemAvailable 0 MiB under 128 MiB for 60 s<br>D-swap-pair-3 K/F: failed 0/13, timeouts 0/0, oom kills 0/0, swap+ MiB 0/8105, PSI some s 0.0/88.0, K peak waiting 7, F guard: MemAvailable 17 MiB under 128 MiB for 61 s |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | PASS | 3 of 3 trials pass (needs 3 of 3); label taught a normal: [True, True, True]<br>criterion amended 2026-12-14 (the pre-registered rule: at least one stop); under the original wording, hogs 2 and 3 both stopped: 3 of 3 (PASS)<br>trial 1: attempts [1, 2, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): pass<br>trial 2: attempts [1, 2, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): pass<br>trial 3: attempts [1, 2, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): pass |
| F cgroup | NOT RUN |  |
