#!/usr/bin/env bash
# burnin.sh: the Linux burn-in (README.md beside this file). One command per machine, unattended; it ends in
# ~/burnin/out/<host>-<date>.tar.gz and <host>-<date>/verdict.md. setup-ubuntu.sh runs first.
# Usage: burnin.sh --bin PATH --sha256 HEX --name robosled|coreslot [--steps A-F] [--skip-swap] [--unshare]
#                  [--out DIR] [--quick]
#   --skip-swap  no swapfile: D and E run once, with the swap the machine has. Without it the
#                machine must start with no swap: D and E run swapless, then again with a 4 GiB swapfile the kit
#                makes with sudo and removes at the end.
#   --unshare    after the preflight, run in a new user and pid namespace (a machine where another
#                service has the same uid): no signal of the kit reaches a process outside it.
#   --out DIR    resume: a step whose DIR/.done-<step> exists is skipped; a rerun set replaces its earlier line.
#   --quick      a dry run of the kit itself: 60 s B phases, one D pair, one E trial (not the burn-in's verdicts).
#   --f-guard MIB,S  the emergency guard of D's F sets (no client) ends the set when MemAvailable stays under MIB
#                for S s (default 128,60, as every other set). A GitHub-hosted runner is shut down the moment the
#                kernel kills a process for memory, so there the F arm must end before the kernel acts: 2048,5.
set -u
HERE=$(cd "$(dirname "$0")" && pwd); R=$HOME/burnin
say() { echo "[$(date -u +%FT%TZ)] $*"; }
die() { say "REFUSED: $*"; exit 2; }
now() { date +%s.%N; }
avail() { awk '/^MemAvailable:/{print int($2/1024)}' /proc/meminfo; }
ev() {  # ev STEP WHAT KEY=VALUE...: one line in events.jsonl; a VALUE that parses as JSON is stored as JSON
  python3 -I -c 'import json,sys,time
def v(x):
    try: return json.loads(x)
    except ValueError: return x
a=sys.argv[1:]; d={"t": time.time(), "step": a[0], "what": a[1]}
d.update((k, v(x)) for k, x in (p.split("=", 1) for p in a[2:])); print(json.dumps(d))' "$@" >> "$OUT/events.jsonl"
}
set_run() {  # set_run ARM TAG CHECK...: one set through setrun.py, 600 s limit, guard 128 MiB for 60 s
  # (an F set: --f-guard)
  local arm=$1 tag=$2; shift 2
  python3 -I "$HERE/setrun.py" --out "$OUT" --arm "$arm" --tag "$tag" --checks "$HERE/checks.sh" \
    --killtree "$HERE/killtree.py" --coreslot "$BIN" --name "$NAME" --tmp "$R/tmp" --limit 600 --stagger 3 \
    --guard-avail-mib "$([ "$arm" = F ] && echo "$GMIB" || echo 128)" --guard-hold-s "$([ "$arm" = F ] && echo "$GS" || echo 60)" "$@" >> "$OUT/sets.log" 2>&1
  say "$(tail -1 "$OUT/sets.log")"
}

if [ "${1:-}" = --f-inner ]; then  # step F's body, inside the MemoryMax scope: burnin.sh --f-inner OUT BIN NAME
  OUT=$2; BIN=$3; NAME=$4; MIXF="tsc-vscode tsc-vscode vitest-vue go-prom pytest-sa mypy-fa"
  CG=/sys/fs/cgroup$(sed -n 's/^0:://p' /proc/self/cgroup)
  mkdir -p "$OUT/F"; python3 -I "$HERE/sampler.py" "$OUT/F/samples.jsonl" "$BIN" & SP=$!
  sleep 10; set_run K F-mix $MIXF; sleep 4; kill "$SP"
  ev F scope max_mib=$(( $(cat "$CG/memory.max") / 1048576 )) oom_kill="$(awk '$1=="oom_kill"{print $2}' "$CG/memory.events")"
  exit 0
fi

