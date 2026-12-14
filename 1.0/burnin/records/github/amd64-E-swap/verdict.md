# Burn-in verdict: amd64-E-swap

| Step | Verdict | Facts |
|---|---|---|
| A smoke | NOT RUN |  |
| B PSI baseline | NOT RUN |  |
| C learning | NOT RUN |  |
| D admission, noswap | NOT RUN |  |
| D admission, swap | NOT RUN |  |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | PASS | 3 of 3 trials pass (needs 3 of 3); label taught a normal: [True, True, True]<br>criterion amended 2026-12-14 (the pre-registered rule: at least one stop); under the original wording, hogs 2 and 3 both stopped: 3 of 3 (PASS)<br>trial 1: attempts [1, 2, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): pass<br>trial 2: attempts [1, 2, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): pass<br>trial 3: attempts [1, 2, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): pass |
| F cgroup | NOT RUN |  |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 c289c20e294ce4a094ffabed3b1bdbdf4113732755d3ed43d8624e29c31f04f3; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626409.
