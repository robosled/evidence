#!/usr/bin/env python3
"""sampler.py OUT_FILE BIN: one JSON line every 2 s until killed. BIN's state directory comes from the environment.

Fields: t; avail, swap_total, swap_used (MiB, /proc/meminfo); psi_some_us, psi_full_us (memory) and cpu_some_us
(PSI totals; null without PSI); pswpin, pswpout, pgmajfault, oom_kill, workingset_refault_anon/_file (/proc/vmstat);
cg, cg_current, cg_max (this process's cgroup v2 and its memory.current/memory.max in MiB, null for "max" or none);
waiting (tickets in the queue) and headroom (mem.headroom_mib) from `BIN status --json`, null when it did not
answer in 3 s.
"""
import json
import subprocess
import sys
import time

VM = ("pswpin", "pswpout", "pgmajfault", "oom_kill", "workingset_refault_anon", "workingset_refault_file")
out_path, binary = sys.argv[1], sys.argv[2]


def meminfo():
    with open("/proc/meminfo") as f:
        return {k: int(v.split()[0]) // 1024 for k, v in (line.split(":", 1) for line in f)}


def psi(kind):
    try:
        with open(f"/proc/pressure/{kind}") as f:
            return {line.split()[0]: int(line.split("total=")[1]) for line in f}
    except (OSError, IndexError, ValueError):
        return {}


def vmstat():
    with open("/proc/vmstat") as f:
        return {k: int(v) for k, v in (line.split() for line in f) if k in VM}


def cgroup():
    try:
        with open("/proc/self/cgroup") as f:
            path = next(line.split("::", 1)[1].strip() for line in f if line.startswith("0::"))
    except (OSError, StopIteration):
        return None, None, None

    def mib(name):
        try:
            with open(f"/sys/fs/cgroup{path}/{name}") as f:
                return int(f.read()) // 1048576
        except (OSError, ValueError):  # "max", or no memory controller here
            return None
    return path, mib("memory.current"), mib("memory.max")


def status():
    try:
        s = json.loads(subprocess.run([binary, "status", "--json"], capture_output=True, timeout=3).stdout)
        return len(s.get("tickets") or []), (s.get("mem") or {}).get("headroom_mib")
    except Exception:  # a client that hangs or prints nothing is a gap in the record, not the sampler's end
        return None, None


with open(out_path, "a", buffering=1) as out:
    while True:
        t, m, mem, cpu = time.time(), meminfo(), psi("memory"), psi("cpu")
        cg, cur, mx = cgroup()
        waiting, headroom = status()
        out.write(json.dumps({"t": round(t, 3), "avail": m["MemAvailable"], "swap_total": m["SwapTotal"],
                              "swap_used": m["SwapTotal"] - m["SwapFree"], "psi_some_us": mem.get("some"),
                              "psi_full_us": mem.get("full"), "cpu_some_us": cpu.get("some"), **vmstat(),
                              "cg": cg, "cg_current": cur, "cg_max": mx, "waiting": waiting,
                              "headroom": headroom}) + "\n")
        time.sleep(max(0.0, 2.0 - (time.time() - t)))
