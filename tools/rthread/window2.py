"""M7 v2 (pc-port-design.md 6.11): the whole render side as PS3_PC_RTHREAD=2 Q=15 queues it (submission + walk tail,
0xCDE2C, 0xF1550, 0xDD450, 0xDD5D4) against main's steps from the hand-over up to a fence step (default the world tick
0x32E030), per frame: what main overwrites that the render side reads, reads that it writes, and both write.

    python -I tools/rthread/window2.py <calltrace.tsv> [fence_hex] [from_hex]
    RT_NOWALK=1: render side = only 0xCDE2C / 0xF1550 / 0xDD450 / 0xDD5D4 (what is left after a partial fence at s_tail_end)
"""
import os
import sys, collections
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fence.py")).read()
exec(src.split("walks = [n for n")[0])
FENCE = int(sys.argv[2], 16) if len(sys.argv) > 2 else 0x32E030
FROM = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0
WALK_MAIN = {0x2E7BEC}   # the walk's update part (before the submission) stays on main
RENDER_STEP = {0xCDE2C, 0xF1550, 0xDD450, 0xDD5D4}
walks = [n for n, (key, rs) in enumerate(order) if key[0] == 0x2E7BEC]
for wi in (1, 2, 3):
    n0, n1 = walks[wi], walks[wi + 1]
    rs = order[n0][1]
    sseq = [x for x in rs if F.get(x["callee"]) == 0x47D664][0]["seq"]
    render = [x for x in rs if x["seq"] >= sseq]          # the submission and the whole walk tail
    main_side = []
    on = FROM == 0
    for key, rr in order[n0 + 1:n1]:
        if key[0] == FENCE: break
        if key[0] in RENDER_STEP: render += rr; continue
        if key[0] == FROM: on = True
        if on: main_side.append((nm(key[0]), rr))
    if os.environ.get("RT_NOWALK"): render = [x for x in render if x not in rs]   # only the frame-boundary steps
    Rr, Wr = sets(render)
    print("\n== frame %d: render side reads %d writes %d granules; main steps until %06X:" % (wi, len(Rr), len(Wr), FENCE))
    for lab, rr in main_side:
        R, W = sets(rr)
        raw = [a for a in W if a in Rr]; war = [a for a in R if a in Wr]; waw = [a for a in W if a in Wr]
        if not (raw or war or waw): continue
        print("  %-40s main overwrites render-read %4d | main reads render-written %4d | both write %4d" % (lab[:40], len(raw), len(war), len(waw)))
        for tag, lst, ms, rside in (("ow", raw, W, Rr), ("rd", war, R, Wr), ("ww", waw, W, Wr)):
            if lst:
                c = collections.Counter((F.get(ms[a], 0), F.get(rside[a], 0)) for a in lst)
                print("      %s: " % tag + "; ".join("%s <- %s %d" % (nm(m)[:34], nm(r)[:34], k) for (m, r), k in c.most_common(6)))
                print("          granules: " + " ".join("%08X" % a for a in sorted(lst)[:24]))
