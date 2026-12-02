"""M7 render thread (pc-port-design.md 6.6): The render side (submission + walk tail + frame-boundary calls) against main's steps up to the phase lists.

    python -I tools/rthread/window.py <calltrace.tsv>
"""
import os
import sys, collections
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fence.py")).read()
exec(src.split("walks = [n for n")[0])
RENDER_WALK = {0x47D664, 0x11F884, 0x0D6350, 0x48E074}
RENDER_STEP = {0xCDE2C, 0xDD450, 0x2BBDE0, 0xDD5D4, 0x2BBE3C}
walks = [n for n, (key, rs) in enumerate(order) if key[0] == 0x2E7BEC]
for wi in (1, 2, 3):
    n0, n1 = walks[wi], walks[wi + 1]
    rs = order[n0][1]
    sseq = [x for x in rs if F.get(x["callee"]) == 0x47D664][0]["seq"]
    render = [x for x in rs if x["seq"] >= sseq and F.get(x["callee"]) in RENDER_WALK]
    main_side = [("walk tail " + nm(F.get(x["callee"])), [x]) for x in sorted(rs, key=lambda x: x["seq"]) if x["seq"] > sseq and F.get(x["callee"]) not in RENDER_WALK]
    for key, rr in order[n0 + 1:n1]:
        if key[0] in RENDER_STEP: render += rr
        else: main_side.append((nm(key[0]), rr))
        if key[0] == 0x46B7EC: break
    Rr, Wr = sets(render)
    print("\n== frame %d: render side reads %d writes %d granules; main steps until phase lists:" % (wi, len(Rr), len(Wr)))
    for lab, rr in main_side:
        R, W = sets(rr)
        raw = [a for a in W if a in Rr]; war = [a for a in R if a in Wr]; waw = [a for a in W if a in Wr]
        if not (raw or war or waw): continue
        print("  %-44s main overwrites render-read %4d | main reads render-written %4d | both write %4d" % (lab[:44], len(raw), len(war), len(waw)))
        for tag, lst, src2 in (("ow", raw, W), ("rd", war, R)):
            if lst:
                c = collections.Counter((F.get(src2[a], 0), F.get((Rr if tag == "ow" else Wr)[a], 0)) for a in lst)
                print("      %s: " % tag + "; ".join("%s <- %s %d" % (nm(m)[:30], nm(r)[:30], k) for (m, r), k in c.most_common(4)))
