# Burn-in verdict: arm64-CD-swap

| Step | Verdict | Facts |
|---|---|---|
| A smoke | NOT RUN |  |
| B PSI baseline | NOT RUN |  |
| C learning | INFO | 8 of 8 checks exited 0 alone<br>8 of 8 labels learned a normal (a tick_share): ['check:cargo-rg', 'check:go-prom', 'check:lint-vscode', 'check:mypy-fa', 'check:pytest-fa', 'check:pytest-sa', 'check:tsc-vscode', 'check:vitest-vue'] |
| D admission, noswap | NOT RUN |  |
| D admission, swap | PASS | D-swap-pair-1 K/F: failed 0/9, timeouts 0/0, oom kills 0/0, swap+ MiB 1030/14, PSI some s 2.5/0.6, K peak waiting 6, F guard: MemAvailable 1164 MiB under 2048 MiB for 5 s<br>D-swap-pair-2 K/F: failed 0/9, timeouts 0/0, oom kills 0/0, swap+ MiB 36/18, PSI some s 0.3/0.2, K peak waiting 6, F guard: MemAvailable 1142 MiB under 2048 MiB for 5 s<br>D-swap-pair-3 K/F: failed 0/9, timeouts 0/0, oom kills 0/0, swap+ MiB 0/9, PSI some s 0.0/0.1, K peak waiting 6, F guard: MemAvailable 987 MiB under 2048 MiB for 5 s |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | NOT RUN |  |
| F cgroup | NOT RUN |  |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 7694aee825402bf1e95bba5ae821f1795d3e470c9a186da5908696b4518a2659; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626723.
