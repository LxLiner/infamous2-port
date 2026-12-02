"""Merge the pipeline recipes (pipelines.rcp) of every shader cache on this PC into one cache directory.

    python -I tools/recipes_merge.py --out <cache dir> [inputs ...] [--dry-run] [--no-keep]

<cache dir> is what PS3RECOMP_VK_SHADER_CACHE points at (the game's default is
%LOCALAPPDATA%\\ps3recomp\\shader_cache\\inFAMOUS_2). Inputs are pipelines.rcp files or the directories that hold
them; without any, the tool takes every %LOCALAPPDATA%\\ps3recomp\\shader_cache\\*\\pipelines.rcp and every
<repo>\\work\\shader_cache and <repo>\\wt-proj\\*\\work\\shader_cache it finds.

What it writes: <out>\\pipelines.rcp in the engine's newest recipe format (v3, rsx_vulkan_backend.c /
vk_pipe_async.inc), one record per distinct pipeline -- identity = the engine's vk_pw_hash fields: both shader
keys, the render state without the alpha-test fields and the FP16 flag, the eight layout values and the context.
A pipeline seen in several inputs keeps its newest last-use day; the merged records get the KEEP flag (never aged
out by PS3RECOMP_VK_PIPE_KEEP_DAYS) unless --no-keep. The .spv files a record names are copied from its own cache
into <out> when <out> lacks them; a record whose .spv files exist nowhere is left out (the prewarm could not build
it: "without their shaders").

This only moves files between caches on this PC. Recipes are our render state plus hashes; the .spv files are
translations of the game's shaders made on this PC and are never meant to leave it.
"""
import argparse, glob, os, shutil, struct, sys, time

MAGIC = b"PS3RVKRC"
HEADER = 48
REC_V1, REC_V2, REC_V3 = 208, 216, 232
STATE = 132                       # sizeof(rsx_be_render_state): 33 u32
F_KEEP = 1
SEED_A = 14695981039346656037
M64 = (1 << 64) - 1


def blob_hash(b):
    """vk_sc_blob_hash (rsx_vulkan_backend.c): eight bytes a step, then the tail byte by byte."""
    n = len(b)
    h = (SEED_A ^ n) & M64
    i = 0
    full = n - n % 8
    for (v,) in struct.iter_unpack("<Q", b[:full]):
        h = ((h ^ v) * 1099511628211) & M64
        h ^= h >> 29
    for c in b[full:]:
        h = ((h ^ c) * 1099511628211) & M64
    h ^= h >> 32
    h = (h * 0xD6E8FEB86659FD93) & M64
    h ^= h >> 32
    return h


def identity(r):
    """The bytes vk_pw_hash reads: vs, fs, the render state with fields 0-3 (alpha test) and 20 (rt_fp16)
    zeroed, nslots..neg, ctx."""
    rs = bytearray(r[32:32 + STATE])
    for f in (0, 1, 2, 3, 20):
        rs[4 * f:4 * f + 4] = b"\0\0\0\0"
    return bytes(r[0:32]) + bytes(rs) + bytes(r[164:196]) + bytes(r[200:208])


def spv_name(key16):
    a, b = struct.unpack_from("<QQ", key16)
    return "%016x%016x.spv" % (a, b)


