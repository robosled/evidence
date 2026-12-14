#!/usr/bin/env python3
"""Acceptance run of the memory guard: four agents' gates at once, unwrapped (F), under
`coreslot run` (K), under the old release (O) or under a rival (S, H, T, D), in ABBA pairs, plus a watchdog demo.

  run.py [--dry] [--smoke] --coreslot BIN [--coreslot-old BIN] [--headroom DIR] [--turnstile DIR]
         --stand DIR --out DIR learn [--runs N] [--arm K|O|H|T|D]
  run.py ... [--mix full|light] [--stagger-s S] [--need-scale X] set F|K|O|S|H|T|D [--slots N] [--order A3,..] --tag TAG
  run.py ... [--newcomer GATE@S].. [--outside GIB:SECONDS@S].. set|pairs ...
  run.py ... --docker-up --sockprobe BIN [--containers N:MIB:SLEEP_S@GAP_S] [--fill-vm] set|pairs ...
  run.py ... [--mix full|light] [--stagger-s S] [--need-scale X] pairs [--first N] [--last N] [--vs F|S|H|T|D|O] [--slots N]
             [--prefix P] [--orders "A1,A2,..;.."]
  run.py ... tune
  run.py ... demo-teach [--arm K|O|H|T] [--hogs SPEC] [--runs N]
  run.py ... demo [--arm K|O|H|T] [--hogs N|GIB:S[@START],..] [--from-taught DIR] [--hog-gib G] [--hog-s S] [--cap-s S]
  run.py ... vm up|fresh|down
  run.py ... flakes --tree DIR --tests REGEX --count N --bound-s S --log FILE
  run.py ... scrub

The arms: F runs each command bare; K under `coreslot run --label L --`; O the same under the old
release (--coreslot-old, its own OUT/state-o); S behind sem.py's N-slot
FIFO semaphore; H under headroom (`headroom run --label L --`, HEADROOM_HOME=OUT/state-h); T under
Turnstile (`turnstile run --class test|compile --`, TURNSTILE_HOME=OUT/state-t); D in a Linux
container (`docker run --rm --memory=<G>g`, G 1.25 x the gate's largest container peak in learn
--arm D, in whole GiB). A2 type-checks in vscode-2, a worktree of the same commit. Each H or T set
(and its learn or demo) starts the rival's daemon in that state directory and stops its process
group after, then copies the rival's own records, scrubbed, into the set; it refuses to start while
another daemon of the rival runs. Each arm runs in its own method's machine state: before every D
set run.py restarts Docker Desktop (a fresh VM) and waits for `docker info`, before any other set,
learn or demo it stops it and waits until the VM's process is gone, then the cooldown; a set
refuses when the VM did not reach that state. With --docker-up the VM stays up for every arm's set
instead (it is started if it is down, never restarted), each set records the VM process's footprint
and resident size at its start and end and coreslot's free reading at its start (read with
--sockprobe, the arm's coreslot, K's for F). --containers N:MIB:SLEEP_S@GAP_S adds N containers to
the set, 2 s (GAP_S) apart from its start, each under the arm's wrapper with the label
ctr:hog-TAG-ARM, new for each set; each writes MIB of /dev/urandom to its tmpfs and sleeps; the
set's `containers` list has each one's start, end, exit, waited and ran seconds. --fill-vm, before
the cooldown of each set, fills the VM to its ceiling less 512 MiB and lets that container end.
vm brings the VM up, up on a fresh start, or down, and exits; flakes runs a Go test command under
the machine's gate beside a CPU load, bounded, and logs what passed. --need-scale X pins, for each
K set, each label's need to X times what coreslot learned for it (OUT/state/needs.toml, removed
after the set), so that admission lets in more than fits and the watchdog has to act.

learn runs each gate alone --runs times (default 3) under coreslot, so that the run's own state
directory (OUT/state) learns each label's need and normal share, or with --arm H|T under that
rival, in its own state directory, max(3, the rival's own threshold) times (learn-h.jsonl,
learn-t.jsonl), or with --arm D in its container with its memory.peak (learn-d.jsonl); its exits
are the false-failure baseline. scrub names this machine's paths in every text file of OUT. A set starts the four agents at once after a cooldown (memory pressure
normal and swap used steady for 5 s, at least --cool-min-s, at most --cool-max-s) and samples the
pressure level and swap used every second. pairs runs PREFIXpair-FIRST..LAST in ABBA order (odd
pairs the other arm first); the prefix defaults to the --vs arm's (sem- for S with one slot,
sN- with N, hr-, ts-, dk-; light- in front with --mix light). demo teaches the label demo-hog a
small need with a short hog under the --arm guard, then starts --hogs hogs (N of --hog-gib for
--hog-s, or one GIB:S each) under it; it stops them all when swap used grows 6 GiB or after
--cap-s. A set's danger scenarios: --newcomer GATE@START_S (K and O) adds an agent under a label
never seen, --outside GIB:SECONDS@START_S an unmanaged hog stopped at the set's end; its tag carries
low-, new-, out- for --need-scale, --newcomer, --outside, and in front of the arm's prefix ctr- for
--containers, vm- for --fill-vm, or reg- for neither. demo-teach teaches each label of --hogs N small runs into OUT/taught-ARM/, which demo
--from-taught copies into its fresh state instead of teaching. --dry prints what would run and starts nothing; --smoke swaps the gates for trivial ones,
and skips the stand's pin check. Every process started is
recorded in OUT/live.json and stopped by its process group at exit, INT, TERM or HUP; a run
refuses to start while one of them is still alive.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PINS = {"vscode": "d956e8a6ac5d904486557eea07e1d6bd62a4d36f",
        "fastapi": "44cc7420b798b70b406516f5f0abf039f99edbe3",
        "sqlalchemy": "4fbf72c07f5bebcabb02e35ee8b742a217ac649d"}
# Each checkout of the stand and its pin. A2 runs the type check in vscode-2, a git worktree of the
# same commit (its node_modules a link to vscode's): two agents work in two trees, and a rival that
# joins the same command on the same tree (Turnstile) would otherwise merge their runs.
CHECKOUTS = {"vscode": PINS["vscode"], "vscode-2": PINS["vscode"], "fastapi": PINS["fastapi"],
             "sqlalchemy": PINS["sqlalchemy"]}
AGENTS = {"A1": ["vscode-typecheck"], "A2": ["vscode-typecheck"],
          "A3": ["fastapi-ruff", "fastapi-tests"], "A4": ["sqlalchemy-orm"]}
LIGHT = ("A3", "A4")  # --mix light: the two agents that fit in the memory free together
PYTEST = [".venv/bin/python", "-m", "pytest", "-q", "-rfE", "-p", "no:cacheprovider", "-n", "auto"]
SWAP_STOP_MIB = 6144


def gates(stand, smoke, agent=None):
    """gate -> (cwd, argv): the stand's commands (A2's type check in vscode-2), or with --smoke
    trivial ones in the stand dir."""
    if smoke:
        alloc = "import time; b = bytearray({} << 20); time.sleep({})"
        py = [sys.executable, "-I", "-c"]
        return {"vscode-typecheck": (stand, py + [alloc.format(200, 4)]),
                "fastapi-ruff": (stand, ["sleep", "1"]),
                "fastapi-tests": (stand, py + [alloc.format(100, 3)]),
                "sqlalchemy-orm": (stand, py + [alloc.format(150, 3)])}
    j = os.path.join
    vscode = "vscode-2" if agent == "A2" else "vscode"
    return {"vscode-typecheck": (j(stand, vscode), ["npm", "run", "--silent", "typecheck-client"]),
            "fastapi-ruff": (j(stand, "fastapi"), [".venv/bin/ruff", "check", "fastapi", "tests"]),
            "fastapi-tests": (j(stand, "fastapi"), PYTEST + ["--dist", "loadgroup"]),
            "sqlalchemy-orm": (j(stand, "sqlalchemy"), PYTEST + ["test/orm"])}


def label(gate, smoke):
    return ("smoke:" if smoke else "air:") + gate


CORESLOT_RESTART = {}  # coreslot binary -> whether its `run` takes --restart (detected once per binary, in main)
CORESLOTS = ("K", "O")  # the arms under a coreslot binary: K the build under test, O the old release


def restart_supported(help_text):
    """Whether `coreslot run --help` offers --restart."""
    return re.search(r"--restart\b", help_text or "") is not None


def detect_restart(coreslot):
    try:
        r = subprocess.run([coreslot, "run", "--help"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return restart_supported(r.stdout + r.stderr)


def wrap(coreslot, lab, argv, restart=None):
    """`coreslot run --label L -- argv`, with --restart=yes when this coreslot takes it."""
    restart = CORESLOT_RESTART.get(coreslot, False) if restart is None else restart
    return [coreslot, "run"] + (["--restart=yes"] if restart else []) + ["--label", lab, "--"] + argv


def agents(mix):
    return {n: c for n, c in AGENTS.items() if mix == "full" or n in LIGHT}


def abba(first, last, other="F", prefix=""):
    """[(tag, arm)] of pairs first..last: odd pairs run `other` first, even pairs K first."""
    return [(f"{prefix}pair-{i}", arm) for i in range(first, last + 1)
            for arm in ((other, "K") if i % 2 else ("K", other))]


def sem_argv(lockdir, slots, argv):
    return [sys.executable, "-I", os.path.join(HERE, "sem.py"), "--fifo", lockdir, str(slots), "--"] + argv


# --- the rivals ------------------------------------------------------------------------------

# Turnstile's class per gate: its tests are `test`, the type check and the lint `compile`.
TS_CLASS = {"vscode-typecheck": "compile", "fastapi-ruff": "compile", "fastapi-tests": "test",
            "sqlalchemy-orm": "test"}
RIVAL_HOME = {"H": "state-h", "T": "state-t"}
# A line a rival prints when it let a command through without gating it: such a gate is recorded
# with it, since its set did not measure the rival.
FALLBACK = {"H": re.compile(r"^.*(?:running directly|not a heavy command; it runs immediately).*$", re.M),
            "T": re.compile(r"^.*(?:\bungated\b|\bpass(?:es|ed)?[ -]through\b|\bpassthrough\b).*$", re.M | re.I)}
# What a guard tells a command it holds: queued, started, paused or frozen, resumed, killed, restarted,
# joined to another run. The demo and the sets keep these lines of each command's stderr.
GUARD_LINE = re.compile(r"queued|starting after|paus|resum|froze|frozen|freez|thaw|kill|requeue|retry|gave up"
                        r"|joined|replac|ungated|running directly|not a heavy command", re.I)
# How many successful runs a rival needs before it uses a workload's own history, from its own text;
# learn --arm X runs max(3, it) alone runs of each gate.
RIVAL_LEARN = {
    "H": (1, "headroom 0.4.14: an estimate is 'p90 of this workload's measured past peaks, used from its"
             " first successful measured run' (headroom's own explanation; its UI's samples_required is 1)"),
    "T": (1, "Turnstile 0.10.0: runaway at 3x a command's high-water peak, '75% before there's history'"
             " (one finished run is history)"),
    "D": (1, "the D arm's --memory: 1.25 x the largest container memory.peak of the alone runs")}
HOGENV = os.path.join(HERE, "hogenv.py")
# The pairs' tag prefix of each arm a pair sets against K (S takes sem- with one slot, sN- with N).
PREFIX = {"F": "", "H": "hr-", "T": "ts-", "D": "dk-", "O": "old-"}


def coreslot_bin(a, arm):
    return a.coreslot_old if arm == "O" else a.coreslot


def coreslot_state(a, arm, base=None):
    """K's state directory (OUT/state, as the earlier runs) or O's (OUT/state-o): each binary learns
    in its own."""
    return os.path.join(base or a.out, "state-o" if arm == "O" else "state")


def hr_argv(bindir, lab, argv):
    return [os.path.join(bindir, "headroom"), "run", "--label", lab, "--"] + argv


def ts_argv(bindir, cls, argv):
    return [os.path.join(bindir, "turnstile"), "run", "--class", cls, "--"] + argv


def heavy(argv, launcher):
    """argv with this interpreter started as `launcher` (a link named pytest): headroom queues a
    command by its name and runs a plain `python3` at once, so the smoke gates and the demo's hogs,
    which stand for test suites, go through it under the name of one."""
    return [launcher] + argv[1:] if argv and argv[0] == sys.executable else argv


def rival_env(arm, home, base):
    """base without any HEADROOM_ or TURNSTILE_ setting (TURNSTILE_DISABLE, the test overrides of
    memory readings), with the rival's state directory set."""
    env = {k: v for k, v in base.items() if not k.startswith(("HEADROOM_", "TURNSTILE_"))}
    if arm == "H":
        env["HEADROOM_HOME"] = home
    elif arm == "T":
        env.update(TURNSTILE_HOME=home, TURNSTILE_CONFIG_DIR=os.path.join(home, "config"))
    return env


def daemon_argv(arm, bindir):
    return {"H": [os.path.join(bindir, "headroomd"), "--headless"],
            "T": [os.path.join(bindir, "turnstile"), "daemon"]}[arm]


def rival_daemons(ps_text, arm):
    """{pid: command} of the rival's daemons running, from `ps -axo pid=,command=` (or with ppid
    and pgid): headroomd or the Headroom app for H, `turnstile daemon` or turnstiled for T."""
    out = {}
    for line in ps_text.splitlines():
        f = line.split()
        if not f or not f[0].isdigit():
            continue
        cmd = f[1:]
        while cmd and cmd[0].isdigit():  # ppid and pgid: the command follows
            cmd = cmd[1:]
        if not cmd:
            continue
        exe, rest = os.path.basename(cmd[0]), cmd[1:]
        if (arm == "H" and exe in ("headroomd", "Headroom")) or \
           (arm == "T" and (exe == "turnstiled" or (exe == "turnstile" and rest[:1] == ["daemon"]))):
            out[int(f[0])] = " ".join(cmd)
    return out


