#!/usr/bin/env python3
"""killtree.py MARK [--prefix]: SIGKILL every process whose environment holds BURNIN_AGENT=MARK (or, with --prefix,
BURNIN_AGENT= any value starting with MARK); print how many.

The time limit's enforcement: it reaches every process an agent started, whatever its process group or
session (coreslot's command, xdist and vitest workers, rustc), because the environment is inherited.
"""
import os
import signal
import sys

prefix = len(sys.argv) > 2 and sys.argv[2] == "--prefix"
want = b"\0BURNIN_AGENT=" + sys.argv[1].encode() + (b"" if prefix else b"\0")
n = 0
for pid in os.listdir("/proc"):
    if not pid.isdigit() or int(pid) == os.getpid():
        continue
    try:
        with open(f"/proc/{pid}/environ", "rb") as f:
            if want in b"\0" + f.read():
                os.kill(int(pid), signal.SIGKILL)
                n += 1
    except OSError:
        continue
print(n)
