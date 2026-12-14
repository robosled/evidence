#!/bin/sh
# On the Air: the watchdog demo (three 6 GiB hogs under a label taught 256 MiB) DEMOS times with the robosled candidate
# (K), then the criteria. Criterion: README.md beside this file. Usage: run.sh OUT [smoke]
# K is bin/robosled beside this file, refused unless its sha256 is the one the candidate record (../candidate-1.0.md)
# gives for TARGET. The harness is evidence/air-v04 at the pinned checkout H, run through demo.py. No other coreslot
# or robosled process may run (owned), at the start and before every demo. Docker Desktop stays up and is never
# started, stopped or reconfigured; the exit trap removes only containers labelled coreslot.probe (the harness's).
set -u
OUT=${1:?usage: run.sh OUT [smoke]}; SMOKE=${2:-}
case "$OUT" in /*) ;; *) OUT=$PWD/$OUT ;; esac
HERE=$(cd "$(dirname "$0")" && pwd); K=$HERE/bin/robosled; STAND=$HOME/bench.noindex
CAND=$HERE/../candidate-1.0.md; TARGET=aarch64-apple-darwin
H=$HOME/Dev/robosled; EV=$H/evidence/air-v04; H_COMMIT=5e0d42d
SET="$HOME/Library/Group Containers/group.com.docker/settings-store.json"
DEMOS=3; DEMO="--hogs 3 --hog-gib 6"; REST_S=90; DEADLINE=$(( $(date +%s) + 7200 ))
if [ "$SMOKE" = smoke ]; then DEMOS=1; DEMO="--hogs 3 --hog-gib 0.25 --hog-s 20 --teach-s 10"; REST_S=5
elif [ -n "$SMOKE" ]; then echo "the second argument is smoke or nothing" >&2; exit 2; fi

say() { echo "[$(date -u +%FT%TZ)] $*"; }
die() { say "REFUSED: $*"; exit 2; }
halt() { say "STOP RULE: $*"; exit 3; }
[ -x "$K" ] || die "no binary: $K"
[ -r "$CAND" ] || die "no candidate record: $CAND"
K_SHA=$(sed -n "s/^binary-sha256 $TARGET \([0-9a-f]\{64\}\)$/\1/p" "$CAND")
[ "$(printf '%s\n' "$K_SHA" | grep -c .)" = 1 ] || die "the candidate record has no single binary-sha256 line for $TARGET"
[ "$(shasum -a 256 "$K" | cut -d' ' -f1)" = "$K_SHA" ] || die "K is not the candidate binary"
case "$("$K" version)" in "robosled 1.0.0 "*) ;; *) die "K is not 1.0.0: $("$K" version)" ;; esac
for f in demo.py criteria.py; do [ -r "$HERE/$f" ] || die "no $f beside the driver"; done
[ "$(git -C "$H" rev-parse --short=7 HEAD)" = "$H_COMMIT" ] || die "the harness checkout is not at $H_COMMIT"
[ -z "$(git -C "$H" status --porcelain -- evidence/air-v04)" ] || die "the harness has uncommitted changes"
# PID NAME of each process named $1 whose first argument is not `status` or `version` (the menu bar's read-only polls)
working() { for p in $(pgrep -x "$1" 2>/dev/null); do ps -o args= -p "$p" 2>/dev/null | awk -v p="$p" '$2 != "status" && $2 != "version" { n = $1; sub(/.*\//, "", n); print p " " n }'; done; }
others() { working '(coreslot|robosled)' | tr '\n' ' ' | sed 's/ $//'; }
[ -z "$(others)" ] || die "the machine is not owned: $(others)"
[ -e "$OUT/meta.txt" ] && die "$OUT has a record: a record is made once"
mkdir -p "$OUT"
cp -p "$SET" "$OUT/settings-store.before.json" || die "cannot save Docker Desktop's settings"

CAF=""; CH=""
child() { "$@" & CH=$!; wait "$CH"; rc=$?; CH=""; return $rc; }
cleanup() {
  rc=$?
  trap '' INT TERM HUP; trap - EXIT
  if [ -n "$CH" ]; then kill -TERM "$CH" 2>/dev/null; wait "$CH" 2>/dev/null; fi
  ids=$(docker ps -aq --filter label=coreslot.probe 2>/dev/null); [ -n "$ids" ] && docker rm -f $ids >/dev/null 2>&1
  [ -n "$CAF" ] && kill "$CAF" 2>/dev/null
  if cmp -s "$SET" "$OUT/settings-store.before.json"; then same="identical to the saved copy"; else same="DIFFERS from the saved copy"; fi
  say "cleanup done: Docker settings $same; swap $(sysctl -n vm.swapusage); driver exit $rc"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP
caffeinate -dims -w $$ & CAF=$!
busy_now() {
  { docker ps --filter label=io.github.shuntman --format '{{.Names}}' 2>/dev/null
    pgrep -lx '(cargo|rustc|go|xcodebuild)' 2>/dev/null | awk '{ print "proc:" $2 }'; } | sort -u | tr '\n' ' ' | sed 's/ $//'
}
ready() {  # owned, Docker up, on AC, nothing busy twice 10 s apart; false at the deadline
  n=0
  while [ "$(date +%s)" -lt "$DEADLINE" ]; do
    [ -z "$(others)" ] || halt "the machine is not owned: $(others)"
    docker info --format '{{.ServerVersion}}' >/dev/null 2>&1 || halt "Docker Desktop does not answer; this driver never starts it"
    if ! pmset -g batt | head -1 | grep -q "AC Power"; then say "on battery: waiting for AC"; n=0; sleep 60; continue; fi
    if [ -z "$(busy_now)" ]; then n=$((n + 1)); [ "$n" -ge 2 ] && return 0; else n=0; fi
    sleep 10
  done
  return 1
}

say "K $K: $("$K" version), sha256 $K_SHA ($TARGET, from the candidate record)"
say "harness $EV at $(git -C "$H" rev-parse HEAD); scripts: run.sh $(shasum -a 256 "$0" | cut -c1-16) demo.py $(shasum -a 256 "$HERE/demo.py" | cut -c1-16) criteria.py $(shasum -a 256 "$HERE/criteria.py" | cut -c1-16)"
say "machine: $(sysctl -n hw.model) $(sw_vers -productVersion); $(uptime); swap $(sysctl -n vm.swapusage); $(pmset -g batt | head -1)" | tee "$OUT/meta.txt"
d=1
while [ "$d" -le "$DEMOS" ]; do
  ready || { say "deadline: demo $d not reached"; break; }
  RO=$OUT/d$d; mkdir -p "$RO"; sleep "$REST_S"
  child python3 -I "$HERE/demo.py" "$EV" --coreslot "$K" --stand "$STAND" --out "$RO" demo --arm K $DEMO
  say "demo $d exit $?; busy after it: $(busy_now)"
  d=$((d + 1))
done
python3 -I "$HERE/criteria.py" "$OUT" "$DEMOS" > "$OUT/criteria.txt" 2>&1; say "criteria exit $?"
say "done"
