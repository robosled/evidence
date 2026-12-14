# Calibration: each check alone

The table the run was designed from, as committed in the private pre-registration before the run began. Each check
ran alone under Robosled on this machine, in a scratch state directory. Peak is Robosled's measured memory peak of
the check's process tree. `cal-*.out` beside this file hold the checks' own output
from the calibration runs. The `tsc-vscode` row is not from those: it is the later alone run of the narrowed
configuration, after the first smoke. The calibration run in `cal-tsc-vscode.out` type-checked an earlier, wider configuration.

| Check | In the mix | Alone (s) | Peak (MiB) | CPU (s) |
|---|---|---|---|---|
| `tsc-vscode` (`tsconfig.stand.json`) | 7 | 101 | 7172 | 128 |
| `lint-vscode` | 3 | 15 | 5260 | 147 |
| `vitest-vue` | 3 | 10 | 1942 | 80 |
| `go-prom` | 2 | 68 | 2121 | 108 |
| `pytest-sa` | 1 | 44 | 759 | 98 |
| `pytest-fa` | 1 | 109 | 323 | 101 |
| `mypy-fa` | 1 | 5 | 338 | 6 |
| `cargo-rg` | 1 | 23 | 551 | 87 |

The mix's alone peaks sum to 78,023 MiB, and the seven type checks' to 50,204 MiB (7 × 7172).
