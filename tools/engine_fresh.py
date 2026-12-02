"""GitHub #95: an update unpacked over an older Linux install must compile the engine files that changed.

On Linux the engine is compiled on the player's PC from engine/ as the release zip unpacked it (tools/rebuild_win.py
step_engine_linux), and a zip's file times say nothing about that build: tools/make_release_zip_linux.py dates every
file 26 hours before it was packed (GitHub #21/#22). Unpacked over an older install, every changed engine file was
therefore OLDER than the object ninja had built from the previous version: ninja compiled nothing, and the new release
ran the old engine (#95's player ran "v0.6.3" with v0.6.2's job runner, which hangs when a job manager is created
again in place, and without v0.6.3's controller thread).

The engine's build folder keeps what its last good build compiled, as `<sha1> <path>` lines (.engine-sources). Before
a build, a file whose bytes are not those, or every file when that list is missing (the first build, or a build made
before this check), is dated now, so ninja compiles it and everything that includes it. Unchanged files keep their
times: nothing is compiled for nothing. After a good build the list is written again. Times only, never content, so
the lift's fingerprints (content hashes) do not change.

This file is not part of rebuild_win.py on purpose: a change there that is not in its NOT_LIFT functions changes the
lift steps' fingerprint, and every Windows update would translate the game again for nothing.
"""
import hashlib
import os
import time

LIST = ".engine-sources"


def digests(tk):
    """{path relative to tk: SHA-1 of its bytes} for every file of the engine tree (the folders
    rebuild_win.clamp_future_times walks, without __pycache__)."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(tk):
        dirnames[:] = [d for d in dirnames if not d.startswith(("build", ".git")) and d != "__pycache__"]
        for n in filenames:
            f = os.path.join(dirpath, n)
            try:
                with open(f, "rb") as fh:
                    out[os.path.relpath(f, tk).replace("\\", "/")] = hashlib.sha1(fh.read()).hexdigest()
            except OSError:
                pass
    return out


def before_build(tk, build):
    """Date now every engine file the last good build in `build` did not compile as it is. Returns the digests
    for after_build."""
    d = digests(tk)
    old = {}
    try:
        with open(os.path.join(build, LIST), encoding="utf-8") as f:
            for line in f:
                h, _, p = line.rstrip("\n").partition(" ")
                if p:
                    old[p] = h
    except OSError:
        old = None
    stale = sorted(d) if old is None else sorted(p for p, h in d.items() if old.get(p) != h)
    now = time.time()
    for p in stale:
        try:
            os.utime(os.path.join(tk, p), (now, now))
        except OSError:
            pass
    if stale and old is None and os.path.isdir(build) and os.listdir(build):
        print(f"  the engine's last build here was made before its file list was kept: all {len(stale)} engine files"
              " are compiled again (once)", flush=True)
    elif stale and old is not None:
        print(f"  {len(stale)} engine file(s) changed since the last build here: compiled again", flush=True)
    return d


def after_build(build, d):
    """The build in `build` succeeded: what it compiled, for the next before_build."""
    path = os.path.join(build, LIST)
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{h} {p}\n" for p, h in sorted(d.items()))
    os.replace(path + ".tmp", path)
