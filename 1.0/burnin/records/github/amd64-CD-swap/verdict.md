# Burn-in verdict: amd64-CD-swap

| Step | Verdict | Facts |
|---|---|---|
| A smoke | NOT RUN |  |
| B PSI baseline | NOT RUN |  |
| C learning | INFO | 8 of 8 checks exited 0 alone<br>8 of 8 labels learned a normal (a tick_share): ['check:cargo-rg', 'check:go-prom', 'check:lint-vscode', 'check:mypy-fa', 'check:pytest-fa', 'check:pytest-sa', 'check:tsc-vscode', 'check:vitest-vue'] |
| D admission, noswap | NOT RUN |  |
| D admission, swap | PASS | D-swap-pair-1 K/F: failed 0/9, timeouts 0/0, oom kills 0/0, swap+ MiB 324/8, PSI some s 0.3/0.7, K peak waiting 6, F guard: MemAvailable 1447 MiB under 2048 MiB for 5 s<br>D-swap-pair-2 K/F: failed 0/9, timeouts 0/0, oom kills 0/0, swap+ MiB 17/1, PSI some s 1.4/0.1, K peak waiting 6, F guard: MemAvailable 1351 MiB under 2048 MiB for 5 s<br>D-swap-pair-3 K/F: failed 0/9, timeouts 0/0, oom kills 0/0, swap+ MiB 0/392, PSI some s 0.0/0.6, K peak waiting 6, F guard: MemAvailable 1322 MiB under 2048 MiB for 5 s |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | NOT RUN |  |
| F cgroup | NOT RUN |  |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 eb6b1df5838300adc95cd6074e6bc62c6dca1c113549e3f16afc920c01d0b3c8; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626612.
