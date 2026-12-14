# Counted burn-in on GitHub-hosted runners: run 49223584787

https://github.com/robosled/evidence/actions/runs/49223584787

| Job | Steps and verdicts | Started, ended (UTC) | Binary | sha256 vs the record |
|---|---|---|---|---|
| amd64-ABCF (success) | A smoke PASS; B PSI baseline FAIL; C learning INFO; F cgroup PASS | 06:00:01, 06:44:33 | robosled 1.0.0 | 8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61 OK |
| amd64-CD-noswap (success) | C learning INFO; D admission, noswap PASS | 06:00:01, 06:35:28 | robosled 1.0.0 | 8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61 OK |
| amd64-CD-swap (success) | C learning INFO; D admission, swap PASS | 06:00:01, 06:37:42 | robosled 1.0.0 | 8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61 OK |
| amd64-E-noswap (success) | E watchdog, noswap PASS (hosted runner, kit in its own scope with OOMPolicy=continue) | 06:00:01, 06:14:05 | robosled 1.0.0 | 8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61 OK |
| amd64-E-swap (success) | E watchdog, swap PASS (amended rule; original wording PASS) | 06:00:01, 06:15:37 | robosled 1.0.0 | 8ed260c6f872ff514ecd02c74ac156c925d88c760e25503c6ae01725db49ce61 OK |
| arm64-ABCF (success) | A smoke PASS; B PSI baseline FAIL; C learning INFO; F cgroup PASS | 06:00:03, 06:47:53 | robosled 1.0.0 | 12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb OK |
| arm64-CD-noswap (success) | C learning INFO; D admission, noswap PASS | 06:00:03, 06:37:28 | robosled 1.0.0 | 12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb OK |
| arm64-CD-swap (success) | C learning INFO; D admission, swap PASS | 06:00:03, 06:43:23 | robosled 1.0.0 | 12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb OK |
| arm64-E-noswap (success) | E watchdog, noswap PASS (hosted runner, kit in its own scope with OOMPolicy=continue) | 06:00:03, 06:13:57 | robosled 1.0.0 | 12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb OK |
| arm64-E-swap (success) | E watchdog, swap PASS (amended rule; original wording FAIL) | 06:00:03, 06:13:36 | robosled 1.0.0 | 12a0dfb83f2f7b7a7746b7a0434bc68fd689abd791fd0c88e8a3a1aa90d32aeb OK |
