#!/usr/bin/env python3
"""The watchdog demo's claim, from its record: criteria.py OUT DEMOS

D (OUT/d1..dN, each OUT/dN/demo/demo.json): a demo passes when the harness's guard never fired
(stopped_by null), the watchdog stopped at least one hog, hog 1 (the oldest) was never stopped,
no hog gave up, and every hog exited 0 (so every stopped hog was restarted and ran to its end).
D holds when all DEMOS demos pass; a demo that did not run counts as not reached.
Described: per demo its stops, restarts, exits, warn seconds (samples at macOS pressure level warn
or critical, one a second) and swap growth.
"""
import json
import os
import sys

def demo_lines():
    lines, passed, ran = ["D: the watchdog demo (three 6 GiB hogs under a label taught 256 MiB)"], 0, 0
    for n in range(1, DEMOS + 1):
        path = os.path.join(OUT, f"d{n}", "demo", "demo.json")
        if not os.path.exists(path):
            lines.append(f"  demo {n}: not run")
            continue
        ran += 1
        d = json.load(open(path))
        hogs, samples = d["hogs"], d["samples"]
        swaps = [s["swap_mib"] for s in samples if s.get("swap_mib") is not None]
        warn = sum(1 for s in samples if (s.get("level") or 0) >= 2)
        stops = sum(h.get("stops", 0) for h in hogs)
        ok = (d.get("stopped_by") is None and stops >= 1 and hogs[0].get("stops", 0) == 0
              and not any(h.get("gave_up") for h in hogs) and all(h.get("exit") == 0 for h in hogs))
        passed += ok
        lines.append(f"  demo {n}: {'PASS' if ok else 'FAIL'}; guard {d.get('stopped_by')}; stops {stops};"
                     f" warn s {warn}; swap+ MiB {round(max(swaps) - d['swap_start_mib']) if swaps and d.get('swap_start_mib') is not None else None};"
                     f" end {d.get('end_s')} s; hogs " + "; ".join(
                         f"{h['hog']}: exit {h['exit']} stops {h.get('stops')} restarts {h.get('restarts')}"
                         f" gave_up {h.get('gave_up')} start {h.get('start_s')} s" for h in hogs))
    verdict = ("holds" if passed == DEMOS else "fails") if ran == DEMOS else "not reached; no verdict"
    lines.append(f"  D: {passed} of {DEMOS} demos pass (needs {DEMOS}); {verdict}")
    return lines


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__.splitlines()[0])
    OUT, DEMOS = sys.argv[1], int(sys.argv[2])
    print("\n".join(demo_lines()))
