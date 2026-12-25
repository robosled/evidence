#!/usr/bin/env python3
"""One `codex app-server` (what the Codex terminal and app talk to), up to three threads on clones of a tiny public
repository, one task each, read-only sandbox. Reads the footprint: empty, one thread at work, idle, three threads, idle.
codex_server.py OUT.csv CLONE CLONE CLONE"""
import csv, datetime, json, os, subprocess, sys, threading, time
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'clean.py')).read().split('out, agent, clones')[0])
out, clones = sys.argv[1], sys.argv[2:5]
env = {k: os.environ[k] for k in ('HOME', 'PATH', 'USER', 'LOGNAME', 'SHELL', 'LANG', 'TMPDIR') if k in os.environ}
p = subprocess.Popen(['codex', 'app-server'], env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
got = {}; done = set(); n = 0
def rd():
    for l in p.stdout:
        try: d = json.loads(l)
        except ValueError: continue
        if 'id' in d and 'method' not in d: got[d['id']] = d
        elif d.get('method') == 'turn/completed': done.add(d['params'].get('threadId'))
        elif 'id' in d: p.stdin.write(json.dumps({'id': d['id'], 'error': {'code': -32000, 'message': 'declined'}}) + '\n'); p.stdin.flush()
threading.Thread(target=rd, daemon=True).start()
def call(m, a):
    global n; n += 1; i = n
    p.stdin.write(json.dumps({'id': i, 'method': m, 'params': a}) + '\n'); p.stdin.flush()
    t = time.time()
    while i not in got and time.time() - t < 60: time.sleep(.1)
    r = got.get(i, {})
    if 'result' not in r: print(m, 'failed:', str(r)[:300]); raise SystemExit(p.terminate())
    return r['result']
new = not os.path.exists(out); f = open(out, 'a', newline=''); w = csv.writer(f); t0 = time.time()
if new: w.writerow(['time', 'phase', 'threads', 'since_start_s', 'server_mib', 'server_lifetime_peak_mib', 'launcher_mib', 'other_mib', 'other_processes'])
def read(phase, k):
    s = pk = la = o = c = 0
    for q, nm in tree(p.pid):
        u = fp(q)
        if not u: continue
        if nm == 'codex': s += u[0]; pk = max(pk, u[1])
        elif q == p.pid: la = u[0]
        else: o += u[0]; c += 1
    M = lambda x: round(x / 1048576, 1)
    w.writerow([datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S'), phase, k, round(time.time() - t0), M(s), M(pk), M(la), M(o), c]); f.flush()
def hold(phase, k, sec):
    t = time.time()
    while time.time() - t < sec: read(phase, k); time.sleep(3)
TASK = ('Read every file in this small repository one by one. Then say what each file is for, name five possible '
        'improvements, and make a table of the test cases. Then read the source again and correct your answer.')
def start(d):
    r = call('thread/start', {'cwd': d, 'sandbox': 'read-only', 'approvalPolicy': 'never', 'ephemeral': True}); i = r['thread']['id']
    call('turn/start', {'threadId': i, 'input': [{'type': 'text', 'text': TASK}]}); return i
try:
    call('initialize', {'clientInfo': {'name': 'ram-measurement', 'title': 'ram', 'version': '1'}})
    p.stdin.write('{"method":"initialized"}\n'); p.stdin.flush(); hold('empty', 0, 20)
    ids = [start(clones[0])]; t = time.time()
    while not set(ids) <= done and time.time() - t < 240: read('work', 1); time.sleep(3)
    hold('idle-after', 1, 90)
    ids += [start(d) for d in clones[1:]]; t = time.time()
    while not set(ids) <= done and time.time() - t < 240: read('work', 3); time.sleep(3)
    hold('idle-after', 3, 180)
    print('turns completed:', len(set(ids) & done), 'of', len(ids))
finally:
    p.stdin.close()
    try: p.wait(10)
    except subprocess.TimeoutExpired: p.terminate(); p.wait()
