#!/usr/bin/env python3
"""hog.py LOG MIB HOLD_S: step E's hog. Each attempt first appends "start PID T" to LOG.

The first attempt (LOG did not exist) grows to MIB MiB of anonymous memory, 256 MiB a step as fast as it can, and
rewrites one byte of every page twice a second, so all of it stays hot, for HOLD_S s; then it exits 0. A later
attempt (the rerun after a memory stop) holds 256 MiB for 5 s and exits 0.
"""
import os
import sys
import time

log, mib, hold = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
if os.path.exists(log):
    mib, hold = 256, 5.0
with open(log, "a") as f:
    f.write(f"start {os.getpid()} {time.time():.3f}\n")
STEP, PAGE = 256 << 20, 4096
chunks = []
for i in range(max(1, mib // 256)):
    b = bytearray(STEP)
    b[::PAGE] = bytes([i % 255 + 1]) * (STEP // PAGE)
    chunks.append(b)
end, n = time.time() + hold, 0
while time.time() < end:
    n += 1
    for b in chunks:
        b[::PAGE] = bytes([n % 255 + 1]) * (STEP // PAGE)
    time.sleep(0.5)
