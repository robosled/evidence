# The watchdog's own CPU cost on a MacBook Air, Robosled 1.0.0

How much CPU Robosled's own process takes while it watches a command, measured on 2026-12-14 on a MacBook Air
(model Mac16,12, M4, 10 cores, macOS 27.2.1). The binary is the 1.0.0 candidate's `aarch64-apple-darwin` build (sha256
`67bc1314d13ec440a6b042f3e08d35401513c4a72b84b497b53fab9eae8f6cbe`, see the [top README](../../README.md)).

**The claim: under 1 % of one core per run, for 1, 4 and 8 concurrent runs. It holds with room: the highest
reading is 0.2370 %, under a quarter of one percent.**

| Concurrent runs | Per run, share of one core |
|---|---|
| 1 | 0.2194 % |
| 4 | 0.1054 % to 0.2370 % |
| 8 | 0.0966 % to 0.1932 % |

## How it was measured

```bash
python3 -I calibration/cost.py <bin>/robosled --seconds 120 --runs 1 4 8 --out <out>
```

- `calibration/cost.py` is the script of
  [robosled/robosled at the candidate's commit `db1b9580`](https://github.com/robosled/robosled/blob/db1b9580883e820a50bc05c462899d8b599ea4c5/calibration/cost.py),
  unchanged; `record/meta.json` records the commit.
- For each N it starts N concurrent `robosled run --restart=yes --mem 64M -- sleep 120`. It reads each `robosled` process's own
  CPU time with `ps` twice: 3 s after the last run has started its command, and 3 s before the first one ends. The
  difference over the wall time between the readings is that run's share of one core.
- `ps` reports CPU time in hundredths of a second. Over the 114 s window that is a step of about 0.009 % of a core.
- The run ended at 10:41 local time, after the [watchdog demo](../demo/). `uptime` gave load averages of 2.10, 3.01 and 13.25 before and 1.38, 1.86 and 9.18 after (`record/cost.log`).

## Files

`record/`:
- `cost.jsonl`: one line per run, with its CPU seconds, wall seconds and share of one core. 13 lines: 1, 4 and 8 runs.
- `meta.json`: the machine, the parameters, the commit and the start time.
- `cost.log`: the binary's sha256, `uptime` before and after, and each N's range. `<bin>` stands for the binary's
  directory.

The table above is each N's minimum and maximum of `cpu_s / wall_s` in `cost.jsonl`, as a percentage rounded up
at the fourth decimal. `core_share` and `cost.log` hold the same values rounded to the nearest, a digit shorter.
