"""M7 render thread (pc-port-design.md 6.6): The walk's direct calls, each against the submission's read / write sets.

    python -I tools/rthread/tail.py <calltrace.tsv>
"""
import os
import sys, runpy
sys.argv = [sys.argv[0], sys.argv[1]]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fence.py")).read()
src = src.split("walks = [n for n")[0]
exec(src)
walks = [n for n, (key, rs) in enumerate(order) if key[0] == 0x2E7BEC]
rs = order[walks[1]][1]
sub = [x for x in rs if x["seq"] > 0 and F.get(x["callee"]) == SUB][0]
Rs, Ws = sets([sub])
print("walk records in order (seq, callee, R, W, overwrites-sub-reads, reads-sub-writes, GCM-emit writes)")
for x in sorted(rs, key=lambda x: x["seq"]):
    R, W = sets([x])
    ga = F.get(x["callee"], 0)
    raw = sum(1 for a in W if a in Rs and a not in Ws); war = sum(1 for a in R if a in Ws)
    emit = sum(1 for a, s in W.items() if F.get(s) in (0x54BB60, 0x549120, 0x548F10, 0x549360))
    print("%3d %-40s R %6d W %6d  raw %4d war %4d emit %d" % (x["seq"], nm(ga) if x["seq"] else "(walk's own)", len(R), len(W), raw, war, emit))