GMIB=128; GS=60; BIN=""; SHA=""; NAME=""; STEPS=A-F; SKIP_SWAP=""; UNSHARE=""; OUT=""; QUICK=""; INNS=""; ARGS=("$@")
while [ $# -gt 0 ]; do
  case $1 in
    --bin) BIN=$2; shift ;; --sha256) SHA=$2; shift ;; --name) NAME=$2; shift ;; --steps) STEPS=$2; shift ;;
    --out) OUT=$2; shift ;; --skip-swap) SKIP_SWAP=1 ;; --unshare) UNSHARE=1 ;; --quick) QUICK=1 ;; --in-ns) INNS=1 ;;
    --f-guard) GMIB=${2%,*}; GS=${2#*,}; shift ;;
    *) die "unknown argument $1 (usage in the header of $0)" ;;
  esac; shift
done
case $NAME in robosled|coreslot) ;; *) die "--name is robosled or coreslot" ;; esac
[[ $GMIB =~ ^[0-9]+$ && $GS =~ ^[0-9]+$ ]] || die "--f-guard is MIB,S like 2048,5"
case $STEPS in [A-F]-[A-F]) S=""; for c in A B C D E F; do [[ $c < ${STEPS:0:1} || $c > ${STEPS:2:1} ]] || S+=$c; done; STEPS=$S ;; esac
[[ $STEPS =~ ^[A-F,]+$ ]] || die "--steps is a range like A-F or a list like A,C"
want() { [[ $STEPS == *$1* ]]; }
[ -x "$BIN" ] || die "no executable at --bin $BIN"; BIN=$(cd "$(dirname "$BIN")" && pwd)/$(basename "$BIN")
[ "$(sha256sum "$BIN" | cut -d' ' -f1)" = "$SHA" ] || die "--bin's sha256 is $(sha256sum "$BIN" | cut -d' ' -f1), not --sha256 $SHA"
case "$("$BIN" version)" in "$NAME "*) ;; *) die "--bin says '$("$BIN" version)', not $NAME" ;; esac
SUDO=""; sudo -n true 2>/dev/null && SUDO=sudo
SV=$(echo "$NAME" | tr a-z A-Z)_STATE_DIR
if [ -z "$INNS" ]; then
  others=$(pgrep -a -x 'coreslot|robosled') && die "another client runs, the machine is not owned: $others"
  # systemd stops a unit with OOMPolicy=stop, the kit inside it, at the first kernel OOM kill: tmux's panes and a
  # service are such units, a logind session is not
  cg=$(sed -n 's|^0::||p' /proc/self/cgroup); sc=systemctl; [[ $cg == */user@* ]] && sc="systemctl --user"
  [ "$($sc show -p OOMPolicy --value "${cg##*/}" 2>/dev/null)" = stop ] && die "${cg##*/} has OOMPolicy=stop: \
start the kit as sudo systemd-run --scope -p OOMPolicy=continue -- sudo -u $(id -un) -H $0 ${ARGS[*]}"
  [ -e "$R/env.sh" ] || ! [[ $STEPS =~ [B-F] ]] || die "no $R/env.sh: run setup-ubuntu.sh first"
  if [ -z "$SKIP_SWAP" ] && [[ $STEPS =~ [DE] ]]; then
    [ -e /swapfile-burnin ] && sudo -n swapoff /swapfile-burnin 2>/dev/null; sudo -n rm -f /swapfile-burnin  # a stopped run's
    [ -n "$SUDO" ] || die "the swapfile needs sudo; pass --skip-swap on a machine without it"
    [ "$(awk '/^SwapTotal:/{print $2}' /proc/meminfo)" = 0 ] || die "the machine has swap; the swapless passes need none (or --skip-swap)"
  fi
  [ -n "$OUT" ] || { OUT=$R/out/$(hostname -s)-$(date -u +%Y%m%d); [ -e "$OUT" ] && die "$OUT exists: resume it with --out $OUT"; }
  mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
  [ -n "$UNSHARE" ] && exec unshare --user --map-root-user --pid --fork --mount-proc "$0" "${ARGS[@]}" --out "$OUT" --in-ns
fi
exec > >(tee -a "$OUT/burnin.log") 2>&1
# the client refuses a group-writable config and runs unbudgeted; a login session on Ubuntu has umask 0002
[ -d "$OUT/state" ] || { mkdir -m 700 "$OUT/state"; printf '[telemetry]\nenabled = true\n' > "$OUT/state/config.toml"; chmod 600 "$OUT/state/config.toml"; }
export "$SV=$OUT/state"
"$BIN" run --mem 64M --label burnin:preflight -- true 2> "$OUT/preflight.err"  # every K run would be unbudgeted
grep -q unbudgeted "$OUT/preflight.err" && die "the client cannot use its state: $(head -1 "$OUT/preflight.err")"
BS=600; PAIRS=3; TRIALS=3; [ -n "$QUICK" ] && { BS=60; PAIRS=1; TRIALS=1; }
CHECKS="tsc-vscode lint-vscode vitest-vue pytest-sa mypy-fa pytest-fa go-prom cargo-rg"
kmsg() { $SUDO dmesg 2>/dev/null || journalctl -k -q --no-pager 2>/dev/null; }
swap_off() { [ -e /swapfile-burnin ] && $SUDO swapoff /swapfile-burnin; $SUDO rm -f /swapfile-burnin; }
DROPIN=/etc/systemd/system/ssh.service.d/zz-burnin-oom.conf; SAMPLER=""
cleanup() {
  rc=$?; trap '' INT TERM HUP; trap - EXIT
  python3 -I "$HERE/killtree.py" set- --prefix >/dev/null; python3 -I "$HERE/killtree.py" burnin- --prefix >/dev/null
  [ -n "$SAMPLER" ] && kill "$SAMPLER" 2>/dev/null
  if [ -n "$SUDO" ]; then swap_off; [ -e "$DROPIN" ] && $SUDO rm -f "$DROPIN" && $SUDO systemctl daemon-reload; fi
  rm -rf "$R/tmp"; kmsg > "$OUT/dmesg-end.txt"
  python3 -I "$HERE/verdict.py" "$OUT" > /dev/null
  tar czf "$OUT.tar.gz" -C "$(dirname "$OUT")" "$(basename "$OUT")" 2>/dev/null
  say "done, exit $rc: $OUT.tar.gz ($(du -h "$OUT.tar.gz" | cut -f1)); verdict:"; cat "$OUT/verdict.md"
  exit "$rc"
}
trap cleanup EXIT; trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP

{ say "bin $BIN sha256 $SHA: $("$BIN" version)"; uname -a; cat /proc/cmdline; echo "pagesize $(getconf PAGESIZE)"
  echo "nproc $(nproc)"; free -m; swapon --show; echo "lru_gen $(cat /sys/kernel/mm/lru_gen/enabled 2>&1)"
  echo "zswap $(cat /sys/module/zswap/parameters/enabled 2>&1)"; echo "oomd $(systemctl is-active systemd-oomd 2>&1)"
  echo "cgroup $(cat /proc/self/cgroup), umask $(umask)"; echo "sudo '${SUDO:-none}', unshare '${INNS:-no}', steps $STEPS, quick '${QUICK:-no}', F guard $GMIB MiB for $GS s"
  ls /proc/pressure 2>&1; cat /etc/wsl.conf 2>/dev/null; sha256sum "$HERE"/*.sh "$HERE"/*.py; "$BIN" doctor 2>&1
} >> "$OUT/meta.txt"
if [ -n "$SUDO" ]; then  # sshd out of the kernel's way: -900 on the running ones, and on a restarted one
  for p in $(pgrep -f '^sshd'); do echo -900 | $SUDO tee "/proc/$p/oom_score_adj" >/dev/null; done
  $SUDO mkdir -p "$(dirname "$DROPIN")"; printf '[Service]\nOOMScoreAdjust=-900\n' | $SUDO tee "$DROPIN" >/dev/null
  $SUDO systemctl daemon-reload
else say "no sudo: sshd keeps its oom_score_adj"; fi
python3 -I "$HERE/sampler.py" "$OUT/samples.jsonl" "$BIN" & SAMPLER=$!

step_A() {
  local c f
  mkdir -p "$OUT/A"
  for c in version doctor "status --json"; do f=$OUT/A/${c// /_}.txt; "$BIN" $c > "$f" 2>&1; ev A rc name="$c" rc=$?; done
  python3 -I -c 'import json,sys; json.load(open(sys.argv[1]))' "$OUT/A/status_--json.txt"; ev A rc name=status-json-parses rc=$?
  "$BIN" run --restart=yes --mem 64M --label burnin:smoke -- true; ev A rc name=run-true rc=$?
  ev A oom name=shell value="$(cat /proc/self/oom_score_adj)"
  for c in yes no; do
    ev A oom name=$c value="$("$BIN" run --restart=$c --mem 64M --label burnin:smoke -- cat /proc/self/oom_score_adj 2>/dev/null | grep -E '^-?[0-9]+$' | head -1)"
  done
}
phase() { local name=$1 t0; shift; t0=$(now); "$@"; ev B phase name="$name" t0="$t0" t1="$(now)"; say "B $name done"; }
busy() { local p=() i; for i in $(seq "$(nproc)"); do sh -c 'while :; do :; done' & p+=($!); done; sleep "$BS"; kill "${p[@]}"; }
check_loop() {  # ripgrep's cargo test, again and again, for BS s: CPU-heavy, memory-light
  BURNIN_AGENT=burnin-B BURNIN_TMP=$R/tmp/burnin-B bash -c 'while :; do bash "$0" cargo-rg >/dev/null 2>&1; done' "$HERE/checks.sh" &
  sleep "$BS"; kill $!; python3 -I "$HERE/killtree.py" burnin-B --prefix >/dev/null
}
step_B() { phase idle sleep "$BS"; phase cpu-loops busy; phase cargo-rg check_loop; }
step_C() { local c; for c in $CHECKS; do set_run K "C-learn-$c" "$c"; done; "$BIN" stats > "$OUT/C-stats.txt" 2>&1; }
mix() {  # the 16 GiB mix, typechecks added until the alone peaks sum to ~2x memory plus swap
  awk '/^(MemTotal|SwapTotal):/{s+=$2} END{n=int((2*s/1024-5483)/7172+0.5); if(n<3)n=3
    for(i=0;i<n;i++) printf "tsc-vscode "; print "vitest-vue go-prom pytest-sa pytest-fa mypy-fa"}' /proc/meminfo
}
rest() { local a0=$1 i; sleep 60; for i in $(seq 48); do [ "$(avail)" -ge $((a0 * 9 / 10)) ] && break; sleep 5; done; }
step_D() {  # step_D MODE: PAIRS pairs, K against F, F first in odd pairs, each pair's order a fixed shuffle
  local mode=$1 m a0 i ord arm; m=$(mix); a0=$(avail); ev D mode mode="$mode" mix="$m"
  for i in $(seq "$PAIRS"); do
    ord=$(python3 -I -c 'import random,sys; m=sys.argv[2].split(); random.Random(int(sys.argv[1])).shuffle(m); print(" ".join(m))' $((16 + i)) "$m")
    for arm in $([ $((i % 2)) = 1 ] && echo F K || echo K F); do rest "$a0"; set_run "$arm" "D-$mode-pair-$i" $ord; done
  done
  "$BIN" doctor > "$OUT/D-$mode-doctor.txt" 2>&1; ev D rc name="doctor-after-D-$mode" rc=$?
}
probe() {  # every 5 s: seconds until sshd's banner arrives on 127.0.0.1:22 (61 when none in 60 s); exec, so $! is
  # the python3 itself and the trial's kill reaches it
  exec python3 -I -c 'import socket,time
while True:
    t = time.time()
    try:
        s = socket.create_connection(("127.0.0.1", 22), timeout=60); s.settimeout(60); s.recv(64); d = time.time() - t
    except OSError:
        d = 61
    print(round(d, 2), flush=True); time.sleep(5)' >> "$1"
}
e_guard() {  # end the trial when MemAvailable stays under 128 MiB for 60 s, or after 900 s
  local low=0
  for _ in $(seq 900); do
    if [ "$(avail)" -lt 128 ]; then low=$((low + 1)); else low=0; fi
    [ "$low" -ge 60 ] && { echo "MemAvailable under 128 MiB for 60 s" > "$1/guard"; break; }; sleep 1
  done
  [ -e "$1/guard" ] || echo "the trial ran 900 s" > "$1/guard"
  python3 -I "$HERE/killtree.py" burnin-E --prefix >/dev/null
}
step_E() {  # step_E MODE: TRIALS trials of three hogs, oldest first, 1 s apart, each in a fresh state
  local mode=$1 n d st k taught mib lost p pp gp t0 rc i hp
  for n in $(seq "$TRIALS"); do
    d=$OUT/E-$mode-$n; rm -rf "$d"; mkdir -p "$d"; st=$d/state; mkdir -m 700 "$st"; printf '[telemetry]\nenabled = true\n' > "$st/config.toml"; chmod 600 "$st/config.toml"
    taught=false
    for k in 1 2 3; do  # teach burnin:hog a 256 MiB normal, as the macOS watchdog demo does
      env "$SV=$st" "$BIN" run --restart=yes --label burnin:hog -- python3 -I "$HERE/hog.py" "$d/teach-$k.log" 256 30 >> "$d/teach.out" 2>&1
      tail -1 "$st/log/runs.jsonl" 2>/dev/null | grep -q '"tick_share"' && { taught=true; break; }
    done
    ev E taught mode="$mode" n="$n" taught=$taught
    sleep 30; mib=$(awk '/^(MemAvailable|SwapFree):/{s+=$2} END{print int(s/1024*0.4)}' /proc/meminfo)
    sshd0=$(pgrep -x -P 1 sshd)  # the listener: per-connection children come and go
    boot0=$(cut -d' ' -f1 /proc/uptime); oom0=$(awk '$1=="oom_kill"{print $2}' /proc/vmstat)
    probe "$d/ssh.txt" & pp=$!; e_guard "$d" & gp=$!; t0=$(now); hp=()
    for i in 1 2 3; do
      BURNIN_AGENT=burnin-E-$i env "$SV=$st" "$BIN" run --restart=yes --label burnin:hog -- python3 -I "$HERE/hog.py" "$d/hog-$i.log" "$mib" 60 > "$d/hog-$i.out" 2>&1 &
      hp+=($!); sleep 1
    done
    rc=""; for p in "${hp[@]}"; do wait "$p"; rc+="${rc:+,}$?"; done
    kill "$gp" "$pp" 2>/dev/null; sleep 5; kmsg > "$d/dmesg.txt"  # verdict.py takes the lines stamped after since_boot
    lost=""; for p in $sshd0; do [ -d "/proc/$p" ] || lost+="${lost:+,}$p"; done
    ev E trial mode="$mode" n="$n" hog_mib="$mib" t0="$t0" t1="$(now)" rc="[$rc]" sshd_lost="[$lost]" since_boot="$boot0" \
      oom_kills=$(( $(awk '$1=="oom_kill"{print $2}' /proc/vmstat) - oom0 )) \
      ssh_s="$(sort -n "$d/ssh.txt" 2>/dev/null | tail -1 | grep . || echo null)" guard="$(cat "$d/guard" 2>/dev/null || echo null)"
    say "E $mode trial $n: hog $mib MiB, exits $rc, attempts $(grep -c ^start "$d"/hog-?.log | tr '\n' ' ')"
    sleep 60
  done
}
step_F() {
  [ -n "$SUDO" ] && [ -d /run/systemd/system ] || { ev F skipped why="needs sudo and systemd (a root cgroupfs change on WSL2)"; return; }
  $SUDO systemd-run --scope --quiet -p MemoryMax=8G -p OOMPolicy=continue -- $SUDO -n -u "$(id -un)" env HOME="$HOME" PATH="$PATH" \
    "$SV=$OUT/state" bash "$0" --f-inner "$OUT" "$BIN" "$NAME"
}
run_step() {  # run_step NAME FUNCTION ARGS...: once per OUT
  [ -e "$OUT/.done-$1" ] && { say "step $1 done before: skipped"; return; }
  say "step $1"; "${@:2}"; touch "$OUT/.done-$1"
}
MODE=$([ -n "$SKIP_SWAP" ] && awk '/^SwapTotal:/{print ($2 > 0 ? "swap" : "noswap")}' /proc/meminfo || echo noswap)
want A && run_step A step_A
want B && run_step B step_B
want C && run_step C step_C
want D && run_step "D-$MODE" step_D "$MODE"
want E && run_step "E-$MODE" step_E "$MODE"
if [ -z "$SKIP_SWAP" ] && [[ $STEPS =~ [DE] ]]; then
  { $SUDO fallocate -l 4G /swapfile-burnin && $SUDO chmod 600 /swapfile-burnin && $SUDO mkswap -q /swapfile-burnin && $SUDO swapon /swapfile-burnin; } || die "could not make the swapfile"
  say "swap on: $(swapon --show --noheadings)"
  want D && run_step D-swap step_D swap
  want E && run_step E-swap step_E swap
  swap_off
fi
want F && run_step F step_F
exit 0
