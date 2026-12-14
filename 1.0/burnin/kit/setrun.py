#!/usr/bin/env python3
"""The burn-in's set runner: setrun.py --out OUT --arm K|F --tag TAG [options] CHECK...

Starts the checks in the given order, STAGGER s apart, each as
  bash -c 'echo 1000 > /proc/self/oom_score_adj && exec "$0" "$@"' checks.sh CHECK
bare in F, under `coreslot run --restart=yes --label check:CHECK --` in K, every process carrying BURNIN=1 and
BURNIN_AGENT=set-TAG-ARM-SLOT in its environment. A waiter thread per agent blocks in wait() and stamps the exit the
moment the kernel reports it; the limit thread kills an agent's whole marked tree (killtree.py) LIMIT s after its
arrival and stamps the kill. A check is a timeout when the limit killed it or its exit stamp is LIMIT s or more after
its arrival. When every agent has exited, anything of the set still alive is killed and counted, and the set's line
is appended to OUT/sets.jsonl and synced before this script returns, so a stop that follows never loses it.
Exit codes are reported as the shell does: a child killed by signal N reads 128 + N in both arms (the client
exits 128 + N itself when its command dies by a signal).
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--arm", choices=["K", "F"], required=True)
ap.add_argument("--tag", required=True)
ap.add_argument("--checks", required=True)
ap.add_argument("--killtree", required=True)
ap.add_argument("--coreslot", required=True)
ap.add_argument("--name", default="coreslot", help="the client's name, the prefix of its memory stop lines")
ap.add_argument("--tmp", required=True)
ap.add_argument("--limit", type=float, default=600)
ap.add_argument("--stagger", type=float, default=3)
ap.add_argument("--guard-avail-mib", type=int, default=0, help="emergency guard: MemAvailable floor (0 = off)")
ap.add_argument("--guard-hold-s", type=float, default=20)
ap.add_argument("--guard-full-avg10", type=float, default=0, help="emergency guard: PSI full avg10 bar, %% (0 = off)")
ap.add_argument("order", nargs="+")
a = ap.parse_args()

d = os.path.join(a.out, "sets", f"{a.tag}-{a.arm}")
os.makedirs(d, exist_ok=True)
prefix = f"set-{a.tag}-{a.arm}-"
env0 = dict(os.environ, BURNIN="1")


def killtree(mark, pfx=False):
    r = subprocess.run([sys.executable, "-I", a.killtree, mark] + (["--prefix"] if pfx else []),
                       capture_output=True, text=True)
    try:
        return int(r.stdout.strip() or 0)
    except ValueError:
        return 0


def on_signal(sig, _frame):  # a stopped driver: kill everything of this set, queued K clients included
    killtree(prefix, True)
    sys.exit(128 + sig)


signal.signal(signal.SIGTERM, on_signal)
signal.signal(signal.SIGINT, on_signal)
signal.signal(signal.SIGHUP, on_signal)

threading.stack_size(256 * 1024)  # ~20 threads, so the locked total stays under RLIMIT_MEMLOCK (64 MiB here)
try:  # keep this process (the guard thread, the stamps) in RAM; an unprivileged lock may exceed RLIMIT_MEMLOCK
    import ctypes
    MLOCKED = ctypes.CDLL(None, use_errno=True).mlockall(3) == 0  # MCL_CURRENT | MCL_FUTURE
except OSError:
    MLOCKED = False

agents = []
mono0, wall0 = time.monotonic(), time.time()
wall = lambda m: wall0 + (m - mono0)  # noqa: E731  wall time of a monotonic stamp


def waiter(x):
    rc = x["proc"].wait()
    x["end_mono"] = time.monotonic()
    x["rc"] = 128 - rc if rc < 0 else rc


def limiter():
    while any(x["end_mono"] is None for x in agents) or len(agents) < len(a.order):
        now = time.monotonic()
        for x in agents:
            if x["end_mono"] is None and x["kill_mono"] is None and now - x["arrival_mono"] >= a.limit:
                x["kill_mono"] = time.monotonic()
                x["killed_procs"] = killtree(x["mark"])
                threading.Timer(2.0, lambda m=x["mark"]: killtree(m)).start()
        time.sleep(0.2)


guard = {"fired": None}  # the emergency guard's verdict: None, or what fired and when


def vm_guard():  # its own thread, reading only /proc/meminfo and /proc/pressure/memory once a second
    low_since = None
    while any(x["end_mono"] is None for x in agents) or len(agents) < len(a.order):
        try:
            with open("/proc/meminfo") as f:
                avail = next(int(l.split()[1]) // 1024 for l in f if l.startswith("MemAvailable:"))
            with open("/proc/pressure/memory") as f:
                full10 = next(float(l.split()[1].split("=")[1]) for l in f if l.startswith("full"))
        except (OSError, StopIteration, ValueError):
            time.sleep(1)
            continue
        now = time.monotonic()
        low_since = (low_since or now) if a.guard_avail_mib and avail < a.guard_avail_mib else None
        why = None
        if low_since is not None and now - low_since >= a.guard_hold_s:
            why = f"MemAvailable {avail} MiB under {a.guard_avail_mib} MiB for {now - low_since:.0f} s"
        elif a.guard_full_avg10 and full10 > a.guard_full_avg10:
            why = f"PSI full avg10 {full10} over {a.guard_full_avg10}"
        if why:
            guard["fired"] = {"why": why, "at": round(now - mono0, 3), "wall": round(wall(now), 3)}
            for x in agents:
                if x["end_mono"] is None:
                    x["guard_killed"] = True
            killtree(prefix, True)
            threading.Timer(2.0, lambda: killtree(prefix, True)).start()
            return
        time.sleep(1)


lim = threading.Thread(target=limiter, daemon=True)
lim.start()
gth = threading.Thread(target=vm_guard, daemon=True)
gth.start()
for i, c in enumerate(a.order, 1):
    due = mono0 + (i - 1) * a.stagger
    if time.monotonic() < due:
        time.sleep(due - time.monotonic())
    mark = f"{prefix}{i}"
    out = open(os.path.join(d, f"{i}-{c}.out"), "w")
    if guard["fired"]:  # the guard ended the set before this agent's turn: it never starts and counts as failed
        now = time.monotonic()
        agents.append({"slot": i, "check": c, "mark": mark, "proc": None, "arrival_mono": now, "end_mono": now,
                       "rc": 137, "kill_mono": None, "killed_procs": 0, "outf": out, "guard_killed": True})
        continue
    argv = ["bash", "-c", 'echo 1000 > /proc/self/oom_score_adj && exec "$0" "$@"', a.checks, c]
    if a.arm == "K":
        argv = [a.coreslot, "run", "--restart=yes", "--label", f"check:{c}", "--"] + argv
    env = dict(env0, BURNIN_AGENT=mark, BURNIN_TMP=os.path.join(a.tmp, mark))
    arrival = time.monotonic()
    p = subprocess.Popen(argv, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                         start_new_session=True)
    x = {"slot": i, "check": c, "mark": mark, "proc": p, "arrival_mono": arrival, "end_mono": None, "rc": None,
         "kill_mono": None, "killed_procs": 0, "outf": out, "guard_killed": False}
    threading.Thread(target=waiter, args=(x,), daemon=True).start()
    agents.append(x)

while any(x["end_mono"] is None for x in agents):
    time.sleep(0.2)
time.sleep(2.5)  # the limit's second sweep, if one is pending
survivors = killtree(prefix, True)
for x in agents:
    x["outf"].close()
    shutil.rmtree(os.path.join(a.tmp, x["mark"]), ignore_errors=True)

rows = []
for x in agents:
    text = open(os.path.join(d, f"{x['slot']}-{x['check']}.out"), errors="replace").read()
    dur = x["end_mono"] - x["arrival_mono"]
    rows.append({"slot": x["slot"], "check": x["check"], "arrive": round(wall(x["arrival_mono"]), 3),
                 "end": round(wall(x["end_mono"]), 3), "dur": round(dur, 3), "rc": x["rc"],
                 "limit_kill": x["kill_mono"] is not None,
                 "limit_kill_at": round(x["kill_mono"] - x["arrival_mono"], 3) if x["kill_mono"] else None,
                 "timed_out": x["kill_mono"] is not None or dur >= a.limit,
                 "guard_killed": x["guard_killed"],
                 "memory_stops": len(re.findall(re.escape(a.name) + r": memory stop \d+ of \d+", text)),
                 "gave_up": "gave up" in text and x["rc"] == 75})
line = {"tag": a.tag, "arm": a.arm, "order": a.order, "t0": rows[0]["arrive"], "t1": max(r["end"] for r in rows),
        "survivors_killed": survivors, "guard": guard["fired"], "mlocked": MLOCKED, "agents": rows}
with open(os.path.join(a.out, "sets.jsonl"), "a") as f:
    f.write(json.dumps(line) + "\n")
    f.flush()
    os.fsync(f.fileno())
bad = [r for r in rows if r["rc"] != 0 or r["timed_out"]]
print(f"set {a.tag} {a.arm}: failed {len(bad)} of {len(rows)} rc {[r['rc'] for r in rows]} timed out"
      f" {sum(r['timed_out'] for r in rows)} memory stops {sum(r['memory_stops'] for r in rows)}"
      f" mean s {sum(r['dur'] for r in rows) / len(rows):.1f} makespan s {line['t1'] - line['t0']:.1f}"
      f" survivors {survivors}" + (f" GUARD: {guard['fired']['why']}" if guard["fired"] else ""))