def fallback_line(arm, err):
    m = FALLBACK[arm].search(err) if arm in FALLBACK else None
    return m.group(0).strip() if m else None


# The scenario markers of a tag, after the arm's prefix, in this order: low- (--need-scale), new-
# (--newcomer), out- (--outside). A tag names the scenarios its set ran, and only those.
SCENARIOS = ("low-", "new-", "out-")
TAG = re.compile(r"(light-)?(ctr-|vm-|reg-)?(sem-|s(\d+)-|hr-|ts-|dk-|old-)?((?:low-)?(?:new-)?(?:out-)?)(?:r\d+-)?(pilot|pair-\d+)|tune-S\d+")  # rN-: a pair run again


def scenarios_of(need_scale=None, newcomers=(), outside=()):
    return "".join(m for m, on in zip(SCENARIOS, (need_scale, newcomers, outside)) if on)


def tag_problem(tag, arm, mix, slots=None, scenarios="", part=""):
    """Why tag does not fit a set of arm in mix, or None. A pair's tag names the arm set against K:
    none for F, sem- for S with one slot and sN- with N slots, hr- H, ts- T, dk- D, old- O; light- in
    front with --mix light, and only then; before the arm's prefix the set's part (ctr- with
    --containers, vm- with --fill-vm, reg- or none with neither); then the scenario markers the set
    runs (low-, new-, out-); tune-SN is an S set of the second run's tuning."""
    m = TAG.fullmatch(tag)
    if not m:
        return f"tag {tag}: want [light-][ctr-|vm-|reg-][sem-|sN-|hr-|ts-|dk-|old-][low-][new-][out-][rN-]pilot or ...pair-N, or tune-SN"
    if tag.startswith("light-") != (mix == "light"):
        return f"tag {tag}: a light- tag goes with --mix light, and only it"
    if tag.startswith("tune-"):
        if scenarios:
            return f"tag {tag}: a tune- set runs no scenario"
        return None if arm == "S" else f"tag {tag}: a tune- tag is an S set's"
    if (m.group(2) or "") != part and not (m.group(2) == "reg-" and not part):
        return (f"tag {tag}: its set's part is {part or 'neither --containers nor --fill-vm'}, so its"
                f" marker is {part or 'reg- or none'} (ctr- --containers, vm- --fill-vm)")
    if m.group(4) is not None and int(m.group(4)) < 2:
        return f"tag {tag}: a semaphore of one slot takes sem-"
    if (m.group(5) or "") != scenarios:
        return (f"tag {tag}: its set runs the scenarios {scenarios or 'none'}, so its markers are"
                f" {scenarios or 'none'} (low- --need-scale, new- --newcomer, out- --outside)")
    have = m.group(3) or ""
    want = ("sem-" if slots == 1 else f"s{slots}-") if arm == "S" else PREFIX.get(arm)
    if arm != "K" and have != want:
        return f"tag {tag}: a{'n' if arm in 'FHSO' else ''} {arm} set" + (
            f" with --slots {slots}" if arm == "S" else "") + f" takes the prefix {want or 'none'}"
    return None


def default_prefix(vs, slots, mix, scenarios=""):
    arm = ("sem-" if slots == 1 else f"s{slots}-") if vs == "S" else PREFIX[vs]
    return ("light-" if mix == "light" else "") + arm + scenarios


# --- the Docker arm --------------------------------------------------------------------------

# Each repository's image (built by docker/docker-setup.sh), and the part of the stand's tree a
# gate mounts at the same place under /w: the source it reads. The rest of /w, the dependencies
# included, is the image's own, from the same pinned commit: the stand's node_modules and .venv
# are macOS builds.
IMAGES = {n: f"air-v04-{n}:{sha[:7]}" for n, sha in PINS.items()}
GATE_REPO = {"vscode-typecheck": "vscode", "fastapi-ruff": "fastapi", "fastapi-tests": "fastapi",
             "sqlalchemy-orm": "sqlalchemy"}
# The type check also reads extensions/ (theme JSON the fixtures import): with src/ alone it fails
# with TS2307, which is how the fourth run's first D phase failed.
DOCKER_MOUNT = {"vscode-typecheck": ("src", "extensions"), "fastapi-ruff": (), "fastapi-tests": (),
                "sqlalchemy-orm": ("test",)}


def docker_image(gate, smoke):
    return IMAGES["fastapi"] if smoke else IMAGES[GATE_REPO[gate]]


def docker_argv(gate, cwd, argv, gib, image, set_label, smoke=False):
    """`docker run` of argv in image with --memory=<gib>g: the gate's source mounted at /w (or its
    sub-tree), the stand's .venv/bin/X replaced by the image's /opt/venv/bin/X, this interpreter
    by the image's python3."""
    subs = () if smoke else DOCKER_MOUNT[gate]
    mounts = [x for sub in subs for x in ("-v", f"{os.path.join(cwd, sub)}:/w/{sub}")] or ["-v", f"{cwd}:/w"]
    inner = list(argv)
    if inner and inner[0] == sys.executable:
        inner[0] = "python3"
    elif inner and inner[0].startswith(".venv/bin/"):
        inner[0] = "/opt/venv/bin/" + inner[0][len(".venv/bin/"):]
    return ["docker", "run", "--rm", f"--memory={gib}g", "--label", f"coreslot.probe={set_label}",
            *mounts, "-w", "/w", image] + inner


