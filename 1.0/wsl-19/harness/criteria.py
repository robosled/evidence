#!/usr/bin/env python3
"""The run's claims, from its record: criteria.py OUT

OUT holds sets.jsonl (set.py), attempts.jsonl, samples.jsonl and guards.jsonl (run.sh). An attempt's line is
rewritten after each of its sets; the last line of a tag is the attempt. The counted attempt of pair I is its first
attempt that saw nothing busy. A counted attempt with only one set on record (the run stopped between its sets) is
incomplete and does not hold for K in any claim; its recorded set still counts where it decides a claim (a K
out-of-memory kill decides P2). A set's figures, from its agents and the 1 s samples between its first arrival t0
and its last exit t1:
- failed: a check whose exit was not 0, or that timed out (the limit killed it, or its exit, stamped by a thread
  blocked in wait(), came LIMIT s or more after its arrival). By kind, the same way in both arms: limit; killed
  (exit 128 + a signal without the limit: the kernel's out-of-memory killer in practice; only the top process's
  exit is seen); gave_up (exit 75, robosled's watchdog after three memory stops, K only); other;
- mean: the plain mean over the set's checks of exit less arrival; makespan: t1 - t0;
- swap growth: the most swap used in the window less the swap used in the last sample before t0;
- PSI some / full s: growth of the memory PSI totals across the window; oom kills: growth of oom_kill;
- peak waiting: the most tickets waiting in K's queue in one 2 s sample (K only); memory stops: K's
  `robosled: memory stop N of 3` lines.
Claims (README.md): P1, P3, P4 and M hold at 9 of 10 pairs, P2 at 10 of 10. A claim is decided before the run ends
only when it can no longer hold: P2 at the first out-of-memory kill in a recorded K set, the others once more than
one pair is lost. Otherwise a claim with a pair not reached has no verdict.
"""
import json
import math
import os
import statistics
import sys

PAIRS, NEED = 10, 9
M_SWAP_MIB = 4096       # M: F's set had an out-of-memory kill, or swap growth at least this
MAKESPAN_RATIO = 1.25   # P3
K_SWAP_MIB = 1024       # P4: K's swap growth at most this, and K's PSI some at most max(PSI_FLOOR_S, PSI_FRAC x F's)
PSI_FRAC = 0.25
PSI_FLOOR_S = 5.0


def jl(path):
    return [json.loads(l) for l in open(path)] if os.path.exists(path) else []


def sign_p(k, n):  # one-sided sign test: P(X >= k), X ~ Binomial(n, 1/2)
    return sum(math.comb(n, j) for j in range(k, n + 1)) / 2 ** n


def figures(s, samples):
    t0, t1 = s["t0"], s["t1"]
    before = [r for r in samples if r["t"] <= t0]
    inside = [r for r in samples if t0 <= r["t"] <= t1]
    after = [r for r in samples if r["t"] >= t1]
    if not before or not inside:
        return None
    b, e = before[-1], (after[0] if after else inside[-1])
    ags = s["agents"]
    bad = [a for a in ags if a["rc"] != 0 or a["timed_out"]]
    kind = {"guard": 0, "limit": 0, "killed": 0, "gave_up": 0, "other": 0}
    for a in bad:
        k = ("guard" if a.get("guard_killed") else "limit" if a["timed_out"] else "killed" if a["rc"] >= 128
             else "gave_up" if a["rc"] == 75 else "other")
        kind[k] += 1
    waits = [r["waiting"] for r in inside if r.get("waiting") is not None]
    return {
        "n": len(ags), "failed": len(bad), **kind,
        "failed_checks": sorted(f"{a['check']}:{'limit' if a['timed_out'] else a['rc']}" for a in bad),
        "mean": statistics.mean(a["dur"] for a in ags), "makespan": t1 - t0, "slowest": max(a["dur"] for a in ags),
        "swap": max(r["swap_used"] for r in inside) - b["swap_used"],
        "psi_some": (e["psi_some_us"] - b["psi_some_us"]) / 1e6,
        "psi_full": (e["psi_full_us"] - b["psi_full_us"]) / 1e6,
        "oom": e["oom_kill"] - b["oom_kill"],
        "swapout_mib": (e["pswpout"] - b["pswpout"]) * 4 // 1024,
        "min_avail": min(r["avail"] for r in inside),
        "peak_waiting": max(waits) if waits else None,
        "memory_stops": sum(a.get("memory_stops", 0) for a in ags),
        "survivors": s.get("survivors_killed", 0),
        "guard_fired": s.get("guard"),
    }


