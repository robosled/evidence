# Burn-in verdict: arm64-ABCF

| Step | Verdict | Facts |
|---|---|---|
| A smoke | PASS | exits {'version': 0, 'doctor': 0, 'status --json': 0, 'status-json-parses': 0, 'run-true': 0}<br>oom_score_adj under yes 500, under no 0, shell 0 |
| B PSI baseline | FAIL | idle: memory PSI some 0 in 299 of 299 periods, 0.000 s in all<br>cpu-loops: memory PSI some 0 in 299 of 299 periods, 0.000 s in all<br>cargo-rg: memory PSI some 0 in 75 of 299 periods, 0.024 s in all<br>all: 673 of 897 periods at 0 (75.0 %; pass at >= 95 %) |
| C learning | INFO | 8 of 8 checks exited 0 alone<br>8 of 8 labels learned a normal (a tick_share): ['check:cargo-rg', 'check:go-prom', 'check:lint-vscode', 'check:mypy-fa', 'check:pytest-fa', 'check:pytest-sa', 'check:tsc-vscode', 'check:vitest-vue'] |
| D admission, noswap | NOT RUN |  |
| D admission, swap | NOT RUN |  |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | NOT RUN |  |
| F cgroup | PASS | headroom MiB min 1061 max 8184 under memory.max 8192; memory.current peak MiB 7130; peak waiting 4 |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 6bd6433e46bc75f9a07400c6b19309e66a7d646adf9dfb35fe1d3cf11a8f7c53; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626623.
