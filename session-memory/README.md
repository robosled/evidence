# The memory of one coding agent session on a Mac

How much memory a Claude Code session and a Codex session take by themselves, without the tests, builds and other
commands they run. Measured on 2026-12-25 on a MacBook Pro (model Mac16,7, M4 Pro, 14 cores, 48 GB, macOS 27.3).
Robosled is not part of this measurement.

This is an exploratory measurement on one person's machine. There was no hypothesis and no criterion fixed
beforehand. The figures are medians and ranges of what was seen.

## Claude Code, 30 real sessions in the Claude desktop app

| Per session | Median | Range |
|---|---|---|
| The `claude` process alone | 153 MiB | 136 to 335 MiB |
| With its MCP servers and small helpers | 480 MiB | 150 to 681 MiB |
| One MCP server | 116 MiB | 108 to 126 MiB |

- **The MCP servers are most of it.** Every session starts its own copies. One session had none (150 MiB in all), 15
  had two (median 402 MiB) and 14 had three (median 518 MiB). No language server ran in any session.
- **Older sessions were larger,** the process alone: median 145 MiB under an hour (16 sessions), 173 MiB from an hour
  to a day (9), 286 MiB over a day (5, from 152 to 335 MiB). Different sessions are compared here; none was
  followed for days.
- **Idle and at work were about the same.** 14 sessions were seen both ways; the process was a median of 4 MiB larger
  at work (from 11 MiB smaller to 18 MiB larger). "At work" is 1 % of a core or more over the minute. That was 24 of
  the 218 rows.
- **The desktop app itself comes once, on top:** median 3471 MiB, from 3278 to 4178 MiB. It had been open for four days
  with 17 to 20 sessions running, so this is not the size of a freshly started app.

## Clean sessions, started for this measurement

Each got the same short reading task on a clone of a tiny public repository
([`jonschlinkert/is-number`](https://github.com/jonschlinkert/is-number)). Claude Code and `codex exec`
ran without the user's configuration, so without its MCP servers. The Codex server ran with it, and its helpers may
include MCP servers.

| Session | State | Agent's process | Its helpers |
|---|---|---|---|
| Claude Code, `claude -p`, 3 sessions | at work | 63 to 65 MiB | none |
| | idle after the task | 65 to 67 MiB | at most 2.5 MiB |
| Codex, `codex exec`, 3 sessions | at work | 420 to 426 MiB | median 74 MiB |
| One Codex server, 1 session | at work | median 514 MiB, at most 515 MiB | median 91 MiB |
| | idle after the task | median 140 MiB | median 78 MiB |
| The same Codex server, 3 sessions | at work | median 179 MiB, at most 476 MiB | median 111 MiB |
| | idle after the task | median 172 MiB | median 111 MiB |

- The rows of three sessions give the range of the three sessions' medians. The rows of the server give its readings.
- **Codex is large while it works and gives memory back when it is idle.** Why the working process is that large was
  not found out.
- "One Codex server" is `codex app-server`, the server process that holds the sessions. Several sessions share it.

## How it was measured

- **The figure is the physical footprint** of a process (`ri_phys_footprint` from `proc_pid_rusage`, close to what
  `footprint` and Activity Monitor show). It includes compressed and swapped memory. `rss` leaves those out and
  counts shared pages once per process: on the same rows it runs from 37 to 943 MiB.
- **A session** is the agent's process, the MCP servers and language servers it started and its other small helpers.
  Shells the agent opened, and everything below them, are left out and kept in a column of their own.
- **Real sessions:** `sample.py` read every session once in ten seconds for a minute, every five minutes, 12 rounds
  in 56 minutes. A row is the median of the minute. A session counts once, by the median of its rows; it was seen in
  2 to 12 rounds. One of the 30 is the session that did the measuring.
- **Clean sessions:** `clean.py` (Claude Code restricted to its reading tools, with the model Haiku; Codex in its
  read-only sandbox, user configuration ignored) and `codex_server.py`.
- **Versions:** Claude Code 2.1.354, desktop app 19.39161.7, Codex CLI 0.177.1. A session open for days may have
  been started by an earlier version of Claude Code.
- The machine was in ordinary use, with other work running and about 10 GB of swap in use at the start.

## What it does not show

- **A typical setup.** All the real sessions belong to one person, and share that person's MCP servers. Two or three of
  other kinds can cost more or less.
- **Interactive sessions in a terminal.** The clean sessions ran without the terminal interface.
- **Real Codex sessions.** There were none to measure. The Codex rows are three short runs and one server on a tiny
  repository. They used an existing Codex folder with its history and plugins, so a fresh install may differ.
- **Large tasks.** The clean sessions read a handful of files. Long work on a large repository was not tried.
- **How many sessions fit in a given amount of RAM.** That also depends on the commands they run, the desktop app and
  everything else that is open. It was not tested.

## Files

- `record/sessions.csv`: 279 rows of the real sessions and the two desktop apps, one per session and round. The sizes
  are in MiB. `excluded_commands_mib` is what the agent's own commands took, `cpu_pct` the share of one core. The
  file also has rows of the Codex processes the ChatGPT app keeps, and one reading of a Codex terminal session
  40 seconds after its start. Neither is used above.
- `record/clean.csv`: 367 readings of the clean sessions. Readings under 20 MiB, taken while a process was starting,
  are not used.
- `record/codex-server.csv`: 169 readings of the Codex server.
- `sample.py`, `clean.py`, `codex_server.py`: the scripts that made them. `summary.py` computes the figures above.

In the records, sessions have numbers instead of names. No project, path, title or command was recorded. The scripts
write clock times, and `sample.py` also a label for the machine. A separate step, which is not in this directory,
turned the clock times into seconds from each file's first row and removed the machine's label; it changed nothing
else.

```bash
python3 session-memory/summary.py
```
