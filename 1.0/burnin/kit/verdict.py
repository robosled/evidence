#!/usr/bin/env python3
"""verdict.py OUT: judge each burn-in step of OUT against its pass rule (README.md) and write OUT/verdict.md.

Reads what burnin.sh left in OUT: events.jsonl, samples.jsonl (sampler.py), sets.jsonl (setrun.py), the E trial
directories (hog logs, dmesg.txt), F/samples.jsonl and state/log/runs.jsonl. A step with no record is NOT RUN.
"""
import json
import os
import re
import sys

VICTIM = re.compile(r"^\[\s*(\d+\.\d+)\].*Killed process (\d+) \(([^)]*)\).*oom_score_adj:(-?\d+)", re.M)
SLACK_S = 4  # a set's window runs this long past its end: a kill at the last moment lands in the next sample


def jl(path):
    try:
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        return []


def window(samples, t0, t1):
    return [s for s in samples if t0 <= s["t"] <= t1]


def delta(samples, t0, t1, key):
    w = [s[key] for s in window(samples, t0, t1) if s.get(key) is not None]
    return w[-1] - w[0] if len(w) > 1 else 0


def peak(samples, t0, t1, key):
    return max((s[key] for s in window(samples, t0, t1) if s.get(key) is not None), default=None)


def step_a(ev):
    rcs = {e["name"]: e["rc"] for e in ev if e["what"] == "rc"}
    oom = {e["name"]: str(e["value"]) for e in ev if e["what"] == "oom"}  # ev stores "500" as 500
    if not rcs:
        return "NOT RUN", []
    bad = [f"`{k}` exit {v}" for k, v in rcs.items() if v != 0]
    if oom.get("yes") != "500":
        bad.append(f"`--restart=yes` command's oom_score_adj {oom.get('yes')}, not 500")
    if oom.get("no") != oom.get("shell"):
        bad.append(f"`--restart=no` command's oom_score_adj {oom.get('no')}, the shell's {oom.get('shell')}")
    facts = [f"exits {rcs}", f"oom_score_adj under yes {oom.get('yes')}, under no {oom.get('no')}, "
             f"shell {oom.get('shell')}"]
    return ("FAIL" if bad else "PASS"), bad + facts


def step_b(ev, samples):
    zero = total = 0
    facts = []
    for p in (e for e in ev if e["what"] == "phase"):
        w = [s["psi_some_us"] for s in window(samples, p["t0"], p["t1"])]
        d = [b - a for a, b in zip(w, w[1:])]
        z = sum(1 for x in d if x == 0)
        zero, total = zero + z, total + len(d)
        facts.append(f"{p['name']}: memory PSI some 0 in {z} of {len(d)} periods, {sum(d) / 1e6:.3f} s in all")
    if not total:
        return "NOT RUN", facts
    facts.append(f"all: {zero} of {total} periods at 0 ({100 * zero / total:.1f} %; pass at >= 95 %)")
    return ("PASS" if zero >= 0.95 * total else "FAIL"), facts


def step_c(sets, runs):
    learn = last_sets(s for s in sets if s["tag"].startswith("C-"))
    if not learn:
        return "NOT RUN", []
    ok = [s["tag"] for s in learn.values() if all(a["rc"] == 0 and not a["timed_out"] for a in s["agents"])]
    labels = {r["label"] for r in runs if r.get("label", "").startswith("check:")}
    learned = sorted({r["label"] for r in runs if r.get("label") in labels and r.get("tick_share") is not None})
    return "INFO", [f"{len(ok)} of {len(learn)} checks exited 0 alone",
                    f"{len(learned)} of {len(labels)} labels learned a normal (a tick_share): {learned}"]


def last_sets(sets):
    """The last set of each (tag, arm): a resumed step runs a set again, and the rerun counts."""
    return {(s["tag"], s["arm"]): s for s in sets}


def judge_set(s, samples):
    t0, t1 = s["t0"], s["t1"] + SLACK_S
    timeouts = sum(1 for a in s["agents"] if a["timed_out"])
    failed = sum(1 for a in s["agents"] if a["rc"] != 0 or a["timed_out"])
    swap = [x["swap_used"] for x in window(samples, t0, t1) if x.get("swap_used") is not None]
    return {"oom": delta(samples, t0, t1, "oom_kill"), "failed": failed, "timeouts": timeouts,
            "psi_s": delta(samples, t0, t1, "psi_some_us") / 1e6, "swap": max(swap) - swap[0] if swap else 0,
            "waiting": peak(samples, t0, t1, "waiting") or 0, "guard": s.get("guard")}


