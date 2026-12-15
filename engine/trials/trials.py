"""trials.py new | schedule | judge | history -- INSTAGRAM TRIAL REELS: the versions file, the posting times, the winner (engine/trials).

A trial reel goes only to people who do not follow the account. Editing Engine posts 2-5 versions of one video as trial reels (each version
differs in the first 2-3 s), reads their numbers, and names the one version to share to followers. It also posts ONE re-edit of a video
that is already posted (a repost trial: "repost: ..." as its change), and warns when its numbers look like a duplicate flag.
The whole method: docs/TRIALS.md.

  ee trials new DELIVERY VERSION1.mp4 VERSION2.mp4 [...] [--change "hook: inspiration video 2" ...]
        writes DELIVERY/trials/trials.json: one entry per version (file, length, its one change, and empty fields for the caption,
        the post id, the posting time and the numbers). Version 1 = the user's first pick. One --change per file, in the same order.
  ee trials new DELIVERY REEDIT.mp4 --change "repost: new hook + new B-roll" --posted "<link or file of the posted video>"
        a repost trial: one file is allowed, and "posted" names the video it re-edits.
  ee trials schedule --count 3 --start "2026-12-16 12:00" [--gap-hours 3] [--per-day 3]
        the posting times in this computer's time zone (ISO 8601 with the offset: give them to the posting service as scheduledFor).
        Version i goes on day i // per-day, gap-hours after the one before it on the same day. More than 5 a day is refused;
        under 3 hours apart prints a warning.
  ee trials judge DELIVERY/trials/trials.json [--log] [--json]
        compares the versions on the 3-SECOND HOLD (100 - skip rate) and the AVERAGE WATCH TIME (as a share of the length):
          SURE WINNER    P(best hold) >= 0.90, at least 2 points of hold over the next version, watch share not more than 5 % under
                         the best other version, views at least half of the most-viewed version, every version 300+ views,
                         read 24 h or more after posting.
          LEAN           the same gaps with P(best hold) >= 0.75, or a sure winner on too few views or too early. Not proof.
          NO DIFFERENCE  nothing passes: share the user's favourite (version 1).
        HOW TO SHARE: read by 48 h after posting = "Share to everyone" in the app (it keeps its views and comments). Later than
        48 h = post the same file again as a NEW normal reel (a late share reaches few followers).
        One repost trial: no winner; under 50 views at 24 h = LIKELY FLAGGED as a duplicate (never post that edit again).
        Raw views never decide (they jump by chance). --log adds the test to .local/trials_log.jsonl; --json writes the verdict into
        trials.json ("result").
  ee trials key | watch | check | inbox
        THE 24-HOUR CHECK (engine/trials/auto.py): a one-time job on this computer reads the numbers from Zernio at the last
        posting time + 24 h, judges them, and posts the winner as a normal reel (mode "auto", when it passes the user's bar) or
        tells the user that the results are ready (mode "ask"). `ee trials key` keeps the user's Zernio API key on this computer.
  ee trials history
        over all this user's logged tests: which kind of change ("hook", "title", "first picture", "first line" = the text before
        ":" in each version's change) won how often.

Numbers per version, in trials.json "metrics" (from the posting service, or typed from the Instagram app's insights):
  {"views": 1200, "skip_rate_pct": 41.5, "avg_watch_ms": 9300, "hours": 24}   (shares, saves, likes, comments: kept, not judged)
Licence: Python standard library (+ ffprobe for the length)."""
import datetime as dt
import json
import os
import random
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths  # noqa: E402

LOG = os.environ.get("EE_TRIALS_LOG") or os.path.join(paths.LOCAL, "trials_log.jsonl")
SURE_P, LEAN_P, MIN_GAP, WATCH_TOL, MIN_VIEWS, MIN_HOURS, DRAWS = 0.90, 0.75, 0.02, 0.95, 300, 24, 20000
SHARE_BY_H, FLAG_VIEWS = 48, 50


def arg(a, name, default=None):
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


def length_s(p):
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                             capture_output=True, text=True, timeout=60).stdout.strip()
        return round(float(out), 2)
    except (ValueError, OSError, subprocess.SubprocessError):
        return None


