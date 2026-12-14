#!/usr/bin/env bash
# setup-ubuntu.sh [--install-tools]: six public projects at pinned commits and their dependencies, all
# under ~/burnin (env.sh there says where every cache lives, so removing ~/burnin removes everything).
# --install-tools, on a fresh machine with sudo: apt packages, then node, go, rustup's stable and uv into
# ~/burnin/opt. Without it: the host's own tools, on PATH; a missing one stops here.
# Re-running skips what is already in place.
set -euo pipefail
R=$HOME/burnin; HERE=$(cd "$(dirname "$0")" && pwd)
NODE=24.22.3; GO=1.26.10  # vscode's .nvmrc and prometheus's go.mod at the commits below
case $(uname -m) in x86_64) NA=x64 GA=amd64 ;; aarch64) NA=arm64 GA=arm64 ;; *) echo "unsupported $(uname -m)" >&2; exit 2 ;; esac
mkdir -p "$R/opt" "$R/src" "$R/cache"
say() { echo "[$(date -u +%FT%TZ)] setup: $*"; }

if [ "${1:-}" = --install-tools ]; then
  sudo apt-get update -q
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -yq build-essential git python3 python3-venv pkg-config \
    libssl-dev libx11-dev libxkbfile-dev libsecret-1-dev libkrb5-dev tmux
  if [ ! -x "$R/opt/node/bin/node" ]; then
    f=node-v$NODE-linux-$NA.tar.xz; curl -fsSLo "$R/opt/$f" "https://nodejs.org/dist/v$NODE/$f"
    (cd "$R/opt" && curl -fsSL "https://nodejs.org/dist/v$NODE/SHASUMS256.txt" | grep " $f\$" | sha256sum -c -)
    mkdir -p "$R/opt/node" && tar xJf "$R/opt/$f" --strip-components=1 -C "$R/opt/node" && rm "$R/opt/$f"
  fi
  if [ ! -x "$R/opt/go/bin/go" ]; then
    f=go$GO.linux-$GA.tar.gz; curl -fsSLo "$R/opt/$f" "https://dl.google.com/go/$f"
    echo "$(curl -fsSL "https://dl.google.com/go/$f.sha256")  $R/opt/$f" | sha256sum -c -
    tar xzf "$R/opt/$f" -C "$R/opt" && rm "$R/opt/$f"
  fi
  [ -x "$R/opt/cargo/bin/cargo" ] || curl -fsSL https://sh.rustup.rs | RUSTUP_HOME=$R/opt/rustup CARGO_HOME=$R/opt/cargo \
    sh -s -- -y -q --no-modify-path --profile minimal
  [ -x "$R/opt/uv/uv" ] || curl -fsSL https://astral.sh/uv/install.sh | UV_INSTALL_DIR=$R/opt/uv UV_NO_MODIFY_PATH=1 sh
elif [ -n "${1:-}" ]; then echo "usage: setup-ubuntu.sh [--install-tools]" >&2; exit 2; fi

cat > "$R/env.sh" <<EOF
# burn-in: every cache under ~/burnin, so removing ~/burnin removes everything this kit fetched
R=\$HOME/burnin
export PATH=\$R/opt/node/bin:\$R/opt/go/bin:\$R/opt/cargo/bin:\$R/opt/uv:\$HOME/opt/node-24.22.0/bin:\$HOME/.cargo/bin:\$HOME/.local/bin:/usr/local/go/bin:/usr/bin:/bin
export npm_config_cache=\$R/cache/npm COREPACK_HOME=\$R/cache/corepack COREPACK_ENABLE_DOWNLOAD_PROMPT=0
export npm_config_store_dir=\$R/cache/pnpm-store
export UV_CACHE_DIR=\$R/cache/uv UV_PYTHON_INSTALL_DIR=\$R/cache/uv-python
export GOPATH=\$R/cache/gopath GOMODCACHE=\$R/cache/gomod GOCACHE=\$R/cache/gobuild GOTOOLCHAIN=local GOFLAGS=-modcacherw
export CARGO_HOME=\$R/cache/cargo RUSTUP_HOME=\$( [ -d \$R/opt/rustup ] && echo \$R/opt/rustup || echo \$HOME/.rustup )
export PYTHONDONTWRITEBYTECODE=1 CI=1
EOF
. "$R/env.sh"
for t in node go cargo uv git python3; do command -v "$t" >/dev/null || { say "no $t on PATH ($PATH)"; exit 2; }; done
say "tools: node $(node --version), $(go version | cut -d' ' -f3), $(cargo --version), $(uv --version)"

