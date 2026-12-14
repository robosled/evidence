# Burn-in verdict: arm64-CD-noswap

| Step | Verdict | Facts |
|---|---|---|
| A smoke | NOT RUN |  |
| B PSI baseline | NOT RUN |  |
| C learning | INFO | 8 of 8 checks exited 0 alone<br>8 of 8 labels learned a normal (a tick_share): ['check:cargo-rg', 'check:go-prom', 'check:lint-vscode', 'check:mypy-fa', 'check:pytest-fa', 'check:pytest-sa', 'check:tsc-vscode', 'check:vitest-vue'] |
| D admission, noswap | PASS | D-noswap-pair-1 K/F: failed 0/8, timeouts 0/0, oom kills 0/0, swap+ MiB 0/0, PSI some s 0.2/0.5, K peak waiting 6, F guard: MemAvailable 1647 MiB under 2048 MiB for 5 s<br>D-noswap-pair-2 K/F: failed 0/8, timeouts 0/0, oom kills 0/0, swap+ MiB 0/0, PSI some s 0.2/0.1, K peak waiting 4, F guard: MemAvailable 777 MiB under 2048 MiB for 5 s<br>D-noswap-pair-3 K/F: failed 0/8, timeouts 0/0, oom kills 0/0, swap+ MiB 0/0, PSI some s 0.0/2.4, K peak waiting 4, F guard: MemAvailable 984 MiB under 2048 MiB for 5 s |
| D admission, swap | NOT RUN |  |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | NOT RUN |  |
| F cgroup | NOT RUN |  |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 5f242385fd67a10c5d80d68175bd49eea32f6632d823e16bc7d91801e90b0bf5; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626715.
