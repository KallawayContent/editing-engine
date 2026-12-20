"""smoke.py [OUT_DIR] [--skip NAME,NAME] [--only NAME,NAME] -- THE END-TO-END TEST of Editing Engine on this computer (Mac or Windows).
Run it with the engine's own Python:  ee tests/smoke.py   (GitHub Actions runs it on Windows and on a Mac: .github/workflows/test.yml)

The raw video = tests/fixtures/raw_clip.mp4 (committed: an eSpeak NG voice reads a short script over the public-domain NASA portrait,
a slow zoom, with one line said twice = a retake; tests/fixtures/SOURCE.txt). --tts makes a new one with this computer's voice instead
(macOS `say` or Windows speech). Then it runs every main tool on it, the way an edit does:
  doctor, ocr, transcribe, cut, faces, events, zoom, matte (SAM 2, 12 frames), sortsounds, creatorsounds, music, mix, analyze (rea-video), newproject +
  render (Remotion, 45 frames, with the mix), qc, older, trials, trialauto, pinterest (network; a failure is only a warning).
Each step prints PASS / FAIL / WARN with its time. Exit 1 when a required step fails. Results: OUT_DIR/results.json (default tests/out/).
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "engine"))
import paths  # noqa: E402

PY = sys.executable
EE = os.path.join(ROOT, "ee.py")
SCRIPT = ("Hello, this is a test of the editing engine. Hello, this is a test of the editing engine. "
          "Today I will show you three simple steps. The first step is to write down one clear goal. "
          "The second step costs nothing and takes ten minutes.")
results = []


def ee(*args, check=True, timeout=1800):
    cmd = [PY, EE, *[str(a) for a in args]]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"`ee {' '.join(str(a) for a in args)[:160]}` exit {r.returncode}\n{(r.stdout + r.stderr)[-1500:]}")
    return r


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *[str(a) for a in args]], check=True)


def probe_frames(p):
    return int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames",
                               "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip() or 0)


def step(name, required=True):
    def wrap(fn):
        def run(ctx):
            if ctx["only"] and name not in ctx["only"] or name in ctx["skip"]:
                return
            t = time.time()
            try:
                info = fn(ctx) or ""
                status = "PASS"
            except Exception as e:  # report and go on: one failure must not hide the others
                info = f"{type(e).__name__}: {e}"[-1200:]
                status = "FAIL" if required else "WARN"
                if os.environ.get("SMOKE_TRACE"):
                    traceback.print_exc()
            dt = time.time() - t
            results.append(dict(step=name, status=status, seconds=round(dt, 1), info=str(info)[:1200], required=required))
            print(f"{status} {name:12s} {dt:6.1f} s  {str(info).splitlines()[0][:150] if str(info) else ''}", flush=True)
            if status != "PASS" and "\n" in str(info):
                print("     " + "\n     ".join(str(info).splitlines()[1:])[-1200:], flush=True)
        run.step_name = name
        return run
    return wrap


def tts(text, wav):
    """A computer voice reading the text, as a 48 kHz mono WAV."""
    tmp = wav + ".src"
    if paths.IS_MAC:
        subprocess.run(["say", "-r", "175", "-o", tmp + ".aiff", text], check=True); src = tmp + ".aiff"
    elif paths.IS_WIN:
        ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Rate = 0; "
              f"$s.SetOutputToWaveFile('{tmp}.wav'); $s.Speak([Console]::In.ReadToEnd()); $s.Dispose()")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], input=text, text=True, check=True); src = tmp + ".wav"
    else:
        raise RuntimeError("no speech voice on this system (Mac and Windows only)")
    ff("-i", src, "-ac", "1", "-ar", "48000", wav)


@step("doctor")
def s_doctor(c):
    r = ee("doctor", "--quick", "--json", os.path.join(c["out"], "doctor.json"), check=False)
    print(r.stdout[-2500:])
    if r.returncode:
        raise RuntimeError("doctor found a missing part")
    return r.stdout.strip().splitlines()[-1]


CLIP = os.path.join(HERE, "fixtures", "raw_clip.mp4")


@step("make video")
def s_make(c):
    wav = os.path.join(c["out"], "voice.wav")
    raw = os.path.join(c["out"], "raw.mp4")
    if not c["tts"]:   # the committed clip (the same on every computer): its voice for the steps that want a WAV
        shutil.copy2(CLIP, raw)
        ff("-i", raw, "-vn", "-ac", "1", "-ar", "48000", wav)
        c["raw"] = raw
        c["dur"] = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav],
                                        capture_output=True, text=True).stdout)
        _script(c)
        return f"the committed clip: {c['dur']:.1f} s of speech, {probe_frames(raw)} frames"
    tts(SCRIPT, wav)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav], capture_output=True, text=True).stdout)
    img = os.path.join(HERE, "fixtures", "portrait.jpg")
    n = int(dur * 30) + 15
    ff("-loop", "1", "-framerate", "30", "-i", img, "-i", wav, "-filter_complex",
       f"[0:v]scale=1440:-2,zoompan=z='1+0.0006*on':x='iw/2-(iw/zoom/2)':y='ih/3-(ih/zoom/3)':d={n}:s=720x1280:fps=30,format=yuv420p[v]",
       "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-shortest", raw)
    c["raw"], c["dur"] = raw, dur
    _script(c)
    return f"{dur:.1f} s of speech, {probe_frames(raw)} frames"


def _script(c):
    with open(os.path.join(c["out"], "script.txt"), "w", encoding="utf-8") as f:
        f.write("Hello, this is a test of the editing engine.\nToday I will show you three simple steps.\n"
                "The first step is to write down one clear goal.\nThe second step costs nothing and takes ten minutes.\n")


@step("ocr")
def s_ocr(c):
    r = ee("ocr", "--self-test"); return r.stdout.strip().splitlines()[-1]


@step("transcribe")
def s_transcribe(c):
    out = os.path.join(c["out"], "words"); ee("transcribe", c["raw"], out, "--lang", "en")
    w = json.load(open(os.path.join(out, "words.json"), encoding="utf-8"))
    words = w["words"] if isinstance(w, dict) else w
    text = " ".join(x.get("w") or x.get("word") or x.get("text") or "" for x in words).lower()
    for need in ("engine", "goal", "minutes"):
        if need not in text:
            raise RuntimeError(f"the word {need!r} is missing: {text[:300]}")
    return f"{len(words)} words"


@step("cut")
def s_cut(c):
    out = os.path.join(c["out"], "edit"); ee("cut", c["raw"], os.path.join(c["out"], "script.txt"), out)
    cut = os.path.join(out, "cut", "rough_cut.mp4")
    if not os.path.exists(cut):
        raise RuntimeError("no rough_cut.mp4")
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cut], capture_output=True, text=True).stdout)
    c["cut"] = cut
    if d >= c["dur"] - 1.0:
        raise RuntimeError(f"the cut ({d:.1f} s) did not remove the repeated line (raw {c['dur']:.1f} s)")
    return f"raw {c['dur']:.1f} s -> cut {d:.1f} s"


@step("faces")
def s_faces(c):
    out = os.path.join(c["out"], "faces.json"); ee("faces", c.get("cut") or c["raw"], out)
    rows = json.load(open(out, encoding="utf-8"))["rows"]
    share = sum(1 for r in rows if r.get("face")) / max(1, len(rows))
    if share < 0.9:
        raise RuntimeError(f"a face on only {share:.0%} of the frames")
    c["faces"] = out
    return f"a face on {share:.0%} of {len(rows)} frames"


@step("events")
def s_events(c):
    out = os.path.join(c["out"], "events.json"); ee("events", "scan", c.get("cut") or c["raw"], "--whole", "--json", out)
    j = json.load(open(out, encoding="utf-8")); return f"{len(j['events'])} picture events at {j['fps']:.2f} fps"


@step("still")
def s_still(c):
    # a moving video vs itself passes; a video that freezes for 4 s fails (ee still exit 1)
    mv, fz = os.path.join(c["out"], "still_moving.mp4"), os.path.join(c["out"], "still_frozen.mp4")
    ff("-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=5", "-pix_fmt", "yuv420p", mv)
    ff("-f", "lavfi", "-i", "testsrc2=size=360x640:rate=30:duration=1", "-loop", "1", "-t", "4", "-i", os.path.join(HERE, "fixtures", "portrait.jpg"),
       "-filter_complex", "[1:v]scale=360:640,setsar=1,fps=30,format=yuv420p[b];[0:v]setsar=1,format=yuv420p[a];[a][b]concat=n=2:v=1[v]", "-map", "[v]", fz)
    ok = ee("still", mv, mv, check=False); bad = ee("still", mv, fz, "--out", os.path.join(c["out"], "still.json"), check=False)
    if ok.returncode != 0 or bad.returncode != 1:
        raise RuntimeError(f"moving vs moving exit {ok.returncode} (want 0), frozen exit {bad.returncode} (want 1): {bad.stdout[-400:]}{bad.stderr[-400:]}")
    j = json.load(open(os.path.join(c["out"], "still.json"), encoding="utf-8"))
    return f"the frozen video fails: longest still {j['ours']['longest_s']} s"


@step("zoom")
def s_zoom(c):
    out = os.path.join(c["out"], "zoomplan.json")
    ee("zoom", "--faces", c["faces"], "--find-cuts", "--pattern", "1,1.15", "--canvas", "720,1280", "--out", out)
    return f"{len(json.load(open(out, encoding='utf-8')).get('keys', []))} zoom keys"


@step("matte")
def s_matte(c):
    out = os.path.join(c["out"], "matte"); webm = os.path.join(c["out"], "cutout.webm")
    ee("matte", c.get("cut") or c["raw"], out, "--start", "0", "--end", "12", "--webm", webm, "--size", "small", timeout=3600)
    n = len(glob.glob(os.path.join(out, "matte", "*.png")))
    if n < 12 or not os.path.exists(webm):
        raise RuntimeError(f"{n} matte frames, webm {'there' if os.path.exists(webm) else 'missing'}")
    c["webm"] = webm
    return f"{n} matte frames + a transparent WebM"


@step("sortsounds")
def s_sort(c):
    lib = os.path.join(c["out"], "my sounds"); shutil.copytree(os.path.join(ROOT, "assets", "sounds"), lib, dirs_exist_ok=True,
                                                               ignore=shutil.ignore_patterns("_build", "*.json", "*.md"))
    ee("sortsounds", lib, "--top", "3", timeout=3600)
    j = json.load(open(os.path.join(paths.SOUND_LOCAL, "sound_jobs.json"), encoding="utf-8"))
    hit = sum(1 for k, v in j["jobs"].items() if v and not v[0].get("starter"))
    c["sound_jobs"] = j
    if hit < 10:
        raise RuntimeError(f"only {hit} jobs got a file from the folder")
    return f"{hit} of {len(j['jobs'])} jobs filled from the folder"


@step("creatorsounds")
def s_creator(c):
    """Three fake downloads named the way Epidemic Sound and Pixabay name them: install finds them, puts them first, keeps the takes."""
    P = json.load(open(os.path.join(ROOT, "assets", "creator_sounds", "creator_sounds.json"), encoding="utf-8"))
    by = {s["id"]: s for s in P["sounds"]}
    dl = os.path.join(c["out"], "downloads"); os.makedirs(dl, exist_ok=True)
    led, lighter = by["ab33e364-877b-4add-bcef-7ae44f0b6aea"], by["47fd40f6-80a5-4f20-b0bf-c61db89cbe45"]
    for name, d in ((f"ES_{led['name']} - Epidemic Sound.wav", 0.28), (f"{lighter['name']}.wav", 1.89),
                    ("alexis_gaming_cam-camera-shutter-346101.mp3", 7.87)):
        ff("-f", "lavfi", "-i", f"sine=frequency=1200:duration={d}", "-af", "volume='if(lt(mod(t,1),0.15),1,0)':eval=frame",
           os.path.join(dl, name))
    r = ee("creatorsounds", "install", dl)
    if "found 3 of" not in r.stdout:
        raise RuntimeError("install should find 3: " + r.stdout[-600:])
    j = json.load(open(os.path.join(paths.SOUND_LOCAL, "sound_jobs.json"), encoding="utf-8"))
    first = j["jobs"]["abrupt_change"][0]
    if not first.get("creator") or first["weight"] != 3:
        raise RuntimeError(f"a creator sound with weight 3 should be first in abrupt_change: {first}")
    lt = next(e for e in j["jobs"]["abrupt_change"] if e.get("name") == lighter["name"])
    if not (lt.get("start_s") is not None and lt.get("end_s")):
        raise RuntimeError("the lighter's first take (start_s/end_s) is missing")
    c["sound_jobs"] = j; c["take"] = lt
    return "3 of 3 fake downloads found; creator sounds first; takes kept"


@step("trials")
def s_trials(c):
    """Three short versions: the versions file, the posting times (more than 5 a day refused), the verdict, the log, the history."""
    d = os.path.join(c["out"], "trials_delivery"); os.makedirs(d, exist_ok=True)
    os.environ["EE_TRIALS_LOG"] = os.path.join(c["out"], "trials_log.jsonl")
    if os.path.exists(os.environ["EE_TRIALS_LOG"]):
        os.remove(os.environ["EE_TRIALS_LOG"])
    tj = os.path.join(d, "trials", "trials.json")
    if os.path.exists(tj):
        os.remove(tj)
    files = []
    for i in (1, 2, 3):
        f = os.path.join(d, f"{i} version.mp4"); files.append(f)
        ff("-f", "lavfi", "-i", f"color=c=gray:s=180x320:d={20 + i}", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
           "-t", str(20 + i), "-shortest", f)
    ee("trials", "new", d, *files, "--change", "hook: inspiration video 1", "--change", "hook: inspiration video 3",
       "--change", "title: a number title")
    if ee("trials", "schedule", "--count", "3", "--per-day", "6", check=False).returncode == 0:
        raise RuntimeError("6 trials a day should be refused")
    times = ee("trials", "schedule", "--count", "3", "--start", "2030-01-02 12:00").stdout
    if "2030-01-02T18:00" not in times:
        raise RuntimeError("the 3 versions should go out the same day, 3 hours apart (version 3 at 18:00): " + times)
    j = json.load(open(tj, encoding="utf-8"))
    for v, (views, skip, watch) in zip(j["versions"], ((1400, 48.0, 9100), (1350, 39.5, 10400), (1500, 47.0, 8800))):
        v["metrics"] = dict(views=views, skip_rate_pct=skip, avg_watch_ms=watch, hours=72)
    json.dump(j, open(tj, "w", encoding="utf-8"), indent=1)
    out = ee("trials", "judge", tj, "--json", "--log").stdout
    if "SURE WINNER: version 2" not in out:
        raise RuntimeError("version 2 should win: " + out)
    if "NEW normal reel" not in out.split("HOW TO SHARE:")[-1][:80]:
        raise RuntimeError("read at 72 h, the winner should go out as a new normal reel: " + out)
    for v, (views, skip, watch) in zip(j["versions"], ((140, 48.0, 9100), (132, 44.5, 9000), (150, 47.0, 8800))):
        v["metrics"] = dict(views=views, skip_rate_pct=skip, avg_watch_ms=watch, hours=24)
    json.dump(j, open(tj, "w", encoding="utf-8"), indent=1)
    if "SURE WINNER" in ee("trials", "judge", tj).stdout:
        raise RuntimeError("140 views at 24 h must never give a sure winner")
    h = ee("trials", "history").stdout
    if "hook" not in h:
        raise RuntimeError("the history should list the hook changes: " + h)
    rd = os.path.join(c["out"], "repost_delivery"); os.makedirs(rd, exist_ok=True)
    rj = os.path.join(rd, "trials", "trials.json")
    if os.path.exists(rj):
        os.remove(rj)
    if ee("trials", "new", rd, files[0], "--change", "repost: new hook", check=False).returncode == 0:
        raise RuntimeError("a repost trial without --posted should be refused")
    ee("trials", "new", rd, files[0], "--change", "repost: new hook + new B-roll", "--posted", "https://example.com/reel/1")
    r = json.load(open(rj, encoding="utf-8"))
    r["versions"][0]["metrics"] = dict(views=31, skip_rate_pct=60.0, avg_watch_ms=4000, hours=30)
    json.dump(r, open(rj, "w", encoding="utf-8"), indent=1)
    if "LIKELY FLAGGED" not in ee("trials", "judge", rj).stdout:
        raise RuntimeError("31 views at 30 h on a repost trial should read as LIKELY FLAGGED")
    return "versions file, times, sure winner on 1,400 views (a new reel at 72 h), no winner on 140 views, history, repost flag"


@step("trialauto")
def s_trialauto(c):
    """The 24-hour check against a fake Zernio on this computer: numbers in, the winner posted once, "ask" mode posts nothing."""
    import datetime as dt
    import http.server
    import threading
    got = dict(posts=[], puts=0)
    numbers = {"p1": (1400, 48.0, 9100), "p2": (1350, 39.5, 10400), "p3": (1500, 47.0, 8800)}

    class Fake(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def answer(self, code, obj=None, loc=""):
            b = json.dumps(obj or {}).encode()
            self.send_response(code); self.send_header("Content-Type", "application/json")
            if loc:
                self.send_header("Location", loc)
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def body(self):
            n = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(n) if n else b""

        def do_GET(self):
            if self.headers.get("Authorization") != "Bearer sk_test_smoke":
                return self.answer(401, {"error": "key"})
            if self.path.startswith("/v2/metrics/posts?postId="):
                v, sk, w = numbers[self.path.split("=")[-1]]
                return self.answer(200, {"data": [{"metrics": {"views": v, "skipRate": sk, "averageWatchTime": w}}]})
            if self.path.startswith("/v2/jobs/"):
                return self.answer(200, {"data": {"status": "succeeded"}})
            return self.answer(200, {"data": []})

        def do_PUT(self):
            self.body(); got["puts"] += 1; self.answer(200)

        def do_POST(self):
            raw = self.body()
            if self.path == "/v2/media/uploads":
                return self.answer(201, {"id": "u1", "uploadUrl": f"http://127.0.0.1:{port}/put/u1", "url": "https://x/u1.mp4"})
            if self.path == "/v2/media/uploads/u1/complete":
                return self.answer(200, {"url": "https://x/u1.mp4"})
            if self.path == "/v2/posts":
                got["posts"].append(dict(json.loads(raw), idem=self.headers.get("Idempotency-Key")))
                return self.answer(202, {}, loc="/v2/jobs/j1")
            return self.answer(404)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    os.environ.update(EE_ZERNIO_BASE=f"http://127.0.0.1:{port}/v2", EE_ZERNIO_KEY="sk_test_smoke", EE_NO_NOTIFY="1",
                      EE_TRIALS_INBOX=os.path.join(c["out"], "trials_inbox.jsonl"), EE_TRIAL_ACCOUNT="acct1",
                      EE_TRIALS_LOG=os.path.join(c["out"], "trials_log.jsonl"))
    if os.path.exists(os.environ["EE_TRIALS_INBOX"]):
        os.remove(os.environ["EE_TRIALS_INBOX"])
    try:
        when = (dt.datetime.now().astimezone() - dt.timedelta(hours=30)).isoformat(timespec="minutes")
        made = {}
        for mode in ("auto", "ask"):
            d = os.path.join(c["out"], f"trialauto_{mode}"); os.makedirs(d, exist_ok=True)
            tj = os.path.join(d, "trials", "trials.json")
            if os.path.exists(tj):
                os.remove(tj)
            files = []
            for i in (1, 2, 3):
                f = os.path.join(d, f"{i} version.mp4"); files.append(f)
                if not os.path.exists(f):
                    ff("-f", "lavfi", "-i", f"color=c=gray:s=180x320:d={20 + i}", "-t", str(20 + i), f)
            ee("trials", "new", d, *files, "--change", "hook: a", "--change", "hook: b", "--change", "title: c")
            j = json.load(open(tj, encoding="utf-8"))
            for v in j["versions"]:
                v.update(post_id=f"p{v['n']}", scheduled_for=when, caption=f"trial caption {v['n']}",
                         final_caption=f"final caption {v['n']}")
            json.dump(j, open(tj, "w", encoding="utf-8"), indent=1)
            made[mode] = tj
        dry = ee("trials", "watch", made["auto"], "--dry-run").stdout
        if "24-hour check runs at" not in dry:
            raise RuntimeError("watch --dry-run should name the time: " + dry)
        out = ee("trials", "check", made["auto"], "--mode", "auto", "--bar", "clear").stdout
        if len(got["posts"]) != 1 or got["posts"][0]["content"] != "final caption 2" or not got["posts"][0]["publishNow"]:
            raise RuntimeError(f"version 2 should be posted once with its final caption: {got['posts']}\n{out}")
        if not got["posts"][0]["idem"] or got["puts"] != 1:
            raise RuntimeError("the post needs an Idempotency-Key and one upload: " + str(got))
        ee("trials", "check", made["auto"], "--mode", "auto", "--bar", "clear")
        if len(got["posts"]) != 1:
            raise RuntimeError("a second check must never post the winner again")
        ask = ee("trials", "check", made["ask"], "--mode", "ask").stdout
        if len(got["posts"]) != 1 or "ready" not in ask:
            raise RuntimeError("ask mode must post nothing and say the results are ready: " + ask)
        inbox = ee("trials", "inbox").stdout
        if "POSTED as a normal reel" not in inbox or "waiting for the user" not in inbox:
            raise RuntimeError("the inbox should list both results: " + inbox)
        if paths.IS_WIN and os.environ.get("CI"):  # the real Task Scheduler, once, on GitHub's Windows computer
            w = ee("trials", "watch", made["ask"], "--at", "2030-01-01 12:00").stdout
            name = w.split("Windows task ")[-1].rstrip(")\n ")
            q = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-ScheduledTask -TaskName '{name}').State"],
                               capture_output=True, text=True)
            subprocess.run(["powershell", "-NoProfile", "-Command", f"Unregister-ScheduledTask -TaskName '{name}' -Confirm:$false"],
                           capture_output=True)
            if "Ready" not in q.stdout:
                raise RuntimeError(f"Task Scheduler did not take the job: {w} {q.stdout} {q.stderr}")
    finally:
        srv.shutdown()
        for k in ("EE_ZERNIO_BASE", "EE_ZERNIO_KEY", "EE_NO_NOTIFY", "EE_TRIALS_INBOX", "EE_TRIAL_ACCOUNT"):
            os.environ.pop(k, None)
    return "watch (dry run), numbers from a fake Zernio, the winner posted once (auto), nothing posted (ask), the inbox"


@step("music")
def s_music(c):
    songs = os.path.join(c["out"], "songs"); os.makedirs(songs, exist_ok=True)
    for i, (f, beat) in enumerate(((220, 0.5), (330, 0.25), (110, 1.0))):
        ff("-f", "lavfi", "-i", f"sine=frequency={f}:duration=20", "-f", "lavfi", "-i", f"anoisesrc=d=20:c=pink:a=0.05",
           "-filter_complex", f"[0][1]amix=inputs=2,volume='0.6+0.4*gt(mod(t,{beat}),{beat}/2)':eval=frame", os.path.join(songs, f"song{i + 1}.wav"))
    out = os.path.join(c["out"], "music.json")
    ee("music", os.path.join(songs, "song2.wav"), 2, 12, songs, out, timeout=3600)
    rank = json.load(open(out, encoding="utf-8"))["ranking"]
    c["song"] = rank[0]["song"]
    if os.path.basename(rank[0]["song"]) != "song2.wav":
        raise RuntimeError(f"song2 should match itself best: {[(os.path.basename(r['song']), r['score']) for r in rank]}")
    return "the stem's own song ranks first"


@step("mix")
def s_mix(c):
    voice = os.path.join(c["out"], "edit", "cut", "voice.wav")
    if not os.path.exists(voice):
        voice = os.path.join(c["out"], "voice.wav")
    jobs = (c.get("sound_jobs") or {}).get("jobs") or json.load(open(os.path.join(ROOT, "assets", "sounds", "starter_jobs.json")))
    def first(job):
        v = jobs[job][0]; return v["file"] if isinstance(v, dict) else os.path.join(ROOT, "assets", "sounds", v)
    mix = dict(fps=30, voice=voice, sounds=[dict(frame=0, file=first("text_appears"), job="text_appears", event="title"),
                                            dict(frame=20, file=first("abrupt_change"), job="abrupt_change", event="card"),
                                            dict(frame=60, file=first("whoosh"), job="whoosh", event="zoom")]
                                     + ([dict(frame=90, file=c["take"]["file"], start_s=c["take"]["start_s"], end_s=c["take"]["end_s"],
                                              job="abrupt_change", event="one take of a file with two")] if c.get("take") else []),
               music=dict(file=c.get("song") or "", start_s=0, bed_db=-16, fade_s=1.0) if c.get("song") else None,
               out=os.path.join(c["out"], "mix"))
    if mix["music"] is None:
        mix.pop("music")
    p = os.path.join(c["out"], "MIX.json"); json.dump(mix, open(p, "w", encoding="utf-8"), indent=1)
    ee("mix", p)
    for f in ("mix_music.wav", "mix_nomusic.wav", "sounds.json"):
        if not os.path.exists(os.path.join(c["out"], "mix", f)) and not (f == "mix_music.wav" and "music" not in mix):
            raise RuntimeError(f"{f} missing")
    c["mixdir"] = os.path.join(c["out"], "mix")
    log = json.load(open(os.path.join(c["out"], "mix", "mix_log.json"), encoding="utf-8"))
    sounds = log.get("sounds") or log.get("log") or []
    if c.get("take"):
        part = next((x for x in sounds if x.get("frame") == 90), None)
        want = c["take"]["end_s"] - c["take"]["start_s"]
        if part is None or part["length_s"] > want + 0.02:
            raise RuntimeError(f"the take should play about {want:.2f} s: {part}")
    return f"{len(sounds)} sounds mixed" + (", one take of a two-take file played alone" if c.get("take") else "")


@step("analyze")
def s_analyze(c):
    proj = os.path.join(c["out"], "project")
    ee("analyze", proj, c["raw"], "--lang", "en", timeout=3600)
    need = [os.path.join(proj, "ref", "rea", "r1", "stems", "vocals.wav"), os.path.join(proj, "ref", "words_r1", "words.json"),
            os.path.join(proj, "ref", "events_r1.json"), os.path.join(proj, "face", "r1_faces.json")]
    miss = [os.path.relpath(p, proj) for p in need if not os.path.exists(p)]
    if miss:
        logs = "".join(open(p, encoding="utf-8", errors="replace").read()[-600:] for p in glob.glob(os.path.join(proj, "logs", "*.log")))
        raise RuntimeError(f"missing {miss}\n{logs}")
    c["proj"] = proj
    r = ee("refsounds", proj, check=False)
    return "breakdown + stems + words + faces + events" + ("" if r.returncode == 0 else " (refsounds failed: " + r.stdout[-200:] + ")")


@step("render")
def s_render(c):
    proj = os.path.join(c["out"], "renderproj")
    shutil.rmtree(proj, ignore_errors=True)
    ee("newproject", proj, "--video", c.get("cut") or c["raw"])
    R = os.path.join(proj, "remotion")
    plan = json.load(open(os.path.join(R, "public", "plan.json"), encoding="utf-8"))
    if c.get("webm"):
        shutil.copy2(c["webm"], os.path.join(R, "public", "v", "cutout.webm")); plan["cutout"] = "v/cutout.webm"
        plan["cards"][0]["behind_head"] = True; plan["cards"][0]["from"] = 0; plan["cards"][0]["to"] = 12
    p = os.path.join(R, "public", "plan_test.json"); json.dump(plan, open(p, "w", encoding="utf-8"), indent=1)
    ee("render", R, "smoke", "--plan", p, "--frames", "0-44", "--mixes", c.get("mixdir") or "", timeout=3600)
    out = os.path.join(proj, "renders", "smoke_nomusic.mp4") if c.get("mixdir") else os.path.join(proj, "renders", "smoke_silent.mp4")
    n = probe_frames(out)
    if n < 44:
        raise RuntimeError(f"{n} frames rendered")
    c["render"] = out
    return f"{n} frames, {os.path.basename(out)}"


@step("qc")
def s_qc(c):
    r = ee("qc", c["render"], "--out", os.path.join(c["out"], "qc"), check=False, timeout=3600)
    if not os.path.isdir(os.path.join(c["out"], "qc")):
        raise RuntimeError(r.stdout[-800:] + r.stderr[-800:])
    return (r.stdout.strip().splitlines() or ["ran"])[-1]


@step("older")
def s_older(c):
    d = os.path.join(c["out"], "delivery"); os.makedirs(d, exist_ok=True)
    for v in ("video v1.mp4", "video v2.mp4"):
        open(os.path.join(d, v), "wb").close()
    ee("older", d)
    if not os.path.exists(os.path.join(d, "Older Versions", "video v1.mp4")):
        raise RuntimeError("v1 did not move into Older Versions/")
    return "v1 moved, v2 on top"


@step("aesthetic searches")
def s_aesthetic(c):
    """the B-roll searches run in the user's look (config aesthetic_file / --aesthetic); "plain:" terms and the thin fallback stay plain"""
    sf = os.path.join(c["out"], "my-style-build-out.md")
    with open(sf, "w", encoding="utf-8") as f:
        f.write("# My style\n\n### 1. Motion Blur (36 % of my keeps: 13 kept)\n\n### 2. Dark Cinematic (56 % of my keeps: 20 kept)\n")
    r = ee("picks", "--root", os.path.join(c["out"], "picks_dry"), "--aesthetic", sf, "--dry-run", "T", "hook|dna helix", "4|plain:acme robotics")
    got = [l for l in r.stdout.splitlines() if l.startswith("SEARCH ")]
    want = ['SEARCH hook|dna helix dark cinematic   (thin -> also plain "dna helix")', "SEARCH 4|acme robotics"]
    if got != want:
        raise RuntimeError(f"searches {got} != {want}")
    return "styled + plain + fallback planned"


