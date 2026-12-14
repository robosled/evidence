#!/usr/bin/env python3
"""The machine sampler: sampler.py OUT_FILE STATE_DIR ROBOSLED. One JSON line a second until killed.

Fields: t, avail and swap_used (MiB), psi_some_us / psi_full_us (memory PSI totals), oom_kill, pswpin, pswpout,
load1; every 2 s `waiting` and `holding`, the tickets and holds in K's state (`robosled status --json`, null when
it did not answer in 3 s); every 5 s `busy`, the names of processes that void an attempt: the Actions runner's
job process (Runner.Worker) by name, and any process named like a build or test tool whose environment does not
carry RUN=1 (another session's or a CI job's work; every process this run starts carries it). A zombie or
exiting process (state Z or X, or an empty environment) is not counted: it is a check of this run on its way out.
"""
import json
import os
import subprocess
import sys
import time

TOOLS = {"Runner.Worker", "node", "go", "cargo", "rustc", "python3", "python", "pytest", "mypy", "java",
         "cc1", "cc1plus", "ld", "npm", "pnpm", "uv"}
out_path, state, robosled = sys.argv[1], sys.argv[2], sys.argv[3]


def meminfo():
    d = {}
    with open("/proc/meminfo") as f:
        for line in f:
            k, v = line.split(":", 1)
            d[k] = int(v.split()[0]) // 1024
    return d


def psi():
    out = {}
    with open("/proc/pressure/memory") as f:
        for line in f:
            kind, *kv = line.split()
            out[kind] = int(dict(x.split("=") for x in kv)["total"])
    return out


def vmstat():
    want = {"oom_kill", "pswpin", "pswpout"}
    with open("/proc/vmstat") as f:
        return {k: int(v) for k, v in (line.split() for line in f) if k in want}


def busy():
    names = set()
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            with open(f"/proc/{pid}/comm") as f:
                c = f.read().strip()
            if c not in TOOLS:
                continue
            if c == "Runner.Worker":
                names.add(c)
                continue
            with open(f"/proc/{pid}/stat") as f:  # a zombie or exiting process has no environment left to read
                if f.read().rsplit(")", 1)[1].split()[0] in ("Z", "X"):
                    continue
            with open(f"/proc/{pid}/environ", "rb") as f:
                env = f.read()
            if env and b"\0RUN=1\0" not in b"\0" + env:
                names.add(c)
        except OSError:
            continue
    return sorted(names)


def queue():
    try:
        r = subprocess.run([robosled, "status", "--json"], capture_output=True, timeout=3,
                           env={**os.environ, "ROBOSLED_STATE_DIR": state})
        s = json.loads(r.stdout)
        return len(s.get("tickets") or []), len(s.get("holds") or [])
    except Exception:
        return None, None


with open(out_path, "a", buffering=1) as out:
    n, b, w, h = 0, [], None, None
    while True:
        if n % 5 == 0:
            b = busy()
        if n % 2 == 0:
            w, h = queue()
        m, p, v = meminfo(), psi(), vmstat()
        with open("/proc/loadavg") as f:
            load1 = float(f.read().split()[0])
        out.write(json.dumps({"t": round(time.time(), 3), "avail": m["MemAvailable"],
                              "swap_used": m["SwapTotal"] - m["SwapFree"], "psi_some_us": p["some"],
                              "psi_full_us": p["full"], **v, "load1": load1, "waiting": w, "holding": h,
                              "busy": b}) + "\n")
        n += 1
        time.sleep(1)
