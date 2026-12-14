#!/usr/bin/env python3
"""The run's claims, from its record: criteria.py OUT

Each claim is judged over the 10 planned pairs of part B. The counted attempt of pair I is its first attempt that is
not void (a pool job seen, or a leftover process or container of an earlier set, OUT/attempts.jsonl); a pair with no
counted attempt leaves every claim not reached. A counted pair whose two sets are not both in OUT/sets.jsonl counts
against K on C1 to C3 and is not reached for M. A safety guard: in K's set, the pair counts against K on every claim, C4 included; in F's set, F's
unfinished checks count as failed at the limit (set.py) and the pair is judged as it stands. C1 to C3 hold at 9 of
10 pairs (one-sided sign test p = 0.0107, under 0.05 / 4 = 0.0125); ties count against K.
- C1 (primary): K had fewer failed checks than F. A check fails when it does not exit 0 or hits the time limit (in K
  the limit includes the queue wait); a vitest run whose only failed tests are set.py's CPU_TIMING cases is waived
  (set.py's rule), and those cases are reported on their own line.
- C2: K's mean time to verdict (each agent's arrival to its end, capped at the limit; a guarded agent at the limit)
  is at most 1.04 x F's.
- C3: K grew swap less than F (swap used, its maximum in the set less its value at the set's start). If a counted pair
  lacks a swap reading in either arm, C3 is not reached.
- C4: no check of K was killed: over the counted K sets (a halted attempt's first set included), no check ended by a
  signal (a negative return code or 128 + N) that our own limit or guard kill did not cause (set.py's exit and kill
  stamps), before or after the limit; no robosled run gave up; and no K set was ended by a guard.
Early decisions: C4 fails at the first such kill or guard, however many pairs were reached; C1 to C3 and M fail once
more than one pair is lost (a lost pair is one that did not hold, an incomplete counted pair, or a pair with K's set
guarded; for M an incomplete pair is not reached, not lost). A claim not decided either way before all 10 pairs are
counted and complete is "not reached".
- M (the workload, not a claim about robosled): F's set grew swap by at least 1024 MiB and spent at least 60 s at
  macOS's warn level or above, in at least 9 of the 10 pairs. Without M the run says nothing about overload.
Described: per pair failures by kind and by check, makespans and their ratio, warn and critical seconds, swap growth,
K's peak queue depth and waits, robosled stops.
"""
import json
import math
import os
import statistics
import sys

PLANNED, NEED, MARGIN = 10, 9, 1.04


def load(p):
    return [json.loads(l) for l in open(p) if l.strip()] if os.path.exists(p) else []


def sign_p(wins, n):
    return sum(math.comb(n, k) for k in range(wins, n + 1)) / 2 ** n


def counted_attempts(atts):
    """{pair: the state of its counted attempt}: each tag's last line is its state (the driver appends one after every
    set); the counted attempt of a pair is its first tag whose state is not void, complete or not (a halt between a
    pair's two sets leaves the first set counted)."""
    last, order = {}, []
    for t in atts:
        if t["part"] != "B":
            continue
        if t["tag"] not in last:
            order.append(t["tag"])
        last[t["tag"]] = t
    got = {}
    for tag in order:
        t = last[tag]
        if not t.get("void", t.get("pool_seen")) and t["pair"] not in got:
            got[t["pair"]] = t
    return got, [last[t] for t in order]