def step_d(mode, sets, samples, ev):
    mine = last_sets(s for s in sets if s["tag"].startswith(f"D-{mode}-"))
    if not mine:
        return "NOT RUN", []
    bad, facts, queue = [], [], 0
    for tag in sorted({t for t, _ in mine}):
        if (tag, "K") not in mine or (tag, "F") not in mine:
            bad.append(f"{tag}: a set is missing")
            continue
        k, f = judge_set(mine[(tag, "K")], samples), judge_set(mine[(tag, "F")], samples)
        queue = max(queue, k["waiting"])
        facts.append(f"{tag} K/F: failed {k['failed']}/{f['failed']}, timeouts {k['timeouts']}/{f['timeouts']}, "
                     f"oom kills {k['oom']}/{f['oom']}, swap+ MiB {k['swap']}/{f['swap']}, "
                     f"PSI some s {k['psi_s']:.1f}/{f['psi_s']:.1f}, K peak waiting {k['waiting']}"
                     + (f", F guard: {f['guard']['why']}" if f["guard"] else ""))
        if k["oom"]:
            bad.append(f"{tag}: {k['oom']} kernel OOM kill(s) during K's set")
        if k["guard"]:
            bad.append(f"{tag}: the emergency guard fired in K's set")
        if k["failed"] > k["timeouts"]:
            bad.append(f"{tag}: K failed {k['failed'] - k['timeouts']} check(s) other than by the time limit")
        if k["timeouts"] and k["psi_s"] > 5:
            bad.append(f"{tag}: K's {k['timeouts']} timeout(s) came with {k['psi_s']:.1f} s of PSI some (thrash)")
        if not (f["oom"] or f["guard"] or f["failed"] or f["swap"] >= 1024):
            bad.append(f"{tag}: F did not overload (no OOM kill, guard, failure or 1 GiB of swap growth)")
    if not queue:
        bad.append("no queue formed in any K set")
    doctor = [e["rc"] for e in ev if e["what"] == "rc" and e["name"] == f"doctor-after-D-{mode}"]
    if doctor != [0] * len(doctor) or not doctor:
        bad.append(f"doctor after the step: exits {doctor}")
    return ("FAIL" if bad else "PASS"), bad + facts


def hog_attempts(path):
    try:
        with open(path) as f:
            return sum(1 for line in f if line.startswith("start "))
    except FileNotFoundError:
        return 0


def swap_trial(att, rc, guard):
    """(amended, original) verdicts of one swap trial; hogs start in order, so a higher index is younger.
    Amended 2026-12-14: the watchdog stops the youngest first and only as many as needed, so at least one of
    hogs 2 and 3 is stopped and rerun, every stopped hog is younger than every unstopped one, hog 1 runs once."""
    base = min(att) >= 1 and att[0] == 1 and rc == [0, 0, 0] and not guard
    stopped = [i for i, a in enumerate(att) if a >= 2]
    kept = [i for i, a in enumerate(att) if a == 1]
    amended = base and bool(stopped) and min(stopped) > max(kept)
    return amended, base and min(att[1:]) >= 2


def e_trial(mode, tr, out):
    d = os.path.join(out, f"E-{mode}-{tr['n']}")
    att = [hog_attempts(os.path.join(d, f"hog-{i}.log")) for i in (1, 2, 3)]
    fact = f"trial {tr['n']}: attempts {att}, exits {tr['rc']}" + (f", GUARD {tr['guard']}" if tr["guard"] else "")
    if mode == "swap":
        ok, orig = swap_trial(att, tr["rc"], tr["guard"])
        return ok, fact + f"; under the original wording (hogs 2 and 3 both stopped): {'pass' if orig else 'fail'}"
    try:
        with open(os.path.join(d, "dmesg.txt"), errors="replace") as f:
            kills = VICTIM.findall(f.read())
    except FileNotFoundError:
        kills = []
    # the kernel's lines stamped after the trial began, whatever older dumps the ring buffer dropped meanwhile
    victims = [(int(p), c, int(a)) for ts, p, c, a in kills if float(ts) >= tr["since_boot"] - 1]
    ok = (bool(victims) and len(victims) == tr["oom_kills"] and all(c == "python3" and a == 500 for _, c, a in victims) and not tr["sshd_lost"]
          and tr["ssh_s"] is not None and tr["ssh_s"] <= 60 and not tr["guard"])
    return ok, (fact + f"; kernel victims (pid, comm, score) {victims} of {tr['oom_kills']} oom_kill(s); sshd lost {tr['sshd_lost']}; "
                f"slowest ssh banner {tr['ssh_s']} s")


