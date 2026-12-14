#!/bin/sh
# The checks: checks.sh STAND CHECK. Each is a real check of a public project pinned in the stand. It does the
# same work on every run: fresh caches where a tool would otherwise skip work, and caddy's caddytest packages left out
# (they bind fixed ports and two of their tests fail even alone). A check is exec'd where it can be, so that its own
# exit or signal is the agent's; caddy-gotest's sh returns go's status (128 + N when go died by signal N), and exits 2
# when `go list` fails or lists nothing. The set runner starts it bare (F) or under
# `robosled run --restart=yes --label check:CHECK --` (K).
set -u
S=$1; C=$2
export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin
PYTEST=".venv/bin/python -m pytest -q -rfE -p no:cacheprovider -n auto"
case "$C" in
  vscode-typecheck)   cd "$S/vscode" && exec node_modules/.bin/tsc --project ./src/tsconfig.json --noEmit --skipLibCheck ;;
  vscode2-typecheck)  cd "$S/vscode-2" && exec node_modules/.bin/tsc --project ./src/tsconfig.json --noEmit --skipLibCheck ;;
  fastapi-tests)      cd "$S/fastapi" && exec $PYTEST --dist loadgroup ;;
  fastapi2-tests)     cd "$S/fastapi-2" && exec $PYTEST --dist loadgroup ;;
  fastapi-ruff)       cd "$S/fastapi" && exec .venv/bin/ruff check --no-cache fastapi tests ;;
  sqlalchemy-orm)     cd "$S/sqlalchemy" && exec $PYTEST test/orm ;;
  sqlalchemy2-orm)    cd "$S/sqlalchemy-2" && exec $PYTEST test/orm ;;
  sqlalchemy-sql)     cd "$S/sqlalchemy-sql" && exec $PYTEST test/sql ;;
  sqlalchemy-engine)  cd "$S/sqlalchemy-engine" && exec $PYTEST test/engine ;;
  fastapi-mypy)       cd "$S/fastapi" && exec .venv/bin/mypy --no-incremental --cache-dir=/dev/null fastapi ;;
  caddy-gotest)       cd "$S/caddy" || exit 2
                      T=$(mktemp -d "${TMPDIR:-/tmp}/rungo.XXXXXX"); trap 'rm -rf "$T"' EXIT INT TERM
                      export GOCACHE=$T/cache TMPDIR=$T GOMODCACHE=$S/gomod GOFLAGS=-mod=mod GOPROXY=off GOTOOLCHAIN=local
                      P=$(go list ./...) || exit 2
                      P=$(echo "$P" | grep -v /caddytest); [ -n "$P" ] || exit 2
                      go test -count=1 $P
                      exit $? ;;
  vue-vitest|vue2-vitest)
                      [ "$C" = vue-vitest ] && cd "$S/vue-core" || cd "$S/vue-core-2" || exit 2
                      exec node_modules/.bin/vitest run --project 'unit*' --reporter=default --reporter=json \
                        --outputFile.json="${RUN_VITEST_JSON:-/dev/null}" ;;
  caddy-ctr-build)    exec docker run --rm --name "${RUN_CTR_NAME:-run-ctr-$$}" --label robosled.probe=run --network none -v "$S/caddy:/w:ro" -v "$S/gomod:/gomod:ro" \
                        -e GOMODCACHE=/gomod -e GOFLAGS=-mod=mod -e GOPROXY=off -e GOTOOLCHAIN=local -e GOCACHE=/tmp/gocache \
                        -w /w golang:1.26 go build -o /dev/null ./... ;;
  *) echo "checks.sh: unknown check $C" >&2; exit 2 ;;
esac