def main(out):
    sets, samples = jl(f"{out}/sets.jsonl"), jl(f"{out}/samples.jsonl")
    last = {}
    for a in jl(f"{out}/attempts.jsonl"):
        last[a["tag"]] = a  # the last line of a tag is the attempt
    atts = list(last.values())
    lines = ["DESCRIBED (counted attempts; K/F)"]
    pairs = {}  # I -> None (not reached) or {"K": fig|None, "F": fig|None, "complete": bool}
    for i in range(1, PAIRS + 1):
        mine = [a for a in atts if a["pair"] == i]
        for a in mine:
            if a["busy"]:
                lines.append(f"  pair {i}: void attempt {a['tag']} (busy: {' '.join(a['busy'])})")
        counted = next((a for a in mine if not a["busy"]), None)
        if counted is None:
            pairs[i] = None
            lines.append(f"  pair {i}: not reached")
            continue
        fig = {arm: next((figures(s, samples) for s in sets if s["tag"] == counted["tag"] and s["arm"] == arm), None)
               for arm in ("K", "F")}
        fig["complete"] = len(counted["sets"]) == 2 and None not in (fig["K"], fig["F"])
        if fig["K"] and fig["K"]["guard_fired"]:  # the emergency guard ended K's set: the pair counts against K
            fig["complete"] = False
            lines.append(f"  pair {i}: GUARD in K's set ({fig['K']['guard_fired']['why']}); counts against K")
        if fig["F"] and fig["F"]["guard_fired"]:
            lines.append(f"  pair {i}: GUARD in F's set ({fig['F']['guard_fired']['why']}); F's unfinished checks fail")
        pairs[i] = fig
        k, f = fig["K"], fig["F"]
        if not fig["complete"]:
            lines.append(f"  pair {i} ({counted['tag']}): INCOMPLETE (sets on record: {counted['sets']}); does not hold for K"
                         + (f"; K oom {k['oom']}" if k else ""))
            continue
        lines.append(f"  pair {i} ({counted['tag']}): failed {k['failed']}/{f['failed']} of {k['n']}"
                     f" (guard {k['guard']}/{f['guard']}, limit {k['limit']}/{f['limit']}, killed {k['killed']}/{f['killed']}, gave up {k['gave_up']}/{f['gave_up']},"
                     f" other {k['other']}/{f['other']}); makespan s {k['makespan']:.0f}/{f['makespan']:.0f};"
                     f" mean s {k['mean']:.0f}/{f['mean']:.0f}; slowest s {k['slowest']:.0f}/{f['slowest']:.0f};"
                     f" swap+ MiB {k['swap']}/{f['swap']}; PSI some s {k['psi_some']:.1f}/{f['psi_some']:.1f};"
                     f" full s {k['psi_full']:.1f}/{f['psi_full']:.1f}; oom {k['oom']}/{f['oom']};"
                     f" min avail MiB {k['min_avail']}/{f['min_avail']}; K peak waiting {k['peak_waiting']};"
                     f" K memory stops {k['memory_stops']}; survivors killed {k['survivors']}/{f['survivors']}")
        lines.append(f"    failed K {k['failed_checks']}; F {f['failed_checks']}")
    for g in jl(f"{out}/guards.jsonl"):
        lines.append(f"  STOP: guard {g['guard']} {g['when']}")

    ok = [p for p in pairs.values() if p and p["complete"]]
    if ok:
        med = lambda key, arm: statistics.median(p[arm][key] for p in ok)  # noqa: E731
        lines.append(f"  medians K/F: failed {med('failed', 'K')}/{med('failed', 'F')}; makespan s {med('makespan', 'K'):.0f}/{med('makespan', 'F'):.0f};"
                     f" mean s {med('mean', 'K'):.0f}/{med('mean', 'F'):.0f}; swap+ MiB {med('swap', 'K')}/{med('swap', 'F')};"
                     f" PSI some s {med('psi_some', 'K'):.1f}/{med('psi_some', 'F'):.1f}; totals over complete pairs: failed"
                     f" {sum(p['K']['failed'] for p in ok)}/{sum(p['F']['failed'] for p in ok)}, oom kills"
                     f" {sum(p['K']['oom'] for p in ok)}/{sum(p['F']['oom'] for p in ok)}, K memory stops"
                     f" {sum(p['K']['memory_stops'] for p in ok)}; K peak waiting max {max((p['K']['peak_waiting'] or 0) for p in ok)}")

    def claim(name, test, need=NEED, pvalue=False):
        held = lost = 0
        reached = True
        for i in range(1, PAIRS + 1):
            p = pairs[i]
            if p is None:
                reached = False
            elif p["complete"] and test(p["K"], p["F"]):
                held += 1
            else:
                lost += 1
        if lost > PAIRS - need:
            return f"{name}: fails, decided: {lost} pairs lost ({held} held)"
        if not reached:
            return f"{name}: not reached, {held} held and {lost} lost; no verdict"
        pv = f"; one-sided sign test p = {sign_p(held, PAIRS):.4f}" if pvalue else ""
        return f"{name}: {held} of {PAIRS} pairs hold (needs {need}){pv}; {'holds' if held >= need else 'fails'}"

    lines.append("VERDICTS (README.md)")
    lines.append(claim(f"M  workload: F's set had an out-of-memory kill or swap growth >= {M_SWAP_MIB} MiB",
                       lambda k, f: f["oom"] > 0 or f["swap"] >= M_SWAP_MIB))
    lines.append(claim("P1 failures: K failed fewer checks than F", lambda k, f: k["failed"] < f["failed"], pvalue=True))
    k_oom = sum(p["K"]["oom"] for p in pairs.values() if p and p["K"])
    if k_oom:
        lines.append(f"P2 oom: fails, decided: {k_oom} out-of-memory kills during recorded K sets")
    else:
        lines.append(claim("P2 oom: no kernel out-of-memory kill during K's set", lambda k, f: k["oom"] == 0, need=PAIRS))
    lines.append(claim(f"P3 time: K's makespan <= {MAKESPAN_RATIO} x F's", lambda k, f: k["makespan"] <= MAKESPAN_RATIO * f["makespan"]))
    lines.append(claim(f"P4 pressure: K's swap growth <= {K_SWAP_MIB} MiB and PSI some <= max({PSI_FLOOR_S}, {PSI_FRAC} x F's)",
                       lambda k, f: k["swap"] <= K_SWAP_MIB and k["psi_some"] <= max(PSI_FLOOR_S, PSI_FRAC * f["psi_some"])))
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__.splitlines()[0])
    print(main(sys.argv[1]))
