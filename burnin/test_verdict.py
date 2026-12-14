#!/usr/bin/env python3
"""Tests of verdict.py on synthetic records: python3 -I test_verdict.py"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verdict  # noqa: E402

KILL = ("[{t}] Out of memory: Killed process {pid} ({comm}) total-vm:6400000kB, anon-rss:6200000kB, "
        "file-rss:0kB, shmem-rss:0kB, UID:1000 pgtables:12400kB oom_score_adj:{adj}\n")


def samples(n, bumps=(), oom_at=None):
    """n samples 2 s apart from t=0; psi some grows at the indexes in bumps, oom_kill at oom_at."""
    out, psi, oom = [], 0, 0
    for i in range(n):
        psi += 1000 if i in bumps else 0
        oom += 1 if i == oom_at else 0
        out.append({"t": 2.0 * i, "psi_some_us": psi, "oom_kill": oom, "swap_used": 0, "waiting": 3})
    return out


def agents(n, rc=0):
    return [{"check": "tsc-vscode", "rc": rc, "timed_out": False} for _ in range(n)]


class Verdict(unittest.TestCase):
    def test_psi_baseline_pass_at_95_percent(self):
        ev = [{"step": "B", "what": "phase", "name": "idle", "t0": 0, "t1": 200}]
        status, _ = verdict.step_b(ev, samples(101, bumps={10, 20, 30, 40, 50}))  # 95 of 100 periods at 0
        self.assertEqual(status, "PASS")
        status, _ = verdict.step_b(ev, samples(101, bumps={10, 20, 30, 40, 50, 60}))  # 94 of 100
        self.assertEqual(status, "FAIL")

    def test_swapless_victim_must_be_score_500(self):
        with tempfile.TemporaryDirectory() as out:
            d = os.path.join(out, "E-noswap-1")
            os.makedirs(d)
            for i in (1, 2, 3):
                with open(os.path.join(d, f"hog-{i}.log"), "w") as f:
                    f.write("start 100 0\n")
            ev = [{"step": "E", "what": "trial", "mode": "noswap", "n": 1, "rc": [0, 137, 0],
                   "sshd_lost": [], "ssh_s": 0.4, "guard": None}]
            with open(os.path.join(d, "dmesg.txt"), "w") as f:
                f.write(KILL.format(t="91.2", pid=4242, comm="python3", adj=500))
            self.assertTrue(verdict.e_trial("noswap", ev[0], out)[0])
            with open(os.path.join(d, "dmesg.txt"), "w") as f:
                f.write(KILL.format(t="91.2", pid=812, comm="sshd", adj=0))
            self.assertFalse(verdict.e_trial("noswap", ev[0], out)[0])
            with open(os.path.join(d, "dmesg.txt"), "w") as f:
                f.write("")  # no kill at all: the load never reached the kernel's killer
            self.assertFalse(verdict.e_trial("noswap", ev[0], out)[0])

    def test_admission_arm_fails_on_oom_kill_delta(self):
        def run(oom_at):
            sets = [{"tag": "D-noswap-pair-1", "arm": "K", "t0": 0, "t1": 100, "guard": None, "agents": agents(8)},
                    {"tag": "D-noswap-pair-1", "arm": "F", "t0": 110, "t1": 190, "guard": None,
                     "agents": agents(8, rc=137)}]
            ev = [{"step": "D", "what": "rc", "name": "doctor-after-D-noswap", "rc": 0}]
            return verdict.step_d("noswap", sets, samples(100, oom_at=oom_at), ev)[0]
        self.assertEqual(run(None), "PASS")
        self.assertEqual(run(20), "FAIL")  # t=40, inside K's set
        self.assertEqual(run(70), "PASS")  # t=140, inside F's set: F's kill proves the load

    def test_end_to_end_writes_verdict_md(self):
        with tempfile.TemporaryDirectory() as out:
            with open(os.path.join(out, "events.jsonl"), "w") as f:
                for e in ({"step": "A", "what": "rc", "name": "version", "rc": 0},
                          {"step": "A", "what": "oom", "name": "yes", "value": "500"},
                          {"step": "A", "what": "oom", "name": "no", "value": "0"},
                          {"step": "A", "what": "oom", "name": "shell", "value": "0"},
                          {"step": "F", "what": "skipped", "why": "no sudo"}):
                    f.write(json.dumps(e) + "\n")
            verdict.main([out])
            text = open(os.path.join(out, "verdict.md")).read()
            self.assertIn("| A smoke | PASS |", text)
            self.assertIn("| F cgroup | NOT RUN |", text)


if __name__ == "__main__":
    unittest.main()
