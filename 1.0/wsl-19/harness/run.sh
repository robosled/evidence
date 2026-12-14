#!/usr/bin/env bash
# On WSL2 Linux: with a mix of real checks whose memory exceeds RAM plus swap, does the robosled candidate (K) fail
# fewer checks than no robosled (F), with no out-of-memory kill, at what cost in time?
# K is bin/robosled beside this file, refused unless its sha256 is the one the candidate record (../candidate-1.0.md)
# gives for TARGET. No other coreslot or robosled process may run (owned), at the start and before every set.
# Criterion: README.md beside this file.
# Usage: run.sh OUT DEADLINE_EPOCH [smoke]
# A: one alone run of each check under K from an empty state (the learn). P: PAIRS pairs, K against F, ABBA (pair I
# runs F first when I is odd); a set (set.py) is the MIX's agents, in the pair's order, STAGGER s apart, each with
# LIMIT s from its arrival (K's queue wait included), every check at oom_score_adj 1000 in both arms. An attempt is
# void when a busy process ran during it (sampler.py). The Actions runner is paused for the window (the driver refuses
# to start while it runs; a runner that comes back is logged). Before and after every set the disk is checked; a stop
# ends the run, which is reported as it stands and never rerun. Every set and every attempt line
# is on record before any check that can stop the run.
set -u
OUT=${1:?usage: run.sh OUT DEADLINE_EPOCH [smoke]}; DEADLINE=${2:?deadline epoch}; SMOKE=${3:-}
HERE=$(cd "$(dirname "$0")" && pwd); K=$HERE/bin/robosled; CAND=$HERE/../candidate-1.0.md; TARGET=x86_64-unknown-linux-musl; R=$HOME/stand
MIX="tsc-vscode tsc-vscode tsc-vscode tsc-vscode tsc-vscode tsc-vscode tsc-vscode lint-vscode lint-vscode lint-vscode vitest-vue vitest-vue vitest-vue go-prom go-prom pytest-sa pytest-fa mypy-fa cargo-rg"
CHECKS="tsc-vscode lint-vscode vitest-vue pytest-sa mypy-fa pytest-fa go-prom cargo-rg"
PAIRS=10; LIMIT=600; STAGGER=3; REST_MIN=60; REST_MAX=300; REST_LOAD=2.0; REST_SWAP=512; BASE_IDLE=60
DISK_MIN_GIB=40; SEED=14
GUARD_AVAIL_MIB=128; GUARD_HOLD_S=180; GUARD_FULL10=0  # the emergency guard (set.py; README "The emergency guard")
if [ "$SMOKE" = smoke ]; then PAIRS=${SMOKE_PAIRS:-1}; BASE_IDLE=10
elif [ -n "$SMOKE" ]; then echo "the third argument is smoke or nothing" >&2; exit 2; fi
export RUN=1

say() { echo "[$(date -u +%FT%TZ)] $*"; }
die() { say "REFUSED: $*"; exit 2; }
halt() { say "STOP RULE: $*"; exit 3; }
[ -x "$K" ] || die "no robosled at $K"
[ -r "$CAND" ] || die "no candidate record: $CAND"
K_SHA=$(sed -n "s/^binary-sha256 $TARGET \([0-9a-f]\{64\}\)$/\1/p" "$CAND")
[ "$(printf '%s\n' "$K_SHA" | grep -c .)" = 1 ] || die "the candidate record has no single binary-sha256 line for $TARGET"
[ "$(sha256sum "$K" | cut -d' ' -f1)" = "$K_SHA" ] || die "K is not the candidate binary"
case "$("$K" version)" in "robosled 1.0.0 "*) ;; *) die "K is not 1.0.0: $("$K" version)" ;; esac
others() { pgrep -lx '(coreslot|robosled)' 2>/dev/null | tr '\n' ' ' | sed 's/ $//'; }
[ -z "$(others)" ] || die "the machine is not owned: $(others)"
[ -e "$OUT/attempts.jsonl" ] && die "$OUT has a record: a record is made once"
mkdir -p "$OUT/sets"; [ -e "$OUT/state" ] && die "K's state exists: the learn starts from an empty state"
mkdir -m 700 "$OUT/state"
export ROBOSLED_STATE_DIR=$OUT/state

