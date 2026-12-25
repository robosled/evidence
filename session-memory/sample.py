#!/usr/bin/env python3
"""Read-only sampler: physical footprint of coding agent sessions on a Mac.

One round reads every session at the start and at the end of a window (default 60 s, a reading each 10 s)
and appends one row per session. Nothing is started, signalled or changed. No name, path, argument or title
is written: sessions get a random label, helpers are only counted by kind.
usage: sample.py OUT.csv MACHINE ROUNDS EVERY_SECONDS [WINDOW_SECONDS]
"""
import collections, csv, ctypes, datetime, os, re, subprocess, sys, time
lib = ctypes.CDLL('/usr/lib/libproc.dylib')
class TB(ctypes.Structure): _fields_ = [('n', ctypes.c_uint32), ('d', ctypes.c_uint32)]
tb = TB(); ctypes.CDLL('/usr/lib/libSystem.dylib').mach_timebase_info(ctypes.byref(tb))
def usage(pid):
    """(footprint, lifetime peak footprint, cpu seconds) from proc_pid_rusage, RUSAGE_INFO_V4"""
    b = (ctypes.c_uint64 * 64)()
    if lib.proc_pid_rusage(pid, 4, ctypes.byref(b)): return None
    return b[9], b[30], (b[2] + b[3]) * tb.n / tb.d / 1e9
def secs(e):
    d, _, r = e.rpartition('-'); n = 0
    for x in r.split(':'): n = n * 60 + int(x)
    return n + int(d or 0) * 86400
def table():
    a = {}
    for l in subprocess.check_output(['ps', '-axww', '-o', 'pid=,ppid=,etime=,rss=,args='], text=True, errors='replace').splitlines():
        p = l.split(None, 4)
        if len(p) == 5: a[int(p[0])] = [int(p[1]), secs(p[2]), int(p[3]) * 1024, p[4], '']
    for l in subprocess.check_output(['ps', '-axww', '-o', 'pid=,comm='], text=True, errors='replace').splitlines():
        p = l.split(None, 1)
        if len(p) == 2 and int(p[0]) in a: a[int(p[0])][4] = p[1]
    return a
LSP = re.compile(r'gopls|rust-analyzer|tsserver|typescript-language|pyright|sourcekit-lsp|clangd|language.?server|/pylsp|jdtls', re.I)
def snap():
    t = table(); kids = collections.defaultdict(list)
    for p, r in t.items(): kids[r[0]].append(p)
    def tree(p):
        o = [p]
        for k in kids[p]: o += tree(k)
        return o
    def anc(p):
        o = []
        while p in t and p > 1:
            p = t[p][0]
            if p in t: o.append(t[p][4])
        return o
    base = lambda p: os.path.basename(t[p][4])
    def fp(ps): return sum((usage(p) or (0,))[0] for p in ps)
    roots = [p for p in t if base(p) in ('claude', 'codex') and usage(p)]
    roots = [p for p in roots if not any(os.path.basename(x) in ('claude', 'codex') for x in anc(p))]
    out = {}; inside = set()
    for p in roots:
        up = ' '.join(anc(p)); inside.update(tree(p))
        app = 'claude-app' if '/Claude.app/' in up else 'chatgpt-app' if '/ChatGPT.app/' in up else 'terminal'
        mode = 'app-server' if re.search(r'app-server', t[p][3]) else 'exec' if re.search(r'codex\S* exec\b', t[p][3]) else 'session'
        g = collections.defaultdict(list); n = collections.Counter()
        for k in kids[p]:
            sub = tree(k); a = t[k][3]
            if base(k) == 'codex': kind = 'main'            # a launcher and its own binary
            elif LSP.search(a.split()[0] if a.split() else '') : kind = 'lsp'
            elif re.search(r'^\S*(zsh|bash)\b', a) or 'shell-snapshots' in a: kind = 'tool'  # commands the agent ran
            elif re.search(r'mcp', ' '.join(t[x][3] for x in sub), re.I): kind = 'mcp'
            else: kind = 'other'
            g[kind] += sub; n[kind] += 1
        u = usage(p)
        if not u: continue
        keep = [p] + g['main'] + g['mcp'] + g['lsp'] + g['other']
        out[(p, base(p))] = dict(agent=base(p), host=app, mode=mode, age_s=t[p][1], main=fp([p] + g['main']), main_peak=u[1],
            mcp=fp(g['mcp']), mcp_n=n['mcp'], lsp=fp(g['lsp']), lsp_n=n['lsp'], other=fp(g['other']),
            total=fp(keep), rss_total=sum(t[x][2] for x in keep), tool=fp(g['tool']), tool_n=n['tool'], cpu=u[2])
    apps = {}
    for a in ('Claude', 'ChatGPT'):
        r = [p for p in t if t[p][4] == f'/Applications/{a}.app/Contents/MacOS/{a}']
        ps = [x for q in r for x in tree(q) if x not in inside]
        if ps: apps[a] = (fp(ps), len(ps), max(t[q][1] for q in r))
    return out, apps
def main():
    out, machine, rounds, every = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
    win = float(sys.argv[5]) if len(sys.argv) > 5 else 60
    F = ['time', 'round', 'machine', 'session', 'agent', 'host', 'mode', 'age_s', 'cpu_pct', 'tool_commands', 'readings',
         'main_mib', 'main_max_mib', 'main_lifetime_peak_mib', 'mcp_mib', 'mcp_servers', 'lsp_mib', 'lsp_servers',
         'other_mib', 'total_mib', 'total_max_mib', 'rss_total_mib', 'excluded_commands_mib']
    names = {}; new = not os.path.exists(out)
    f = open(out, 'a', newline=''); w = csv.writer(f)
    if new: w.writerow(F); f.flush()
    M = lambda x: round(x / 1048576, 1)
    med = lambda v: sorted(v)[len(v) // 2]
    for r in range(rounds):
        t0 = time.time(); S = []; A = []
        while True:
            s, a = snap(); S.append((time.time(), s)); A.append(a)
            if time.time() - t0 + 1 >= win: break
            time.sleep(min(10, win))
        now = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M')
        for k in dict.fromkeys(k for _, s in S for k in s):
            v = [(x, s[k]) for x, s in S if k in s]; m = [y for _, y in v]; L = m[-1]
            nm = names.setdefault(k, f'{machine}-{L["agent"]}-{len(names) + 1:02d}')
            dt = v[-1][0] - v[0][0]; cpu = round(100 * (L['cpu'] - m[0]['cpu']) / dt, 1) if dt > 5 else ''
            q = lambda c: M(med([y[c] for y in m]))
            w.writerow([now, r + 1, machine, nm, L['agent'], L['host'], L['mode'], L['age_s'], cpu, max(y['tool_n'] for y in m), len(m),
                q('main'), M(max(y['main'] for y in m)), M(L['main_peak']), q('mcp'), L['mcp_n'], q('lsp'), L['lsp_n'], q('other'),
                q('total'), M(max(y['total'] for y in m)), q('rss_total'), q('tool')])
        for app in A[-1]:
            v = [a[app] for a in A if app in a]
            w.writerow([now, r + 1, machine, f'{machine}-app', app, 'app-itself', 'app', v[-1][2], '', '', len(v), M(med([x[0] for x in v])),
                M(max(x[0] for x in v)), '', '', '', '', '', '', M(med([x[0] for x in v])), M(max(x[0] for x in v)), '', ''])
        f.flush()
        if r + 1 < rounds: time.sleep(max(0, every - (time.time() - t0)))
main()
