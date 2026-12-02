"""Frame-completeness check over a PS3RECOMP_ENG_FRAMESIG file (rsx_draw_engine.c, flicker064).

    python -I tools/framesig.py <framesig.txt> [--from N] [--shots <dir>] [--show 12]

Per frame the engine logs its passes in order (id:asked/sent per run of draws on one target) and the GPU light
pass' bookkeeping (L d/ran/fallback). On a still camera every frame should match the one --period frames before (2: the game
alternates two back buffers, so their pass ids alternate too):
  - ORDER   the sequence of pass ids differs from the previous frame
  - COUNT   a pass' draw count moved by more than --tol (default 10% and 3 draws)
  - DROP    a run whose asked > sent (the engine did not hand draws to the backend)
  - TWO     more runs than 1.5x the median: two game frames ended in one present (one never shown)
  - STALE   the presented buffer was not drawn in the frame (an older picture shown)
  - NOSHOW  a present found no surface and ended no frame
  - LIGHT   the light pass ran with another frame's constants (d != 1), did not run, or a composite unit fell
            back to the guest buffer (fallback > 0)
--shots: mean brightness of each shot_*.png in the folder (in name order) and the jump from the previous one.
"""
import argparse, glob, os, re, sys

ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--from", dest="start", type=int, default=0, help="ignore frames before this frame number")
ap.add_argument("--tol", type=float, default=0.10)
ap.add_argument("--show", type=int, default=12)
ap.add_argument("--period", type=int, default=2, help="compare with the frame this many before (2: double-buffered targets)")
ap.add_argument("--shots", default="")
a = ap.parse_args()

LINE = re.compile(r"^F(\d+) d(\d+) L(-?\d+)/(\d+)/(\d+)(?: P(\d+):(\d+):(-?\d+)/(\d+):(\d+))?(?: S[0-9A-F]+/[dc]/\d+)? R(.*)$")
frames = []
for l in open(a.file, encoding="utf-8", errors="replace"):
    m = LINE.match(l.strip())
    if not m:
        continue
    f = int(m.group(1))
    if f < a.start:
        continue
    runs = []
    for tok in m.group(11).split():
        if tok.startswith("+"):
            continue
        pid, rest = tok.split(":")
        asked, sent = rest.split("/")
        runs.append((int(pid), int(asked), int(sent)))
    pres = None if m.group(6) is None else dict(src=int(m.group(6)), buf=int(m.group(7)), last=int(m.group(8)), noshow=int(m.group(10)))
    frames.append(dict(f=f, d=int(m.group(2)), ld=int(m.group(3)), lran=int(m.group(4)), lfb=int(m.group(5)), runs=runs, pres=pres))
if not frames:
    sys.exit("no frames in " + a.file)

flags = {"ORDER": [], "COUNT": [], "DROP": [], "LIGHT": [], "TWO": [], "STALE": [], "NOSHOW": []}
nr = sorted(len(x["runs"]) for x in frames); med = nr[len(nr) // 2] if nr else 0
ld_hist = {}
hist = []
for fr in frames:
    prev = hist[-a.period] if len(hist) >= a.period else None
    hist.append(fr)
    ld_hist[(fr["ld"], fr["lran"], fr["lfb"])] = ld_hist.get((fr["ld"], fr["lran"], fr["lfb"]), 0) + 1
    if fr["ld"] != 1 or fr["lran"] != 1 or fr["lfb"]:
        flags["LIGHT"].append((fr["f"], "L%d/%d/%d" % (fr["ld"], fr["lran"], fr["lfb"])))
    if med and len(fr["runs"]) > 1.5 * med:
        flags["TWO"].append((fr["f"], "%d runs (median %d): more than one game frame in this present" % (len(fr["runs"]), med)))
    pr = fr["pres"]
    if pr:
        if pr["last"] < 0 and fr["runs"]:
            flags["STALE"].append((fr["f"], "presented buffer %d (src %d) was not drawn in this frame" % (pr["buf"], pr["src"])))
        if pr["noshow"]:
            flags["NOSHOW"].append((fr["f"], "%d present(s) before it found no surface" % pr["noshow"]))
    drops = [(p, s0, s1) for p, s0, s1 in fr["runs"] if s0 != s1]
    if drops:
        flags["DROP"].append((fr["f"], " ".join("%d:%d/%d" % x for x in drops[:6])))
    if prev:
        so = [r[0] for r in fr["runs"]]; po = [r[0] for r in prev["runs"]]
        if so != po:
            # first difference, for the report
            i = next((k for k in range(min(len(so), len(po))) if so[k] != po[k]), min(len(so), len(po)))
            flags["ORDER"].append((fr["f"], "runs %d->%d, first diff at run %d: %s vs %s" %
                                   (len(po), len(so), i, po[i:i + 4], so[i:i + 4])))
        else:
            moved = [(r[0], q[1], r[1]) for r, q in zip(fr["runs"], prev["runs"])
                     if abs(r[1] - q[1]) > max(3, a.tol * max(r[1], q[1]))]
            if moved:
                flags["COUNT"].append((fr["f"], " ".join("%d:%d->%d" % x for x in moved[:6])))

n = len(frames)
print("%d frames (F%d..F%d), %.0f draws/frame, %.1f passes/frame" %
      (n, frames[0]["f"], frames[-1]["f"], sum(x["d"] for x in frames) / n, sum(len(x["runs"]) for x in frames) / n))
print("light pass d/ran/fallback:", ", ".join("%d/%d/%d x%d" % (k + (v,)) for k, v in sorted(ld_hist.items(), key=lambda kv: -kv[1])))
for k, v in flags.items():
    print("%-5s %5d frames (%.1f%%)" % (k, len(v), 100.0 * len(v) / n))
    for f, why in v[:a.show]:
        print("      F%d  %s" % (f, why))

if a.shots:
    try:
        from PIL import Image
    except ImportError:
        sys.exit("--shots needs Pillow (work\\venv)")
    lum = []
    for p in sorted(glob.glob(os.path.join(a.shots, "shot_*.png"))):
        im = Image.open(p).convert("L")
        im.thumbnail((320, 180))
        px = list(im.getdata())
        lum.append((os.path.basename(p), sum(px) / len(px)))
    print("shots: %d" % len(lum))
    jumps = []
    for i in range(1, len(lum)):
        jumps.append((abs(lum[i][1] - lum[i - 1][1]), lum[i - 1][0], lum[i][0], lum[i - 1][1], lum[i][1]))
    for j in sorted(jumps, reverse=True)[:a.show]:
        print("  luma jump %.2f  %s %.1f -> %s %.1f" % (j[0], j[1], j[3], j[2], j[4]))