def cmd_new(a):
    if len(a) < 3:
        sys.exit("ee trials new DELIVERY VERSION1.mp4 VERSION2.mp4 [...] [--change TEXT ...]")
    D = os.path.abspath(a[0])
    files, changes, posted, i = [], [], "", 1
    while i < len(a):
        if a[i] == "--change" and i + 1 < len(a):
            changes.append(a[i + 1]); i += 2
        elif a[i] == "--posted" and i + 1 < len(a):
            posted = a[i + 1]; i += 2
        else:
            files.append(os.path.abspath(a[i])); i += 1
    repost = bool(posted) or (len(changes) == 1 and kind(changes[0]) == "repost")
    if repost and len(files) != 1:
        sys.exit("a repost trial is ONE re-edit of a posted video (docs/TRIALS.md, 'Re-edit a posted video')")
    if repost and not posted:
        sys.exit('name the posted video it re-edits: --posted "<link or file>"')
    if not repost and len(files) < 2:
        sys.exit("a trial needs 2 or more versions (or one re-edit of a posted video: --posted)")
    if len(files) > 5:
        sys.exit("at most 5 versions of one video (the account's trial limit; docs/TRIALS.md)")
    for f in files:
        if not os.path.isfile(f):
            sys.exit(f"not found: {f}")
    T = os.path.join(D, "trials"); os.makedirs(T, exist_ok=True)
    out = os.path.join(T, "trials.json")
    if os.path.exists(out):
        sys.exit(f"{out} exists: edit it, or move it away first (never overwrite a running test)")
    vs = []
    for n, f in enumerate(files, 1):
        vs.append(dict(n=n, file=os.path.relpath(f, D) if f.startswith(D + os.sep) else f, length_s=length_s(f),
                       change=changes[n - 1] if n <= len(changes) else ("the user's first pick" if n == 1 else f"version {n}"),
                       caption="", status="made", post_id="", scheduled_for="", metrics={}))
    doc = dict(video=os.path.basename(D), made=dt.datetime.now().astimezone().isoformat(timespec="seconds"), versions=vs)
    if repost:
        doc["posted"] = posted
    json.dump(doc, open(out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print(f"wrote {out}: {len(vs)} versions")
    for v in vs:
        print(f"  {v['n']}  {v['length_s']} s  {v['change']}  ({v['file']})")


def cmd_schedule(a):
    count = int(arg(a, "--count", 3)); gap = float(arg(a, "--gap-hours", 3)); per = int(arg(a, "--per-day", 3))
    start = arg(a, "--start")
    if per > 5:
        sys.exit("more than 5 trial reels a day is refused (docs/TRIALS.md)")
    if per < 1 or count < 1:
        sys.exit("--count and --per-day must be 1 or more")
    t0 = dt.datetime.fromisoformat(start.replace(" ", "T")) if start else (dt.datetime.now() + dt.timedelta(minutes=30)).replace(second=0, microsecond=0)
    t0 = t0.astimezone() if t0.tzinfo is None else t0
    if gap < 3:
        print("WARNING: under 3 hours apart. The advice is 3 hours or more (docs/TRIALS.md).")
    times = [t0 + dt.timedelta(days=i // per, hours=gap * (i % per)) for i in range(count)]
    for i, t in enumerate(times, 1):
        print(f"version {i}: {t.isoformat(timespec='minutes')}")


def judge(doc):
    vs = [v for v in doc["versions"] if (v.get("metrics") or {}).get("views") is not None
          and (v.get("metrics") or {}).get("skip_rate_pct") is not None]
    if doc.get("posted"):
        return judge_repost(doc, vs)
    if len(vs) < 2:
        return dict(verdict="NO NUMBERS", winner=None, note="numbers for 2 or more versions are needed (views + skip rate)", rows=[])
    rng = random.Random(7)
    rows = []
    for v in vs:
        m = v["metrics"]; views = int(m["views"]); hold = max(0.0, min(1.0, 1 - float(m["skip_rate_pct"]) / 100))
        held = round(views * hold)
        ws = (m["avg_watch_ms"] / 1000 / v["length_s"]) if m.get("avg_watch_ms") is not None and v.get("length_s") else None
        rows.append(dict(n=v["n"], change=v.get("change", ""), views=views, hold=round(hold, 4), a=1 + held, b=1 + views - held,
                         watch_share=round(ws, 4) if ws is not None else None, hours=m.get("hours")))
    wins = [0] * len(rows)
    for _ in range(DRAWS):
        d = [rng.betavariate(r["a"], r["b"]) for r in rows]
        wins[d.index(max(d))] += 1
    for r, w in zip(rows, wins):
        r["p_best"] = round(w / DRAWS, 3)
        del r["a"], r["b"]
    top = max(rows, key=lambda r: r["p_best"]); others = [r for r in rows if r is not top]
    gap = top["hold"] - max(r["hold"] for r in others)
    ows = [r["watch_share"] for r in others if r["watch_share"] is not None]
    watch_ok = top["watch_share"] is None or not ows or top["watch_share"] >= WATCH_TOL * max(ows)
    views_ok = top["views"] >= 0.5 * max(r["views"] for r in rows)
    enough = all(r["views"] >= MIN_VIEWS for r in rows)
    hrs = [r["hours"] for r in rows if r["hours"] is not None]
    late = len(hrs) == len(rows) and min(hrs) >= MIN_HOURS
    notes = []
    if not watch_ok:
        notes.append(f"version {top['n']} holds more but is watched less: the watch-time guard stops it")
    if not views_ok:
        notes.append(f"version {top['n']} got under half the views of the most-viewed version")
    if not enough:
        notes.append(f"a version has under {MIN_VIEWS} views: a result is a lean, not proof")
    if not late:
        notes.append(f"read under {MIN_HOURS} h after posting (or the hours are missing): read again at {MIN_HOURS} h")
    if top["p_best"] >= SURE_P and gap >= MIN_GAP and watch_ok and views_ok and enough and late:
        verdict, win = "SURE WINNER", top["n"]
    elif top["p_best"] >= LEAN_P and gap >= MIN_GAP and watch_ok and views_ok:
        verdict, win = "LEAN", top["n"]
    else:
        verdict, win = "NO DIFFERENCE", None
        notes.append("share the user's favourite (version 1)")
    if hrs and max(hrs) > SHARE_BY_H:
        how = (f"over {SHARE_BY_H} h after posting: post that version again as a NEW normal reel "
               "(a late 'Share to everyone' reaches few followers)")
    else:
        how = (f"'Share to everyone' in the Instagram app before {SHARE_BY_H} h after posting "
               f"(after that, post it as a NEW normal reel)")
    return dict(verdict=verdict, winner=win, hold_gap_points=round(gap * 100, 1), note="; ".join(notes), how=how, rows=rows)


def judge_repost(doc, vs):
    """One re-edit of a posted video: no winner to pick. Warn when the numbers look like a duplicate flag."""
    if not vs:
        return dict(verdict="NO NUMBERS", winner=None, note="numbers are needed (views + skip rate)", rows=[])
    m = vs[0]["metrics"]; views = int(m["views"]); hours = m.get("hours")
    row = dict(n=vs[0]["n"], change=vs[0].get("change", ""), views=views,
               hold=round(max(0.0, min(1.0, 1 - float(m["skip_rate_pct"]) / 100)), 4), watch_share=None, hours=hours, p_best=1.0)
    if hours is None or hours < MIN_HOURS:
        verdict, note = "TOO EARLY", f"read again at {MIN_HOURS} h after posting"
    elif views < FLAG_VIEWS:
        verdict, note = "LIKELY FLAGGED", (f"under {FLAG_VIEWS} views at {hours} h: Instagram most likely saw it as a copy of "
                                           f"{doc['posted']}. Never post this edit again. Ask the user to open the trial in the "
                                           "app: a notice 'looks like something you shared before' confirms it")
    else:
        verdict, note = "RUNNING", "not flagged. A repost trial stays a trial: its followers saw the original"
    return dict(verdict=verdict, winner=None, note=note, how="", rows=[row])


def cmd_judge(a):
    if not a:
        sys.exit("ee trials judge DELIVERY/trials/trials.json [--log] [--json]")
    f = os.path.abspath(a[0]); doc = json.load(open(f, encoding="utf-8"))
    r = judge(doc)
    print(f"{'ver':>3}  {'views':>7}  {'hold %':>6}  {'watch %':>7}  {'P(best)':>7}  change")
    for x in r["rows"]:
        ws = f"{x['watch_share'] * 100:.1f}" if x["watch_share"] is not None else "-"
        print(f"{x['n']:>3}  {x['views']:>7}  {x['hold'] * 100:6.1f}  {ws:>7}  {x['p_best']:7.3f}  {x['change']}")
    print(f"== {r['verdict']}" + (f": version {r['winner']}" if r["winner"] else "") + (f"  ({r['note']})" if r["note"] else ""))
    if r.get("how") and r["verdict"] in ("SURE WINNER", "LEAN", "NO DIFFERENCE"):
        print("== HOW TO SHARE:", r["how"])
    stamp = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    if "--json" in a:
        doc["result"] = dict(r, judged=stamp)
        json.dump(doc, open(f, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        print("wrote the verdict into", f)
    if "--log" in a and r["rows"]:
        os.makedirs(paths.LOCAL, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as o:
            o.write(json.dumps(dict(date=stamp, video=doc.get("video", ""), verdict=r["verdict"], winner=r["winner"],
                                    versions=r["rows"]), ensure_ascii=False) + "\n")
        print("logged in", LOG)


def kind(change):
    return (change.split(":")[0] if ":" in change else change).strip().lower() or "?"


def cmd_history(a):
    if not os.path.exists(LOG):
        print("no logged trial tests yet (ee trials judge ... --log)"); return
    stats = {}
    tests = [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]
    for t in tests:
        for v in t["versions"]:
            s = stats.setdefault(kind(v.get("change", "")), dict(tested=0, sure=0, lean=0))
            s["tested"] += 1
            if t["winner"] == v["n"]:
                s["sure" if t["verdict"] == "SURE WINNER" else "lean"] += 1
    print(f"{len(tests)} logged tests")
    print(f"{'change':24s} {'tested':>6} {'sure wins':>9} {'leans':>6}")
    for k, s in sorted(stats.items(), key=lambda x: -(x[1]["sure"] * 2 + x[1]["lean"])):
        print(f"{k[:24]:24s} {s['tested']:>6} {s['sure']:>9} {s['lean']:>6}")


def main():
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); sys.exit(0 if a else 2)
    cmds = dict(new=cmd_new, schedule=cmd_schedule, judge=cmd_judge, history=cmd_history)
    if a[0] in ("key", "watch", "check", "inbox"):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import auto
        return dict(key=auto.cmd_key, watch=auto.cmd_watch, check=auto.cmd_check, inbox=auto.cmd_inbox)[a[0]](a[1:])
    if a[0] not in cmds:
        sys.exit(f"unknown: {a[0]} (new, schedule, judge, history, key, watch, check, inbox)")
    cmds[a[0]](a[1:])


if __name__ == "__main__":
    main()
