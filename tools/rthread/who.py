"""M7 render thread (pc-port-design.md 6.6): Who writes what in the frame-tail steps (0xCDE2C, 0xDD450, 0xDD5D4, ...).

    python -I tools/rthread/who.py <calltrace.tsv>
"""
import os
import sys, collections
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fence.py")).read()
exec(src.split("walks = [n for n")[0])
walks = [n for n, (key, rs) in enumerate(order) if key[0] == 0x2E7BEC]
for key, rr in order[walks[1] + 1:walks[2]]:
    if key[0] not in (0xCDE2C, 0xDD450, 0xDD5D4, 0x2BBDE0, 0x2BBE3C, 0xF1550, 0x2EADC4, 0x741AD8): continue
    R, W = sets(rr)
    fw = collections.Counter(F.get(s, 0) for s in W.values())
    print(nm(key[0]), "W", len(W), "R", len(R), "| writers:", "; ".join("%s %d" % (nm(g)[:34], c) for g, c in fw.most_common(8)))
