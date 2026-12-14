# Burn-in verdict: arm64-E-swap

| Step | Verdict | Facts |
|---|---|---|
| A smoke | NOT RUN |  |
| B PSI baseline | NOT RUN |  |
| C learning | NOT RUN |  |
| D admission, noswap | NOT RUN |  |
| D admission, swap | NOT RUN |  |
| E watchdog, noswap | NOT RUN |  |
| E watchdog, swap | PASS | 3 of 3 trials pass (needs 3 of 3); label taught a normal: [True, True, True]<br>criterion amended 2026-12-14 (the pre-registered rule: at least one stop); under the original wording, hogs 2 and 3 both stopped: 0 of 3 (FAIL)<br>trial 1: attempts [1, 1, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): fail<br>trial 2: attempts [1, 1, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): fail<br>trial 3: attempts [1, 1, 2], exits [0, 0, 0]; under the original wording (hogs 2 and 3 both stopped): fail |
| F cgroup | NOT RUN |  |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 a2b4e3fa8aa44a05405221cb4736af42e59cbf249ca33cb416864304570789c1; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626802.