def learned_need_mib(learn, lab):
    """coreslot's need for lab from learn.jsonl's run-log lines: the p90 of the memory peaks of the
    label's last 20 counted runs (labelled, not fail-open, not stopped), rounded up to a whole MiB."""
    counted = [r for row in learn for r in row.get("runlog") or []
               if r.get("label") == lab and not r.get("fail_open") and not r.get("stops")][-20:]
    peaks = sorted(r["mem_peak_kib"] for r in counted if r.get("mem_peak_kib") is not None)
    return (peaks[min(len(peaks) - 1, len(peaks) * 9 // 10)] + 1023) // 1024 if peaks else None


def gib_up(mib):
    return max(1, -(-mib // 1024))


def parse_mem(spec):
    """{gate: GiB} from --docker-mem gate=G,..; ValueError on anything else."""
    out = {}
    for part in filter(None, (spec or "").split(",")):
        gate, _, g = part.partition("=")
        if gate not in GATE_REPO or not g.isdigit() or int(g) < 1:
            raise ValueError(f"--docker-mem {part}: want gate=G, a known gate and a whole GiB of at least 1")
        out[gate] = int(g)
    return out


D_HEADROOM = 1.25  # the D arm's --memory: this times the largest container peak of a gate's alone runs


def docker_mem(learn_d, given):
    """{gate: GiB} for the D arm: given (--docker-mem) where it names the gate, else 1.25 x the largest
    cgroup memory.peak of the gate's alone runs in its container (learn-d.jsonl), rounded up to a
    whole GiB; a gate with neither is left out."""
    peaks = {}
    for r in learn_d:
        if r.get("mem_peak_bytes") and not r.get("exit"):
            peaks[r["gate"]] = max(peaks.get(r["gate"], 0), r["mem_peak_bytes"])
    out = {g: max(1, -(-int(p * D_HEADROOM) // 2**30)) for g, p in peaks.items()}
    out.update(given)
    return out


PEAK_SH = '"$@"; rc=$?; echo "air-v04 memory.peak $(cat /sys/fs/cgroup/memory.peak 2>/dev/null || echo none)" >&2; exit $rc'


def docker_learn_argv(gate, cwd, argv, image, set_label, smoke=False):
    """An alone run of the D arm: no --memory, and the command wrapped so that the container's cgroup
    memory.peak is printed on stderr after it, its exit status kept."""
    run = docker_argv(gate, cwd, argv, 0, image, set_label, smoke)
    i = run.index(image)
    return [x for x in run[:i] if not x.startswith("--memory=")] + [image, "sh", "-c", PEAK_SH, "sh"] + run[i + 1:]


def container_peak(err):
    m = re.search(r"^air-v04 memory\.peak (\d+)$", err, re.M)
    return int(m.group(1)) if m else None


def dockerfile_bases(text):
    """The images a Dockerfile builds on (FROM and COPY --from), its ARG defaults filled in: each
    pinned by digest."""
    args = dict(re.findall(r"^ARG\s+(\w+)=(\S+)", text, re.M))
    refs = re.findall(r"^FROM\s+(\S+)", text, re.M) + re.findall(r"--from=(\S+)", text)
    return [re.sub(r"\$\{(\w+)\}", lambda m: args.get(m.group(1), m.group(0)), r) for r in refs]


def docker_bases():
    out = {}
    for n in PINS:
        out[n] = dockerfile_bases(read(os.path.join(HERE, "docker", f"{n}.Dockerfile")))
    return out


def docker_vm_up(ps_text):
    """Whether Docker Desktop's Linux VM runs, from `ps` (pid [ppid pgid] command): a process whose
    program is its virtualization process. Only the program counts: another command's arguments may
    name it."""
    return any(os.path.basename(cmd[0]) in ("com.docker.virtualization", "com.docker.krun", "com.docker.sailor")
               or ("Docker.app/" in cmd[0] and "qemu" in os.path.basename(cmd[0])) for cmd in programs(ps_text))


def programs(ps_text):
    """Each process's command as a list, from `ps` lines of pid [ppid pgid] command."""
    out = []
    for line in ps_text.splitlines():
        f = line.split()
        if not f or not f[0].isdigit():
            continue
        cmd = f[1:]
        while cmd and cmd[0].isdigit():
            cmd = cmd[1:]
        if cmd:
            out.append(cmd)
    return out


def docker_engine():
    """Whether `docker info` answers."""
    try:
        r = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"], capture_output=True,
                           text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return r.returncode == 0 and bool(r.stdout.strip())


def desktop_up(ps_text):
    """Whether Docker Desktop itself runs (its backend), from `ps`: a stop has taken only when neither
    the VM nor Docker Desktop is left, since Desktop can bring the VM back."""
    return any(os.path.basename(cmd[0]) == "com.docker.backend" and len(cmd) == 1 for cmd in programs(ps_text))


def docker_any(ps_text):
    return docker_vm_up(ps_text) or desktop_up(ps_text)


def vm_state(want, vm=lambda: docker_any(ps()), engine=docker_engine, run=None,
             sleep=time.sleep, clock=time.monotonic, wait_s=300, retry_s=30, settle_s=8):
    """Brings the Docker VM to want before a set, outside its measured time: up (`docker desktop
    start`, then until `docker info` answers) for a D set, stopped (`docker desktop stop`, then until
    the VM's process is gone) for every other arm, each in its own method's machine state. Returns
    {"want_up", "toggled": start|stop|None, "toggle_s", "ok"}; a set does not run when ok is false.
    The state must hold settle_s seconds: Docker Desktop can bring its VM back after a stop."""
    run = run or (lambda argv: subprocess.run(argv, capture_output=True, timeout=wait_s + 30))

    def ok():
        return (vm() and engine()) if want else not vm()
    t0, toggled, sent, since = clock(), None, None, None
    while clock() - t0 < wait_s:
        if ok():
            since = clock() if since is None else since
            if clock() - since >= settle_s:
                break
        else:
            since, toggled = None, "start" if want else "stop"
            if sent is None or clock() - sent >= retry_s:  # again while it has not taken
                try:  # blocking: a --detach stop returns while Docker Desktop still shuts down, and a start
                    run(["docker", "desktop", toggled, "--timeout", str(int(wait_s))])  # sent then comes back later
                except (OSError, subprocess.TimeoutExpired):
                    pass
                sent = clock()
        sleep(1)
    good = since is not None and clock() - since >= settle_s and ok()
    return {"want_up": want, "toggled": toggled, "toggle_s": round(clock() - t0, 1), "ok": good}


def ensure_vm(want, what, fresh=False, state=None):
    """The VM in the state wanted, or exit; with fresh (a D set) it is stopped first and started
    again, so every D set starts on a fresh VM."""
    state = state or vm_state
    if fresh and want:
        down = state(False)
        if not down["ok"]:
            sys.exit(f"{what}: the Docker VM is still up after `docker desktop stop`; a D set starts on a fresh VM")
        v = state(True)
        v.update(toggled="restart", stop_s=down["toggle_s"], start_s=v["toggle_s"],
                 toggle_s=round(down["toggle_s"] + v["toggle_s"], 1))
    else:
        v = state(want)
    if v["toggled"]:
        print(f"{what}: Docker VM {v['toggled']} in {v['toggle_s']} s", flush=True)
    if not v["ok"]:
        sys.exit(f"{what}: the Docker VM is {'not up' if want else 'still up'} after `docker desktop"
                 f" {v['toggled'] or ('start' if want else 'stop')}`; a {'D' if want else 'non-D'} set"
                 f" runs with it {'up' if want else 'stopped'}")
    return v


# --- containers in a set, and an idle VM at its ceiling (--containers, --fill-vm) -------------

ALPINE = "alpine:3.20"
FILL_ROOM_MIB = 512  # what --fill-vm leaves of the VM's memory: a tmpfs of all of it starves its kernel


def parse_containers(spec):
    """(N, MiB, sleep s, gap s) from --containers N:MIB:SLEEP_S@GAP_S."""
    m = re.fullmatch(r"(\d+):(\d+):(\d+)@(\d+(?:\.\d+)?)", spec or "")
    if not m or int(m.group(1)) < 1 or not 1 <= int(m.group(2)) <= 1024:
        raise ValueError(f"--containers {spec}: want N:MIB:SLEEP_S@GAP_S, MIB at most the tmpfs's 1024, such as 6:1024:20@2")
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), float(m.group(4))


def alpine_argv(set_label, memory, shm, script):
    """`docker run` of script in the small image: no network, no pull, labelled for docker_cleanup."""
    return ["docker", "run", "--rm", "--label", f"coreslot.probe={set_label}", "--network", "none", "--pull", "never",
            "--memory", memory, "--shm-size", shm, ALPINE, "sh", "-c", script]


def container_argv(set_label, mib, sleep_s):
    """One container of --containers: 2g of memory, 1200m of tmpfs, MIB of random data in it, then a
    sleep: random, so that the host's compressor cannot shrink it."""
    return alpine_argv(set_label, "2g", "1200m", f"dd if=/dev/urandom of=/dev/shm/x bs=1M count={mib} && sleep {sleep_s}")


def fill_mib(mem_total):
    """What --fill-vm writes: `docker info`'s MemTotal (bytes) less FILL_ROOM_MIB, in MiB."""
    return mem_total // 2**20 - FILL_ROOM_MIB


def fill_argv(set_label, mib):
    """The one container of --fill-vm. It ends with the write: its tmpfs goes with it."""
    return alpine_argv(set_label, f"{mib + 256}m", f"{mib}m", f"dd if=/dev/urandom of=/dev/shm/x bs=1M count={mib}")


def docker_mem_total():
    try:
        return int(sh("docker", "info", "--format", "{{.MemTotal}}") or 0)
    except ValueError:
        return 0


def containers_preflight(what):
    """Before a set with --containers or --fill-vm: no container of an earlier run left and the small
    image here (--pull never); the owner's own containers are named in the set's record, not refused."""
    left = docker_leftovers()
    if left:
        sys.exit(f"{what}: a container of an earlier run is left ({' '.join(left)}); remove it first"
                 " (docker rm -f), its run is not recorded")
    if not sh("docker", "image", "inspect", "--format", "{{.Id}}", ALPINE):
        sys.exit(f"{what}: no image {ALPINE}: docker pull it first")


VM_PROCESS = "com.apple.Virtualization.VirtualMachine"
VMM_PROCESS = "com.docker.sailor"  # Docker VMM's VM process, which holds its memory


def vm_pid(ps_text):
    """The pid of the process that holds the VM's memory, from `ps` (pid [ppid pgid] command), or None."""
    for line in ps_text.splitlines():
        f = line.split()
        if f and f[0].isdigit():
            cmd = f[1:]
            while cmd and cmd[0].isdigit():
                cmd = cmd[1:]
            if cmd and os.path.basename(cmd[0]) in (VM_PROCESS, VMM_PROCESS):
                return int(f[0])
    return None


def vm_memory(text):
    """(footprint MiB, resident MiB) from a line of `sockprobe mem PID`, or (None, None)."""
    m = re.search(r"footprint=(\d+) resident=(\d+)", text or "")
    return (int(m.group(1)) // 2**20, int(m.group(2)) // 2**20) if m else (None, None)


def vm_reading(sockprobe):
    """The VM's footprint and resident MiB, and how many containers run in it."""
    pid = vm_pid(ps())
    fp, res = vm_memory(sh(sockprobe, "mem", str(pid))) if pid else (None, None)
    return {"footprint_mib": fp, "resident_mib": res, "running": len(sh("docker", "ps", "-q").split())}


def free_mib(binary, state):
    """coreslot's free reading, from `coreslot status --json`, or None."""
    r = subprocess.run([binary, "status", "--json"], capture_output=True, text=True, env=coreslot_env(state))
    try:
        return json.loads(r.stdout)["mem"]["free_mib"]
    except (ValueError, KeyError, TypeError):
        return None


def attribute_runlog(starts_ns, lines):
    """Each container's run-log lines. A line names only the label, shared by the set's containers:
    a first attempt logs its arrival, so the nearest line goes to each arrival; a restart's line goes
    to the container whose stopped attempt ended nearest to it."""
    left, out = sorted(lines, key=lambda r: r["time_ns"]), [[] for _ in starts_ns]
    for i, s in enumerate(starts_ns):
        if left:
            first = min(left, key=lambda r: abs(r["time_ns"] - s))
            left.remove(first)
            out[i].append(first)

    def ended(i):
        last = out[i][-1]
        return last["time_ns"] + int((last.get("waited_s", 0) + last.get("ran_s", 0)) * 1e9)
    for line in left:
        stopped = [i for i, o in enumerate(out) if o and o[-1].get("stops")] or [i for i, o in enumerate(out) if o]
        if stopped:
            out[min(stopped, key=lambda i: abs(line["time_ns"] - ended(i)))].append(line)
    return out


def container_recs(recs, lines, wall0_ns, guarded_arm):
    """The set's containers: `recs` their rows of run_set, `lines` their label's run-log lines. Under
    a guard waited and ran are the log's, summed over attempts; bare they are 0 and the wall time."""
    recs = sorted(recs, key=lambda r: r["start_s"])
    attr = attribute_runlog([wall0_ns + int(r["start_s"] * 1e9) for r in recs], lines) if guarded_arm else None
    out = []
    for i, r in enumerate(recs):
        wall = round(r["end_s"] - r["start_s"], 2)
        rows = attr[i] if attr else []
        out.append({"name": r["agent"], "label": r["label"], "start_s": r["start_s"], "end_s": r["end_s"], "exit": r["exit"],
                    "verdict_s": wall, "waited_s": round(sum(x.get("waited_s", 0) for x in rows), 2) if attr else 0.0,
                    "ran_s": round(sum(x.get("ran_s", 0) for x in rows), 2) if attr else wall,
                    "attempts": len(rows) if attr else 1, "stops": sum(x.get("stops", 0) for x in rows),
                    "kept_lines": r.get("kept_lines", [])})
    return out


# --- pinned needs (--need-scale) -----------------------------------------------------------

def size_mib(s):
    """A size of PROTOCOL.md section 5.2 (`"9.5G"`, `"768M"`, `"3"`) in MiB, rounded up; None if not one."""
    m = re.fullmatch(r"(\d{1,6})(?:\.(\d{1,3}))?([GM]?)", s or "")
    if not m:
        return None
    milli = int(m.group(1)) * 1000 + int((m.group(2) or "").ljust(3, "0"))
    return -(-milli * (1 if m.group(3) == "M" else 1024) // 1000)


def scaled_pins(stats, labels, scale):
    """({label: learned MiB}, {label: pinned size}) from `coreslot stats --json`: each label's
    learned need times scale, rounded up to a whole MiB, at least 1; KeyError names a label that
    has learned no need."""
    learned = {x["label"]: size_mib(x.get("need")) for x in stats.get("labels") or []}
    missing = [lab for lab in labels if not learned.get(lab)]
    if missing:
        raise KeyError(", ".join(missing))
    return ({lab: learned[lab] for lab in labels},
            {lab: f"{max(1, -(-int(learned[lab] * scale * 1000) // 1000))}M" for lab in labels})


def needs_toml(pins):
    return "".join(f'[needs."{lab}"]\nmem = "{v}"\n\n' for lab, v in sorted(pins.items()))


NEEDS_WRITTEN = []  # the needs.toml files this run wrote, removed after their set


def demo_plan(spec, gib, secs, teach_s):
    """([(GiB, seconds, label, start s)] per hog, [(label, teach seconds)]): N hogs share the one
    label demo-hog, taught for teach_s, as the earlier runs did; GIB:S hogs run under demo-hog-S, one
    label per distinct duration, each taught with a small hog for that duration, so that a guard
    learns each one's typical time."""
    hogs = parse_hogs(spec, gib, secs)
    if spec.isdigit():
        return [(g, s, "demo-hog", t) for g, s, t in hogs], [("demo-hog", teach_s)]
    durations = sorted({s for _, s, _ in hogs})
    return [(g, s, f"demo-hog-{s}", t) for g, s, t in hogs], [(f"demo-hog-{s}", s) for s in durations]


def parse_hogs(spec, gib, secs):
    """[(GiB, seconds, start s)] per hog: N hogs of gib for secs, or GIB:SECONDS[@START],.. one each;
    a hog without @START starts as the earlier runs' did, 1 s after the one before it in the list
    (hog i at i - 1 s)."""
    if spec.isdigit() and int(spec) > 0:
        return [(gib, secs, float(i)) for i in range(int(spec))]
    out = []
    for i, part in enumerate(spec.split(",")):
        m = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+)(?:@(\d+(?:\.\d+)?))?", part)
        if not m or float(m.group(1)) <= 0 or int(m.group(2)) <= 0:
            raise ValueError(part)
        out.append((float(m.group(1)), int(m.group(2)), float(m.group(3)) if m.group(3) is not None else float(i)))
    return out


# --- machine readings -----------------------------------------------------------------------

def sh(*argv):
    try:
        r = subprocess.run(argv, capture_output=True, text=True)
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def swap_mib(text):
    """Swap used, in MiB, from `sysctl vm.swapusage`."""
    m = re.search(r"used = ([0-9.]+)([KMG])", text)
    return round(float(m.group(1)) * {"K": 1 / 1024, "M": 1, "G": 1024}[m.group(2)]) if m else None


def vm_counters(text):
    return {k.lower(): int(v) for k, v in re.findall(r"^(Swapouts|Pageouts):\s+(\d+)", text, re.M)}


def reading():
    """The pressure level (1 normal, 2 warn, 4 critical) and swap used, from one sysctl call."""
    lines = sh("sysctl", "-n", "kern.memorystatus_vm_pressure_level", "vm.swapusage").splitlines()
    level = int(lines[0]) if lines and lines[0].isdigit() else None
    return level, swap_mib(lines[1] if len(lines) > 1 else "")


def thermal():
    """The macOS thermal state (0 nominal .. 3 critical), or None."""
    v = sh("osascript", "-l", "JavaScript", "-e",
           'ObjC.import("Foundation"); $.NSProcessInfo.processInfo.thermalState')
    return int(v) if v.isdigit() else None


def settled(samples, now_s, min_s, steady=5, tol_mib=64):
    """Whether a cooldown may end: at least min_s passed, the level is normal and swap used has
    moved at most tol_mib over the last `steady` samples [(level, swap)]."""
    last = samples[-steady:]
    swaps = [s for _, s in last if s is not None]
    return (now_s >= min_s and len(last) == steady and samples[-1][0] == 1
            and len(swaps) == steady and max(swaps) - min(swaps) <= tol_mib)


def cooldown(min_s, max_s):
    t0, samples = time.monotonic(), []
    while True:
        samples.append(reading())
        el = time.monotonic() - t0
        if settled(samples, el, min_s) or el >= max_s:
            break
        time.sleep(1)
    return {"cooldown_s": round(el, 1), "gave_up": not settled(samples, el, min_s),
            "level": samples[-1][0], "swap_mib": samples[-1][1]}


# --- the processes this run started ---------------------------------------------------------

def descendants(ps_text, roots):
    """{pid: (pgid, command)} of roots and every descendant, from `ps -axo pid=,ppid=,pgid=,command=`."""
    rows, kids = {}, {}
    for line in ps_text.splitlines():
        f = line.split(None, 3)
        if len(f) >= 3 and f[0].isdigit():
            pid, ppid = int(f[0]), int(f[1])
            rows[pid] = (int(f[2]), f[3] if len(f) > 3 else "")
            kids.setdefault(ppid, []).append(pid)
    out, todo = {}, [p for p in roots if p in rows]
    while todo:
        pid = todo.pop()
        if pid not in out:
            out[pid] = rows[pid]
            todo.extend(kids.get(pid, []))
    return out


def ps():
    return sh("ps", "-axo", "pid=,ppid=,pgid=,command=")


class Procs:
    """Every process this run started and their descendants, kept in OUT/live.json."""

    def __init__(self, path):
        self.path, self.roots, self.seen, self.lock = path, [], {}, threading.Lock()
        self.stopping = False  # set by stop(): no agent thread starts its next gate after it

    def alive(self):
        """Recorded processes still running the recorded command (an earlier run's included)."""
        try:
            rec = {int(k): v for k, v in json.loads(read(self.path) or "{}").items()}
        except ValueError:
            return {}
        now = descendants(ps(), list(rec))
        return {p: c for p, c in rec.items() if p in now and now[p][1] == c[1]}

    def refresh(self):
        with self.lock:
            self.seen.update(descendants(ps(), self.roots))
            tmp = self.path + ".tmp"
            with open(tmp, "w") as f:
                json.dump({str(p): v for p, v in self.seen.items()}, f)
            os.replace(tmp, self.path)

    def stop(self):
        """SIGTERM every recorded process group, then SIGKILL what is left after 5 s."""
        with self.lock:
            self.stopping = True
        if not self.roots:
            return
        self.refresh()
        own = os.getpgid(0)
        for sig in (signal.SIGTERM, signal.SIGKILL):
            groups = {g for g, _ in self.alive().values() if g != own}
            for g in groups:
                try:
                    os.killpg(g, sig)
                except OSError:
                    pass
            for _ in range(10 if groups else 0):
                time.sleep(0.5)
                if not self.alive():
                    break
        left = self.alive()
        if not left:
            self.roots, self.seen = [], {}
            self.refresh()
        else:
            print("still alive, stop them by pid:", *[f"{p} {c[1]}" for p, c in left.items()],
                  sep="\n  ", file=sys.stderr)


PROCS = None


def start(argv, cwd, env, out_base):
    with PROCS.lock, open(out_base + ".out", "w") as fo, open(out_base + ".err", "w") as fe:
        if PROCS.stopping:
            raise OSError("stopping")
        p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=fo,
                             stderr=fe, start_new_session=True)
        PROCS.roots.append(p.pid)
    PROCS.refresh()
    return p


class Daemon:
    """A rival's daemon for one phase, in its own process group, outside PROCS: a set's guard
    stops the set's commands, not the daemon the next set needs."""

    def __init__(self, arm, bindir, home, log_base):
        self.arm, self.bindir, self.home, self.log_base, self.p = arm, bindir, home, log_base, None

    def ready(self):
        if self.arm == "H":
            argv = [os.path.join(self.bindir, "headroom"), "ls"]
        else:
            argv = [os.path.join(self.bindir, "turnstile"), "status", "--json"]
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=10,
                               env=rival_env(self.arm, self.home, os.environ))
        except (OSError, subprocess.TimeoutExpired):
            return False
        if self.arm == "H":
            return r.returncode == 0
        try:  # {"daemon": false} without one, its pid and queues with one
            return bool(json.loads(r.stdout).get("daemonPid"))
        except (ValueError, AttributeError):
            return False

    def start(self):
        other = rival_daemons(ps(), self.arm)
        if other:
            sys.exit(f"another {self.arm} daemon runs; stop it first:\n  "
                     + "\n  ".join(f"{p} {c}" for p, c in other.items()))
        os.makedirs(self.home, mode=0o700, exist_ok=True)
        with open(self.log_base + ".out", "a") as fo, open(self.log_base + ".err", "a") as fe:
            self.p = subprocess.Popen(daemon_argv(self.arm, self.bindir), cwd=self.home,
                                      env=rival_env(self.arm, self.home, os.environ), stdin=subprocess.DEVNULL,
                                      stdout=fo, stderr=fe, start_new_session=True)
        for _ in range(60):
            if self.p.poll() is not None:
                break
            if self.ready():
                print(f"{self.arm} daemon {self.p.pid} ready in {self.home}", flush=True)
                return
            time.sleep(0.5)
        self.stop()
        sys.exit(f"the {self.arm} daemon did not come up; see {self.log_base}.err")

    def alive(self):
        return self.p is not None and self.p.poll() is None

    def stop(self):
        """SIGTERM the daemon's group and its descendants' groups, SIGKILL after 10 s; then say
        whether a daemon of the rival is still running."""
        if self.p is None:
            return {}
        groups = {g for g, _ in descendants(ps(), [self.p.pid]).values()} | {self.p.pid}
        groups.discard(os.getpgid(0))
        for sig, wait in ((signal.SIGTERM, 10), (signal.SIGKILL, 5)):
            for g in groups:
                try:
                    os.killpg(g, sig)
                except OSError:
                    pass
            try:
                self.p.wait(wait)
                break
            except subprocess.TimeoutExpired:
                pass
        left = rival_daemons(ps(), self.arm)
        if left:
            print(f"a {self.arm} daemon is still running:", *[f"{p} {c}" for p, c in left.items()],
                  sep="\n  ", file=sys.stderr)
        else:
            print(f"{self.arm} daemon stopped; none left", flush=True)
        self.p = None
        return left


DAEMONS = {}       # arm -> the Daemon of this phase
CONTAINERS = []    # the coreslot.probe labels of the D sets this run started


def docker_cleanup(set_label):
    """Removes the containers a D set left (a command stopped from outside leaves its container)."""
    ids = sh("docker", "ps", "-aq", "--filter", f"label=coreslot.probe={set_label}").split()
    if ids:
        subprocess.run(["docker", "rm", "-f", *ids], capture_output=True)
    return ids


def watch(done, t0, guard=None):
    """Samples every second until done() or the guard names a reason; returns (samples, reason)."""
    samples, reason, w0 = [], None, time.monotonic()
    while not done():
        level, swap = reading()
        samples.append({"t": round(time.monotonic() - t0, 1), "level": level, "swap_mib": swap})
        PROCS.refresh()
        reason = guard(samples) if guard else None
        if reason:
            break
        time.sleep(max(0.0, w0 + len(samples) - time.monotonic()))
    return samples, reason


def guard_for(swap0, cap_s, swap_stop=SWAP_STOP_MIB):
    def guard(samples):
        s = samples[-1]
        if s["swap_mib"] is not None and swap0 is not None and s["swap_mib"] - swap0 > swap_stop:
            return "swap"
        return "time" if s["t"] >= cap_s else None
    return guard


# --- state directory and records ------------------------------------------------------------

def coreslot_env(state):
    return dict(os.environ, CORESLOT_STATE_DIR=state)


def make_state(state):
    os.makedirs(state, mode=0o700, exist_ok=True)
    os.chmod(state, 0o700)
    with open(os.path.join(state, "config.toml"), "w") as f:
        f.write("[watch]\nsample_log = true\n\n[telemetry]\nenabled = true\n")  # waiting reasons


def log_size(state, name):
    try:
        return os.path.getsize(os.path.join(state, "log", name))
    except OSError:
        return 0


def read(path, offset=0):
    try:
        with open(path, "rb") as f:
            f.seek(offset)
            return f.read().decode(errors="replace")
    except OSError:
        return ""


def log_since(state, name, offset):
    return read(os.path.join(state, "log", name), offset)


def runlog_since(state, offset):
    out = []
    for line in log_since(state, "runs.jsonl", offset).splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def budget_empty(binary, state):
    """No live hold and no ticket but dead ones: a run killed while waiting leaves its ticket
    dead, and reconciliation removes it later (PROTOCOL.md sections 13.2 and 10.4)."""
    r = subprocess.run([binary, "status", "--json"], capture_output=True, text=True,
                       env=coreslot_env(state))
    try:
        st = json.loads(r.stdout)
    except ValueError:
        return False
    return not st.get("holds") and all(t.get("state") == "dead" for t in st.get("tickets") or [])


def append(path, rec):
    with open(path, "a") as f:
        f.write(json.dumps(rec) + "\n")


def scrub(text, repo, stand, bindir, home, extra=()):
    """text with the machine's paths named: <repo>, <stand>, <bin> and ~ for home, and each
    (path, name) of extra (the rivals' directories), longest first."""
    for path, name in sorted(((repo, "<repo>"), (stand, "<stand>"), (bindir, "<bin>"), (home, "~"), *extra),
                             key=lambda pn: -len(pn[0] or "")):
        if path and path != os.sep:  # a whole path only: a sibling whose name only starts with the home path stays as it is
            text = re.sub(re.escape(path) + r"(?![\w.-])", lambda _: name, text)
    return text


AGENT_MARKERS = ("CODEX_SANDBOX", "CODEX_THREAD_ID",
                 "CODEX_MANAGED_BY_NPM", "CURSOR_AGENT")


def meminfo(text):
    """{key: bytes} of /proc/meminfo's lines in kB."""
    return {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB$", text, re.M)}


def docker_meta(images, probe=None):
    """The Docker VM: memory, CPUs and versions from `docker info`, Docker Desktop's version, the
    VM's swap from /proc/meminfo inside a container of probe (an image), and each image's id."""
    try:
        info = json.loads(sh("docker", "info", "--format", "{{json .}}") or "{}")
    except ValueError:
        info = {}
    keep = ("MemTotal", "NCPU", "ServerVersion", "OperatingSystem", "KernelVersion", "Architecture")
    vm = {k: info.get(k) for k in keep}
    vm["DesktopVersion"] = sh("docker", "version", "--format", "{{.Server.Platform.Name}}") or None
    if probe:
        mi = meminfo(sh("docker", "run", "--rm", probe, "cat", "/proc/meminfo"))
        vm.update(SwapTotal=mi.get("SwapTotal"), VMMemTotal=mi.get("MemTotal"))
    return {"info": vm, "images": {i: sh("docker", "image", "inspect", "--format", "{{.Id}}", i) or None for i in images},
            "base_images": docker_bases()}


def docker_leftovers():
    return sh("docker", "ps", "-aq", "--filter", "label=coreslot.probe").split()


def docker_preflight(a, what, gates_used, sized=True):
    """Before D runs, with the VM up: no container of an earlier run left, every image there, the VM's
    memory at least the largest --memory; returns the VM's config and the images' ids."""
    left = docker_leftovers()
    if left:
        sys.exit(f"{what}: a container of an earlier run is left ({' '.join(left)}); remove it first"
                 " (docker rm -f), its run is not recorded")
    images = sorted({docker_image(g, a.smoke) for g in gates_used})
    missing = [i for i in images if not sh("docker", "image", "inspect", "--format", "{{.Id}}", i)]
    if missing:
        sys.exit(f"{what}: no image {', '.join(missing)}: build it with evidence/air-v04/docker/docker-setup.sh")
    m = docker_meta(images, images[0])
    cap = max((a.docker_mem.get(g, 0) for g in gates_used), default=0) if sized else 0
    total = m["info"].get("MemTotal") or 0
    if cap * 2**30 > total:
        sys.exit(f"{what}: the Docker VM has {total / 2**30:.1f} GiB, less than the largest --memory {cap} GiB")
    return m


def binary_version(path):
    """The version a binary carries (headroom 0.4.14 has `version0.4.14` in its strings), or None."""
    try:
        with open(path, "rb") as f:
            m = re.search(rb"version\x00?(\d+\.\d+\.\d+)", f.read())
    except OSError:
        return None
    return m.group(1).decode() if m else None


SCRUB_SKIP = re.compile(r"^(state|state-[a-z]+|slots|bin)$")


def scrub_tree(out, clean):
    """Names this machine's paths in every text file under out (the run's records), the run's working
    state (state/, state-*/, slots/, bin/) and live.json left alone; returns the files changed."""
    changed = []
    for root, dirs, files in os.walk(out):
        dirs[:] = [x for x in dirs if not SCRUB_SKIP.match(x)]
        for n in files:
            if n == "live.json" or not n.endswith((".json", ".jsonl", ".out", ".err", ".log", ".txt")):
                continue
            path = os.path.join(root, n)
            text = read(path)
            new = clean(text)
            if new != text:
                with open(path, "w") as f:
                    f.write(new)
                changed.append(path)
    return changed


def meta(a, cmd):
    def sha256(p):
        try:
            with open(p, "rb") as f:
                return hashlib.sha256(f.read()).hexdigest()
        except OSError:
            return None
    stand = {n: sh("git", "-C", os.path.join(a.stand, n), "rev-parse", "HEAD") for n in CHECKOUTS}
    venv = {f"python_{n}": sh(os.path.join(a.stand, n, ".venv", "bin", "python"), "--version") for n in ("fastapi", "sqlalchemy")}
    # the harness itself modified, not the run's own records (record*/ beside this file)
    own = ":(exclude)" + os.path.join(os.path.relpath(HERE, REPO), "record*")
    m = {"cmd": cmd, "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "smoke": a.smoke, "machine": sh("sysctl", "-n", "hw.model"),
         "os": sh("sw_vers", "-productVersion"), "mem_bytes": int(sh("sysctl", "-n", "hw.memsize") or 0),
         "ncpu": os.cpu_count(), "coreslot": os.path.abspath(a.coreslot),
         "coreslot_version": sh(a.coreslot, "version"), "coreslot_sha256": sha256(a.coreslot),
         "coreslot_restart_flag": CORESLOT_RESTART.get(a.coreslot, False),
         "repo_commit": sh("git", "-C", REPO, "rev-parse", "HEAD"),
         "repo_dirty": bool(sh("git", "-C", REPO, "status", "--porcelain", "--", ".", own)),
         "stand": stand, "pins": PINS,
         "toolchain": {"node": sh("node", "--version"), "npm": sh("npm", "--version"), "uv": sh("uv", "--version"),
                       "python_run": sys.version, **venv},
         # the rivals read these to tell an agent's command from a person's (Turnstile pauses only an agent's)
         "agent_env": sorted(k for k in AGENT_MARKERS if k in os.environ),
         "docker_vm_up": docker_vm_up(ps())}
    extra = []
    if getattr(a, "coreslot_old", None):
        old = os.path.abspath(a.coreslot_old)
        m.update(coreslot_old=old, coreslot_old_version=sh(old, "version"), coreslot_old_sha256=sha256(old),
                 coreslot_old_restart_flag=CORESLOT_RESTART.get(a.coreslot_old, False))
        if os.path.dirname(old) != os.path.dirname(os.path.abspath(a.coreslot)):
            extra.append((os.path.dirname(old), "<bin-old>"))
    if a.headroom:
        hr = os.path.abspath(a.headroom)
        m.update(headroom=hr, headroom_version=binary_version(os.path.join(hr, "headroomd")),
                 headroom_sha256={b: sha256(os.path.join(hr, b)) for b in ("headroom", "headroomd")})
        extra.append((hr, "<headroom>"))
    if a.turnstile:
        ts = os.path.abspath(a.turnstile)
        try:
            r = subprocess.run([os.path.join(ts, "turnstile"), "--version"], capture_output=True, text=True, timeout=10,
                               env=rival_env("T", os.path.join(a.out, RIVAL_HOME["T"]), os.environ))
            tv = r.stdout.strip() if r.returncode == 0 and re.fullmatch(r"\d+\.\d+\.\d+", r.stdout.strip()) else None
        except (OSError, subprocess.TimeoutExpired):
            tv = None
        m.update(turnstile=ts, turnstile_version=tv,
                 turnstile_sha256=sha256(os.path.join(ts, "turnstile")))
        extra.append((ts, "<turnstile>"))
    if "D" in arms_of(a):  # the VM's own config and the images' ids are in each D set's record
        m.update(docker_base_images=docker_bases(), docker_mem_gib=a.docker_mem, docker_headroom=D_HEADROOM)
    if a.cmd == "learn" and a.arm not in CORESLOTS:
        m["rival_learn"] = {"threshold_runs": RIVAL_LEARN[a.arm][0], "source": RIVAL_LEARN[a.arm][1], "runs": a.runs}
    text = scrub(json.dumps(m, ensure_ascii=False), REPO, a.stand,
                 os.path.dirname(os.path.abspath(a.coreslot)), os.path.expanduser("~"), extra)
    return json.loads(text)


def arms_of(a):
    """The arms a phase runs."""
    return {"learn": lambda: {a.arm}, "set": lambda: {a.arm}, "pairs": lambda: {a.vs, "K"},
            "tune": lambda: {"S"}, "demo": lambda: {a.arm}, "demo-teach": lambda: {a.arm}, "scrub": set}[a.cmd]()


# --- phases ---------------------------------------------------------------------------------

def launcher(a):
    return os.path.join(a.out, "bin", "pytest")


def make_launcher(path):
    """A link named pytest to this interpreter (see heavy)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.realpath(path) != os.path.realpath(sys.executable):
        if os.path.lexists(path):
            os.unlink(path)
        os.symlink(sys.executable, path)


def guarded(a, arm, gate, cwd, argv, lab, setdir=None, slots=None):
    """The argv that runs argv under arm, and its environment."""
    state = os.path.join(a.out, "state")
    if arm in CORESLOTS:
        return wrap(coreslot_bin(a, arm), lab, argv), coreslot_env(coreslot_state(a, arm))
    if arm in RIVAL_HOME:
        home = os.path.join(a.out, RIVAL_HOME[arm])
        if arm == "H":
            return hr_argv(a.headroom, lab, heavy(argv, launcher(a)) if a.smoke else argv), rival_env(arm, home, os.environ)
        return ts_argv(a.turnstile, TS_CLASS[gate], argv), rival_env(arm, home, os.environ)
    if arm == "S":
        return sem_argv(os.path.join(setdir, "slots"), slots, argv), coreslot_env(state)
    if arm == "D":
        set_label = hashlib.sha256(setdir.encode()).hexdigest()[:12]
        return docker_argv(gate, cwd, argv, a.docker_mem.get(gate), docker_image(gate, a.smoke), set_label,
                           a.smoke), coreslot_env(state)
    return argv, coreslot_env(state)


def learn_runs(arm, runs=None):
    """The alone runs of each gate: --runs, else 3 for K and max(3, the rival's own threshold)."""
    return runs if runs else 3 if arm in CORESLOTS else max(3, RIVAL_LEARN[arm][0])


def run_learn(a):
    state = coreslot_state(a, a.arm) if a.arm in CORESLOTS else os.path.join(a.out, "state")
    g = gates(a.stand, a.smoke)
    name = "learn" if a.arm == "K" else f"learn-{a.arm.lower()}"
    lab_d = "learn-" + hashlib.sha256(a.out.encode()).hexdigest()[:12]

    def argv_of(gate, cwd, argv):
        if a.arm == "D":
            return docker_learn_argv(gate, cwd, argv, docker_image(gate, a.smoke), lab_d, a.smoke), coreslot_env(state)
        return guarded(a, a.arm, gate, cwd, argv, label(gate, a.smoke))
    if a.dry:
        if a.arm == "D":
            print(f"{name}: the Docker VM restarted first; no --memory, the container's memory.peak printed after each run")
        for r in range(1, a.runs + 1):
            for gate, (cwd, argv) in g.items():
                print(f"{name} {gate} run {r}: cd {cwd} && {shlex.join(argv_of(gate, cwd, argv)[0])}")
        return
    os.makedirs(os.path.join(a.out, name), exist_ok=True)
    dm = None
    if a.arm == "D":
        ensure_vm(True, name, fresh=True)
        docker_preflight(a, name, set(g), sized=False)
        CONTAINERS.append(lab_d)
    elif a.arm in RIVAL_HOME:
        dlog = os.path.join(a.out, f"daemon-{a.arm.lower()}")
        doff = [os.path.getsize(dlog + x) if os.path.exists(dlog + x) else 0 for x in (".out", ".err")]
        dm = DAEMONS[a.arm] = Daemon(a.arm, rival_bin(a, a.arm), os.path.join(a.out, RIVAL_HOME[a.arm]), dlog)
        dm.start()
    pids = []
    for r in range(1, a.runs + 1):
        for gate, (cwd, argv) in g.items():
            argv_g, env = argv_of(gate, cwd, argv)
            if dm and not dm.alive():
                sys.exit(f"the {a.arm} daemon is gone; {name} stops")
            cd = cooldown(min(a.cool_min_s, 3), a.cool_max_s)
            off, t0 = log_size(state, "runs.jsonl"), time.monotonic()
            base = os.path.join(a.out, name, f"{gate}-{r}")
            p = start(argv_g, cwd, env, base)
            rc = p.wait()
            rec = {"gate": gate, "label": label(gate, a.smoke), "run": r, "exit": rc,
                   "dur_s": round(time.monotonic() - t0, 2), **cd}
            err = read(base + ".err")
            if a.arm in CORESLOTS:
                rec["runlog"] = runlog_since(state, off)
            elif a.arm == "D":
                rec.update(arm="D", mem_peak_bytes=container_peak(err))
            else:
                rec.update(arm=a.arm, pid=p.pid, fallback=fallback_line(a.arm, err), guard_lines=guard_lines(err))
                pids.append((len(pids), p.pid))
            append(os.path.join(a.out, f"{name}.jsonl"), rec)
            print(f"{name} {gate} run {r}: exit {rc}, {rec['dur_s']} s"
                  + (f", container peak {rec['mem_peak_bytes']} bytes" if a.arm == "D" else ""), flush=True)
    if a.arm == "D":
        docker_cleanup(CONTAINERS.pop())
    if dm:
        dm.stop()
        DAEMONS.pop(a.arm, None)
        clean = scrubber(a)
        tables = export_rival(a.arm, os.path.join(a.out, RIVAL_HOME[a.arm]), os.path.join(a.out, name, "rival"), clean)
        with open(os.path.join(a.out, name, "rival", "daemon.log"), "w") as f:
            f.write(clean(daemon_log_since(dlog, doff)))
        if a.arm == "T":
            jobs = ts_jobs(tables, {pid for _, pid in pids})
            mg = [pid for _, pid in pids if merged(jobs.get(pid))]
            if mg:
                print(f"{name}: Turnstile merged runs of pids {mg}", flush=True)


def pin_needs(a, state, order, binary):
    """Writes state/needs.toml pinning each label of the set to --need-scale x the need coreslot
    learned for it (`coreslot stats --json`); unpin_needs removes it after the set."""
    path = os.path.join(state, "needs.toml")
    if os.path.lexists(path):
        sys.exit(f"{path} exists: --need-scale writes it for one set and removes it after")
    labels = sorted({label(gt, a.smoke) for n in order for gt in AGENTS[n]})
    r = subprocess.run([binary, "stats", "--json"], capture_output=True, text=True, env=coreslot_env(state))
    try:
        learned, pins = scaled_pins(json.loads(r.stdout or "{}"), labels, a.need_scale)
    except (ValueError, KeyError) as e:
        sys.exit(f"--need-scale: no learned need for {e}; run learn in this --out first")
    NEEDS_WRITTEN.append(path)
    with open(path, "w") as f:
        f.write(needs_toml(pins))
    print(f"needs pinned at {a.need_scale} x learned: {pins}", flush=True)
    return learned, pins


def unpin_needs():
    while NEEDS_WRITTEN:
        try:
            os.unlink(NEEDS_WRITTEN.pop())
        except OSError:
            pass


def rival_bin(a, arm):
    return a.headroom if arm == "H" else a.turnstile


def scrubber(a):
    """The function that names this machine's paths in a text, as meta does."""
    extra = [(p, n) for p, n in ((a.headroom, "<headroom>"), (a.turnstile, "<turnstile>")) if p]
    old = getattr(a, "coreslot_old", None)
    if old and os.path.dirname(old) != os.path.dirname(os.path.abspath(a.coreslot)):
        extra.append((os.path.dirname(old), "<bin-old>"))
    return lambda text: scrub(text, REPO, a.stand, os.path.dirname(os.path.abspath(a.coreslot)),
                              os.path.expanduser("~"), extra)


def ts_tables(home):
    """Every table of Turnstile's state.sqlite as rows of dicts, read from a copy (with its WAL)."""
    src = os.path.join(home, "state.sqlite")
    if not os.path.exists(src):
        return {}
    with tempfile.TemporaryDirectory() as tmp:
        for n in os.listdir(home):
            if n.startswith("state.sqlite"):
                shutil.copy(os.path.join(home, n), tmp)
        con = sqlite3.connect(os.path.join(tmp, "state.sqlite"))
        con.row_factory = sqlite3.Row
        try:
            names = [r[0] for r in con.execute("select name from sqlite_master where type = 'table'")
                     if r[0] != "sqlite_sequence"]
            return {n: [dict(r) for r in con.execute(f'select * from "{n}"')] for n in names}
        finally:
            con.close()


def export_rival(arm, home, dest, clean):
    """Copies the rival's own records from its state directory into dest, each text scrubbed by
    clean: headroom's JSON files (history, profiles, stats), Turnstile's tables as JSON and its job
    logs; no socket, no lock. Returns Turnstile's tables ({} for headroom)."""
    os.makedirs(dest, exist_ok=True)
    tables = {}
    if arm == "H":
        for n in sorted(os.listdir(home)):
            if n.endswith(".json"):
                with open(os.path.join(dest, n), "w") as f:
                    f.write(clean(read(os.path.join(home, n))))
    else:
        tables = ts_tables(home)
        with open(os.path.join(dest, "state.json"), "w") as f:
            f.write(clean(json.dumps(tables, indent=1)))
        logs = os.path.join(home, "logs")
        for n in sorted(os.listdir(logs)) if os.path.isdir(logs) else []:
            os.makedirs(os.path.join(dest, "logs"), exist_ok=True)
            with open(os.path.join(dest, "logs", n), "w") as f:
                f.write(clean(read(os.path.join(logs, n))))
    return tables


TS_JOB_KEYS = ("id", "state", "outcome", "joined_to", "class", "key", "peak", "estimate", "queued_at",
               "started_at", "finished_at", "paused_for", "would_pause", "min_level", "max_pressure")
HR_HISTORY_KEYS = ("id", "label", "cmd", "outcome", "why", "exit", "peak", "estimate", "waited_ms",
                   "duration_ms", "retry", "tuned", "ahead_of", "ended_at")


def ts_jobs(tables, pids):
    """{client pid: its Turnstile job row}, for the commands this run started."""
    return {r["client_pid"]: {k: r.get(k) for k in TS_JOB_KEYS}
            for r in tables.get("jobs") or [] if r.get("client_pid") in pids}


def merged(job):
    """Whether Turnstile merged this run into another: it joined one, or a newer one replaced it."""
    return bool(job and (job.get("joined_to") is not None or "replac" in (job.get("outcome") or "").lower()
                         or "join" in (job.get("outcome") or "").lower()))


def hr_history(home, since_epoch):
    """headroom's history entries that ended at or after since_epoch, trimmed to the useful keys."""
    try:
        rows = json.loads(read(os.path.join(home, "history.json")) or "[]")
    except ValueError:
        return []
    return [{k: r.get(k) for k in HR_HISTORY_KEYS} for r in rows if (r.get("ended_at") or 0) >= since_epoch]


def kept_lines(err):
    """coreslot's lines saying a red round kept this nearly finished command running (keep rule)."""
    return re.findall(r"^coreslot: kept .*$", err, re.M)


def guard_lines(err, limit=50):
    return [x for x in err.splitlines() if GUARD_LINE.search(x)][:limit]


def daemon_log_size(base):
    return sum(os.path.getsize(base + x) if os.path.exists(base + x) else 0 for x in (".out", ".err"))


def daemon_log_since(base, offsets):
    return "".join(read(base + x, o) for x, o in zip((".out", ".err"), offsets))


def parse_newcomer(spec):
    """(gate, start s) from --newcomer GATE@START_S."""
    m = re.fullmatch(r"([a-z-]+)@(\d+(?:\.\d+)?)", spec or "")
    if not m or m.group(1) not in GATE_REPO:
        raise ValueError(f"--newcomer {spec}: want GATE@START_S, GATE one of {', '.join(GATE_REPO)}")
    return m.group(1), float(m.group(2))


def parse_outside(spec):
    """(GiB, seconds, start s) from --outside GIB:SECONDS@START_S."""
    m = re.fullmatch(r"(\d+(?:\.\d+)?):(\d+)@(\d+(?:\.\d+)?)", spec or "")
    if not m or float(m.group(1)) <= 0 or int(m.group(2)) <= 0:
        raise ValueError(f"--outside {spec}: want GIB:SECONDS@START_S, such as 6:60@10")
    return float(m.group(1)), int(m.group(2)), float(m.group(3))


def newcomer_plan(specs, tag, arm, smoke):
    """[(agent, gate, label, start s)]: agent N1, N2.. runs its gate once from its start under a label
    no state has seen (unique to this set), the type check in vscode-2 as A2's does."""
    out = []
    for i, (gate, start_s) in enumerate(specs, 1):
        lab = ("smoke:" if smoke else "air:") + f"new-{tag}-{arm}" + (f"-{i}" if len(specs) > 1 else "")
        out.append((f"N{i}", gate, lab, start_s))
    return out


def stop_group(p, grace_s=5):
    """SIGTERM p's process group, SIGKILL after grace_s; its exit status."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(p.pid, sig)
        except OSError:
            pass
        try:
            return p.wait(grace_s)
        except subprocess.TimeoutExpired:
            pass
    return p.wait()


def fill_vm(set_label, setdir):
    """Fills the VM to its ceiling less FILL_ROOM_MIB, outside the set's measured time, and lets the
    container end: what a VM's ceiling leaves behind once the work is over."""
    mib = fill_mib(docker_mem_total())
    if mib <= 0:
        return {"mib": mib, "exit": None, "s": 0}
    t0 = time.monotonic()
    rc = start(fill_argv(set_label, mib), setdir, dict(os.environ), os.path.join(setdir, "fill")).wait()
    return {"mib": mib, "exit": rc, "s": round(time.monotonic() - t0, 1)}


def run_set(a, arm, tag, slots=None, order=None):
    state = coreslot_state(a, arm) if arm in CORESLOTS else os.path.join(a.out, "state")
    setdir = os.path.join(a.out, "sets", f"{tag}-{arm}")
    order = order or list(agents(a.mix))  # agent i of the order arrives i x --stagger-s after t0
    arrive = {n: round(i * a.stagger_s, 2) for i, n in enumerate(order)}
    plan = {n: [(gt, label(gt, a.smoke)) for gt in AGENTS[n]] for n in order}
    checkout = {n: n for n in order}
    newcomers = newcomer_plan(a.newcomer, tag, arm, a.smoke)
    for name, gt, lab, start_s in newcomers:
        plan[name], arrive[name], checkout[name] = [(gt, lab)], start_s, "A2"
    outside = [(f"X{i}", g, secs, t) for i, (g, secs, t) in enumerate(a.outside, 1)]
    hog = [sys.executable, "-I", HOGENV]
    set_label = hashlib.sha256(setdir.encode()).hexdigest()[:12]  # the coreslot.probe label of its containers
    n_ctr, ctr_mib, ctr_sleep, ctr_gap = a.containers or (0, 0, 0, 0)
    for i in range(n_ctr):  # in the agents' threads, so the set ends with them; apart from them in the record
        plan[f"C{i + 1}"], arrive[f"C{i + 1}"] = [("container", f"ctr:hog-{tag}-{arm}")], round(i * ctr_gap, 2)
    uses_docker = arm == "D" or a.containers or a.fill_vm

    def argv_of(agent, gate, lab):
        if gate == "container":
            return (setdir, *guarded(a, arm, gate, setdir, container_argv(set_label, ctr_mib, ctr_sleep), lab, setdir, slots))
        cwd, argv = gates(a.stand, a.smoke, checkout[agent])[gate]
        return (cwd, *guarded(a, arm, gate, cwd, argv, lab, setdir, slots))

    def outside_env(name, g, secs):
        return dict(os.environ, **hog_env(os.path.join(setdir, f"{name}.jsonl"), int(g * 1024), secs, 0))

    if a.dry:
        for agent in plan:
            for gate, lab in plan[agent]:
                cwd, argv, _ = argv_of(agent, gate, lab)
                print(f"{tag} {arm} {agent} {gate} at +{arrive[agent]} s: cd {cwd} && {shlex.join(argv)}")
        for name, g, secs, t in outside:
            print(f"{tag} {arm} outside {name} at +{t:g} s, unmanaged, stopped at the set's end:"
                  f" AIR_HOG_STEP_MIB={int(g * 1024)} AIR_HOG_SECONDS={secs} {shlex.join(hog)}")
        print(f"before {tag} {arm}: the Docker VM "
              + ("restarted (stopped, then started)" if arm == "D" else "up" if a.docker_up else "stopped")
              + (f"; filled to `docker info`'s memory less {FILL_ROOM_MIB} MiB in one container, which ends" if a.fill_vm else "")
              + (f", the {arm} daemon started (stopped after the set)" if arm in RIVAL_HOME else "")
              + ", then the cooldown"
              + (f"; each label's need pinned to {a.need_scale} x its learned need in {state}/needs.toml"
                 if arm in CORESLOTS and a.need_scale else ""))
        return
    if os.path.exists(setdir):
        sys.exit(f"{setdir} exists: a set is recorded once")
    if arm in CORESLOTS and not budget_empty(coreslot_bin(a, arm), state):
        sys.exit(f"{tag} {arm}: the budget in {state} has a hold or a ticket")
    vm_up = arm == "D" or a.docker_up
    vm = ensure_vm(vm_up, f"{tag} {arm}", fresh=arm == "D")
    dk = docker_preflight(a, f"{tag} {arm}", {gt for n in order for gt in AGENTS[n]}) if arm == "D" else None
    if a.containers or a.fill_vm:
        containers_preflight(f"{tag} {arm}")
    dm, dlog = None, None
    if arm in RIVAL_HOME:
        dlog = os.path.join(a.out, f"daemon-{arm.lower()}")
        doff = [os.path.getsize(dlog + x) if os.path.exists(dlog + x) else 0 for x in (".out", ".err")]
        dm = DAEMONS[arm] = Daemon(arm, rival_bin(a, arm), os.path.join(a.out, RIVAL_HOME[arm]), dlog)
        dm.start()
    pins = pin_needs(a, state, order, coreslot_bin(a, arm)) if arm in CORESLOTS and a.need_scale else None
    os.makedirs(setdir)
    if uses_docker:
        CONTAINERS.append(set_label)
    fill = fill_vm(set_label, setdir) if a.fill_vm else None
    cd = cooldown(a.cool_min_s, a.cool_max_s)
    vm_start = None
    if a.docker_up:
        vm_start = dict(vm_reading(a.sockprobe), free_mib=free_mib(coreslot_bin(a, arm if arm in CORESLOTS else "K"), state))
    th, vm0, run_off, watch_off = thermal(), vm_counters(sh("vm_stat")), log_size(state, "runs.jsonl"), log_size(state, "watch.jsonl")
    recs, t0, wall0 = [], time.monotonic(), datetime.now(timezone.utc)

    def agent(name, chain):
        time.sleep(max(0.0, t0 + arrive[name] - time.monotonic()))
        for gate, lab in chain:
            cwd, argv, env = argv_of(name, gate, lab)
            s, base, pid = time.monotonic() - t0, os.path.join(setdir, f"{name}-{gate}"), None
            try:
                p = start(argv, cwd, env, base)
                pid, rc = p.pid, p.wait()
            except OSError:
                rc = 127
            rec = {"agent": name, "gate": gate, "label": lab,
                   "start_s": round(s, 2), "end_s": round(time.monotonic() - t0, 2), "exit": rc}
            if arm in FALLBACK:
                err = read(base + ".err")
                rec.update(pid=pid, fallback=fallback_line(arm, err), guard_lines=guard_lines(err))
            elif arm in CORESLOTS:
                rec.update(kept_lines=kept_lines(read(base + ".err")))
            recs.append(rec)

    over, out_procs = threading.Event(), {}

    def outsider(name, g, secs, t):  # unmanaged: no guard, never an agent; it starts unless the set is over
        if over.wait(max(0.0, t0 + t - time.monotonic())):
            return
        try:
            p = start(hog, setdir, outside_env(name, g, secs), os.path.join(setdir, name))
        except OSError:
            return
        out_procs[name] = [time.monotonic() - t0, p, None]
        p.wait()
        out_procs[name][2] = time.monotonic() - t0

    threads = [threading.Thread(target=agent, args=(n, plan[n]), daemon=True) for n in plan]
    xthreads = [threading.Thread(target=outsider, args=x, daemon=True) for x in outside]
    for t in threads + xthreads:
        t.start()
    samples, reason = watch(lambda: not any(t.is_alive() for t in threads), t0,
                            guard_for(None, a.set_cap_s))
    over.set()  # the agents are done: an outside hog not yet started never starts, a running one is stopped
    stopped = set()
    for name, (_, p, _) in list(out_procs.items()):
        if p.poll() is None:
            stopped.add(name)
            stop_group(p)
    for t in xthreads:
        t.join()
    outside_recs = []
    for name, g, secs, t in outside:
        s0, p, e = out_procs.get(name, (None, None, None))
        outside_recs.append({"name": name, "gib": g, "hold_s": secs, "planned_start_s": t, "started": p is not None,
                             "start_s": None if s0 is None else round(s0, 2), "end_s": None if e is None else round(e, 2),
                             "exit": None if p is None else p.returncode, "stopped_at_set_end": name in stopped})
    if reason:
        PROCS.stop()
        for t in threads:
            t.join()
        PROCS.stopping = False  # the next set of a sequence may start
    left = docker_cleanup(CONTAINERS.pop()) if uses_docker else []
    unpin_needs()
    run_lines = runlog_since(state, run_off) if arm in CORESLOTS else []
    ctr_rows = [r for r in recs if r["gate"] == "container"]
    ctrs = container_recs(ctr_rows, [x for x in run_lines if str(x.get("label")).startswith("ctr:hog-")],
                          int(wall0.timestamp() * 1e9), arm in CORESLOTS)
    recs = [r for r in recs if r["gate"] != "container"]
    vm1 = vm_counters(sh("vm_stat"))
    rival = None
    if dm:
        dm.stop()
        DAEMONS.pop(arm, None)
        home, clean = os.path.join(a.out, RIVAL_HOME[arm]), scrubber(a)
        tables = export_rival(arm, home, os.path.join(setdir, "rival"), clean)
        dtext = daemon_log_since(dlog, doff)
        with open(os.path.join(setdir, "rival", "daemon.log"), "w") as f:
            f.write(clean(dtext))
        rival = {"daemon_lines": [clean(x) for x in guard_lines(dtext, 200)]}
        if arm == "T":
            jobs = ts_jobs(tables, {r.get("pid") for r in recs})
            for r in recs:
                r["rival_job"] = jobs.get(r.get("pid"))
            rival["merged"] = [f"{r['agent']}-{r['gate']}" for r in recs if merged(r.get("rival_job"))]
        else:
            rival["history"] = hr_history(home, wall0.timestamp() - 1)
    swaps = [s["swap_mib"] for s in samples if s["swap_mib"] is not None]
    verdicts = {}
    for name in plan:
        mine = [r for r in recs if r["agent"] == name]
        if not mine:  # a container, recorded apart
            continue
        verdicts[name] = {"arrive_s": arrive[name], "verdict_s": round(max(r["end_s"] for r in mine) - arrive[name], 2),
                          "exit": next((r["exit"] for r in mine if r["exit"]), 0)}
    if arm in CORESLOTS:
        with open(os.path.join(setdir, "watch.jsonl"), "w") as f:
            f.write(log_since(state, "watch.jsonl", watch_off))
    rec = {"tag": tag, "arm": arm, "mix": a.mix, "slots": slots, "sem_fifo": arm == "S", "order": order,
           "stagger_s": a.stagger_s, "started": wall0.isoformat(timespec="seconds"), "cooldown": cd,
           "thermal_start": th, "stopped_by": reason, "gates": sorted(recs, key=lambda r: (r["agent"], r["start_s"])),
           "agents": verdicts, "makespan_s": max(r["end_s"] for r in recs + ctr_rows),
           "swap_mib": {"start": swaps[0] if swaps else None, "end": swaps[-1] if swaps else None,
                        "peak": max(swaps) if swaps else None},
           "vm_delta": {k: vm1.get(k, 0) - v for k, v in vm0.items()}, "samples": samples,
           "runlog": run_lines}
    if a.containers:
        rec["containers"] = ctrs
        rec["containers_left"] = len(left)
    if fill:
        rec["fill"] = fill
    if a.docker_up:
        rec["vm"] = {"start": vm_start, "end": vm_reading(a.sockprobe)}
    if arm == "D":
        rec["docker"] = {"mem_gib": {gt: a.docker_mem.get(gt) for n in order for gt in AGENTS[n]},
                         **dk, "containers_left": len(left)}
    if rival is not None:
        rec["rival"] = rival
    rec["docker_vm"] = {k: v for k, v in vm.items() if k != "ok"}
    rec["docker_vm"]["up_at_end"] = docker_vm_up(ps())
    if rec["docker_vm"]["up_at_end"] != vm_up:
        print(f"{tag} {arm}: the Docker VM was {'down' if vm_up else 'up'} at the end of the set", file=sys.stderr)
    if pins:
        rec.update(need_scale=a.need_scale, needs_learned_mib=pins[0], needs_pinned=pins[1])
    if newcomers:
        rec["newcomers"] = [{"agent": n, "gate": gt, "label": lab, "start_s": t} for n, gt, lab, t in newcomers]
    if outside:
        rec["outside"] = outside_recs
    append(os.path.join(a.out, "sets.jsonl"), rec)
    warn = sum((s["level"] or 1) >= 2 for s in samples)
    fb = [r["agent"] + "-" + r["gate"] for r in recs if r.get("fallback")]
    mg = (rival or {}).get("merged")
    print(f"{tag} {arm}: cooldown {cd['cooldown_s']} s, makespan {rec['makespan_s']} s, warn+ {warn} s,"
          f" exits {[r['exit'] for r in rec['gates']]}" + (f", UNGATED {fb}" if fb else "")
          + (f", containers exits {[c['exit'] for c in ctrs]} waited {[c['waited_s'] for c in ctrs]}" if a.containers else "")
          + (f", fill exit {fill['exit']} in {fill['s']} s" if fill else "")
          + (f", VM footprint {vm_start['footprint_mib']} MiB, free {vm_start['free_mib']} MiB" if vm_start else "")
          + (f", MERGED {mg}" if mg else ""), flush=True)


def run_pairs(a):
    for k, (tag, arm) in enumerate(abba(a.first, a.last, a.vs, a.prefix)):
        run_set(a, arm, tag, a.slots if arm == "S" else None, a.orders[k // 2] if a.orders else None)


def run_tune(a):
    for n in (1, 2, 3):
        run_set(a, "S", f"tune-S{n}", n)


def demo_dir(a):
    return os.path.join(a.out, "demo")


def hog_env(log, step_mib, seconds, slow_pct=None):
    """The environment that sizes one run of hogenv.py (its command line is the same for every run)."""
    env = {"AIR_HOG_LOG": log, "AIR_HOG_STEP_MIB": str(step_mib), "AIR_HOG_HOLD_S": "3600",
           "AIR_HOG_SECONDS": str(seconds)}
    if slow_pct is not None:
        env["AIR_HOG_SLOW_PCT"] = str(slow_pct)
    return env


# What each guard keys a workload by: a hog differs from its teach only by label (K) or not at all
KEYS_BY = {"K": "the label (--label demo-hog or demo-hog-S)", "O": "the label (--label demo-hog or demo-hog-S)",
           "H": "the command line and its directory (headroom's v2 key; its label is shown, not keyed)",
           "T": "the command line and its working tree (Turnstile's key)"}


def demo_guard(a, arm, state):
    """(argv of a guarded hog under label, its environment) for the demo's arm."""
    hog = [sys.executable, "-I", HOGENV]

    def under(lab):
        if arm in CORESLOTS:
            return wrap(coreslot_bin(a, arm), lab, hog)
        if arm == "H":
            return hr_argv(a.headroom, lab, heavy(hog, launcher(a)))
        return ts_argv(a.turnstile, "test", hog)
    return under, (coreslot_env(state) if arm in CORESLOTS else rival_env(arm, state, os.environ))


def teach_one(a, arm, state, under, env, lab, secs, log, base):
    """One 256 MiB hog for secs under lab: (exit, the run-log line that counts for K or O, or None)."""
    off = log_size(state, "runs.jsonl")
    rc = start(under(lab), os.path.dirname(base), dict(env, **hog_env(log, 256, secs)), base).wait()
    line = next((r for r in runlog_since(state, off) if r.get("label") == lab), None) if arm in CORESLOTS else None
    return rc, line


def counted(line):
    """Whether a coreslot run-log line is a counted run (labelled, not fail-open, not stopped)."""
    return bool(line and line.get("label") and not line.get("fail_open") and not line.get("stops"))


def taught_summary_path(taught):
    return taught.rstrip(os.sep) + ".json"


def demo_state(a, arm, d):
    if arm in CORESLOTS:
        return coreslot_state(a, arm, d)
    return os.path.join(d, RIVAL_HOME[arm])


def copy_taught(src, dst, arm):
    """The taught state into the demo's fresh state directory: everything for coreslot, a rival's
    home without its sockets and locks (its daemon makes them anew)."""
    ignore = None if arm in CORESLOTS else shutil.ignore_patterns("*.sock", "*.lock")
    shutil.copytree(src, dst, ignore=ignore, symlinks=True)
    os.chmod(dst, 0o700)


def run_demo_teach(a):
    """Teaches each label of --hogs --runs small (256 MiB) runs of its own duration under the arm's
    guard, into OUT/taught-<arm>/, a state directory kept in the record, so that every demo of a
    night can start from the same learned state (demo --from-taught); the keep rule of a stop round
    needs at least 10 counted runs of the victim's label."""
    arm = a.arm
    taught = os.path.join(a.out, f"taught-{arm}")
    logs = taught + "-runs"
    _, teaches = demo_plan(a.hogs, 1, 1, a.teach_s)
    under, env = demo_guard(a, arm, taught)
    if a.dry:
        for r in range(1, a.runs + 1):
            for lab, secs in teaches:
                e = hog_env(os.path.join(logs, f"{lab}-{r}.jsonl"), 256, secs)
                print(f"teach {lab} run {r}: {' '.join(f'{k}={v}' for k, v in e.items())} {shlex.join(under(lab))}")
        print(f"into {taught} (kept in the record); summary {taught_summary_path(taught)}")
        return
    if os.path.exists(taught):
        sys.exit(f"{taught} exists: a taught state is made once")
    os.makedirs(logs, exist_ok=True)
    if arm in CORESLOTS:
        make_state(taught)
    dm = None
    if arm in RIVAL_HOME:
        dm = DAEMONS[arm] = Daemon(arm, rival_bin(a, arm), taught, os.path.join(logs, f"daemon-{arm.lower()}"))
        dm.start()
    labels = {lab: {"seconds": secs, "exits": [], "counted": 0} for lab, secs in teaches}
    for r in range(1, a.runs + 1):
        for lab, secs in teaches:
            rc, line = teach_one(a, arm, taught, under, env, lab, secs, os.path.join(logs, f"{lab}-{r}.jsonl"),
                                 os.path.join(logs, f"{lab}-{r}"))
            labels[lab]["exits"].append(rc)
            labels[lab]["counted"] += counted(line) if arm in CORESLOTS else (rc == 0)
            print(f"teach {lab} run {r}: exit {rc}", flush=True)
    if dm:
        dm.stop()
        DAEMONS.pop(arm, None)
    summary = {"arm": arm, "hogs_spec": a.hogs, "runs": a.runs, "labels": labels,
               "copyable": True, "keys_by": KEYS_BY[arm]}
    if arm in CORESLOTS:
        r = subprocess.run([coreslot_bin(a, arm), "stats", "--json"], capture_output=True, text=True, env=coreslot_env(taught))
        try:
            summary["stats"] = json.loads(r.stdout)
        except ValueError:
            summary["stats"] = None
    with open(taught_summary_path(taught), "w") as f:
        f.write(scrubber(a)(json.dumps(summary, indent=1)))
    short = [lab for lab, v in labels.items() if v["counted"] < 10]
    print(f"taught {taught}: " + ", ".join(f"{lab} {v['counted']} counted" for lab, v in labels.items())
          + (f"; under 10 for {', '.join(short)}: the keep rule cannot fire for them" if short else ""), flush=True)


def check_taught(taught, arm, labels):
    """Why taught cannot seed this demo, or None: its summary names its arm and the labels it taught."""
    try:
        with open(taught_summary_path(taught)) as f:
            summary = json.load(f)
    except (OSError, ValueError):
        return f"--from-taught {taught}: no summary {taught_summary_path(taught)} (made by demo-teach)", None
    if not os.path.isdir(taught):
        return f"--from-taught {taught}: no such state directory", None
    if summary.get("arm") != arm:
        return f"--from-taught {taught}: taught under {summary.get('arm')}, not {arm}", None
    missing = sorted(set(labels) - set(summary.get("labels") or {}))
    if missing:
        return f"--from-taught {taught}: no taught runs of {', '.join(missing)}", None
    return None, summary


def run_demo(a):
    d, arm = demo_dir(a), a.arm
    state = demo_state(a, arm, d)
    mem_gib = int(sh("sysctl", "-n", "hw.memsize") or 0) / 2**30
    gib = a.hog_gib or (0.125 if a.smoke else max(0.5, round(mem_gib * 0.375 * 2) / 2))
    spec, teaches = demo_plan(a.hogs, gib, a.hog_s, a.teach_s)
    under, env = demo_guard(a, arm, state)
    one = len(teaches) == 1 and teaches[0][0] == "demo-hog"  # the earlier runs' file names
    hog = [sys.executable, "-I", HOGENV]

    def tname(lab):
        return "teach" if one else f"teach-{lab}"
    taught_from = None
    if a.from_taught:
        problem, taught_from = check_taught(a.from_taught, arm, [lab for lab, _ in teaches])
        if problem:
            sys.exit(problem)
    hogs = [(under(lab), hog_env(os.path.join(d, f"hog-{i}.jsonl"), int(g * 1024), s, 0), t)
            for i, (g, s, lab, t) in enumerate(spec, 1)]
    if a.dry:
        print(f"demo arm {arm}, state: {state} " + ("([watch] sample_log = true, every other key its default)"
                                                    if arm in CORESLOTS else "(the rival's defaults)")
              + f"; keyed by {KEYS_BY[arm]}")
        if a.from_taught:
            print(f"from taught: copy {a.from_taught} into {state}; no teaching run")
        for lab, secs in ([] if a.from_taught else teaches):
            e = hog_env(os.path.join(d, tname(lab) + ".jsonl"), 256, secs)
            until = f"the run log has a tick_share for {lab}" if arm in CORESLOTS else "one exits 0"
            print(f"teach {lab} (up to 3 times, until {until}): {' '.join(f'{k}={v}' for k, v in e.items())} {shlex.join(under(lab))}")
        for i, (h, e, t) in enumerate(hogs, 1):
            print(f"hog {i} (at +{t:g} s): {' '.join(f'{k}={v}' for k, v in e.items())} {shlex.join(h)}")
        print(f"guard: stop everything when swap used grows {SWAP_STOP_MIB} MiB or after {a.cap_s} s")
        return
    os.makedirs(d, exist_ok=True)
    if a.from_taught:
        copy_taught(a.from_taught, state, arm)
    elif arm in CORESLOTS:
        make_state(state)
    dm = None
    if arm in RIVAL_HOME:
        dlog = os.path.join(d, f"daemon-{arm.lower()}")
        dm = DAEMONS[arm] = Daemon(arm, rival_bin(a, arm), state, dlog)
        dm.start()
    taught = {}
    for lab, secs in ([] if a.from_taught else teaches):
        learned = None
        for i in range(1, 4):
            rc, line = teach_one(a, arm, state, under, env, lab, secs, os.path.join(d, tname(lab) + ".jsonl"),
                                 os.path.join(d, f"{tname(lab)}-{i}"))
            if arm in CORESLOTS:
                learned = line if line and line.get("tick_share") is not None and not line.get("stops") else None
            elif rc == 0:  # a rival learns a command's peak from its first run that succeeds
                learned = {"attempt": i, "exit": rc, "fallback": fallback_line(arm, read(os.path.join(d, f"{tname(lab)}-{i}.err")))}
            if learned:
                break
        if not learned:
            sys.exit(f"demo: three teaching runs left {lab} without a "
                     + ("normal share; nothing to judge a stop by" if arm in CORESLOTS else "successful run"))
        taught[lab] = learned
    learned = {"from_taught": taught_from} if a.from_taught else taught["demo-hog"] if one else taught
    cd = cooldown(a.cool_min_s, a.cool_max_s)
    off, t0, swap0 = log_size(state, "runs.jsonl"), time.monotonic(), reading()[1]
    procs = {}
    for i, (h, e, t) in sorted(enumerate(hogs, 1), key=lambda x: (x[1][2], x[0])):  # by planned start
        time.sleep(max(0.0, t0 + t - time.monotonic()))
        procs[i] = (time.monotonic() - t0, start(h, d, dict(env, **e), os.path.join(d, f"hog-{i}")))
    procs = [procs[i] for i in sorted(procs)]
    samples, reason = watch(lambda: all(p.poll() is not None for _, p in procs), t0, guard_for(swap0, a.cap_s))
    if reason:
        PROCS.stop()
    jobs = {}
    if dm:
        dm.stop()
        DAEMONS.pop(arm, None)
        clean = scrubber(a)
        tables = export_rival(arm, state, os.path.join(d, "rival"), clean)
        jobs = ts_jobs(tables, {p.pid for _, p in procs})
    runs = []
    for i, (s, p) in enumerate(procs, 1):
        err = read(os.path.join(d, f"hog-{i}.err"))
        attempts = read(os.path.join(d, f"hog-{i}.jsonl")).count('"event": "start"')
        g, hold, lab, planned = spec[i - 1]
        r = {"hog": i, "gib": g, "hold_s": hold, "label": lab, "planned_start_s": planned,
             "start_s": round(s, 1), "exit": p.wait(), "attempts": attempts, "restarts": max(0, attempts - 1)}
        if arm in CORESLOTS:
            r.update(stops=len(re.findall(r"^coreslot: memory stop \d", err, re.M)), gave_up="coreslot: gave up after" in err,
                     kept=len(kept_lines(err)))
        else:  # a rival's restart follows its stop; a pause or freeze keeps the run and is counted apart
            job = jobs.get(p.pid)
            r.update(stops=max(0, attempts - 1), gave_up="gave up" in err, fallback=fallback_line(arm, err),
                     guard_lines=guard_lines(err),
                     pauses=len([x for x in err.splitlines() if re.search(r"paus|froze|frozen|freez", x, re.I)])
                     + (1 if job and job.get("paused_for") else 0),
                     paused_s=(job or {}).get("paused_for"), rival_job=job, merged=merged(job))
        runs.append(r)
    if arm in CORESLOTS:
        with open(os.path.join(d, "watch.jsonl"), "w") as f:
            f.write(log_since(state, "watch.jsonl", 0))
    gibs = sorted({g for g, _, _, _ in spec})
    rec = {"arm": arm, "keys_by": KEYS_BY[arm], "hog_command": hog,
           "hog_gib": gibs[0] if len(gibs) == 1 else [g for g, _, _, _ in spec],
           "hog_s": a.hog_s if one else [s for _, s, _, _ in spec], "teach_s": dict(teaches),
           "hogs_spec": a.hogs, "taught": learned, "cooldown": cd, "stopped_by": reason,
           "end_s": round(time.monotonic() - t0, 1), "swap_start_mib": swap0, "hogs": runs,
           "runlog": runlog_since(state, off) if arm in CORESLOTS else [], "samples": samples}
    with open(os.path.join(d, "demo.json"), "w") as f:
        f.write(scrubber(a)(json.dumps(rec, indent=1)) if a.from_taught else json.dumps(rec, indent=1))
    print(f"demo {arm}: stopped_by {reason}, hogs {runs}", flush=True)


def run_vm(a):
    """`vm up`, `vm fresh` (stopped, then started) or `vm down`: exit 0 when the VM holds that state."""
    ensure_vm(a.want != "down", f"vm {a.want}", fresh=a.want == "fresh")
    return 0


def go_results(text):
    """(passed, [failed test names]) from `go test -v` output, subtests left out."""
    passed = re.findall(r"^\s*--- PASS: (\S+) ", text, re.M)
    failed = re.findall(r"^\s*--- FAIL: (\S+) ", text, re.M)
    return [t for t in passed if "/" not in t], [t for t in failed if "/" not in t]


LOAD_PY = "import sys, time\nend = time.time() + float(sys.argv[1])\nwhile time.time() < end:\n    sum(range(1000))\n"
GATE = "~/.local/bin/gate"


def run_flakes(a):
    """The tests, under the machine's gate as its index says, beside about 2 x the core count of CPU
    load, all bounded by --bound-s. Exploratory: its outcome fails nothing, so this returns 0 unless
    the command never ran."""
    n, wall0 = 2 * (os.cpu_count() or 1), time.time()
    argv = [os.path.expanduser(GATE), "check:gotest", "--", "go", "test", "-v", "-tags", "coreslot_testhooks",
            f"-count={a.count}", "-run", a.tests, "./conformance/"]
    env = {k: v for k, v in os.environ.items() if k != "CORESLOT_STATE_DIR"}  # the machine's own budget
    base = a.log + ".go"
    load = [start([sys.executable, "-I", "-c", LOAD_PY, str(a.bound_s)], a.tree, env, f"{base}.load{i}") for i in range(n)]
    p = start(argv, a.tree, env, base)
    try:
        rc, cut = p.wait(a.bound_s), False
    except subprocess.TimeoutExpired:
        rc, cut = stop_group(p), True
    for q in load:
        stop_group(q, 2)
    for i in range(n):
        for x in (".out", ".err"):
            os.unlink(f"{base}.load{i}{x}")
    out, err = read(base + ".out"), read(base + ".err")
    passed, failed = go_results(out)
    waits = [x for x in err.splitlines() if x.startswith("coreslot: waiting")]
    with open(a.log, "w") as f:
        f.write(f"exit {rc}; {'cut at the bound' if cut else 'ended by itself'} after {round(time.time() - wall0)} s,"
                f" bound {a.bound_s} s; load {n} processes; count {a.count}; {' '.join(argv[2:])}\n"
                f"passes {len(passed)}; failures {len(failed)}\nfailing tests: {sorted(set(failed)) or 'none'}\n"
                f"gate's wait lines: {len(waits)}\n" + "".join(x + "\n" for x in waits))
        f.write("".join(x + "\n" for x in out.splitlines() if re.match(r"^\s*--- FAIL: ", x)))
    print(read(a.log).splitlines()[0], flush=True)
    return 0 if passed or failed else 1


def main(argv=None):
    global PROCS
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--coreslot", required=True, help="the coreslot build under test (arm K)")
    ap.add_argument("--coreslot-old", help="the coreslot release it is compared with (arm O), such as v0.4.1")
    ap.add_argument("--headroom", help="the directory of headroom 0.4.14's headroom and headroomd")
    ap.add_argument("--turnstile", help="the directory of Turnstile 0.10.0's turnstile")
    ap.add_argument("--docker-mem", help="gate=G,.. the D arm's --memory in whole GiB"
                    " (default: 1.25 x the gate's largest container peak in learn --arm D, rounded up)")
    ap.add_argument("--stand", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--cool-min-s", type=float, default=15)
    ap.add_argument("--cool-max-s", type=float, default=120)
    ap.add_argument("--set-cap-s", type=float, default=900)
    ap.add_argument("--mix", choices=("full", "light"), default="full")
    ap.add_argument("--stagger-s", type=float, default=0.0, help="between arrivals in a set's order")
    ap.add_argument("--need-scale", type=float, help="pin each K set's label needs to X x their learned needs")
    ap.add_argument("--newcomer", action="append", default=[], metavar="GATE@START_S",
                    help="an extra agent N1 (N2..) running GATE from START_S under a label never seen (K and O only)")
    ap.add_argument("--outside", action="append", default=[], metavar="GIB:SECONDS@START_S",
                    help="an unmanaged hog from START_S, holding GIB for SECONDS, stopped at the set's end")
    ap.add_argument("--docker-up", action="store_true", help="every arm's set runs with the VM up, none restarts it")
    ap.add_argument("--sockprobe", help="sockprobe's path, to read the VM's footprint (with --docker-up)")
    ap.add_argument("--containers", metavar="N:MIB:SLEEP_S@GAP_S",
                    help="N containers in each set, each under the arm's wrapper (K, O and F sets)")
    ap.add_argument("--fill-vm", action="store_true", help="before each set, fill the VM to its ceiling and let that end")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ln = sub.add_parser("learn")
    ln.add_argument("--runs", type=int, help="alone runs of each gate (default 3; a rival's max(3, its threshold))")
    ln.add_argument("--arm", choices=("K", "O", "H", "T", "D"), default="K")
    s = sub.add_parser("set")
    s.add_argument("arm", choices=("F", "K", "S", "H", "T", "D", "O"))
    s.add_argument("--tag", required=True)
    s.add_argument("--slots", type=int)
    s.add_argument("--order", help="agent names in arrival order, such as A3,A4,A1,A2")
    p = sub.add_parser("pairs")
    p.add_argument("--first", type=int, default=1)
    p.add_argument("--last", type=int, default=5)
    p.add_argument("--vs", choices=("F", "S", "H", "T", "D", "O"), default="F")
    p.add_argument("--slots", type=int)
    p.add_argument("--prefix", help="the tags' prefix (default: the --vs arm's, light- in front with --mix light)")
    p.add_argument("--orders", help="one arrival order per pair, separated by ;")
    sub.add_parser("tune")
    v = sub.add_parser("vm", help="bring the Docker VM to a state and exit")
    v.add_argument("want", choices=("up", "fresh", "down"))
    fl = sub.add_parser("flakes", help="Go tests under the gate beside a CPU load, bounded")
    fl.add_argument("--tree", required=True)
    fl.add_argument("--tests", required=True)
    fl.add_argument("--count", type=int, default=20)
    fl.add_argument("--bound-s", type=int, default=2700)
    fl.add_argument("--log", required=True)
    sub.add_parser("scrub", help="name this machine's paths in every text file of OUT (after a run)")
    dt = sub.add_parser("demo-teach", help="teach each label of --hogs --runs runs into OUT/taught-ARM/")
    dt.add_argument("--arm", choices=("K", "O", "H", "T"), default="K")
    dt.add_argument("--hogs", default="3")
    dt.add_argument("--runs", type=int, default=10, help="runs per label (the keep rule needs at least 10)")
    dt.add_argument("--teach-s", type=int, default=30, help="the duration of demo-hog's runs, for --hogs N")
    d = sub.add_parser("demo")
    d.add_argument("--arm", choices=("K", "O", "H", "T"), default="K")
    d.add_argument("--from-taught", help="a taught state (OUT/taught-ARM of demo-teach) to start from, no teaching")
    d.add_argument("--hogs", default="3", help="N hogs of --hog-gib for --hog-s, or GIB:SECONDS[@START_S],.. one hog each")
    d.add_argument("--hog-gib", type=float, default=0, help="each hog's size (default 3/8 of memory)")
    d.add_argument("--hog-s", type=int, default=90)
    d.add_argument("--teach-s", type=int, default=30)
    d.add_argument("--cap-s", type=float, default=600)
    a = ap.parse_args(argv)
    for name in ("headroom", "turnstile", "coreslot_old"):
        setattr(a, name, getattr(a, name) and os.path.abspath(getattr(a, name)))
    if a.cmd == "scrub":
        a.out, a.stand = os.path.abspath(a.out), os.path.abspath(a.stand)
        changed = scrub_tree(a.out, scrubber(a))
        print(f"scrubbed {len(changed)} files in {a.out}")
        return 0
    if a.cmd == "vm":
        return run_vm(a)
    if a.cmd == "learn":
        a.runs = learn_runs(a.arm, a.runs)
    if a.cmd == "pairs" and a.vs == "S" and not (a.slots or 0) > 0:
        ap.error("an S set needs --slots N")
    try:
        a.newcomer = [parse_newcomer(x) for x in a.newcomer]
        a.outside = [parse_outside(x) for x in a.outside]
        a.containers = parse_containers(a.containers) if a.containers else None
    except ValueError as e:
        ap.error(str(e))
    if a.cmd == "flakes":
        a.out, a.log, a.tree = os.path.abspath(a.out), os.path.abspath(a.log), os.path.abspath(a.tree)
        os.makedirs(a.out, exist_ok=True)
        PROCS = Procs(os.path.join(a.out, "live.json"))
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, lambda n, _: sys.exit(128 + n))
        try:
            return run_flakes(a)
        finally:
            PROCS.stop()
    if (a.newcomer or a.outside) and a.cmd not in ("set", "pairs"):
        ap.error("--newcomer and --outside go with a set or pairs")
    if a.newcomer and not arms_of(a) <= set(CORESLOTS):
        ap.error("--newcomer: K and O sets only (a rival keys a command by its line, not by its label)")
    if a.docker_up and a.cmd not in ("set", "pairs", "learn"):
        ap.error("--docker-up goes with a set, pairs or learn")
    if (a.containers or a.fill_vm) and a.cmd not in ("set", "pairs"):
        ap.error("--containers and --fill-vm go with a set or pairs")
    if (a.containers or a.fill_vm) and not a.docker_up:
        ap.error("--containers and --fill-vm: the VM has to be up, give --docker-up")
    if a.containers and a.fill_vm:
        ap.error("--containers or --fill-vm: a set is one part or the other")
    if a.docker_up and not a.sockprobe and a.cmd != "learn":
        ap.error("--docker-up needs --sockprobe BIN: the record names the VM's footprint")
    if a.docker_up and not arms_of(a) <= {"F", *CORESLOTS}:
        ap.error("--docker-up: F, K and O sets only (the D arm restarts the VM, a rival runs in its own state)")
    scen = scenarios_of(a.need_scale, a.newcomer, a.outside)
    part = "ctr-" if a.containers else "vm-" if a.fill_vm else ""
    if a.cmd == "pairs" and a.prefix is None:
        a.prefix = default_prefix(a.vs, a.slots, a.mix, scen)
    if a.need_scale is not None and not (a.need_scale > 0 and set(CORESLOTS) & arms_of(a) and a.cmd in ("set", "pairs")):
        ap.error("--need-scale X: X above 0, for a K or O set or pairs")
    if a.cmd in ("demo", "demo-teach"):
        try:
            parse_hogs(a.hogs, 1, 1)
        except ValueError:
            ap.error(f"--hogs {a.hogs}: want N, or GIB:SECONDS[@START_S],.. such as 6:120@0,6:120@1,4:30@12")
    if a.cmd == "demo-teach" and a.runs < 1:
        ap.error("--runs N: at least 1")
    if a.cmd == "demo" and a.from_taught:
        a.from_taught = os.path.abspath(a.from_taught)
    tags = {"set": lambda: [(a.tag, a.arm)], "pairs": lambda: abba(a.first, a.last, a.vs, a.prefix),
            "tune": lambda: [("tune-S1", "S")]}.get(a.cmd, list)()
    for tag, arm in tags:
        if arm == "S" and a.cmd != "tune" and not (a.slots or 0) > 0:
            ap.error("an S set needs --slots N")
        problem = tag_problem(tag, arm, a.mix, 1 if a.cmd == "tune" else a.slots, scen, part)
        if problem:
            ap.error(problem)
    arms = arms_of(a)
    for arm, name in (("H", "headroom"), ("T", "turnstile"), ("O", "coreslot_old")):
        if arm in arms and not getattr(a, name):
            flag = "--" + name.replace("_", "-")
            ap.error(f"{'an' if arm in 'HO' else 'a'} {arm} phase needs {flag} " + ("PATH" if arm == "O" else "DIR"))
    given = {"set": lambda: a.order and [a.order], "pairs": lambda: a.orders and a.orders.split(";")}.get(a.cmd, list)()
    orders = [o.strip().split(",") for o in given or []]
    if any(sorted(o) != sorted(agents(a.mix)) for o in orders):
        ap.error(f"an order must name each of {', '.join(agents(a.mix))} once")
    if a.cmd == "pairs" and orders and len(orders) != a.last - a.first + 1:
        ap.error(f"--orders: want one order for each of pairs {a.first}..{a.last}")
    a.order, a.orders = (orders or [None])[0], orders
    a.out, a.stand = os.path.abspath(a.out), os.path.abspath(a.stand)
    CORESLOT_RESTART.clear()
    CORESLOT_RESTART.update({b: detect_restart(b) for b in {a.coreslot, a.coreslot_old} if b})
    try:
        given_mem = parse_mem(a.docker_mem)
    except ValueError as e:
        ap.error(str(e))
    a.docker_mem = docker_mem(analyse_load(os.path.join(a.out, "learn-d.jsonl")), given_mem)
    if "D" in arms and a.cmd != "learn":
        need = {g for n in agents(a.mix) for g in AGENTS[n]}
        missing = sorted(need - set(a.docker_mem))
        if missing:
            ap.error(f"the D arm has no memory size for {', '.join(missing)}: run learn --arm D in this --out first,"
                     " or give --docker-mem gate=G,..")
    PROCS = Procs(os.path.join(a.out, "live.json"))
    left = PROCS.alive()
    if left:
        print("a process of an earlier set is still alive; stop it by pid first:",
              *[f"{p} {c[1]}" for p, c in left.items()], sep="\n  ", file=sys.stderr)
        if not a.dry:
            return 3
    if a.cmd == "demo" and os.path.exists(demo_dir(a)) and not a.dry:
        print(f"{demo_dir(a)} exists: a demo is recorded once", file=sys.stderr)
        return 2
    if not a.smoke:
        bad = {n: h for n, h in meta(a, a.cmd)["stand"].items() if h != CHECKOUTS[n]}
        if bad:
            print(f"the stand is not at its pins: {bad}", file=sys.stderr)
            if not a.dry:
                return 2
    phase = {"learn": run_learn, "set": lambda a: run_set(a, a.arm, a.tag, a.slots if a.arm == "S" else None, a.order), "pairs": run_pairs,
             "tune": run_tune, "demo": run_demo, "demo-teach": run_demo_teach}[a.cmd]
    if a.dry:
        print(f"state: {os.path.join(a.out, 'state')}; cooldown {a.cool_min_s}..{a.cool_max_s} s")
        for arm in sorted(arms & set(RIVAL_HOME)):  # started around each of its sets, or its learn or demo
            home = os.path.join(demo_dir(a) if a.cmd == "demo" else a.out, RIVAL_HOME[arm])
            print(f"{arm} daemon: {shlex.join(daemon_argv(arm, rival_bin(a, arm)))}"
                  f" with {', '.join(f'{k}={v}' for k, v in rival_env(arm, home, {}).items())}")
        return phase(a)
    make_state(os.path.join(a.out, "state"))
    if "O" in arms:
        make_state(coreslot_state(a, "O"))
    append(os.path.join(a.out, "meta.jsonl"), meta(a, " ".join(sys.argv[1:] if argv is None else argv)))
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda n, _: sys.exit(128 + n))
    try:
        if "H" in arms and (a.smoke or a.cmd in ("demo", "demo-teach")):
            make_launcher(launcher(a))
        if a.cmd == "learn" and a.arm != "D" and a.docker_up:
            ensure_vm(True, a.cmd)  # --docker-up: the VM stays up, idle, as in every set of the run
        elif a.cmd in ("demo", "demo-teach") or a.cmd == "learn" and a.arm != "D":
            ensure_vm(False, a.cmd)  # learn runs with Docker stopped: an idle VM would be in what it measures
        phase(a)
    except KeyboardInterrupt:
        return 130
    finally:
        for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, signal.SIG_IGN)
        PROCS.stop()
        unpin_needs()
        for c in CONTAINERS:
            docker_cleanup(c)
        for dm in DAEMONS.values():
            dm.stop()
        DAEMONS.clear()
    return 0


def analyse_load(path):
    try:
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        return []


if __name__ == "__main__":
    sys.exit(main())
