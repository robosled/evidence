#!/usr/bin/env python3
"""Start up to three clean sessions of one agent on clones of a tiny public repository, read their footprint
every 5 s, and end them. clean.py OUT.csv claude|codex CLONE...
claude: print mode with a stream-json input, which stays open between turns; restricted, read-only tools, no MCP.
codex: `codex exec`, one run per session, read-only sandbox, user configuration ignored (so no MCP servers)."""
import csv, ctypes, collections, datetime, json, os, subprocess, sys, threading, time
lib = ctypes.CDLL('/usr/lib/libproc.dylib')
def fp(pid):
    b = (ctypes.c_uint64 * 64)()
    return None if lib.proc_pid_rusage(pid, 4, ctypes.byref(b)) else (b[9], b[30])
def tree(root):
    kids = collections.defaultdict(list); nm = {}
    for l in subprocess.check_output(['ps', '-axo', 'pid=,ppid=,comm='], text=True).splitlines():
        p, q, c = l.split(None, 2); kids[int(q)].append(int(p)); nm[int(p)] = os.path.basename(c)
    out = []; todo = [root]
    while todo:
        p = todo.pop(); out.append((p, nm.get(p, ''))); todo += kids[p]
    return out
out, agent, clones = sys.argv[1], sys.argv[2], sys.argv[3:6]
env = {k: os.environ[k] for k in ('HOME', 'PATH', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'TMPDIR') if k in os.environ}
TASK = ('Read every file in this small repository one by one. Then say what each file is for, name five possible '
        'improvements, and make a table of the test cases. Then read the source again and correct your answer.')
IDLE, END = 90, 420
S = []
for d in clones:
    if agent == 'claude':
        cmd = ['claude', '-p', '--restricted', '--strict-mcp-config', '--tools', 'Read,Glob,Grep', '--model', 'haiku', '--verbose',
               '--no-session-persistence', '--input-format', 'stream-json', '--output-format', 'stream-json']
    else:
        cmd = ['codex', 'exec', '--ignore-user-config', '--ephemeral', '-s', 'read-only', '--json', TASK]
    s = dict(p=subprocess.Popen(cmd, cwd=d, env=env, stdin=subprocess.PIPE if agent == 'claude' else subprocess.DEVNULL,
             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), lines=[], phase='idle-before' if agent == 'claude' else 'work')
    def rd(s=s):
        for l in s['p'].stdout:
            s['lines'].append(l)
            if '"type":"result"' in l: s['phase'] = 'idle-after'
    threading.Thread(target=rd, daemon=True).start(); S.append(s)
t0 = time.time(); sent = False; new = not os.path.exists(out)
f = open(out, 'a', newline=''); w = csv.writer(f)
if new: w.writerow(['time', 'session', 'agent', 'phase', 'since_start_s', 'agent_mib', 'agent_lifetime_peak_mib', 'other_mib', 'other_processes'])
while time.time() - t0 < END and any(s['p'].poll() is None for s in S):
    if agent == 'claude' and not sent and time.time() - t0 > IDLE:
        for s in S:
            s['phase'] = 'work'; s['p'].stdin.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': TASK}}) + '\n'); s['p'].stdin.flush()
        sent = True
    for i, s in enumerate(S, 1):
        if s['p'].poll() is not None: continue
        a = o = pk = n = 0
        for p, c in tree(s['p'].pid):
            u = fp(p)
            if not u: continue
            if p == s['p'].pid or c == agent: a += u[0]; pk = max(pk, u[1])
            else: o += u[0]; n += 1
        w.writerow([datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), f'clean-{agent}-{i}', agent, s['phase'], round(time.time() - t0),
                    round(a / 1048576, 1), round(pk / 1048576, 1), round(o / 1048576, 1), n])
    f.flush(); time.sleep(5 if agent == 'claude' else 2)
for i, s in enumerate(S, 1):
    if agent == 'claude' and s['p'].poll() is None: s['p'].stdin.close()
    try: s['p'].wait(15)
    except subprocess.TimeoutExpired: s['p'].terminate(); s['p'].wait()
    print(i, s['p'].returncode, len(s['lines']), 'lines; last:', s['lines'][-1][:300] if s['lines'] else '')
