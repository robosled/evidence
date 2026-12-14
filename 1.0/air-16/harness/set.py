#!/usr/bin/env python3
"""The set runner: one set of agents' checks, bare (F) or under robosled (K). Appends one JSON line to OUT.

  set.py --arm K|F --tag TAG --order C1,C2,.. --stand DIR --checks SCRIPT --out FILE
           [--robosled BIN --state DIR] [--stagger-s 2] [--limit-s 600] [--cool-min-s 15] [--cool-max-s 120]
           [--disk-stop-gib 10] [--swap-stop-mib 10240]

Before the set, the same in both arms: every process left from an earlier set (any process in a process group an
earlier set's agents held, any whose command line names the stand or the checks script, and any container labelled
robosled.probe=run) is killed and listed in `leftover`
(the driver voids the attempt when a list is not empty); the temp directories of earlier caddy-gotest runs and vue's
vitest results cache are removed; then a cooldown until macOS's pressure level is normal and swap used is steady for
5 s (at least cool-min, at most cool-max).

Each agent I arrives at (I - 1) x stagger seconds and runs one check, `sh SCRIPT STAND CHECK` (F), or that under
`robosled run --restart=yes --label check:CHECK --` (K, ROBOSLED_STATE_DIR=STATE), in a session of its own. Its time
limit runs from its arrival, so in K it includes the queue wait, as an agent tool's timeout does. A thread blocked
in `wait()` on each agent stamps its exit; a check is a timeout when that exit came 600 s or more after its arrival,
however late the main loop sees it. At the limit the agent's processes are frozen (SIGSTOP),
then killed (SIGKILL) by a sweep over its process tree and every process group the tree has held (robosled puts its
child in a group of its own), three times over, and its container is removed (`docker rm -f`, 30 s at most).

The fate of a check, the same rule in both arms: exit 0; an exit by a signal N, read as a negative return code, or as
128 + N, which robosled, sh and docker return when their child died by signal N; or another non-zero exit. A death by
signal is ours (the limit's or the guard's kill) only when the exit's stamp is at or after our kill's stamp; any
other death by signal is `killed`, after the limit too. A check
fails when it does not exit 0, or hits the limit. A vitest check reads vitest's JSON report: a missing or unreadable
report fails it; an exit 0 needs `success` true; and an exit 1 is waived (not a C1 failure) only when every failed
test is one of the six CPU_TIMING cases, their number equals `numFailedTests`, and no test file failed without a
failed test. `failed_any` is the failure without that waiver.

During the set, one sample a second on a thread of its own: pressure level, swap used, free disk, and in K the
waiting tickets in STATE/queue. Warn and critical seconds are time-weighted: each reading's level holds until the
next reading (the largest gap between readings is recorded). Safety guard: free disk under disk-stop or swap growth over swap-stop ends the set at once; its running
agents are killed, and they and the agents not yet arrived count as failed at the limit. The line has `guard` set,
and the exit is 3; what the guard means for the claims is criteria.py's. The line is written and synced to disk the
moment the set ends, before the driver applies any stop rule.
"""
import argparse
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

# vue core's wall-clock asserts (a test fails when a step takes longer than a fixed number of milliseconds). They fail
# under CPU contention whatever the memory, and robosled gates memory, not CPU. Pre-registered by full name:
# they run in both arms, are reported on their own line, and are left out of C1's failure count.
CPU_TIMING = (
    "scheduler queuePostFlushCb should not overflow the call stack with a very large cb array",
    "scheduler queuePostFlushCb should not overflow the call stack when merging a very large cb array into an active flush",
    "reactivity/computed should not lead to exponential perf cost with deeply chained computed",
    "reactivity/computed performance when removing dependencies from deeply nested computeds",
    "cached string functions evict entries after many distinct inputs (0)",
    "cached string functions evict entries after many distinct inputs (1)",
)
VUE_TREES = ("vue-core", "vue-core-2")


def sh(*argv, timeout=10):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def reading():
    """(pressure level 1/2/4, swap used MiB, free disk GiB); None for what could not be read."""
    out = sh("sysctl", "-n", "kern.memorystatus_vm_pressure_level", "vm.swapusage").splitlines()
    level = int(out[0]) if out and out[0].isdigit() else None
    m = re.search(r"used = ([\d.]+)M", out[1] if len(out) > 1 else "")
    try:
        st = os.statvfs(os.path.expanduser("~"))
        disk = round(st.f_bavail * st.f_frsize / 2**30, 1)
    except OSError:
        disk = None
    return level, (round(float(m.group(1))) if m else None), disk


