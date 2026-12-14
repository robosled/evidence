#!/bin/sh
# On the Air: under a heavy, varied load (16 agents a set, 2 s apart; 10 real check commands of 7 kinds, 14 labels),
# does the robosled candidate (K) prevent the failures that running without it (F) causes, and at what cost in time?
# Criterion: README.md beside this file. Usage: run.sh OUT [smoke]
# Parts: A learn under K from an empty state (3 alone runs of each check); B 10 pairs K against F, ABBA, a rest before
# every set (set.py); the criteria. K is bin/robosled beside this file, refused unless its sha256 is the one the
# candidate record (../candidate-1.0.md) gives for TARGET. No other coreslot or robosled process may run (owned).
# Docker Desktop stays up and is never started, stopped or reconfigured; the exit trap removes only containers
# labelled robosled.probe. An attempt during which a pool job ran is void and runs again (PART-rN-pair-I).
set -u
OUT=${1:?usage: run.sh OUT [smoke]}; SMOKE=${2:-}
case "$OUT" in /*) ;; *) OUT=$PWD/$OUT ;; esac
HERE=$(cd "$(dirname "$0")" && pwd); B=$HERE/bin; K=$B/robosled; STAND=$HOME/bench.noindex
CHECKS=$HERE/checks.sh; SETPY=$HERE/set.py
SET="$HOME/Library/Group Containers/group.com.docker/settings-store.json"
CAND=$HERE/../candidate-1.0.md; TARGET=aarch64-apple-darwin
CHECKS_ALL="vscode-typecheck vscode2-typecheck caddy-gotest fastapi-tests fastapi2-tests vue-vitest vue2-vitest sqlalchemy-orm sqlalchemy2-orm sqlalchemy-sql sqlalchemy-engine caddy-ctr-build fastapi-mypy fastapi-ruff"
ORD10="sqlalchemy-orm,fastapi-ruff,vscode-typecheck,fastapi-mypy,vscode2-typecheck,vue2-vitest,vue-vitest,sqlalchemy-sql,caddy-ctr-build,fastapi-tests,caddy-ctr-build,caddy-gotest,caddy-ctr-build,sqlalchemy-engine,fastapi2-tests,sqlalchemy2-orm;vue-vitest,vscode2-typecheck,caddy-ctr-build,sqlalchemy2-orm,fastapi-tests,sqlalchemy-orm,caddy-ctr-build,caddy-ctr-build,fastapi2-tests,fastapi-mypy,fastapi-ruff,sqlalchemy-engine,caddy-gotest,vue2-vitest,vscode-typecheck,sqlalchemy-sql;fastapi2-tests,vscode2-typecheck,fastapi-mypy,caddy-ctr-build,vscode-typecheck,caddy-gotest,fastapi-ruff,sqlalchemy-engine,vue-vitest,vue2-vitest,sqlalchemy-sql,sqlalchemy2-orm,sqlalchemy-orm,fastapi-tests,caddy-ctr-build,caddy-ctr-build;vscode-typecheck,fastapi-tests,fastapi2-tests,vue2-vitest,vue-vitest,vscode2-typecheck,caddy-ctr-build,caddy-ctr-build,fastapi-ruff,sqlalchemy-engine,sqlalchemy-orm,caddy-gotest,caddy-ctr-build,sqlalchemy-sql,sqlalchemy2-orm,fastapi-mypy;caddy-ctr-build,sqlalchemy2-orm,vscode-typecheck,sqlalchemy-engine,vue-vitest,vscode2-typecheck,caddy-ctr-build,fastapi-tests,sqlalchemy-orm,caddy-ctr-build,caddy-gotest,vue2-vitest,fastapi-ruff,sqlalchemy-sql,fastapi2-tests,fastapi-mypy;fastapi2-tests,sqlalchemy-sql,sqlalchemy2-orm,caddy-gotest,vue-vitest,caddy-ctr-build,vscode2-typecheck,fastapi-tests,fastapi-ruff,caddy-ctr-build,vscode-typecheck,vue2-vitest,sqlalchemy-orm,fastapi-mypy,sqlalchemy-engine,caddy-ctr-build;vue2-vitest,sqlalchemy-orm,vscode-typecheck,sqlalchemy-engine,vscode2-typecheck,fastapi2-tests,sqlalchemy-sql,caddy-gotest,fastapi-ruff,caddy-ctr-build,fastapi-tests,vue-vitest,caddy-ctr-build,caddy-ctr-build,fastapi-mypy,sqlalchemy2-orm;vue2-vitest,caddy-ctr-build,sqlalchemy-orm,vscode-typecheck,sqlalchemy2-orm,sqlalchemy-engine,fastapi-ruff,fastapi-tests,fastapi2-tests,caddy-gotest,fastapi-mypy,caddy-ctr-build,caddy-ctr-build,sqlalchemy-sql,vue-vitest,vscode2-typecheck;fastapi-ruff,vscode2-typecheck,fastapi-tests,fastapi-mypy,fastapi2-tests,caddy-ctr-build,caddy-ctr-build,vue-vitest,sqlalchemy-orm,vscode-typecheck,caddy-ctr-build,sqlalchemy2-orm,sqlalchemy-sql,sqlalchemy-engine,vue2-vitest,caddy-gotest;fastapi-ruff,caddy-ctr-build,sqlalchemy-engine,caddy-gotest,sqlalchemy2-orm,vscode-typecheck,fastapi-mypy,vue-vitest,sqlalchemy-orm,vscode2-typecheck,caddy-ctr-build,sqlalchemy-sql,caddy-ctr-build,fastapi2-tests,vue2-vitest,fastapi-tests"
LAST=10; LEARN_RUNS=3; STAGGER=2; LIMIT=600; REST_MIN=90; REST_MAX=300; REST_LOAD=1.0; BASE_IDLE=180
DISK_START_GIB=15; RECOVER_S=600; DISK_STOP_GIB=10; SWAP_SET_STOP_MIB=10240
SWAP_RISE_MAX_MIB=10240; FAIL_RUN_MAX=3
START=$(date +%s); DEADLINE=$(( START + 25200 ))
if [ "$SMOKE" = smoke ]; then LAST=${RUN_SMOKE_PAIRS:-2}; LEARN_RUNS=1; BASE_IDLE=60
  # uncounted smokes only: a lowered in-set guard and a shorter recovery wait, to exercise the guard and halt paths
  DISK_STOP_GIB=${RUN_SMOKE_DISK_STOP_GIB:-$DISK_STOP_GIB}; DISK_START_GIB=${RUN_SMOKE_DISK_START_GIB:-$DISK_START_GIB}
  RECOVER_S=${RUN_SMOKE_RECOVER_S:-$RECOVER_S}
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
for f in "$CHECKS" "$SETPY" "$HERE/criteria.py"; do [ -r "$f" ] || die "no $f"; done
# PID NAME of each process named $1 whose first argument is not `status` or `version` (the menu bar's read-only polls)
working() { for p in $(pgrep -x "$1" 2>/dev/null); do ps -o args= -p "$p" 2>/dev/null | awk -v p="$p" '$2 != "status" && $2 != "version" { n = $1; sub(/.*\//, "", n); print p " " n }'; done; }
others() { working '(coreslot|robosled)' | tr '\n' ' ' | sed 's/ $//'; }
[ -z "$(others)" ] || die "the machine is not owned: $(others)"
[ -e "$OUT/meta.txt" ] && die "$OUT has a record: a record is made once"
mkdir -p "$OUT"
cp -p "$SET" "$OUT/settings-store.before.json" || die "cannot save Docker Desktop's settings"

POOLER=""; CAF=""; CH=""; FAILS=0
child() { "$@" & CH=$!; wait "$CH"; rc=$?; CH=""; return $rc; }
cleanup() {
  rc=$?
  trap '' INT TERM HUP; trap - EXIT
  if [ -n "$CH" ]; then kill -TERM "$CH" 2>/dev/null; wait "$CH" 2>/dev/null; fi
  ids=$(docker ps -aq --filter label=robosled.probe 2>/dev/null); [ -n "$ids" ] && docker rm -f $ids >/dev/null 2>&1
  [ -n "$POOLER" ] && kill "$POOLER" 2>/dev/null
  [ -n "$CAF" ] && kill "$CAF" 2>/dev/null
  if cmp -s "$SET" "$OUT/settings-store.before.json"; then same="identical to the saved copy"; else same="DIFFERS from the saved copy"; fi
  say "cleanup done: probe containers left $(docker ps -aq --filter label=robosled.probe 2>/dev/null | wc -l | tr -d ' '); Docker settings $same; swap $(sysctl -n vm.swapusage); disk free $(disk_gib) GiB; driver exit $rc"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP

caffeinate -dims -w $$ & CAF=$!
pool_now() { docker ps --filter label=io.github.shuntman --format '{{.Names}}' 2>/dev/null | sort -u | tr '\n' ' ' | sed 's/ $//'; }
procs_now() { pgrep -lx '(cargo|rustc|go|xcodebuild)' 2>/dev/null | awk '{ print "proc:" $2 }' | sort -u | tr '\n' ' ' | sed 's/ $//'; }
gate_now() { working coreslot | awk '{ print "gate:" $1 }' | tr '\n' ' ' | sed 's/ $//'; }  # another session's gate client (K is robosled)
( while :; do echo "$(date +%s) $(pool_now) $(gate_now)"; sleep 5; done ) >> "$OUT/pool.log" & POOLER=$!
on_ac() { pmset -g batt | head -1 | grep -q "AC Power"; }
swap_mib() { sysctl -n vm.swapusage | awk '{ v = $6; sub(/M$/, "", v); print int(v) }'; }
disk_gib() { df -g "$HOME" | awk 'NR == 2 { print $4 }'; }
SWAP0=$(swap_mib)
guards() {  # the stop rules checked before every set; each ends the run (exit 3). Disk and swap first wait up
  # to RECOVER_S for the machine to recover (after a guarded set, or swap left by F), and halt only after that wait.
  [ -z "$(others)" ] || halt "the machine is not owned: $(others)"
  docker info --format '{{.ServerVersion}}' >/dev/null 2>&1 || halt "Docker Desktop does not answer; this driver never starts it"
  w=0
  while { [ "$(disk_gib)" -lt "$DISK_START_GIB" ] || [ $(( $(swap_mib) - SWAP0 )) -gt "$SWAP_RISE_MAX_MIB" ]; } && [ "$w" -lt "$RECOVER_S" ]; do
    sleep 30; w=$((w + 30))
  done
  [ "$w" -gt 0 ] && say "recovery wait $w s: disk $(disk_gib) GiB, swap $(swap_mib) MiB"
  [ "$(disk_gib)" -ge "$DISK_START_GIB" ] || halt "free disk $(disk_gib) GiB, under $DISK_START_GIB GiB after waiting $RECOVER_S s"
  [ $(( $(swap_mib) - SWAP0 )) -le "$SWAP_RISE_MAX_MIB" ] || halt "swap used $(swap_mib) MiB, more than $SWAP_RISE_MAX_MIB MiB over the start's $SWAP0 MiB after waiting $RECOVER_S s"
  [ "$FAILS" -lt "$FAIL_RUN_MAX" ] || halt "$FAILS attempts in a row had a set that exited other than 0 or 3"
}
ready() {  # on AC; no pool job and no other session's build process, twice 10 s apart; false at the deadline
  n=0
  while [ "$(date +%s)" -lt "$DEADLINE" ]; do
    if ! on_ac; then say "on battery: waiting for AC"; n=0; sleep 60; continue; fi
    b="$(pool_now) $(procs_now)"
    if [ -z "$(echo $b)" ]; then n=$((n + 1)); [ "$n" -ge 2 ] && { guards; return 0; }; else n=0; fi
    sleep 10
  done
  return 1
}
pool_between() {
  awk -v a="$1" -v b="$2" '$1 >= a - 5 && $1 <= b + 5 { for (i = 2; i <= NF; i++) print $i }' "$OUT/pool.log" | sort -u
}
iso() { date -u -r "$1" +%FT%TZ; }
load1() { sysctl -n vm.loadavg | awk '{print $2}'; }
rest() {  # rest TAG: at least REST_MIN s, then until load1 <= BASE + REST_LOAD, at most REST_MAX s
  rt=$(date +%s); l0=$(load1); s0=$(swap_mib); sleep "$REST_MIN"
  while [ $(( $(date +%s) - rt )) -lt "$REST_MAX" ] && awk -v l="$(load1)" -v b="$BASE" -v d="$REST_LOAD" 'BEGIN { exit !(l > b + d) }'; do sleep 5; done
  el=$(( $(date +%s) - rt )); l1=$(load1)
  gave=false; awk -v l="$l1" -v b="$BASE" -v d="$REST_LOAD" 'BEGIN { exit !(l > b + d) }' && gave=true
  python3 -I -c 'import json,sys; a=sys.argv; print(json.dumps({"tag": a[1], "rest_s": int(a[2]), "load1_before": float(a[3]), "load1_after": float(a[4]), "base": float(a[5]), "gave_up": a[6] == "true", "swap_mib_before": int(a[7]), "swap_mib_after": int(a[8]), "disk_gib": int(a[9])}))' \
    "$1" "$el" "$l0" "$l1" "$BASE" "$gave" "$s0" "$(swap_mib)" "$(disk_gib)" >> "$OUT/rests.jsonl"
}
record() {  # record PART I TAG T0 T1 COMPLETE RC...: the attempt's line in OUT/attempts.jsonl, appended after EVERY set
  # (the last line of a tag is its state), so that a halt between a pair's sets still leaves the first set on record.
  # Void: a pool job seen from 5 s before it to 5 s after, or a process or container of an earlier set found at the
  # start of one of its sets (named, with its set, in `leftover`). Returns 1 when void. Set exit 3 is the guard.
  p=$1; n=$2; tg=$3; a0=$4; a1=$5; done=$6; shift 6
  jobs=$(pool_between "$a0" "$a1"); seen=false; [ -n "$jobs" ] && seen=true
  python3 -I -c 'import json,sys
a = sys.argv
sets = [json.loads(l) for l in open(a[1]) if l.strip()] if __import__("os").path.exists(a[1]) else []
left = [{"arm": r["arm"], "leftover": r.get("leftover") or []} for r in sets if r["tag"] == a[4] and r.get("leftover")]
print(json.dumps({"part": a[2], "pair": int(a[3]), "tag": a[4], "t0": a[5], "t1": a[6], "complete": a[7] == "true",
                  "rcs": [int(x) for x in a[10:]], "pool_seen": a[8] == "true", "pool_jobs": a[9].split(),
                  "leftover": left, "void": a[8] == "true" or bool(left)}))' \
    "$OUT/sets.jsonl" "$p" "$n" "$tg" "$(iso "$a0")" "$(iso "$a1")" "$done" "$seen" "$jobs" "$@" >> "$OUT/attempts.jsonl"
  void=$(tail -1 "$OUT/attempts.jsonl" | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["void"])')
  [ "$done" = true ] || return 0
  bad=0; for r in "$@"; do case "$r" in 0|3) ;; *) bad=1 ;; esac; done
  if [ "$bad" = 1 ]; then FAILS=$((FAILS + 1)); else FAILS=0; fi
  say "$tg exits $*$( [ "$seen" = true ] && echo "; VOID, pool jobs: $(echo $jobs)")$( [ "$void" = True ] && [ "$seen" = false ] && echo "; VOID, leftover from an earlier set (named in attempts.jsonl)")"
  [ "$void" = False ]
}
SETRUN() { child python3 -I "$SETPY" --stand "$STAND" --checks "$CHECKS" --out "$OUT/sets.jsonl" --stagger-s "$STAGGER" \
          --limit-s "$LIMIT" --disk-stop-gib "$DISK_STOP_GIB" --swap-stop-mib "$SWAP_SET_STOP_MIB" --robosled "$K" --state "$OUT/state" "$@"; }

say "K $K: $("$K" version), sha256 $K_SHA ($TARGET, from the candidate record)"
say "scripts: run.sh $(shasum -a 256 "$0" | cut -c1-16) set.py $(shasum -a 256 "$SETPY" | cut -c1-16) checks.sh $(shasum -a 256 "$CHECKS" | cut -c1-16) criteria.py $(shasum -a 256 "$HERE/criteria.py" | cut -c1-16)"
say "smoke '$SMOKE'; deadline $(iso "$DEADLINE"); limit $LIMIT s; stagger $STAGGER s"
for d in vscode vscode-2 fastapi fastapi-2 sqlalchemy sqlalchemy-2 sqlalchemy-sql sqlalchemy-engine caddy vue-core vue-core-2; do
  echo "stand $d $(git -C "$STAND/$d" rev-parse HEAD) dirty=$(git -C "$STAND/$d" status --porcelain --untracked-files=no | wc -l | tr -d ' ')"
done | tee "$OUT/meta.txt"
say "Docker: $(docker info --format '{{.ServerVersion}} MemTotal {{.MemTotal}} NCPU {{.NCPU}}'); images $(docker image inspect --format '{{.Id}}' golang:1.26 | cut -c1-19)"
say "machine: $(sysctl -n hw.model) $(sw_vers -productVersion); $(uptime); swap $(sysctl -n vm.swapusage); disk free $(disk_gib) GiB; $(pmset -g batt | head -1)"

say "part A: learn under K from an empty state, $LEARN_RUNS alone runs of each check"
[ -e "$OUT/state" ] && die "K's state exists before the learn"
mkdir -m 700 "$OUT/state"
ready || die "deadline before the learn"
t0=$(date +%s); mkdir -p "$OUT/learn"
r=1; while [ "$r" -le "$LEARN_RUNS" ]; do
  for c in $CHECKS_ALL; do
    s=$(date +%s)
    ( cd "$STAND" && RUN_CTR_NAME="run-learn-$c-$r" RUN_VITEST_JSON="$OUT/learn/$c-$r.vitest.json" ROBOSLED_STATE_DIR=$OUT/state "$K" run --restart=yes --label "check:$c" -- sh "$CHECKS" "$STAND" "$c" ) > "$OUT/learn/$c-$r.out" 2> "$OUT/learn/$c-$r.err"
    echo "learn $c run $r: exit $?, $(( $(date +%s) - s )) s"
  done
  r=$((r + 1))
done
say "pool jobs during the learn: $(pool_between "$t0" "$(date +%s)" | tr '\n' ' ')"
ROBOSLED_STATE_DIR=$OUT/state "$K" stats > "$OUT/learn-stats.txt" 2>&1
sleep "$BASE_IDLE"; BASE=$(load1)
say "baseline load1 $BASE after $BASE_IDLE s idle"

say "part B: $LAST pairs, K against F, 16 agents a set"
i=1
while [ "$i" -le "$LAST" ]; do
  k=1
  while :; do
    ready || { say "deadline: pair $i not reached"; break 2; }
    if [ "$k" = 1 ]; then tag="pair-$i"; else tag="r$k-pair-$i"; fi
    ord=$(echo "$ORD10" | cut -d';' -f"$i")
    if [ $((i % 2)) = 1 ]; then arms="F K"; else arms="K F"; fi
    t0=$(date +%s); rcs=""; nset=0
    for arm in $arms; do
      [ "$nset" = 1 ] && guards   # the stop rules before the second set too; the first set is already on record
      rest "$tag-$arm"
      SETRUN --arm "$arm" --tag "$tag" --order "$ord"; rc=$?
      [ "$rc" = 3 ] && say "GUARD: the safety guard ended $tag $arm (criteria.py counts it as README says); the run goes on after recovery"
      rcs="$rcs $rc"; nset=$((nset + 1))
      [ "$nset" = 1 ] && record B "$i" "$tag" "$t0" "$(date +%s)" false $rcs
    done
    record B "$i" "$tag" "$t0" "$(date +%s)" true $rcs && break
    k=$((k + 1))
  done
  i=$((i + 1))
done
say "part B done"

python3 -I "$HERE/criteria.py" "$OUT" > "$OUT/criteria.txt" 2>&1; say "criteria exit $?"
say "done"
