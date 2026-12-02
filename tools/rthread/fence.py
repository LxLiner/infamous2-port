"""M7 render thread (work/maps/pc-port-design.md 6.6): from a calltrace.tsv recorded with PS3_CALLTRACE_DEP=1 and
PS3_CALLTRACE_ITER = every direct callee of the main loop 0x1EF000 (calltrace build with CT_ILOOPS >= 64,
PS3_CALLTRACE_ITER_SHIFT=4), which steps after the draw submission 0x47D664 overwrite what it read / read what it
wrote, per frame, in time order.

    python -I tools/rthread/fence.py <calltrace.tsv>
"""
# fence.py <calltrace.tsv> : per frame, which steps after the draw submission 0x47D664 (frame tail + frame N+1)
# write 16-byte granules the submission read, and which read granules it wrote. Needs PS3_CALLTRACE_ITER over
# every direct callee of the main loop 0x1EF000 (one "L" per step).
import os, sys, collections, sqlite3
tsv = sys.argv[1]
SUB = 0x47D664
F = {}; recs = []; P = {}
for line in open(tsv, encoding="utf-8", errors="replace"):
    r = line.rstrip("\n").split("\t")
    k = r[0]
    if k == "F": F[int(r[1])] = int(r[2], 16)
    elif k == "I":
        recs.append(dict(i=int(r[1]), L=int(r[2], 16), inst=int(r[3]), seq=int(r[4]), callee=int(r[5]), lr=int(r[8], 16)))
    elif k == "P":
        i = int(r[1]); rw = r[2]
        d = P.setdefault(i, {"R": {}, "W": {}})[rw]
        for x in r[3:]:
            a, s = x.split(":")
            d[int(a, 16)] = int(s)
_fn = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work", "fnmap", "fn.sqlite")
names = dict(sqlite3.connect("file:" + _fn.replace(os.sep, "/") + "?mode=ro", uri=True).execute("select ea,name from f"))
nm = lambda ga: "%06X %s" % (ga, names.get(ga, "")[:28])
def stack(a): return 0x0FE00000 <= a < 0x10000000 or a >= 0xD0000000
# step calls in completion order: a step call = its seq-0 record + the seq>0 records before it with the same (L, inst)
order = []; pend = collections.defaultdict(list)
for x in recs:
    pend[(x["L"], x["inst"])].append(x)
    if x["seq"] == 0:
        order.append(((x["L"], x["inst"]), pend.pop((x["L"], x["inst"]))))
def sets(rs):
    R, W = {}, {}
    for x in rs:
        p = P.get(x["i"], {"R": {}, "W": {}})
        for a, s in p["R"].items():
            if not stack(a): R.setdefault(a, s)
        for a, s in p["W"].items():
            if not stack(a): W.setdefault(a, s)
    return R, W
walks = [n for n, (key, rs) in enumerate(order) if key[0] == 0x2E7BEC]
print("step calls", len(order), "walks", len(walks))
for wi in range(len(walks) - 1):
    n0, n1 = walks[wi], walks[wi + 1]
    rs = order[n0][1]
    sub = [x for x in rs if x["seq"] > 0 and F.get(x["callee"]) == SUB]
    if not sub: continue
    Rs, Ws = sets(sub)
    Rin = {a: s for a, s in Rs.items() if a not in Ws}
    print("\n== frame (walk #%d): submission reads %d granules (%d not written by it), writes %d" % (wi, len(Rs), len(Rin), len(Ws)))
    sseq = sub[0]["seq"]
    seqs = []
    # the walk's own parts after the submission
    seqs.append(("walk tail after 0x47D664", [x for x in rs if x["seq"] > sseq or x["seq"] == 0]))
    for key, rr in order[n0 + 1:n1]:
        seqs.append((nm(key[0]), rr))
    nxt = order[n1][1]
    nsub = [x for x in nxt if x["seq"] > 0 and F.get(x["callee"]) == SUB]
    lim = nsub[0]["seq"] if nsub else 1 << 30
    seqs.append(("next walk before 0x47D664", [x for x in nxt if 0 < x["seq"] < lim]))
    first = None
    for lab, rr in seqs:
        R, W = sets(rr)
        raw = [a for a in W if a in Rin]          # N+1 writes what N's submission read
        war = [a for a in R if a in Ws]           # N+1 reads what N's submission wrote
        if not raw and not war: continue
        wr = collections.Counter(F.get(W[a], 0) for a in raw)
        rd = collections.Counter(F.get(Rs[a], 0) for a in raw)
        rw2 = collections.Counter(F.get(R[a], 0) for a in war)
        if raw and first is None: first = lab
        print("  %-40s overwrites %5d read granules  | reads %5d written" % (lab[:40], len(raw), len(war)))
        if raw:
            print("      writers: " + "; ".join("%s %d" % (nm(g), c) for g, c in wr.most_common(5)))
            print("      readers in the submission: " + "; ".join("%s %d" % (nm(g), c) for g, c in rd.most_common(4)))
            ranges = collections.Counter((a >> 16) << 16 for a in raw)
            print("      64K regions: " + " ".join("%08X:%d" % (b, c) for b, c in ranges.most_common(6)))
        if war:
            print("      readers of its writes: " + "; ".join("%s %d" % (nm(g), c) for g, c in rw2.most_common(4)))
    print("  first overwrite at:", first)
    if wi >= 3: break
