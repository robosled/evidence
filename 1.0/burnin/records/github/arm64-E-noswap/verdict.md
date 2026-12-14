Row label (E watchdog, noswap): hosted runner, kit in its own scope with OOMPolicy=continue (as a logind session scope); systemd's default for the runner's service is OOMPolicy=stop, which ends the job at the first kernel OOM kill.

# Burn-in verdict: arm64-E-noswap

| Step | Verdict | Facts |
|---|---|---|
| A smoke | NOT RUN |  |
| B PSI baseline | NOT RUN |  |
| C learning | NOT RUN |  |
| D admission, noswap | NOT RUN |  |
| D admission, swap | NOT RUN |  |
| E watchdog, noswap | PASS | 3 of 3 trials pass (needs 3 of 3); label taught a normal: [True, True, True]<br>trial 1: attempts [1, 1, 1], exits [0, 137, 0]; kernel victims (pid, comm, score) [(7677, 'python3', 500)] of 1 oom_kill(s); sshd lost []; slowest ssh banner 0.03 s<br>trial 2: attempts [1, 1, 1], exits [0, 137, 0]; kernel victims (pid, comm, score) [(8143, 'python3', 500)] of 1 oom_kill(s); sshd lost []; slowest ssh banner 0.02 s<br>trial 3: attempts [1, 1, 1], exits [0, 137, 0]; kernel victims (pid, comm, score) [(8667, 'python3', 500)] of 1 oom_kill(s); sshd lost []; slowest ssh banner 0.02 s |
| E watchdog, swap | NOT RUN |  |
| F cgroup | NOT RUN |  |

---
Published copy. The runner's verdict.md, above byte for byte, has sha256 9de7946e9aad3a29bff5f6b04c62effe2b9d335e484b09fe66a1da8e58f412dc; run https://github.com/robosled/evidence/actions/runs/49223584787, job 151430626666; the row label was added after the run.