@step("fallback keys")
def s_keys(c):
    """`ee keys` answers (the Pixabay / Apify fallback of `ee picks`); the keys themselves are the user's own"""
    r = ee("keys")
    if "pixabay:" not in r.stdout or "apify:" not in r.stdout:
        raise RuntimeError(r.stdout[-300:])
    return r.stdout.strip().replace("\n", ", ")


@step("pinterest", required=False)
def s_pin(c):
    out = os.path.join(c["out"], "pins"); ee("pinterest", "get", "sunrise ocean", out, "2", timeout=600)
    files = [f for f in os.listdir(out) if not f.startswith(".")] if os.path.isdir(out) else []
    if not files:
        raise RuntimeError("no download (Pinterest may block this network)")
    return f"{len(files)} files"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("out", nargs="?", default=os.path.join(HERE, "out"))
    ap.add_argument("--skip", default=""); ap.add_argument("--only", default="")
    ap.add_argument("--tts", action="store_true", help="make the raw video with this computer's voice (not the committed clip)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    ctx = dict(out=os.path.abspath(a.out), skip=set(filter(None, a.skip.split(","))), only=set(filter(None, a.only.split(","))), tts=a.tts)
    # the sound steps write into a test folder, never into the user's own sound setup (.local/sound_jobs.json)
    os.environ["EE_SOUND_LOCAL"] = paths.SOUND_LOCAL = os.path.join(ctx["out"], "sound_local")
    os.makedirs(paths.SOUND_LOCAL, exist_ok=True)
    if ctx["only"]:
        ctx["only"].add("make video")
    print(f"Editing Engine smoke test on {paths.machine()}, Python {sys.version.split()[0]}", flush=True)
    for fn in (s_doctor, s_make, s_ocr, s_transcribe, s_cut, s_faces, s_events, s_still, s_zoom, s_matte, s_sort, s_creator, s_music, s_mix, s_analyze,
               s_render, s_qc, s_older, s_trials, s_trialauto, s_aesthetic, s_keys, s_pin):
        fn(ctx)
    json.dump(results, open(os.path.join(ctx["out"], "results.json"), "w", encoding="utf-8"), indent=1)
    bad = [r for r in results if r["status"] == "FAIL"]
    print(f"== {sum(r['status'] == 'PASS' for r in results)} pass, {len(bad)} fail, {sum(r['status'] == 'WARN' for r in results)} warn")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