runner_pids() { pgrep -f 'actions-runner-app/(supervise.sh|bin/Runner.Listener)' | sort -n | tr '\n' ' ' | sed 's/ $//'; }
RUNNER=$(runner_pids)
[ -z "$RUNNER" ] || die "the Actions runner runs ($RUNNER): pause it for the window first"
SAMPLER=""; SETPID=""
cleanup() {
  rc=$?; trap '' INT TERM HUP; trap - EXIT
  [ -n "$SETPID" ] && kill -TERM "$SETPID" 2>/dev/null && wait "$SETPID" 2>/dev/null
  python3 -I "$HERE/killtree.py" run- --prefix >/dev/null  # every agent of the run, queued K clients included
  rm -rf "$R/tmp"
  [ -n "$SAMPLER" ] && kill "$SAMPLER" 2>/dev/null
  say "cleanup done: runner pids now '$(runner_pids)'; driver exit $rc"
  exit "$rc"
}
trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP
python3 -I "$HERE/sampler.py" "$OUT/samples.jsonl" "$OUT/state" "$K" & SAMPLER=$!

last() { tail -1 "$OUT/samples.jsonl"; }
field() { last | python3 -I -c 'import json,sys; print(json.loads(sys.stdin.read())[sys.argv[1]])' "$1"; }
busy_now() { last | python3 -I -c 'import json,sys; print(" ".join(json.loads(sys.stdin.read())["busy"]))'; }
disk_gib() { df -BG --output=avail "$HOME" | tail -1 | tr -dc 0-9; }
sleep 3; SWAP0=$(field swap_used)
guards() {  # guards WHEN: the stop rules, checked before and after every set; each ends the run (exit 3)
  [ -z "$(others)" ] || halt "the machine is not owned: $(others) ($1)"
  now=$(runner_pids); [ "$now" = "$RUNNER" ] || { say "runner pids changed: '$RUNNER' -> '$now' ($1)"; RUNNER=$now; }
  [ "$(disk_gib)" -ge "$DISK_MIN_GIB" ] || { echo "{\"guard\": \"disk\", \"when\": \"$1\", \"t\": $(date +%s.%N)}" >> "$OUT/guards.jsonl"; halt "free disk $(disk_gib) GiB, under $DISK_MIN_GIB ($1)"; }
}
ready() {  # nothing busy twice in a row 10 s apart; false past the deadline
  n=0
  while [ "$(date +%s)" -lt "$DEADLINE" ]; do
    if [ -z "$(busy_now)" ]; then n=$((n + 1)); [ "$n" -ge 2 ] && return 0; else n=0; fi
    sleep 10
  done
  return 1
}
rest() {  # at least REST_MIN s, then until load1 <= BASE + REST_LOAD and swap used <= SWAP0 + REST_SWAP, at most REST_MAX s
  rt=$(date +%s); l0=$(field load1); s0=$(field swap_used); sleep "$REST_MIN"
  while [ $(( $(date +%s) - rt )) -lt "$REST_MAX" ] && \
    { awk -v l="$(field load1)" -v b="$BASE" -v d="$REST_LOAD" 'BEGIN { exit !(l > b + d) }' || [ $(( $(field swap_used) - SWAP0 )) -gt "$REST_SWAP" ]; }; do sleep 5; done
  python3 -I -c 'import json,sys; a=sys.argv; print(json.dumps({"tag": a[1], "rest_s": int(a[2]), "load1_before": float(a[3]), "load1_after": float(a[4]), "base": float(a[5]), "swap_before": int(a[6]), "swap_after": int(a[7])}))' \
    "$1" $(( $(date +%s) - rt )) "$l0" "$(field load1)" "$BASE" "$s0" "$(field swap_used)" >> "$OUT/rests.jsonl"
}
set_run() {  # set_run ARM TAG CHECK...: one set through set.py; its line is in sets.jsonl when this returns
  arm=$1; tag=$2; shift 2
  guards "before set $tag $arm"
  python3 -I "$HERE/set.py" --out "$OUT" --arm "$arm" --tag "$tag" --checks "$HERE/checks.sh" --killtree "$HERE/killtree.py" \
    --robosled "$K" --tmp "$R/tmp" --limit "$LIMIT" --stagger "$STAGGER" \
    --guard-avail-mib "$GUARD_AVAIL_MIB" --guard-hold-s "$GUARD_HOLD_S" --guard-full-avg10 "$GUARD_FULL10" "$@" >> "$OUT/set.log" 2>&1 & SETPID=$!
  wait "$SETPID"; src=$?; SETPID=""
  say "$(tail -1 "$OUT/set.log" 2>/dev/null)"
  [ "$src" = 0 ] || say "set.py exit $src for set $tag $arm"
}
busy_between() {  # busy names in the samples from A - 5 to B + 5
  python3 -I -c 'import json,sys; a,b=float(sys.argv[2]),float(sys.argv[3]); s=set()
for l in open(sys.argv[1]):
    r=json.loads(l)
    if a-5 <= r["t"] <= b+5: s.update(r["busy"])
print(" ".join(sorted(s)))' "$OUT/samples.jsonl" "$1" "$2"
}
order() {  # order I: pair I's arrival order of the MIX, a fixed shuffle (seed SEED + I)
  python3 -I -c 'import random,sys; m=sys.argv[2].split(); random.Random(int(sys.argv[1])).shuffle(m); print(" ".join(m))' $(( SEED + $1 )) "$MIX"
}

