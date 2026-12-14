# The watchdog demo on a MacBook Air, Robosled 1.0.0

Three programs under one label each grow to 6 GiB on a 16 GiB MacBook Air, 1 s apart, under the 1.0.0 candidate
(binary sha256 `67bc1314d13ec440a6b042f3e08d35401513c4a72b84b497b53fab9eae8f6cbe`, see the [top README](../../README.md)). The label was first taught a run of about
270 MiB. The demo asks whether Robosled's watchdog stops the youngest of them, reruns each stopped one once memory
is calm, and leaves the oldest alone, so that all three finish. It ran three times on 2026-12-14, right after the
[16-agent run](../air-16/).

**Result: D holds, 3 of 3 demos pass.**

## The claim

**D.** A demo passes when:
- the harness's safety guard never fired;
- the watchdog stopped at least one hog;
- hog 1, the oldest, was never stopped;
- no hog gave up;
- every hog exited 0, so every stopped hog was rerun to its end.

D holds when all 3 demos pass. The claim and the scripts in `harness/` were fixed and committed, in a private
repository, before the first demo. `harness/criteria.py` judges it. The [Linux burn-in](../burnin/)'s amended E
rule follows this one.

## What runs

- **The demo.** `harness/run.sh` runs three demos, each after a 90 s rest. Each demo works like this:
  - `harness/demo.py` runs the demo of the evidence harness `harness/air-v04/run.py`.
  - A teaching run of `hogenv.py` gives the label `demo-hog` its normal. It ran 30 s and peaked at 275,792 KiB in
    demo 1 (`record/d1/demo/demo.json`, `taught`).
  - Then three hogs start 1 s apart, each `robosled run --restart=yes --label demo-hog`. Each grows to 6 GiB and
    holds it for 90 s.
- **Robosled's settings.** The harness writes each demo's `config.toml` (`run.py`'s `make_state`) with two keys:
  - `[telemetry] enabled = true`, which has Robosled record each run's wait and a sample of the machine;
  - `[watch] sample_log = true`, a key of an earlier release that 1.0 ignores.

  Nothing else is configured: the watchdog's mode and every other setting are 1.0's defaults. The files are in
  `record/d*/demo/state/` and `record/d*/state/`.
- **Docker Desktop stays up.** The harness stops Docker Desktop before a demo. `demo.py` replaces that one function
  with a check that the VM is up, so the demo runs on the same machine state as the 16-agent run.
- **The rename.** The harness predates Robosled's name, so `demo.py` also swaps three strings for Robosled's: its
  state variable and the two stderr prefixes it counts.

## The machine

The MacBook Air of the 16-agent run: model Mac16,12, M4, 10 cores, 16 GiB, macOS 27.2.1, on AC power, with Docker
Desktop up. The demos began at 09:14:09 UTC, 64 s after the 16-agent run ended, with load averages 24.97, 64.42 and
52.59 (`record/run.log`). They ended at 09:34:45 UTC, with Docker's settings the same as at the start.

## Verdict

From `record/criteria.txt`:

| Demo | Guard | Stops | Hog 1 | Hog 2 | Hog 3 | At warn (s) | Swap growth (MiB) | End (s) |
|---|---|---|---|---|---|---|---|---|
| 1 | none | 2 | exit 0, never stopped | exit 0, stopped once, rerun once | exit 0, stopped once, rerun once | 21 | 3263 | 275.1 |
| 2 | none | 2 | exit 0, never stopped | exit 0, stopped once, rerun once | exit 0, stopped once, rerun once | 27 | 2778 | 257.1 |
| 3 | none | 2 | exit 0, never stopped | exit 0, stopped once, rerun once | exit 0, stopped once, rerun once | 21 | 2963 | 257.1 |

No hog gave up. Each stopped hog's `hog-N.err` holds Robosled's messages: which command it stopped and why, and its wait
to run again.

## Files

- `harness/`: `run.sh`, `demo.py` and `criteria.py`. `record/run.log`'s second line gives the first 16 hex digits
  of each one's sha256. `demo.py` and `criteria.py` are byte for byte as they ran. `run.sh` differs in one line: the
  harness checkout's path, which named a private directory, is now `$HOME/Dev/robosled`. `run.sh` reads K's sha256
  from a candidate record, a file not published here; its value is in the top README.
- `harness/air-v04/`: `run.py` and `hogenv.py`, the evidence harness at commit `5e0d42d`. That commit is on a branch
  of the Robosled repository that was never pushed, and `run.sh` refuses a checkout at any other commit.
  **The published `run.py` is not the file that ran: it differs from it in four lines.** Each is listed here with
  its published text; where the original text is withheld, it is described instead.
  - Line 947, in `make_state`, which the demo calls: a trailing comment named a private run number and is now
    `# waiting reasons`. The code on the line is the same.
  - Line 1007, `AGENT_MARKERS = ("CODEX_SANDBOX", "CODEX_THREAD_ID",`: the original listed two more environment
    variables first, the ones a coding agent sets in the commands it runs. The demo reads `AGENT_MARKERS` to fill
    `agent_env` in each demo's `meta.jsonl`: the markers set in its environment. All three records have
    `"agent_env": []`, so none of the original markers was set, and the published file writes the same value.
  - Line 1907, `GATE = "~/.local/bin/gate"`: the original named a private tool's path.
  - Line 1915, the label `check:gotest`: the original named that tool's label.

  Lines 1907 and 1915 are in `run_flakes`, which only the harness's `flakes` command runs; the demo does not.
  `hogenv.py` is unchanged.

- `record/`: the demos' output, under these placeholders:
  - `<repo>` is the harness checkout;
  - `<stand>` is the directory of the checks' repositories;
  - `<bin>` is the binary's directory;
  - `<out>` is the output directory.

  macOS's AppleDouble files are left out. `d1/` to `d3/` hold one demo each: `demo/demo.json`, each hog's output
  and Robosled's messages, and K's state.

To recompute the verdict:

```bash
cp -R 1.0/demo/record /tmp/demo && python3 1.0/demo/harness/criteria.py /tmp/demo 3
```

It prints `record/criteria.txt` byte for byte.
