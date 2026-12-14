"""sort_library.py [SOUNDS_DIR] [--top 6] [--with-starter]
SORT THE USER'S OWN SOUND-EFFECT FOLDER INTO THE ENGINE'S SOUND JOBS (engine/sound/jobs.json), so that every edit uses the user's sounds.
SOUNDS_DIR: the folder (default: config.json "sounds_dir"). Every audio file in it (and its sub-folders) is heard by two CLAP models
(laion/larger_clap_general + laion/clap-htsat-unfused, Apache-2.0) and compared with each job's text prompts; a file longer than the
job's max_s is skipped for that job. Out: .local/sound_jobs.json = for each job, the best files (score, length). The starter pack
(assets/sounds/, public domain) fills a job the folder has nothing for (--with-starter puts it in every job, after the user's files).
The user can edit .local/sound_jobs.json by hand: a file listed first is used first ("weight": 3 = a favourite, used most).
Run it again after the folder changes. A cache (.local/clap_cache.npz) makes a second run fast.
"""
import argparse
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402
sys.path.insert(0, os.path.join(paths.ENGINE, "music"))
from clap_common import Clap, decode, list_library, trim_for_embed  # noqa: E402

JOBS = os.path.join(HERE, "jobs.json")
STARTER = os.path.join(paths.ROOT, "assets", "sounds")
STARTER_MAP = os.path.join(STARTER, "starter_jobs.json")
OUT = os.path.join(paths.SOUND_LOCAL, "sound_jobs.json")
CACHE = os.path.join(paths.SOUND_LOCAL, "clap_cache.npz")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?"); ap.add_argument("--top", type=int, default=6); ap.add_argument("--with-starter", action="store_true")
    a = ap.parse_args()
    folder = a.folder or paths.setting("sounds_dir")
    J = json.load(open(JOBS, encoding="utf-8"))["jobs"]
    starter = json.load(open(STARTER_MAP, encoding="utf-8")) if os.path.exists(STARTER_MAP) else {}
    out = {"sounds_dir": folder, "jobs": {}}
    files = []
    if folder and os.path.isdir(folder):
        files = [str(p) for p in list_library([folder])]
        print(f"{len(files)} sound files in {folder}")
    else:
        print("no sound folder given (and none in .local/config.json): the starter pack only")
    if files:
        clap = Clap()
        cache = dict(np.load(CACHE, allow_pickle=True)) if os.path.exists(CACHE) else {}
        keys = list(cache.get("keys", np.array([]))); vec = {m: list(cache.get(f"v_{i}", [])) for i, m in enumerate(c[0] for c in clap.models)}
        lens = list(cache.get("lens", np.array([])))
        index = {k: i for i, k in enumerate(keys)}
        todo = [f for f in files if f"{f}|{os.path.getmtime(f)}" not in index]
        print(f"hearing {len(todo)} new files ({len(files) - len(todo)} from the cache)")
        for i in range(0, len(todo), 32):
            batch = todo[i:i + 32]
            waves, L = [], []
            for f in batch:
                try:
                    y = decode(f, max_s=30.0)
                except Exception:
                    y = np.zeros(4800, np.float32)
                L.append(len(y) / 48000.0); waves.append(trim_for_embed(y))
            E = clap.embed(waves)
            for j, f in enumerate(batch):
                keys.append(f"{f}|{os.path.getmtime(f)}"); lens.append(L[j])
                for m in vec:
                    vec[m].append(E[m][j])
            print(f"  {min(i + 32, len(todo))} / {len(todo)}", flush=True)
        os.makedirs(paths.SOUND_LOCAL, exist_ok=True)
        np.savez(CACHE, keys=np.array(keys, dtype=object), lens=np.array(lens), **{f"v_{i}": np.array(vec[m]) for i, m in enumerate(vec)})
        index = {k: i for i, k in enumerate(keys)}
        rows = [index[f"{f}|{os.path.getmtime(f)}"] for f in files]
        for job, spec in J.items():
            T = clap.embed_text(spec["prompts"])
            score = np.zeros(len(files))
            for m in vec:
                A = np.array(vec[m])[rows]; t = T[m].mean(0); t /= np.linalg.norm(t) + 1e-9
                score += A @ t / len(vec)
            ok = [k for k in np.argsort(-score) if lens[rows[k]] <= spec.get("max_s", 99) + 0.5]
            out["jobs"][job] = [dict(file=files[k], score=round(float(score[k]), 4), length_s=round(float(lens[rows[k]]), 2), weight=2)
                                for k in ok[:a.top]]
    for job in J:
        mine = out["jobs"].get(job, [])
        extra = [dict(file=os.path.join(STARTER, f), score=None, length_s=None, weight=1, starter=True) for f in starter.get(job, [])]
        if not mine or a.with_starter:
            out["jobs"][job] = mine + extra
    sys.path.insert(0, HERE)
    from creator_sounds import merge   # the creator's sound pack, when installed, stays first in each job
    out["jobs"] = merge(out["jobs"])
    os.makedirs(paths.SOUND_LOCAL, exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    for job, lst in out["jobs"].items():
        print(f"{job:14s} " + (", ".join(os.path.basename(x['file']) for x in lst[:3]) or "(nothing: no file for this job)"))
    print("->", OUT, "\nListen to the first file of each job before an edit; reorder or remove files in that JSON as you like.")


if __name__ == "__main__":
    main()
