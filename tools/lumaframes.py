"""Frames of a PS3RECOMP_VK_LUMALOG <file>.rgb (PS3RECOMP_VK_LUMALOG_CELLS=N, N >= 32): find and show short flickers.

    python tools/lumaframes.py <luma.txt.rgb> --grid 128 find [--from P --to P] [--jump 30] [--top 12]
    python tools/lumaframes.py <luma.txt.rgb> --grid 128 sheet <present> [--n 12] [--out sheet.png]

find: per frame, the pixels that differ from BOTH neighbour frames by more than --jump in the same direction while
the neighbours agree (within jump/3): a one-frame flicker. Ranks frames by the larger of the lighter / darker counts
when the other direction is small (coherent: a surface flashing, not the camera moving). sheet: --n consecutive
frames from <present - 2>, each upscaled 4x, with the frame-to-frame luma difference row below (needs Pillow).
"""
import argparse, struct, sys
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("file")
ap.add_argument("--grid", type=int, default=128)
ap.add_argument("cmd", choices=["find", "sheet"])
ap.add_argument("at", nargs="?", type=int, default=0)
ap.add_argument("--from", dest="ffrom", type=int, default=0)
ap.add_argument("--to", type=int, default=1 << 30)
ap.add_argument("--jump", type=float, default=30.0)
ap.add_argument("--top", type=int, default=12)
ap.add_argument("--n", type=int, default=12)
ap.add_argument("--out", default="sheet.png")
a = ap.parse_args()
gw, gh = a.grid, a.grid * 9 // 16
fsz = 8 + gw * gh * 3
raw = np.fromfile(a.file, dtype=np.uint8)
nf = len(raw) // fsz
raw = raw[:nf * fsz].reshape(nf, fsz)
hdr = raw[:, :8].copy().view(np.uint32).reshape(nf, 2)
img = raw[:, 8:].reshape(nf, gh, gw, 3)
pres = hdr[:, 0]
if a.cmd == "find":
    sel = np.where((pres >= a.ffrom) & (pres <= a.to))[0]
    if len(sel) < 3: sys.exit("no frames in range")
    L = (img[sel].astype(np.int16) * np.array([2, 5, 1], dtype=np.int16)).sum(axis=3) // 8
    A, B, C = L[:-2], L[1:-1], L[2:]
    agree = np.abs(A - C) < a.jump / 3
    up = (agree & (B - A > a.jump) & (B - C > a.jump)).sum(axis=(1, 2))
    dn = (agree & (A - B > a.jump) & (C - B > a.jump)).sum(axis=(1, 2))
    coh = np.where(up >= 4 * np.maximum(dn, 1), up, np.where(dn >= 4 * np.maximum(up, 1), -dn, 0))
    n = len(B)
    big = np.abs(coh) >= 20
    print("%d frames: coherent flicker frames (>=20 of %d pixels) lighter %d, darker %d; all one-frame pixels lighter %d darker %d"
          % (n, gw * gh, int((coh >= 20).sum()), int((coh <= -20).sum()), int(up.sum()), int(dn.sum())))
    order = np.argsort(-np.abs(coh))[:a.top]
    for i in order:
        if coh[i] == 0: break
        print("  present %d frame %d: %s %d px (other way %d)" % (pres[sel[i + 1]], hdr[sel[i + 1], 1],
              "LIGHTER" if coh[i] > 0 else "darker", abs(coh[i]), dn[i] if coh[i] > 0 else up[i]))
else:
    from PIL import Image
    i0 = int(np.searchsorted(pres, a.at)) - 2
    i0 = max(0, i0)
    k = min(a.n, nf - i0)
    S = 4
    cols = 4
    rows = (k + cols - 1) // cols
    sheet = Image.new("RGB", (gw * S * cols, (gh * S) * 2 * rows))
    for j in range(k):
        f = img[i0 + j]
        im = Image.fromarray(f).resize((gw * S, gh * S), Image.NEAREST)
        x, y = (j % cols) * gw * S, (j // cols) * gh * S * 2
        sheet.paste(im, (x, y))
        if i0 + j > 0:
            d = f.astype(np.int16).sum(axis=2) - img[i0 + j - 1].astype(np.int16).sum(axis=2)
            dv = np.zeros((gh, gw, 3), np.uint8)
            dv[..., 0] = np.clip(d, 0, 255).astype(np.uint8)       # red = lighter than the frame before
            dv[..., 2] = np.clip(-d, 0, 255).astype(np.uint8)      # blue = darker
            sheet.paste(Image.fromarray(dv).resize((gw * S, gh * S), Image.NEAREST), (x, y + gh * S))
    sheet.save(a.out)
    print("presents", [int(p) for p in pres[i0:i0 + k]], "->", a.out)
