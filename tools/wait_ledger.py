"""(work/maps/job-waits.md §7) The wait ledger of a PS3_FTRACE timeline (kinds 1,2,5,7,9,10,12,22,23,26-34): every wait of every host thread,
us/frame, count, and its producer from the trace.  python -I ledger.py <ftrace.txt> [--min-us 0]
Producers: a token wait -> the job of the waited manager that ended within 10 us after the wait (module, manager, how
long it had run when the wait began); other waits -> the producer thread's own wait spans overlapping it (busy %)."""
import bisect, collections, sys

path = sys.argv[1]
WS = {0: 'token 0x38B43C', 1: 'array 0x38AA14', 2: 'arena 0x38AAB8', 3: 'drain 0x29A8EC', 4: 'job-1 0x350CE0',
      5: 'RSX ref 0x13ACE8', 6: 'stream 0x1E485C', 7: 'job-2 0x351644'}
spans = collections.defaultdict(list)   # kind -> [(t0, t1, who, a, b)]
names = {}
flips = []
with open(path) as f:
    for ln in f:
        if ln.startswith('T '):
            p = ln.split(None, 2); names[p[1]] = p[2].strip(); continue
        if ln[0] not in '0123456789':
            continue
        p = ln.split()
        if len(p) < 6:
            continue
        k = int(p[0]); t0, t1 = float(p[4]), float(p[5])
        if k == 9:
            flips.append(t0); continue
        spans[k].append((t0, t1, p[1], int(p[2], 16), int(p[3], 16)))
fr = max(1, len(flips) - 1)
dur_ms = (flips[-1] - flips[0]) / 1000 if len(flips) > 1 else 0
print(f"== {path}: {len(flips)} flips, {dur_ms / fr:.3f} ms/frame")


def iv(kind, pred=lambda s: True):
    v = sorted((s[0], s[1]) for s in spans.get(kind, []) if pred(s))
    return v


def overlap(ivs, t0, t1):
    """time of [t0, t1) covered by the sorted intervals ivs (may overlap each other: merged first)"""
    i = bisect.bisect_left(ivs, (t0 - 20000, 0))
    tot = 0.0; cur = t0
    for a, b in ivs[i:]:
        if a >= t1:
            break
        a = max(a, cur); b = min(b, t1)
        if b > a:
            tot += b - a; cur = b
    return tot


rows = []   # (thread, site, us/frame, n/frame, p50, producer text)


def pct(v, q):
    v = sorted(v); return v[min(len(v) - 1, int(q * len(v)))] if v else 0


# ---- main: kind 26 (the runner-timed waits), kind 1 syscalls and 2 usleeps of guest thread 1
jobs_by_mgr = collections.defaultdict(list)
for t0, t1, who, a, b in spans.get(30, []):
    jobs_by_mgr[(a >> 8) & 255].append((t1, t0, a & 255, who))
for m in jobs_by_mgr:
    jobs_by_mgr[m].sort()
g = collections.defaultdict(list)
for t0, t1, who, a, b in spans.get(26, []):
    g[(a & 255, a >> 8, b)].append((t0, t1))
rsx_busy_ivs = iv(28)            # rsx_exec idle
walker_kw = iv(27)
for (kind, mod, lr), v in sorted(g.items(), key=lambda kv: -sum(x[1] - x[0] for x in kv[1])):
    tot = sum(x[1] - x[0] for x in v)
    if tot / fr < 2:
        continue
    d = [x[1] - x[0] for x in v]
    prod = ''
    if kind in (0, 1, 2) and mod in jobs_by_mgr:
        e = jobs_by_mgr[mod]; rel = collections.Counter(); ran = []; relt = collections.defaultdict(float)
        for t0, t1 in v:
            if t1 - t0 < 20:
                continue
            i = bisect.bisect_left(e, (t1 - 3,))
            if i < len(e) and e[i][0] - t1 < 10:
                rel[e[i][2]] += 1; relt[e[i][2]] += t1 - t0; ran.append(t0 - e[i][1])
        if rel:
            prod = 'released by ' + ', '.join(f'job {m} ({100 * relt[m] / max(1e-9, sum(relt.values())):.0f}% of the long-wait time)' for m, c in rel.most_common(3))
            prod += f'; the job had run {pct(ran, .5):.0f} us (p50) when the wait began, started after it in {sum(1 for x in ran if x < 0)}/{len(ran)}'
    elif kind == 5:
        idle = sum(overlap(rsx_busy_ivs, t0, t1) for t0, t1 in v); kw = sum(overlap(walker_kw, t0, t1) for t0, t1 in v)
        prod = f'the RSX side (one frame behind): during these waits rsx_exec idle {100 * idle / max(1e-9, tot):.0f}%, walker waiting for kicks {100 * kw / max(1e-9, tot):.0f}%'
    rows.append(('ps3-main', f'{WS.get(kind, kind)} lr {lr:X} mgr {mod}', tot / fr, len(v) / fr, pct(d, .5), prod))
