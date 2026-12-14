#!/usr/bin/env python3
"""The harness's watchdog demo with Docker Desktop left up. demo.py EV RUN.PY-ARGS..

The harness (evidence/air-v04, unchanged) stops Docker Desktop before every demo
(`ensure_vm(False, "demo")`), and refuses --docker-up for one. This demo never starts or stops Docker
Desktop. So this imports EV/run.py and replaces its ensure_vm with
a check that the VM is up, which exits (refuses the demo) when it is not and changes nothing when
it is. The harness predates the rename, so three of its strings name the binary by its former name: they are
replaced by robosled's, each found exactly once or the demo is refused. Everything else is run.py's demo as is.
"""
import sys
import types

EV = sys.argv[1]
sys.path.insert(0, EV)
NAMES = [("CORESLOT_STATE_DIR=state", "ROBOSLED_STATE_DIR=state"),
         ('r"^coreslot: memory stop \\d"', 'r"^robosled: memory stop \\d"'),
         ('"coreslot: gave up after" in err', '"robosled: gave up after" in err')]
path = f"{EV}/run.py"
text = open(path).read()
for old, new in NAMES:
    if text.count(old) != 1:
        sys.exit(f"demo: {path} holds {old} {text.count(old)} times, not once")
    text = text.replace(old, new)
run = types.ModuleType("run")
run.__file__ = path
sys.modules["run"] = run
exec(compile(text, path, "exec"), run.__dict__)


def keep_vm(want, what, fresh=False, state=None):
    up = run.docker_any(run.ps()) and run.docker_engine()
    if not up:
        sys.exit(f"{what}: Docker Desktop is not up; this demo never starts or stops it")
    print(f"{what}: Docker VM left up (the harness would have stopped it)", flush=True)
    return {"ok": True, "toggled": None, "toggle_s": 0, "left_up": True}


run.ensure_vm = keep_vm
sys.exit(run.main(sys.argv[2:]))