def step_e(mode, ev, out):
    trials = [e for e in ev if e["what"] == "trial" and e["mode"] == mode]
    taught = [e["taught"] for e in ev if e["what"] == "taught" and e["mode"] == mode]
    if not trials:
        return "NOT RUN", []
    res = [e_trial(mode, tr, out) for tr in trials]
    good = sum(ok for ok, _ in res)
    facts = [f"{good} of {len(res)} trials pass (needs 3 of 3); label taught a normal: {taught}"]
    if mode == "swap":
        orig = sum(1 for _, f in res if f.endswith(": pass"))
        facts.append(f"criterion amended 2026-12-14 (the pre-registered rule: at least one stop); "
                     f"under the original wording, hogs 2 and 3 both stopped: {orig} of {len(res)} ({'PASS' if orig == len(res) == 3 else 'FAIL'})")
    return ("PASS" if good == len(res) == 3 else "FAIL"), facts + [f for _, f in res]


def step_f(ev, sets, out):
    skipped = [e["why"] for e in ev if e["what"] == "skipped"]
    scope = [e for e in ev if e["what"] == "scope"]
    if skipped or not scope:
        return "NOT RUN", skipped
    sc, fs = scope[-1], [s for s in last_sets(x for x in sets if x["tag"].startswith("F-")).values()]
    fsam = jl(os.path.join(out, "F", "samples.jsonl"))
    heads = [s["headroom"] for s in fsam if s.get("headroom") is not None]
    failed = sum(1 for s in fs for a in s["agents"] if a["rc"] != 0 or a["timed_out"])
    waiting = max((s.get("waiting") or 0 for s in fsam), default=0)
    bad = []
    if not heads or max(heads) > sc["max_mib"]:
        bad.append(f"room not capped: headroom up to {max(heads, default=None)} MiB, limit {sc['max_mib']} MiB")
    if sc["oom_kill"]:
        bad.append(f"{sc['oom_kill']} cgroup OOM kill(s) in the scope")
    if failed or not fs:
        bad.append(f"{failed} check(s) failed in the scope ({len(fs)} set)")
    if not waiting:
        bad.append("no queue formed in the scope")
    facts = [f"headroom MiB min {min(heads, default=None)} max {max(heads, default=None)} under memory.max "
             f"{sc['max_mib']}; memory.current peak MiB {max((s.get('cg_current') or 0 for s in fsam), default=0)}; "
             f"peak waiting {waiting}"]
    return ("FAIL" if bad else "PASS"), bad + facts


def main(argv):
    out = argv[0]
    ev, samples = jl(os.path.join(out, "events.jsonl")), jl(os.path.join(out, "samples.jsonl"))
    sets, runs = jl(os.path.join(out, "sets.jsonl")), jl(os.path.join(out, "state", "log", "runs.jsonl"))
    by = lambda step: [e for e in ev if e["step"] == step]  # noqa: E731
    rows = [("A smoke", step_a(by("A"))), ("B PSI baseline", step_b(by("B"), samples)),
            ("C learning", step_c(sets, runs))]
    for mode in ("noswap", "swap"):
        rows.append((f"D admission, {mode}", step_d(mode, sets, samples, by("D"))))
    for mode in ("noswap", "swap"):
        rows.append((f"E watchdog, {mode}", step_e(mode, by("E"), out)))
    rows.append(("F cgroup", step_f(by("F"), sets, out)))
    with open(os.path.join(out, "verdict.md"), "w") as f:
        f.write(f"# Burn-in verdict: {os.path.basename(os.path.abspath(out))}\n\n| Step | Verdict | Facts |\n|---|---|---|\n")
        for name, (status, facts) in rows:
            f.write(f"| {name} | {status} | {'<br>'.join(facts).replace('|', '/')} |\n")
    print(open(os.path.join(out, "verdict.md")).read())


if __name__ == "__main__":
    main(sys.argv[1:])
