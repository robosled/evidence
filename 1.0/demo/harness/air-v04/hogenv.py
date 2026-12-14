#!/usr/bin/env python3
"""The demo's hog with its arguments from the environment: hogenv.py

Runs calibration/hog.py with --log AIR_HOG_LOG, --step-mib AIR_HOG_STEP_MIB, --hold-s AIR_HOG_HOLD_S
and --seconds AIR_HOG_SECONDS, and --slow-pct AIR_HOG_SLOW_PCT when it is set. So every teaching run
and every hog of a demo is the same command line, byte for byte, whatever its size and duration: a
guard that keys a workload by its command line (headroom, Turnstile) sees the hogs as the workload it
was taught. It replaces itself with hog.py, under this same interpreter.
"""
import os
import sys

HOG = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                   "calibration", "hog.py")
ARGS = (("AIR_HOG_LOG", "--log"), ("AIR_HOG_STEP_MIB", "--step-mib"), ("AIR_HOG_HOLD_S", "--hold-s"),
        ("AIR_HOG_SECONDS", "--seconds"), ("AIR_HOG_SLOW_PCT", "--slow-pct"))


def argv(env):
    out = [sys.executable, "-I", HOG]
    for var, flag in ARGS:
        if env.get(var) is not None:
            out += [flag, env[var]]
        elif var != "AIR_HOG_SLOW_PCT":
            raise KeyError(var)
    return out


def main():
    try:
        a = argv(os.environ)
    except KeyError as e:
        print(f"hogenv.py: {e.args[0]} is not set", file=sys.stderr)
        return 64
    os.execv(sys.executable, a)


if __name__ == "__main__":
    sys.exit(main())
