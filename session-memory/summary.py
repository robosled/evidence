#!/usr/bin/env python3
"""summary.py [RECORD_DIR] : every figure of the README, from the record. A session counts once, by the median of its rounds."""
import collections, csv, os, sys
D = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'record')
load = lambda f: list(csv.DictReader(open(os.path.join(D, f))))
def med(v): s = sorted(v); return (s[(len(s) - 1) // 2] + s[len(s) // 2]) / 2
def line(name, v, n=''): print(f'  {name:46} median {med(v):6.0f}   range {min(v):.0f}-{max(v):.0f}   {len(v)} {n}')
R = load('sessions.csv'); C = [r for r in R if r['agent'] == 'claude']
S = collections.defaultdict(list)
for r in C: S[r['session']].append(r)
per = lambda c, rs: med([float(r[c]) for r in rs])
print(f"Claude Code in the desktop app: {len(S)} sessions, {len(C)} rows, {len({r['round'] for r in R})} rounds (MiB)")
line('process alone', [per('main_mib', x) for x in S.values()], 'sessions')
line('with its MCP servers and helpers', [per('total_mib', x) for x in S.values()], 'sessions')
line('highest single reading, with helpers', [max(float(r['total_max_mib']) for r in x) for x in S.values()], 'sessions')
line("process's lifetime peak", [max(float(r['main_lifetime_peak_mib']) for r in x) for x in S.values()], 'sessions')
for n in sorted({r['mcp_servers'] for r in C}):
    x = [v for v in S.values() if v[-1]['mcp_servers'] == n]
    if x: line(f'{n} MCP servers: with helpers', [per('total_mib', v) for v in x], 'sessions')
line('one MCP server (session mean)', [per('mcp_mib', v) / int(v[-1]['mcp_servers']) for v in S.values() if int(v[-1]['mcp_servers'])], 'sessions')
print('  language servers seen:', sum(int(r['lsp_servers']) for r in C))
print('by age at the last round, process alone')
for nm, lo, hi in (('under 1 hour', 0, 3600), ('1 hour to 1 day', 3600, 86400), ('over 1 day', 86400, 1e12)):
    v = [per('main_mib', x) for x in S.values() if lo <= int(x[-1]['age_s']) < hi]
    if v: line(nm, v, 'sessions')
busy = lambda r: r['cpu_pct'] != '' and float(r['cpu_pct']) >= 1
W = [r for r in C if busy(r)]; I = [r for r in C if r['cpu_pct'] != '' and not busy(r)]
print(f'idle and at work (1 % of a core or more over the minute): {len(I)} and {len(W)} rows')
line('at work, process alone', [float(r['main_mib']) for r in W], 'rows'); line('idle, process alone', [float(r['main_mib']) for r in I], 'rows')
d = []
for x in S.values():
    a = [float(r['main_mib']) for r in x if r in W]; b = [float(r['main_mib']) for r in x if r in I]
    if a and b: d.append(med(a) - med(b))
if d: line('same session, at work minus idle', d, 'sessions seen both ways')
print('the apps themselves, without the sessions')
for a in ('Claude', 'ChatGPT'): line(a + '.app', [float(r['total_mib']) for r in R if r['agent'] == a], 'rounds')
rs = [float(r['rss_total_mib']) for r in C]; line('rss of the same rows, for comparison', rs, 'rows')
print('clean sessions'); K = collections.defaultdict(lambda: collections.defaultdict(list)); H = collections.defaultdict(list)
for r in load('clean.csv'):
    if float(r['agent_mib']) > 20: K[r['agent'], r['phase']][r['session']].append(float(r['agent_mib'])); H[r['agent'], r['phase']].append(float(r['other_mib']))
for k, v in K.items():
    line(' '.join(k), [med(x) for x in v.values()], 'sessions'); print(f"      highest reading {max(max(x) for x in v.values()):.0f}, helpers median {med(H[k]):.0f}, at most {max(H[k]):.0f}")
print('one Codex server'); Q = collections.OrderedDict()
for r in load('codex-server.csv'): Q.setdefault((r['phase'], r['threads']), []).append(r)
for (p, n), v in Q.items():
    line(f'{p}, {n} session(s): server', [float(r['server_mib']) for r in v], 'readings'); print(f"      helpers median {med([float(r['other_mib']) for r in v]):.0f}; server and helpers together {med([float(r['server_mib']) + float(r['other_mib']) for r in v]):.0f}, at most {max(float(r['server_mib']) + float(r['other_mib']) for r in v):.0f}")
