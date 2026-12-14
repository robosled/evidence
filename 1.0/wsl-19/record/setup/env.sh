# every cache under ~/stand, so removing ~/stand removes everything this run fetched
R=$HOME/stand
export PATH=$HOME/opt/node-24.22.0/bin:$HOME/.cargo/bin:$HOME/.local/bin:/usr/local/go/bin:/usr/bin:/bin
export npm_config_cache=$R/cache/npm COREPACK_HOME=$R/cache/corepack COREPACK_ENABLE_DOWNLOAD_PROMPT=0
export npm_config_store_dir=$R/cache/pnpm-store
export UV_CACHE_DIR=$R/cache/uv UV_PYTHON_INSTALL_DIR=$R/cache/uv-python
export GOPATH=$R/cache/gopath GOMODCACHE=$R/cache/gomod GOCACHE=$R/cache/gobuild GOTOOLCHAIN=local GOFLAGS=-modcacherw
export CARGO_HOME=$R/cache/cargo RUSTUP_HOME=$HOME/.rustup
export PYTHONDONTWRITEBYTECODE=1 CI=1
