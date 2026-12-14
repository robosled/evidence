#!/bin/bash
# The checks: checks.sh NAME. One real check of a pinned public project under ~/stand/src, run in the
# caller's per-agent scratch directory RUN_TMP (TMPDIR, cargo's target). Exit is the check's own.
# The caller (run.sh) has already raised oom_score_adj to 1000 and set RUN_AGENT.
. "$HOME/stand/env.sh"
S=$R/src; T=${RUN_TMP:?RUN_TMP unset}; mkdir -p "$T"; export TMPDIR=$T
case "$1" in
  tsc-vscode)    # TypeScript typecheck of vscode's sources; tsconfig.stand.json is src/tsconfig.json less vs/**/test/**
    cd "$S/vscode" && exec node --max-old-space-size=16384 node_modules/typescript/bin/tsc6 -p src/tsconfig.stand.json --noEmit --skipLibCheck ;;
  lint-vscode)   # vscode's own lint (`npm run oxlint`: oxlint with eslint's rules, type-aware where configured)
    cd "$S/vscode" && exec node build/oxlint.ts ;;
  vitest-vue)    # vue core's unit tests; results cache off (it orders files by earlier runs). Per-test timeout 60 s, not 5 s,
                 # and the tests that assert wall-clock bounds (Suspense, the computed perf test) left out: under CPU load they fail in both arms alike
                 # (smokes 2 and 3), and the run is about memory
    cd "$S/vue-core" && exec node_modules/.bin/vitest run --no-cache --testTimeout=60000 --project unit --reporter=dot \
      -t '^(?!Suspense |reactivity/computed should not lead to exponential perf cost).*' ;;
  pytest-sa)     # sqlalchemy's core tests (sql, base, engine) on sqlite, four xdist workers
    cd "$S/sqlalchemy" && exec "$R/venv-sa/bin/pytest" -p no:cacheprovider -q -n 4 test/sql test/base test/engine ;;
  mypy-fa)       # mypy over fastapi as its CI runs it, no cache (a fresh worktree's check)
    cd "$S/fastapi" && exec "$R/venv-fa/bin/mypy" --cache-dir=/dev/null fastapi ;;
  pytest-fa)     # fastapi's tests, less test_fastapi_cli.py (it starts the CLI and never returns on this host)
    cd "$S/fastapi" && exec "$R/venv-fa/bin/pytest" -p no:cacheprovider -q --ignore=tests/test_fastapi_cli.py tests ;;
  go-prom)       # prometheus tsdb tests, four packages at a time
    cd "$S/prometheus" && exec go test -count=1 -p 4 ./tsdb/... ;;
  cargo-rg)      # ripgrep's tests, release build, from a cold target directory (an agent's fresh worktree), four jobs
    cd "$S/ripgrep" && CARGO_TARGET_DIR=$T/target exec cargo test --offline --release -j 4 -q ;;
  *) echo "unknown check $1" >&2; exit 2 ;;
esac