say "K $("$K" version), sha256 $(sha256sum "$K" | cut -d' ' -f1)"
mkdir -p "$OUT/setup"; cp -p "$R/env.sh" "$R/src/vscode/src/tsconfig.stand.json" "$R"/setup/cal-*.out "$OUT/setup/" 2>/dev/null
for f in "$0" "$HERE"/checks.sh "$HERE"/set.py "$HERE"/sampler.py "$HERE"/killtree.py "$HERE"/criteria.py "$R/env.sh" "$R/src/vscode/src/tsconfig.stand.json"; do
  say "sha256 $(sha256sum "$f" | cut -d' ' -f1) $f"; done
say "smoke '$SMOKE'; deadline $(date -u -d @"$DEADLINE" +%FT%TZ); $(uname -r), $(nproc) CPUs; $(free -m | awk 'NR>1{printf "%s total %s used %s; ", $1, $2, $3}')load $(cut -d' ' -f1-3 /proc/loadavg); disk free $(disk_gib) GiB; runner pids $RUNNER"
for s in vscode vue-core sqlalchemy fastapi prometheus ripgrep; do say "src $s $(git -C "$R/src/$s" rev-parse HEAD)"; done
say "mix ($(echo $MIX | wc -w) agents): $MIX; limit $LIMIT s; stagger $STAGGER s"

say "part A: the learn, one alone run of each check under K from an empty state"
ready || die "deadline before the learn"
for c in $CHECKS; do set_run K "learn-$c" "$c"; guards "after learn $c"; done
"$K" stats > "$OUT/learn-stats.txt" 2>&1
sleep "$BASE_IDLE"; BASE=$(field load1); say "baseline load1 $BASE; swap used $(field swap_used) MiB (start $SWAP0)"

say "part P: $PAIRS pairs, K against F"
attempt_line() {  # attempt_line I TAG AT0 SETS...: the attempt so far, rewritten after every set (criteria reads the last)
  i=$1; tag=$2; at0=$3; shift 3; at1=$(date +%s.%N); seen=$(busy_between "$at0" "$at1")
  python3 -I -c 'import json,sys; a=sys.argv; print(json.dumps({"pair": int(a[1]), "tag": a[2], "t0": float(a[3]), "t1": float(a[4]), "order": a[5].split(), "busy": a[6].split(), "sets": a[7:]}))' \
    "$i" "$tag" "$at0" "$at1" "$ord" "$seen" "$@" >> "$OUT/attempts.jsonl"
  SEEN=$seen
}
for i in $(seq 1 "$PAIRS"); do
  k=1; ord=$(order "$i")
  while :; do
    ready || { say "deadline: pair $i not reached"; break 2; }
    if [ "$k" = 1 ]; then tag="mix-pair-$i"; else tag="mix-r$k-pair-$i"; fi
    if [ $((i % 2)) = 1 ]; then arms="F K"; else arms="K F"; fi
    at0=$(date +%s.%N); done_arms=()
    for arm in $arms; do
      rest "$tag-$arm"; set_run "$arm" "$tag" $ord; done_arms+=("$arm")
      attempt_line "$i" "$tag" "$at0" "${done_arms[@]}"
      guards "after set $tag $arm"
    done
    say "$tag done$( [ -n "$SEEN" ] && echo "; VOID, busy: $SEEN")"
    [ -z "$SEEN" ] && break
    k=$((k + 1))
  done
done
"$K" stats > "$OUT/end-stats.txt" 2>&1
say "load $(cut -d' ' -f1-3 /proc/loadavg); swap used $(field swap_used) MiB; done"
