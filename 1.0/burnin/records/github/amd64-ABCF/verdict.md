# Burn-in verdict: amd64-ABCF

| Step | Verdict | Facts |
|---|---|---|
| A smoke | PASS | exits {'version': 0, 'doctor': 0, 'status --json': 0, 'status-json-parses': 0, 'run-true': 0}<br>oom_score_adj under yes 500, under no 0, shell 0 |
| B PSI baseline | FAIL | idle: memory PSI some 0 in 299 of 299 periods, 0.000 s in all<br>cpu-loops: memory PSI some 0 in 299 of 299 periods, 0.000 s in all<br>cargo-rg: memory PSI some 0 in 8 of 299 periods, 0.011 s in all<br>all: 606 of 897 periods at 0 (67.6 %; pass at >= 95 %) |
| C learning | INFO | 8 of 8 checks exited 0 alone<br>8 of 8 labels learned a normal (a tick_share): ['check:cargo-rg', 'check:go-prom', 'check:lint-vscode', 'check:mypy-fa', 'check:pytest-fa', 'check:pytest-sa', 'check:tsc-vscode', 'check:vitest-vue'] |
| D admission, noswap | NOT RUN |  |
| D admission, swap | NOT RUN |  |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | NOT RUN |  |
| F cgroup | PASS | headroom MiB min 953 max 8183 under memory.max 8192; memory.current peak MiB 7238; peak waiting 4 |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 0c1808ca94778347e951ffb36f858c9986140dc6ba9857a11c171110e136b599; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626807.