for k, nm in ((1, 'syscall'), (2, 'usleep')):
    gg = collections.defaultdict(list)
    for t0, t1, who, a, b in spans.get(k, []):
        if who == '1':
            gg[(a, b)].append(t1 - t0)
    for (a, b), d in sorted(gg.items(), key=lambda kv: -sum(kv[1]))[:6]:
        if sum(d) / fr >= 2:
            rows.append(('ps3-main', f'{nm} {a:X} lr {b:X}', sum(d) / fr, len(d) / fr, pct(d, .5), ''))
# ---- the walker (ps3-rsx): kick waits 27, semaphore acquires 5/6, split-ring waits 34
main_waits = iv(26, lambda s: s[2] == '1')
for k, site, prodf in ((27, 'kick wait (cellGcm_fifo_kick_wait)', 'main'), (5, 'semaphore ACQUIRE', None), (6, 'semaphore ACQUIRE (gave up)', None),
                       (34, 'split ring full (sp_wait_r)', 'exec')):
    v = spans.get(k, [])
    if not v:
        continue
    d = [s[1] - s[0] for s in v]; tot = sum(d)
    prod = ''
    if prodf == 'main':
        mw = sum(overlap(main_waits, s[0], s[1]) for s in v)
        prod = f'producer ps3-main (its FIFO kicks): main in a job/RSX wait during {100 * mw / max(1e-9, tot):.0f}% of it'
    elif prodf == 'exec':
        idle = sum(overlap(rsx_busy_ivs, s[0], s[1]) for s in v)
        prod = f'producer rsx_exec (consumes the ring): rsx_exec idle during {100 * idle / max(1e-9, tot):.0f}% of it'
    else:
        labs = collections.Counter(s[3] for s in v)
        prod = 'label offsets ' + ', '.join(f'{a:X} x{c}' for a, c in labs.most_common(3))
    rows.append(('ps3-rsx walker', site, tot / fr, len(v) / fr, pct(d, .5), prod))
# ---- rsx_exec: idle 28, recording-worker waits 33, GPU waits 12
tq_idle = iv(32)
for k, site in ((28, 'idle: no records'), (33, 'waits for the recording worker'), (12, 'waits for the GPU')):
    v = spans.get(k, [])
    if not v:
        continue
    by = collections.defaultdict(list)
    for s in v:
        by[s[3] if k in (33, 12) else 0].append(s)
    for a, vv in by.items():
        d = [s[1] - s[0] for s in vv]; tot = sum(d)
        if k == 28:
            kw = sum(overlap(walker_kw, s[0], s[1]) for s in vv); mw = sum(overlap(main_waits, s[0], s[1]) for s in vv)
            prod = f'producer the walker: in its kick wait {100 * kw / max(1e-9, tot):.0f}% of it (main in a wait {100 * mw / max(1e-9, tot):.0f}%)'
        elif k == 33:
            wi = sum(overlap(tq_idle, s[0], s[1]) for s in vv)
            prod = f'{["vk_tq_sync", "present wait", "ring full"][a] if a < 3 else a}: producer the recording worker (idle {100 * wi / max(1e-9, tot):.0f}% of it)'
        else:
            prod = f'reason a={a}: producer the GPU'
        rows.append(('rsx_exec' if k != 12 else 'GPU waits (thread of the call)', site, tot / fr, len(vv) / fr, pct(d, .5), prod))
# ---- recording worker idle 32
v = spans.get(32, [])
if v:
    d = [s[1] - s[0] for s in v]; tot = sum(d)
    ex_idle = sum(overlap(rsx_busy_ivs, s[0], s[1]) for s in v)
    rows.append(('vk recording worker', 'idle (spin + sleep)', tot / fr, len(v) / fr, pct(d, .5),
                 f'producer rsx_exec (records): rsx_exec idle {100 * ex_idle / max(1e-9, tot):.0f}% of it'))
# ---- pool idle 29, per thread and in total; what main does meanwhile
v = spans.get(29, [])
if v:
    tot = sum(s[1] - s[0] for s in v)
    mw = sum(overlap(main_waits, s[0], s[1]) for s in v)
    fl = sorted(s[0] for s in spans.get(23, []) if s[2] == '1')
    rows.append(('8 pool threads', 'idle: no ticket (spin + sleep), all 8', tot / fr, len(v) / fr, pct([s[1] - s[0] for s in v], .5),
                 f'producer the flushes ({len(fl) / fr:.0f}/frame by main); main in a job/RSX wait during {100 * mw / max(1e-9, tot):.0f}% of the idle time'))
print(f"{'thread':<30} {'site':<46} {'us/frame':>9} {'n/frame':>8} {'p50 us':>7}  producer")
for th, site, us, n, p50, prod in rows:
    print(f"{th:<30} {site:<46} {us:9.1f} {n:8.1f} {p50:7.1f}  {prod}")
# pool busy by module (who ran what)
jm = collections.defaultdict(float)
for t0, t1, who, a, b in spans.get(30, []):
    jm[(a & 255, 'main' if who == '100' else 'pool')] += t1 - t0
print('job time per frame (ms): ' + ', '.join(f'{m}{"@main" if w == "main" else ""} {t / fr / 1000:.2f}' for (m, w), t in sorted(jm.items(), key=lambda kv: -kv[1])[:14]))