def queue_depth(state):
    try:
        return sum(1 for n in os.listdir(os.path.join(state, "queue")) if not n.startswith("."))
    except OSError:
        return None


def ps_table():
    """[(pid, ppid, pgid)] from one ps listing."""
    rows = []
    for line in sh("ps", "-Ao", "pid=,ppid=,pgid=").splitlines():
        try:
            rows.append(tuple(int(v) for v in line.split()))
        except ValueError:
            pass
    return rows


def members(root, pgids, rows, kids=None):
    """Pids of root's tree and of every process in one of pgids."""
    if kids is None:
        kids = {}
        for p, pp, _ in rows:
            kids.setdefault(pp, []).append(p)
    out, todo = set(), [root]
    while todo:
        p = todo.pop()
        if p not in out:
            out.add(p)
            todo += kids.get(p, [])
    if pgids:
        out |= {p for p, _, g in rows if g in pgids}
    return out


def kill_agent(x):
    """Freeze, then kill, the agent's processes and groups, three sweeps; remove its container."""
    me = os.getpid()
    for sig in (signal.SIGSTOP, signal.SIGKILL, signal.SIGKILL, signal.SIGKILL):
        rows = ps_table()
        pids = members(x["proc"].pid, x["pgids"], rows) - {me}
        x["pgids"] |= {g for p, _, g in rows if p in pids}
        for p in pids:
            try:
                os.kill(p, sig)
            except OSError:
                pass
        if sig == signal.SIGKILL:
            for g in x["pgids"]:
                if g > 1 and g != os.getpgrp():
                    try:
                        os.killpg(g, signal.SIGKILL)
                    except OSError:
                        pass
        time.sleep(0.2)
    if x.get("ctr"):
        try:
            subprocess.run(["docker", "rm", "-f", x["ctr"]], capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass


def fate(rc):
    """('exit', 0) | ('signal', N) | ('exit', rc) | ('none', None), by the same rule in both arms."""
    if rc is None:
        return "none", None
    if rc < 0:
        return "signal", -rc
    if 128 < rc <= 128 + 64:
        return "signal", rc - 128
    return "exit", rc


def vitest_verdict(path, rc, timed_out):
    """(failed, failed_any, cpu-timing cases failed, every failed test or file, why) for one vitest run."""
    try:
        d = json.load(open(path))
        names = [a["fullName"] for t in d["testResults"] for a in t["assertionResults"] if a["status"] == "failed"]
        files = [t["name"] for t in d["testResults"]
                 if t["status"] == "failed" and not any(a["status"] == "failed" for a in t["assertionResults"])]
        success, nfailed = bool(d["success"]), int(d["numFailedTests"])
    except (OSError, ValueError, KeyError, TypeError):
        return True, True, [], None, "no readable report"
    cpu = [n for n in names if n in CPU_TIMING]
    if timed_out or rc != 0 and rc != 1:
        return True, True, cpu, names + files, "limit or other exit"
    if rc == 0:
        return (not success), (not success), cpu, names + files, "exit 0" if success else "exit 0, success false"
    waived = bool(names) and all(n in CPU_TIMING for n in names) and len(names) == nfailed and not files
    return (not waived), True, cpu, names + files, "waived: only CPU-timing asserts" if waived else "exit 1"


def PGIDS_FILE(out):
    return os.path.join(os.path.dirname(os.path.abspath(out)), "last-set-pgids.json")


def leftovers(stand, checks, out):
    """Kill every process in a process group an earlier set held, every process naming the stand or the checks script,
    and every probe container; return what was found, one line each."""
    me, found = os.getpid(), []
    try:
        old = set(json.load(open(PGIDS_FILE(out))))
    except (OSError, ValueError):
        old = set()
    for p, _, g in ps_table():
        if g in old and p != me and g != os.getpgrp():
            found.append(f"{p} pgid {g} (an earlier set's group)")
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
    for line in sh("ps", "-Ao", "pid=,command=").splitlines():
        pid, _, cmd = line.strip().partition(" ")
        if pid.isdigit() and int(pid) != me and (stand in cmd or checks in cmd) and "set.py" not in cmd \
                and not any(f.startswith(pid + " ") for f in found):
            found.append(f"{pid} {cmd[:120]}")
            try:
                os.kill(int(pid), signal.SIGKILL)
            except OSError:
                pass
    ids = sh("docker", "ps", "-aq", "--filter", "label=robosled.probe=run", timeout=30).split()
    if ids:
        found += [f"container {i}" for i in ids]
        sh("docker", "rm", "-f", *ids, timeout=60)
    return found


def reset_caches(stand):
    """What a check would carry from an earlier set: caddy-gotest's temp dirs and vue's vitest results cache."""
    tmp = os.environ.get("TMPDIR") or "/tmp"
    gone = glob.glob(os.path.join(tmp, "rungo.*"))
    for t in VUE_TREES:
        gone += glob.glob(os.path.join(stand, t, "node_modules", ".vite", "vitest"))
    for p in gone:
        shutil.rmtree(p, ignore_errors=True)
    return gone


def cooldown(lo, hi):
    t0, last = time.monotonic(), []
    while True:
        level, swap, _ = reading()
        last = (last + [swap])[-5:]
        el = time.monotonic() - t0
        steady = len(last) == 5 and None not in last and max(last) - min(last) <= 64
        if el >= hi or (el >= lo and level == 1 and steady):
            return {"cooldown_s": round(el, 1), "level": level, "gave_up": el >= hi}
        time.sleep(1)


def main():
    ap = argparse.ArgumentParser()
    for k in ("--arm", "--tag", "--order", "--stand", "--checks", "--out"):
        ap.add_argument(k, required=True)
    ap.add_argument("--robosled")
    ap.add_argument("--state")
    ap.add_argument("--stagger-s", type=float, default=2.0)
    ap.add_argument("--limit-s", type=float, default=600)
    ap.add_argument("--cool-min-s", type=float, default=15)
    ap.add_argument("--cool-max-s", type=float, default=120)
    ap.add_argument("--disk-stop-gib", type=float, default=10)
    ap.add_argument("--swap-stop-mib", type=float, default=10240)
    a = ap.parse_args()
    if a.arm == "K" and not (a.robosled and a.state):
        sys.exit("set.py: K needs --robosled and --state")
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(sig, lambda n, _: sys.exit(128 + n))  # so that `finally` kills every agent
    checks = a.order.split(",")
    logdir = os.path.join(os.path.dirname(os.path.abspath(a.out)), "logs", f"{a.tag}-{a.arm}")
    os.makedirs(logdir, exist_ok=True)
    left = leftovers(a.stand, a.checks, a.out)
    reset = reset_caches(a.stand)
    cd = cooldown(a.cool_min_s, a.cool_max_s)
    env0 = dict(os.environ)
    if a.arm == "K":
        env0["ROBOSLED_STATE_DIR"] = a.state
    agents, samples, guard = [], [], None
    t0 = time.monotonic()  # the set's clock; arrivals, exits and kills are stamped on it
    wall0 = time.time()
    swap0 = reading()[1]
    stop = threading.Event()

    def sampler():  # one reading a second on its own thread, so that a slow process sweep never delays it
        while not stop.is_set():
            level, swap, disk = reading()
            q = queue_depth(a.state) if a.arm == "K" else None
            samples.append({"t": round(time.monotonic() - t0, 2), "level": level, "swap_mib": swap, "disk_gib": disk, "queue": q})
            stop.wait(max(0.0, 1.0 - ((time.monotonic() - t0) % 1.0)))
    th = threading.Thread(target=sampler, daemon=True)
    th.start()

    def waiter(x):  # blocks on this agent alone, and stamps its exit the moment the kernel reports it
        rc = x["proc"].wait()
        x["end_mono"] = time.monotonic()
        x["rc"] = rc

    def start(i, c):
        ctr = f"run-{a.tag}-{a.arm}-{i}"
        argv = ["sh", a.checks, a.stand, c]
        if a.arm == "K":
            argv = [a.robosled, "run", "--restart=yes", "--label", f"check:{c}", "--"] + argv
        base = os.path.join(logdir, f"{i:02d}-{c}")
        if os.path.exists(base + ".vitest.json"):
            os.unlink(base + ".vitest.json")
        env = dict(env0, RUN_CTR_NAME=ctr, RUN_VITEST_JSON=base + ".vitest.json")
        arrival = time.monotonic()
        p = subprocess.Popen(argv, cwd=a.stand, env=env, stdin=subprocess.DEVNULL,
                             stdout=open(base + ".out", "w"), stderr=open(base + ".err", "w"), start_new_session=True)
        x = {"agent": i, "check": c, "arrival_mono": arrival, "proc": p, "pgids": {p.pid},
             "ctr": ctr if c.endswith("-ctr-build") else None, "base": base, "limit_kill_mono": None,
             "guard_kill_mono": None, "end_mono": None, "rc": None}
        x["waiter"] = threading.Thread(target=waiter, args=(x,), daemon=True)
        x["waiter"].start()
        return x

    def running():
        return [x for x in agents if x.get("proc") and x["end_mono"] is None]

    pending = list(enumerate(checks, 1))
    try:
        while pending or running():
            now = time.monotonic()
            while pending and now - t0 >= (pending[0][0] - 1) * a.stagger_s:
                agents.append(start(*pending.pop(0)))
            rows = ps_table()
            kids, gid = {}, {}
            for p, pp, g in rows:
                kids.setdefault(pp, []).append(p)
                gid[p] = g
            for x in running():
                x["pgids"] |= {gid[p] for p in members(x["proc"].pid, set(), rows, kids) if p in gid}
            for x in running():
                if time.monotonic() - x["arrival_mono"] >= a.limit_s and x["limit_kill_mono"] is None:
                    x["limit_kill_mono"] = time.monotonic()  # the kill's own stamp; the waiter stamps the exit
                    kill_agent(x)
            last = samples[-1] if samples else {}
            disk, swap = last.get("disk_gib"), last.get("swap_mib")
            if disk is not None and disk < a.disk_stop_gib:
                guard = "disk"
            elif swap is not None and swap0 is not None and swap - swap0 > a.swap_stop_mib:
                guard = "swap"
            if guard:
                for x in running():
                    x["guard_kill_mono"] = time.monotonic()
                    kill_agent(x)
                agents += [{"agent": i, "check": c, "arrival_mono": None, "proc": None, "base": None,
                            "unarrived": True} for i, c in pending]
                pending = []
                break
            time.sleep(max(0.0, 1.0 - ((time.monotonic() - t0) % 1.0)))
    finally:
        for x in agents:
            if x.get("proc") and x["proc"].poll() is None:
                kill_agent(x)
        for x in agents:
            if x.get("waiter"):
                x["waiter"].join(30)
        stop.set()
        th.join(5)
    survivors = [f"{p}" for x in agents if x.get("proc")
                 for p in members(x["proc"].pid, x["pgids"], ps_table()) if p != x["proc"].pid]
    try:  # the next set's leftover check also kills what is still alive in these groups
        with open(PGIDS_FILE(a.out), "w") as f:
            json.dump(sorted({g for x in agents if x.get("pgids") for g in x["pgids"]}), f)
    except OSError:
        pass
    out = []
    for x in agents:
        err = open(x["base"] + ".err", errors="replace").read() if x.get("base") else ""
        if x.get("unarrived"):
            arr = end = None
            rc, to, lk, gk = None, False, False, True
        else:
            arr = x["arrival_mono"] - t0
            end = (x["end_mono"] - t0) if x["end_mono"] is not None else None
            rc = x["rc"]
            # a timeout is judged from the exit's own stamp; a kill is ours only if the exit came after we sent it
            to = end is not None and end - arr >= a.limit_s
            lk = x["limit_kill_mono"] is not None and x["end_mono"] is not None and x["end_mono"] >= x["limit_kill_mono"]
            gk = x["guard_kill_mono"] is not None and x["end_mono"] is not None and x["end_mono"] >= x["guard_kill_mono"]
        kind, n = fate(rc)
        failed_any = bool(to or gk or rc != 0)
        failed, cpu, vfail, why = failed_any, [], None, None
        if x["check"].endswith("-vitest") and x.get("base") and not gk:
            failed, failed_any, cpu, vfail, why = vitest_verdict(x["base"] + ".vitest.json", rc, to)
        verdict = a.limit_s if gk or end is None else min(end - arr, a.limit_s)
        out.append({"agent": x["agent"], "check": x["check"],
                    "arrival_s": round(arr, 2) if arr is not None else None,
                    "end_s": round(end, 2) if end is not None else None,
                    "verdict_s": round(verdict, 2), "rc": rc, "fate": kind, "signal": n if kind == "signal" else None,
                    "timed_out": to, "limit_killed": lk, "guard": gk, "failed": failed, "failed_any": failed_any,
                    # a death by signal that our own limit or guard kill did not cause: C4 counts it, after the limit too
                    "killed": kind == "signal" and not lk and not gk,
                    "cpu_timing_failed": cpu, "vitest_failed": vfail, "vitest_why": why,
                    "robosled_stops": len(re.findall(r"^robosled: memory stop \d", err, re.M)),
                    "robosled_gave_up": "robosled: gave up after" in err,
                    "robosled_waits": len(re.findall(r"^robosled: waiting", err, re.M)),
                    "robosled_signal_lines": [ln[:200] for ln in err.splitlines() if ln.startswith("robosled:")
                                              and re.search(r"signal|SIG[A-Z]+|killed", ln)]})
    lv = [s["level"] for s in samples]

    def held(pred):  # seconds the level held, each reading until the next one (time-weighted, not a count)
        return round(sum(max(0.0, b["t"] - s["t"]) for s, b in zip(samples, samples[1:]) if s["level"] and pred(s["level"])), 1)
    sw = [s["swap_mib"] for s in samples if s["swap_mib"] is not None]
    qs = [s["queue"] for s in samples if s["queue"] is not None]
    ends = [x["end_s"] for x in out if x["end_s"] is not None]
    rec = {"tag": a.tag, "arm": a.arm, "order": checks, "stagger_s": a.stagger_s, "limit_s": a.limit_s,
           "started": wall0, "leftover": left, "reset": reset, "survivors": survivors, "cooldown": cd, "guard": guard,
           "agents": out,
           "failures": sum(x["failed"] for x in out), "failures_any": sum(x["failed_any"] for x in out),
           "cpu_timing_failed": sum(len(x["cpu_timing_failed"]) for x in out),
           "cpu_timing_agents": sum(1 for x in out if x["cpu_timing_failed"]),
           "timeouts": sum(x["timed_out"] for x in out), "guarded": sum(x["guard"] for x in out),
           "killed": sum(x["killed"] for x in out),
           "nonzero": sum(1 for x in out if x["failed"] and x["fate"] == "exit" and not x["timed_out"]
                          and not x["guard"] and x["rc"] != 0),
           "makespan_s": round(max(ends), 2) if ends else None,
           "mean_verdict_s": round(sum(x["verdict_s"] for x in out) / len(out), 2),
           "samples_n": len(samples), "samples_missing": sum(1 for s in samples if s["level"] is None or s["swap_mib"] is None),
           "warn_s": held(lambda v: v >= 2), "critical_s": held(lambda v: v >= 4),
           "warn_samples": sum(1 for v in lv if v and v >= 2), "critical_samples": sum(1 for v in lv if v and v >= 4),
           "sample_gap_max_s": round(max((b["t"] - s["t"] for s, b in zip(samples, samples[1:])), default=0), 2),
           "swap_start_mib": swap0, "swap_max_mib": max(sw) if sw else None,
           "swap_growth_mib": (max(sw) - swap0) if sw and swap0 is not None else None,
           "disk_min_gib": min((s["disk_gib"] for s in samples if s["disk_gib"] is not None), default=None),
           "queue_peak": max(qs) if qs else None, "samples": samples}
    with open(a.out, "a") as f:  # written and synced the moment the set ends, before the driver applies any stop rule
        f.write(json.dumps(rec) + "\n")
        f.flush()
        os.fsync(f.fileno())
    print(f"{a.tag} {a.arm}: failures {rec['failures']} (any {rec['failures_any']}; CPU-timing asserts failed"
          f" {rec['cpu_timing_failed']} in {rec['cpu_timing_agents']} agents; timeouts {rec['timeouts']}, killed"
          f" {rec['killed']}, nonzero {rec['nonzero']}, guarded {rec['guarded']}), makespan {rec['makespan_s']} s,"
          f" mean {rec['mean_verdict_s']} s, warn {rec['warn_s']} s, critical {rec['critical_s']} s, swap+"
          f" {rec['swap_growth_mib']} MiB, queue peak {rec['queue_peak']}, guard {guard}, leftover {len(left)},"
          f" survivors {len(survivors)}", flush=True)
    return 3 if guard else 0


if __name__ == "__main__":
    sys.exit(main())