def main(out):
    sets, atts = load(os.path.join(out, "sets.jsonl")), load(os.path.join(out, "attempts.jsonl"))
    got, states = counted_attempts(atts)
    lines = ["DESCRIBED"]
    held = {"C1": 0, "C2": 0, "C3": 0, "M": 0}
    lost = {"C1": 0, "C2": 0, "C3": 0, "M": 0}
    c3_missing, m_missing, kguards, kills, complete = 0, 0, 0, 0, 0
    kinds = {arm: {"nonzero": 0, "killed": 0, "timeouts": 0, "guarded": 0, "failures": 0, "failures_any": 0} for arm in ("K", "F")}
    ratios, mks, qpk, cpu = [], [], [], {"K": [0, 0], "F": [0, 0]}
    fails = {"K": {}, "F": {}}
    for i in sorted(got):
        tag = got[i]["tag"]
        p = {s["arm"]: s for s in sets if s["tag"] == tag}
        for arm, st in p.items():
            for kk in kinds[arm]:
                kinds[arm][kk] += st[kk]
            cpu[arm][0] += st["cpu_timing_failed"]
            cpu[arm][1] += st["cpu_timing_agents"]
            for a in st["agents"]:
                if a["failed"]:
                    fails[arm][a["check"]] = fails[arm].get(a["check"], 0) + 1
        k, f = p.get("K"), p.get("F")
        if k is not None:  # C4 looks at every counted K set, in a complete pair or not
            kills += k["killed"] + sum(a["robosled_gave_up"] for a in k["agents"])
            kguards += bool(k.get("guard"))
        if f is not None and k is not None:
            if f["swap_growth_mib"] is None:
                m_missing += 1
            elif f["swap_growth_mib"] >= 1024 and f["warn_s"] >= 60:
                held["M"] += 1
            else:
                lost["M"] += 1
        else:
            m_missing += 1  # an incomplete pair is not reached for M, not a miss
        if k is None or f is None:
            for c in ("C1", "C2", "C3"):
                lost[c] += 1
            lines.append(f"  pair-{i} ({tag}): incomplete, arms {sorted(p)}: counts against K on C1 to C3")
            continue
        complete += 1
        if k.get("guard"):
            for c in ("C1", "C2", "C3"):
                lost[c] += 1
            lines.append(f"  pair-{i} ({tag}): K's set ended by the guard ({k['guard']}): counts against K on every claim")
            continue
        for c, ok in (("C1", k["failures"] < f["failures"]), ("C2", k["mean_verdict_s"] <= MARGIN * f["mean_verdict_s"])):
            held[c] += ok
            lost[c] += not ok
        if k["swap_growth_mib"] is None or f["swap_growth_mib"] is None:
            c3_missing += 1
        elif k["swap_growth_mib"] < f["swap_growth_mib"]:
            held["C3"] += 1
        else:
            lost["C3"] += 1
        r, m = k["mean_verdict_s"] / f["mean_verdict_s"], k["makespan_s"] / f["makespan_s"]
        ratios.append(r); mks.append(m); qpk.append(k["queue_peak"] or 0)
        first = min(p.values(), key=lambda s: s["started"])["arm"]
        lines.append(
            f"  pair-{i} ({tag}): first {first}; failures K {k['failures']} F {f['failures']}"
            f" (counting CPU-timing asserts: K {k['failures_any']} F {f['failures_any']})"
            + (f" [F's set ended by the guard: {f['guard']}]" if f.get("guard") else "")
            + f" (F: nonzero {f['nonzero']}, killed {f['killed']}, timeouts {f['timeouts']}; K: nonzero {k['nonzero']},"
            f" killed {k['killed']}, timeouts {k['timeouts']}); mean K {k['mean_verdict_s']} F {f['mean_verdict_s']} s,"
            f" K/F {r:.4f}; makespan K {k['makespan_s']} F {f['makespan_s']} s, K/F {m:.4f}; warn s K {k['warn_s']}"
            f" F {f['warn_s']}; critical s K {k['critical_s']} F {f['critical_s']}; swap+ MiB K {k['swap_growth_mib']}"
            f" F {f['swap_growth_mib']}; K queue peak {k['queue_peak']}; K robosled stops"
            f" {sum(a['robosled_stops'] for a in k['agents'])}; F failed: "
            + (", ".join(a["check"] for a in f["agents"] if a["failed"]) or "none")
            + "; K failed: " + (", ".join(a["check"] for a in k["agents"] if a["failed"]) or "none"))
    if ratios:
        lines.append(f"  K/F mean verdict: median {statistics.median(ratios):.4f}, range {min(ratios):.4f} to {max(ratios):.4f}")
        lines.append(f"  K/F makespan: median {statistics.median(mks):.4f}, range {min(mks):.4f} to {max(mks):.4f}")
        lines.append(f"  K queue peak: median {statistics.median(qpk)}, range {min(qpk)} to {max(qpk)}")
    lines.append(f"  failed checks by check, counted pairs: F {fails['F']}; K {fails['K']}")
    lines.append(f"  failures by kind, counted sets (a signal is a negative code or 128 + N, the same rule in both arms):"
                 f" F {kinds['F']}; K {kinds['K']}")
    lines.append(f"  failures_any (CPU-timing asserts counted too), total over counted sets: K {kinds['K']['failures_any']},"
                 f" F {kinds['F']['failures_any']}")
    lines.append(f"  CPU-timing asserts (vue's six wall-clock tests, outside C1): failures K {cpu['K'][0]} in"
                 f" {cpu['K'][1]} vitest runs, F {cpu['F'][0]} in {cpu['F'][1]} vitest runs")
    lines.append(f"ATTEMPTS: {len(states)}, void {sum(bool(t.get('void')) for t in states)},"
                 f" incomplete {sum(not t.get('complete', True) for t in states)}")
    lines += [f"  {t['tag']}: {t['t0']} to {t['t1']}, exits {t.get('rcs')}" + ("" if t.get("complete", True) else ", INCOMPLETE")
              + (f", VOID: pool jobs {' '.join(t['pool_jobs'])}" if t.get("pool_seen") else "")
              + (f", VOID: leftover {t['leftover']}" if t.get("leftover") else "") for t in states]
    lines.append("VERDICTS (README.md), each at 9 of 10 pairs, alpha 0.05 / 4 = 0.0125; a claim is decided early only"
                 " when it can no longer hold (more than one pair lost) or, for C4, at the first K kill or K guard")
    reached = len(got) == PLANNED and complete == PLANNED
    names = {"C1": "K had fewer failed checks than F", "C2": "K's mean verdict <= 1.04 x F's", "C3": "K grew less swap than F"}
    for c, n in names.items():
        if lost[c] > PLANNED - NEED:
            lines.append(f"  {c} {n}: fails, decided: {lost[c]} pairs lost ({held[c]} held, {len(got)} of {PLANNED} counted)")
        elif c == "C3" and c3_missing:
            lines.append(f"  C3 {n}: not reached, {c3_missing} counted pairs lack a swap reading; no verdict")
        elif not reached:
            lines.append(f"  {c} {n}: not reached, {held[c]} held and {lost[c]} lost of {len(got)} counted pairs"
                         f" ({complete} complete); no verdict")
        else:
            pv = sign_p(held[c], PLANNED)
            lines.append(f"  {c} {n}: {held[c]} of {PLANNED} pairs (needs {NEED}); p = {pv:.4f}; {'holds' if held[c] >= NEED else 'fails'}")
    k4 = kills + kguards
    if k4:
        lines.append(f"  C4 no K check killed: fails, decided: {kills} killed or gave up, {kguards} K sets ended by the guard")
    else:
        lines.append(f"  C4 no K check killed: {'holds' if reached else 'not reached; no verdict'}")
    if lost["M"] > PLANNED - NEED:
        mv = f"fails, decided: {lost['M']} pairs missed"
    elif reached and not m_missing:
        mv = f"{held['M']} of {PLANNED} pairs (needs {NEED}); " + ("holds" if held["M"] >= NEED else "fails")
    else:
        mv = f"not reached, {held['M']} met, {lost['M']} missed, {m_missing} not reached"
    lines.append(f"  M F's set overloaded (swap +1024 MiB and 60 warn s): {mv}"
                 + ("; the run is then no evidence about overload, and C1 cannot be read as harm prevented by memory"
                    if mv.startswith("fails") or "fails" in mv else ""))
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__.splitlines()[0])
    print(main(sys.argv[1]))
