"""One-frame picture glitches in a PS3RECOMP_VK_LUMALOG file (rsx_vulkan_backend.c, glitch064).

    python -I tools/lumaglitch.py <luma.txt> [--jump 12] [--show 20] [--fps-note]

Each line: <present> <engine frame> <mean R> <G> <B> of a 16x9 pixel grid of the shown picture. A glitch is a
frame whose colour jumps away from BOTH neighbours by more than --jump (0..255 scale, summed over R,G,B
distance) while the neighbours agree with each other: a one-frame flash (white, brown, black), not a camera
move or a cut. Prints the count, the rate per minute of shown frames (at the log's own frame count, assumes
--fps for time), and the flagged frames with their colours.
"""
import argparse, math

ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--jump", type=float, default=12.0)
ap.add_argument("--show", type=int, default=20)
ap.add_argument("--fps", type=float, default=60.0)
ap.add_argument("--skip", type=int, default=600, help="ignore the first N presents (boot, menus)")
a = ap.parse_args()

rows = []
for l in open(a.file, encoding="utf-8", errors="replace"):
    p = l.split()
    if len(p) >= 5:
        rows.append((int(p[0]), int(p[1]), float(p[2]), float(p[3]), float(p[4])))
rows = rows[a.skip:]
def dist(x, y):
    return math.sqrt((x[2] - y[2]) ** 2 + (x[3] - y[3]) ** 2 + (x[4] - y[4]) ** 2)
hits = []
for i in range(1, len(rows) - 1):
    p, c, n = rows[i - 1], rows[i], rows[i + 1]
    dp, dn, pn = dist(c, p), dist(c, n), dist(p, n)
    if dp > a.jump and dn > a.jump and pn < 0.35 * min(dp, dn):
        hits.append((c, p, n, min(dp, dn)))
mins = len(rows) / a.fps / 60.0 if rows else 0
print("%d shown frames (~%.1f min at %.0f fps), %d one-frame glitches (%.1f per minute)" %
      (len(rows), mins, a.fps, len(hits), len(hits) / mins if mins else 0))
for c, p, n, d in hits[:a.show]:
    print("  present %d engine frame %d: RGB %.0f,%.0f,%.0f  (before %.0f,%.0f,%.0f  after %.0f,%.0f,%.0f)  jump %.0f" %
          (c[0], c[1], c[2], c[3], c[4], p[2], p[3], p[4], n[2], n[3], n[4], d))