clone() {  # clone NAME URL COMMIT: a shallow checkout of exactly COMMIT
  d=$R/src/$1; [ "$(git -C "$d" rev-parse HEAD 2>/dev/null)" = "$3" ] && return
  rm -rf "$d"; git init -q "$d"; git -C "$d" fetch -q --depth 1 "$2" "$3"; git -C "$d" checkout -q FETCH_HEAD
  say "$1 at $3"
}
clone vscode https://github.com/microsoft/vscode cac5153c3f24d181f54a3f8c2e641917bd3a772c
clone vue-core https://github.com/vuejs/core f26ce724ea942298d1cabef73b128e51ed494f7c
clone sqlalchemy https://github.com/sqlalchemy/sqlalchemy b0f97f56cc71a1ec96f39c76bdef36f453b81cc6
clone fastapi https://github.com/fastapi/fastapi 0f7b6fd38a70f53680cc4b78123873c41c6ae04a
clone prometheus https://github.com/prometheus/prometheus f4f7b0b9ce495c4ff266eb116d95c3be502ca307
clone ripgrep https://github.com/BurntSushi/ripgrep 3e85c6c148fdce38a99ceeb9d2780dc7b03b4a4f
printf '{\n\t"extends": "./tsconfig.json",\n\t"exclude": [\n\t\t"vs/workbench/contrib/webview/browser/pre/service-worker.js",\n\t\t"vs/**/test/**"\n\t]\n}\n' \
  > "$R/src/vscode/src/tsconfig.burnin.json"  # src/tsconfig.json less vs/**/test/**

S=$R/src
# no install scripts: the two vscode checks need only tsc6 and oxlint, and the scripts need libkrb5-dev (kerberos)
# and a node at least as new as .nvmrc's, which a machine without sudo may not have
[ -e "$S/vscode/node_modules/typescript/bin/tsc6" ] || (cd "$S/vscode" && corepack pnpm install --frozen-lockfile --ignore-scripts)
[ -e "$S/vue-core/node_modules/.bin/vitest" ] || (cd "$S/vue-core" && corepack pnpm install --frozen-lockfile)
[ -x "$R/venv-sa/bin/pytest" ] || { uv venv -q "$R/venv-sa"; DISABLE_SQLALCHEMY_CEXT=1 uv pip install -q \
  --python "$R/venv-sa/bin/python" -e "$S/sqlalchemy" pytest pytest-xdist greenlet; }
[ -x "$R/venv-fa/bin/mypy" ] || (cd "$S/fastapi" && UV_PROJECT_ENVIRONMENT=$R/venv-fa uv sync -q --frozen --no-dev --group tests --extra all)  # as fastapi's CI
(cd "$S/prometheus" && go mod download)
(cd "$S/ripgrep" && cargo fetch -q --locked)
miss=0
for f in "$S/vscode/node_modules/typescript/bin/tsc6" "$S/vscode/build/oxlint.ts" "$S/vue-core/node_modules/.bin/vitest" \
  "$R/venv-sa/bin/pytest" "$R/venv-fa/bin/pytest" "$R/venv-fa/bin/mypy"; do
  [ -e "$f" ] || { say "MISSING $f"; miss=1; }; done
[ "$miss" = 0 ] && say "ready: $(du -sh "$R" | cut -f1) under $R; checks.sh at $HERE/checks.sh"
exit "$miss"
