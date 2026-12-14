# Burn-in verdict: amd64-CD-noswap

| Step | Verdict | Facts |
|---|---|---|
| A smoke | NOT RUN |  |
| B PSI baseline | NOT RUN |  |
| C learning | INFO | 8 of 8 checks exited 0 alone<br>8 of 8 labels learned a normal (a tick_share): ['check:cargo-rg', 'check:go-prom', 'check:lint-vscode', 'check:mypy-fa', 'check:pytest-fa', 'check:pytest-sa', 'check:tsc-vscode', 'check:vitest-vue'] |
| D admission, noswap | PASS | D-noswap-pair-1 K/F: failed 0/9, timeouts 0/0, oom kills 0/0, swap+ MiB 0/0, PSI some s 0.2/0.5, K peak waiting 5, F guard: MemAvailable 1606 MiB under 2048 MiB for 5 s<br>D-noswap-pair-2 K/F: failed 0/7, timeouts 0/0, oom kills 0/0, swap+ MiB 0/0, PSI some s 0.2/0.0, K peak waiting 4, F guard: MemAvailable 1355 MiB under 2048 MiB for 5 s<br>D-noswap-pair-3 K/F: failed 0/8, timeouts 0/0, oom kills 0/0, swap+ MiB 0/0, PSI some s 0.0/0.0, K peak waiting 4, F guard: MemAvailable 1294 MiB under 2048 MiB for 5 s |
| D admission, swap | NOT RUN |  |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | NOT RUN |  |
| F cgroup | NOT RUN |  |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 dcbced1d5c1b74a106ee6d8ff07691cc4449688e0b34eb8772bae2877cf998f2; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626703.