def read_rcp(path):
    b = open(path, "rb").read()
    if len(b) < HEADER or b[:8] != MAGIC:
        raise ValueError("not a recipe file")
    ver, rsz, ssz, n, run = struct.unpack_from("<5I", b, 8)
    (h,) = struct.unpack_from("<Q", b, 32)
    if not (1 <= ver <= 3) or rsz not in (REC_V1, REC_V2, REC_V3) or ssz != STATE:
        raise ValueError("version %u / record %u / state %u not known" % (ver, rsz, ssz))
    body = b[HEADER:]
    if len(body) != n * rsz or blob_hash(body) != h:
        raise ValueError("damaged")
    today = int(time.time() // 86400)
    out = []
    for i in range(n):
        r = bytearray(REC_V3)
        r[:rsz] = body[i * rsz:(i + 1) * rsz]
        last_day = struct.unpack_from("<I", r, 208)[0]
        if not last_day:
            struct.pack_into("<I", r, 208, today)
        out.append(r)
    return ver, run, out


def default_inputs(repo):
    found = glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "ps3recomp", "shader_cache", "*",
                                   "pipelines.rcp"))
    found += glob.glob(os.path.join(repo, "work", "shader_cache", "pipelines.rcp"))
    found += glob.glob(os.path.join(repo, "wt-proj", "*", "work", "shader_cache", "pipelines.rcp"))
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="the cache directory to write into")
    ap.add_argument("inputs", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-keep", action="store_true", help="merged recipes age like any other")
    a = ap.parse_args()
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parts = repo.split(os.sep)
    if "wt-proj" in parts:                    # run from a worktree: the main checkout holds wt-proj
        repo = os.sep.join(parts[:parts.index("wt-proj")])
    paths = []
    for p in (a.inputs or default_inputs(repo)):
        p = os.path.join(p, "pipelines.rcp") if os.path.isdir(p) else p
        if os.path.isfile(p):
            paths.append(os.path.abspath(p))
    out_dir = os.path.abspath(a.out)
    out_rcp = os.path.join(out_dir, "pipelines.rcp")
    if os.path.isfile(out_rcp) and out_rcp not in paths:
        paths.insert(0, out_rcp)              # what the target already holds is kept
    if not paths:
        print("no recipe files found"); return 1
    merged = {}                               # identity -> [record, source dir]
    run_max = 0
    for p in paths:
        try:
            ver, run, recs = read_rcp(p)
        except (OSError, ValueError) as e:
            print("  skip %s: %s" % (p, e)); continue
        run_max = max(run_max, run)
        new = 0
        for r in recs:
            k = identity(r)
            o = merged.get(k)
            if o is None:
                merged[k] = [r, os.path.dirname(p)]; new += 1; continue
            od, nd = struct.unpack_from("<I", o[0], 208)[0], struct.unpack_from("<I", r, 208)[0]
            if nd > od:
                struct.pack_into("<I", o[0], 208, nd)
            if not struct.unpack_from("<Q", o[0], 224)[0] and struct.unpack_from("<Q", r, 224)[0]:
                o[0][216:232] = r[216:232]   # the guest program hashes, from a v3 record
        print("  %s: v%u, %u recipes, %u new" % (p, ver, len(recs), new))
    kept, dropped, copied = [], 0, 0
    for r, src in merged.values():
        names = [spv_name(r[0:16]), spv_name(r[16:32])]
        ok = True
        for nm in names:
            if os.path.isfile(os.path.join(out_dir, nm)):
                continue
            s = os.path.join(src, nm)
            if not os.path.isfile(s):
                ok = False; break
            if not a.dry_run:
                os.makedirs(out_dir, exist_ok=True)
                shutil.copyfile(s, os.path.join(out_dir, nm))
            copied += 1
        if not ok:
            dropped += 1; continue
        if not a.no_keep:
            struct.pack_into("<I", r, 212, struct.unpack_from("<I", r, 212)[0] | F_KEEP)
        kept.append(bytes(r))
    ctxs = {}
    for r in kept:
        ctxs[r[200:208]] = ctxs.get(r[200:208], 0) + 1
    with_prog = sum(1 for r in kept if struct.unpack_from("<Q", r, 224)[0])
    print("merged: %u recipes (%u contexts: %s), %u with guest program hashes; %u left out (no .spv anywhere); "
          ".spv copied %u" % (len(kept), len(ctxs), ", ".join(str(v) for v in sorted(ctxs.values(), reverse=True)),
                               with_prog, dropped, copied))
    if a.dry_run:
        print("dry run: nothing written"); return 0
    body = b"".join(kept)
    head = bytearray(HEADER)
    head[:8] = MAGIC
    struct.pack_into("<5I", head, 8, 3, REC_V3, STATE, len(kept), run_max)
    struct.pack_into("<Q", head, 32, blob_hash(body))
    os.makedirs(out_dir, exist_ok=True)
    tmp = out_rcp + ".tmp"
    with open(tmp, "wb") as f:
        f.write(head); f.write(body)
    os.replace(tmp, out_rcp)
    print("wrote", out_rcp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
