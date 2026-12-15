"""auto.py -- the 24-HOUR CHECK of a trial test: read the numbers from Zernio, judge them, then post the winner or tell the user.
Used through `ee trials key | watch | check | inbox` (trials.py). The method: docs/TRIALS.md "The 24-hour check".

  ee trials key [--remove]
        asks for the user's Zernio API key in a hidden box (never in the chat), tests it, and keeps it in .local/zernio_key.
  ee trials watch DELIVERY/trials/trials.json [--at "YYYY-MM-DD HH:MM"] [--dry-run]
        sets a one-time job on this computer (Mac: launchd, Windows: Task Scheduler) at the last version's posting time + 24 h.
        A computer that is asleep then runs it when it wakes. --dry-run prints the job and sets nothing.
  ee trials check DELIVERY/trials/trials.json [--mode ask|auto] [--bar clear|likely] [--min-views N] [--scheduled]
        reads each version's views, skip rate and average watch time from Zernio, judges them (ee trials judge), and then:
          mode "auto" + the winner passes the bar = posts the winner NOW as a normal reel (its approved final_caption) and says so;
          anything else = a notice: "your trial results are ready", and the result waits in the inbox for the user's choice.
        The mode, the bar and the minimum views come from config "trial_winner" unless given here. Without a Zernio key it only
        reminds the user. It never posts a winner twice (an idempotency key + "winner_post" in trials.json).
  ee trials inbox [--clear]
        the results waiting for the user, and the checks that are late (the computer was off at their time: run them now).

Zernio API v2 (https://api.zernio.com/v2): GET /metrics/posts?postId=, POST /media/uploads (+ PUT + /complete), POST /posts
(publishNow), GET /jobs/{id}. Test overrides: EE_ZERNIO_BASE, EE_ZERNIO_KEY, EE_TRIALS_INBOX, EE_NO_NOTIFY=1.
Licence: Python standard library."""
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import paths  # noqa: E402

BASE = os.environ.get("EE_ZERNIO_BASE", "https://api.zernio.com/v2").rstrip("/")
KEY_FILE = os.path.join(paths.LOCAL, "zernio_key")
INBOX = os.environ.get("EE_TRIALS_INBOX") or os.path.join(paths.LOCAL, "trials_inbox.jsonl")
EE = os.path.join(paths.ROOT, "ee.py")


def arg(a, name, default=None):
    return a[a.index(name) + 1] if name in a and a.index(name) + 1 < len(a) else default


def now():
    return dt.datetime.now().astimezone()


def load(f):
    return json.load(open(f, encoding="utf-8"))


def save(f, doc):
    json.dump(doc, open(f, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


# ---------- the key ----------

def read_key():
    k = os.environ.get("EE_ZERNIO_KEY")
    if k:
        return k.strip()
    if os.path.exists(KEY_FILE):
        return open(KEY_FILE, encoding="utf-8").read().strip() or None
    return None


def ask_key():
    """A hidden input box, so that the key never passes through the chat."""
    msg = "Paste your Zernio API key (it starts with sk_). Zernio: Settings > API keys > Create API key."
    if paths.IS_MAC:
        r = subprocess.run(["/usr/bin/osascript", "-e",
                            f'text returned of (display dialog "{msg}" default answer "" with hidden answer '
                            'with title "Your editing engine")'], capture_output=True, text=True)
        return r.stdout.strip()
    if paths.IS_WIN:
        ps = ("$c = Get-Credential -UserName 'zernio' -Message 'Paste your Zernio API key (sk_...) in the Password box'; "
              "if ($c) { $c.GetNetworkCredential().Password }")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
        return r.stdout.strip()
    import getpass
    return getpass.getpass(msg + " ")


def cmd_key(a):
    if "--remove" in a:
        if os.path.exists(KEY_FILE):
            os.remove(KEY_FILE)
        print("removed the Zernio key from this computer"); return
    k = ask_key()
    if not (k.startswith("sk_") and len(k) >= 20):
        sys.exit("no key saved: a Zernio API key starts with sk_ (Zernio: Settings > API keys)")
    st, body = api("GET", "/metrics/catalog?entity=posts", key=k)
    if st != 200:
        sys.exit(f"no key saved: Zernio answered {st} to a test call ({short(body)})")
    os.makedirs(paths.LOCAL, exist_ok=True)
    with open(KEY_FILE, "w", encoding="utf-8") as o:
        o.write(k)
    try:
        os.chmod(KEY_FILE, 0o600)
    except OSError:
        pass
    print("the Zernio key works and is saved on this computer only (.local/zernio_key)")


# ---------- Zernio ----------

def short(b):
    s = b if isinstance(b, str) else json.dumps(b)
    return s[:300]


def api(method, path, body=None, key=None, headers=None, raw=None, url=None, timeout=120):
    """One HTTP call. Returns (status, parsed JSON or text). The key goes only in the Authorization header."""
    h = dict(headers or {})
    data = raw
    if url is None:
        url = BASE + path
        h["Authorization"] = "Bearer " + (key or read_key() or "")
    if body is not None:
        data = json.dumps(body).encode(); h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode("utf-8", "replace"); st = r.status; loc = r.headers.get("Location", "")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "replace"); st = e.code; loc = ""
    except (urllib.error.URLError, OSError) as e:
        return 0, str(e)
    try:
        out = json.loads(txt) if txt else {}
    except ValueError:
        out = txt
    if isinstance(out, dict) and loc:
        out.setdefault("_location", loc)
    return st, out


def find(d, *names):
    """The first of these keys in a row or in its metrics / analytics part."""
    for part in (d, d.get("metrics") if isinstance(d.get("metrics"), dict) else {},
                 d.get("analytics") if isinstance(d.get("analytics"), dict) else {}):
        for n in names:
            if part.get(n) is not None:
                return part[n]
    return None


def post_metrics(post_id):
    st, b = api("GET", f"/metrics/posts?postId={post_id}")
    if st != 200 or not isinstance(b, dict):
        return None, f"Zernio answered {st}: {short(b)}"
    rows = b.get("data") or []
    if not rows:
        return None, "no numbers yet (Zernio reads them about every 90 minutes)"
    r = rows[0]
    m = dict(views=find(r, "views"), skip_rate_pct=find(r, "skipRate"), avg_watch_ms=find(r, "averageWatchTime"),
             likes=find(r, "likes"), comments=find(r, "comments"), shares=find(r, "shares"), saves=find(r, "saves"),
             follows=find(r, "follows"))
    if m["views"] is None or m["skip_rate_pct"] is None:
        return None, "views or skip rate missing in Zernio's answer"
    return m, ""


def upload(path):
    name = os.path.basename(path)
    st, b = api("POST", "/media/uploads", dict(filename=name, contentType="video/mp4", size=os.path.getsize(path)))
    if st not in (200, 201) or not isinstance(b, dict):
        raise RuntimeError(f"upload start: Zernio answered {st}: {short(b)}")
    up = b.get("data", b)
    with open(path, "rb") as f:
        st2, b2 = api("PUT", "", raw=f.read(), url=up["uploadUrl"], headers={"Content-Type": "video/mp4"}, timeout=1800)
    if st2 not in (200, 201, 204):
        raise RuntimeError(f"upload: the storage answered {st2}: {short(b2)}")
    for _ in range(10):
        st3, b3 = api("POST", f"/media/uploads/{up['id']}/complete")
        if st3 in (200, 201):
            return (b3.get("data", b3) if isinstance(b3, dict) else {}).get("url") or up.get("url")
        if st3 != 404:
            raise RuntimeError(f"upload confirm: Zernio answered {st3}: {short(b3)}")
        time.sleep(3)
    raise RuntimeError("upload confirm: the file did not reach Zernio's storage")


def post_now(caption, url, account, idem):
    st, b = api("POST", "/posts", dict(content=caption, mediaItems=[dict(type="video", url=url)],
                                        platforms=[dict(platform="instagram", accountId=account)], publishNow=True),
                headers={"Idempotency-Key": idem})
    if st not in (200, 201, 202):
        raise RuntimeError(f"post: Zernio answered {st}: {short(b)}")
    job = ""
    if isinstance(b, dict):
        job = (b.get("_location") or "").rstrip("/").split("/")[-1] or str(b.get("jobId") or (b.get("data") or {}).get("id") or "")
    return dict(status=st, job=job, answer=short(b))


def job_state(job):
    if not job:
        return "unknown", ""
    for _ in range(12):
        st, b = api("GET", f"/jobs/{job}")
        d = (b.get("data", b) if isinstance(b, dict) else {}) or {}
        s = str(d.get("status") or "")
        if s in ("succeeded", "completed", "failed", "partial"):
            return s, short(d.get("errors") or "")
        time.sleep(10)
    return "running", ""


# ---------- the computer's scheduler ----------

def label(f):
    return "com.editingengine.trials." + hashlib.sha1(os.path.abspath(f).encode()).hexdigest()[:10]


def plist_path(f):
    return os.path.expanduser(f"~/Library/LaunchAgents/{label(f)}.plist")


def job_cmd(f):
    return [sys.executable, EE, "trials", "check", os.path.abspath(f), "--scheduled"]


def after_exit(shell_mac, ps_win):
    """Run scheduler commands in a detached process a few seconds after this one ends: a job that unloads itself directly would
    end its own process before the rest of the command runs."""
    if paths.IS_MAC:
        subprocess.Popen(["/bin/sh", "-c", "sleep 3; " + shell_mac], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    elif paths.IS_WIN:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", "Start-Sleep 5; " + ps_win],
                         creationflags=0x00000008 | 0x00000200, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def schedule_job(f, at, dry, inside_job=False):
    cmd = job_cmd(f)
    if paths.IS_MAC:
        args = "".join(f"<string>{x.replace('&', '&amp;').replace('<', '&lt;')}</string>" for x in cmd)
        pl = (f'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
              f'"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict><key>Label</key><string>{label(f)}'
              f'</string><key>ProgramArguments</key><array>{args}</array><key>StartCalendarInterval</key><dict>'
              f'<key>Month</key><integer>{at.month}</integer><key>Day</key><integer>{at.day}</integer><key>Hour</key>'
              f'<integer>{at.hour}</integer><key>Minute</key><integer>{at.minute}</integer></dict>'
              f'<key>StandardErrorPath</key><string>{os.path.join(paths.LOCAL, "trials_check.log")}</string>'
              f'<key>StandardOutPath</key><string>{os.path.join(paths.LOCAL, "trials_check.log")}</string></dict></plist>\n')
        if dry:
            return f"launchd job {label(f)} at {at:%Y-%m-%d %H:%M}: {' '.join(cmd)}"
        os.makedirs(os.path.dirname(plist_path(f)), exist_ok=True)
        open(plist_path(f), "w", encoding="utf-8").write(pl)
        uid = os.getuid()
        if inside_job:
            after_exit(f"launchctl bootout gui/{uid}/{label(f)}; launchctl bootstrap gui/{uid} '{plist_path(f)}'", "")
            return f"launchd job {label(f)}"
        subprocess.run(["launchctl", "bootout", f"gui/{uid}/{label(f)}"], capture_output=True)
        r = subprocess.run(["launchctl", "bootstrap", f"gui/{uid}", plist_path(f)], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("launchctl: " + (r.stderr or r.stdout).strip())
        return f"launchd job {label(f)}"
    if paths.IS_WIN:
        q = lambda s: s.replace("'", "''")  # noqa: E731
        argline = " ".join(f'"{x}"' for x in cmd[1:])
        ps = (f"$a = New-ScheduledTaskAction -Execute '{q(cmd[0])}' -Argument '{q(argline)}'; "
              f"$t = New-ScheduledTaskTrigger -Once -At ([datetime]::Parse('{at:%Y-%m-%dT%H:%M:%S}')); "
              "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries; "
              f"Register-ScheduledTask -TaskName '{label(f)}' -Action $a -Trigger $t -Settings $s -Force | Out-Null")
        if dry:
            return f"Windows task {label(f)} at {at:%Y-%m-%d %H:%M}: {' '.join(cmd)}"
        if inside_job:
            after_exit("", ps)
            return f"Windows task {label(f)}"
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError("Task Scheduler: " + (r.stderr or r.stdout).strip())
        return f"Windows task {label(f)}"
    return ""


def unschedule_job(f):
    """The last step of a scheduled check: the job removes itself after this process ends."""
    if paths.IS_MAC:
        if os.path.exists(plist_path(f)):
            os.remove(plist_path(f))
        after_exit(f"launchctl bootout gui/{os.getuid()}/{label(f)}", "")
    elif paths.IS_WIN:
        after_exit("", f"Unregister-ScheduledTask -TaskName '{label(f)}' -Confirm:$false")


def notify(text):
    print("NOTICE:", text)
    if os.environ.get("EE_NO_NOTIFY"):
        return
    t = text.replace('"', "'")
    if paths.IS_MAC:
        subprocess.run(["/usr/bin/osascript", "-e", f'display notification "{t}" with title "Your editing engine" sound name "Glass"'],
                       capture_output=True)
    elif paths.IS_WIN:
        ps = ("Add-Type -AssemblyName System.Windows.Forms; $n = New-Object System.Windows.Forms.NotifyIcon; "
              "$n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true; "
              f"$n.ShowBalloonTip(15000, 'Your editing engine', '{t.replace(chr(39), '')}', 'Info'); Start-Sleep 15; $n.Dispose()")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)


# ---------- commands ----------

def last_time(doc):
    ts = [dt.datetime.fromisoformat(v["scheduled_for"]) for v in doc["versions"] if v.get("scheduled_for")]
    return max(ts) if ts else None


def cmd_watch(a):
    if not a:
        sys.exit('ee trials watch DELIVERY/trials/trials.json [--at "YYYY-MM-DD HH:MM"] [--dry-run]')
    f = os.path.abspath(a[0]); doc = load(f)
    at = arg(a, "--at")
    if at:
        at = dt.datetime.strptime(at, "%Y-%m-%d %H:%M").astimezone()
    else:
        lt = last_time(doc)
        if lt is None:
            sys.exit("no posting times in trials.json yet (ee trials schedule, then the posts)")
        at = (lt + dt.timedelta(hours=24)).astimezone()
    dry = "--dry-run" in a
    try:
        how = schedule_job(f, at, dry)
    except RuntimeError as e:
        how = ""; print("could not set the job on this computer:", e)
    if not dry:
        doc["auto"] = dict(check_at=at.isoformat(timespec="minutes"), job=how, set=now().isoformat(timespec="seconds"))
        save(f, doc)
    if how:
        print(f"the 24-hour check runs at {at:%Y-%m-%d %H:%M} ({how})" + (" [dry run: nothing set]" if dry else ""))
    else:
        print(f"no scheduler here: ask your agent to run `ee trials check` at {at:%Y-%m-%d %H:%M}, or set a reminder")


def inbox_add(entry):
    os.makedirs(os.path.dirname(INBOX), exist_ok=True)
    with open(INBOX, "a", encoding="utf-8") as o:
        o.write(json.dumps(entry, ensure_ascii=False) + "\n")


def judge_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("ee_trials", os.path.join(os.path.dirname(os.path.abspath(__file__)), "trials.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def cmd_check(a):
    T = judge_module()
    if not a:
        sys.exit("ee trials check DELIVERY/trials/trials.json [--mode ask|auto] [--bar clear|likely] [--min-views N]")
    f = os.path.abspath(a[0]); doc = load(f)
    cfg = dict(mode="ask", bar="clear", min_views=0)
    cfg.update(paths.config().get("trial_winner") or {})
    cfg.update({k: v for k, v in (("mode", arg(a, "--mode")), ("bar", arg(a, "--bar")),
                                  ("min_views", arg(a, "--min-views"))) if v is not None})
    min_views = int(cfg.get("min_views") or 0)
    name = doc.get("video", os.path.basename(os.path.dirname(os.path.dirname(f))))
    done = lambda: unschedule_job(f) if "--scheduled" in a else None  # noqa: E731
    if not read_key():
        notify(f"Your trial reels of '{name}' are 24 hours old. Open your agent and say 'check my trials'.")
        inbox_add(dict(date=now().isoformat(timespec="seconds"), trials=f, video=name, verdict="NO KEY", winner=None, posted=False))
        done(); return
    missing = []
    for v in doc["versions"]:
        if not v.get("post_id"):
            continue
        m, why = post_metrics(v["post_id"])
        if m is None:
            missing.append(f"version {v['n']}: {why}"); continue
        if v.get("scheduled_for"):
            m["hours"] = round((now() - dt.datetime.fromisoformat(v["scheduled_for"])).total_seconds() / 3600, 1)
        v["metrics"] = m
    save(f, doc)
    if missing:
        print("numbers missing:", "; ".join(missing))
    tries = doc.setdefault("auto", {}).get("tries", 0)
    if missing and tries < 3 and "--scheduled" in a:
        doc["auto"]["tries"] = tries + 1; save(f, doc)
        try:
            schedule_job(f, now() + dt.timedelta(hours=3), False, inside_job=True)
            print("numbers are not all in yet: the check runs again in 3 hours"); return
        except RuntimeError:
            pass
    r = T.judge(doc)
    doc["result"] = dict(r, judged=now().isoformat(timespec="seconds")); save(f, doc)
    print(f"== {r['verdict']}" + (f": version {r['winner']}" if r.get("winner") else "") + (f"  ({r['note']})" if r.get("note") else ""))
    if doc.get("posted"):  # a repost trial: no winner to post
        notify(f"Your repost trial of '{name}': {r['verdict']}. Open your agent and say 'check my trials'.")
        inbox_add(dict(date=now().isoformat(timespec="seconds"), trials=f, video=name, verdict=r["verdict"], winner=None, posted=False))
        done(); return
    win = next((v for v in doc["versions"] if v["n"] == r.get("winner")), None)
    passes = (r["verdict"] == "SURE WINNER" or (cfg.get("bar") == "likely" and r["verdict"] == "LEAN"))
    passes = passes and win is not None and (win.get("metrics") or {}).get("views", 0) >= min_views
    posted = False
    if cfg.get("mode") == "auto" and passes and not doc.get("winner_post"):
        cap = (win.get("final_caption") or "").strip()
        acct = (paths.config().get("trial_account") or os.environ.get("EE_TRIAL_ACCOUNT") or "")
        why = ("no approved final caption for the winner" if not cap else
               "the final caption is the same as the trial caption (Zernio refuses the same text twice in 24 h)"
               if cap == (win.get("caption") or "").strip() else "no trial_account in config" if not acct else "")
        if why:
            r["note"] = (r.get("note", "") + "; not posted: " + why).strip("; ")
        else:
            try:
                fp = win["file"] if os.path.isabs(win["file"]) else os.path.join(os.path.dirname(os.path.dirname(f)), win["file"])
                url = upload(fp)
                idem = str(uuid.uuid5(uuid.NAMESPACE_URL, f"editing-engine:{f}:winner"))
                res = post_now(cap, url, acct, idem)
                state, errs = job_state(res["job"])
                doc["winner_post"] = dict(n=win["n"], when=now().isoformat(timespec="seconds"), job=res["job"], state=state, errors=errs)
                save(f, doc)
                if state in ("failed",):
                    raise RuntimeError(f"Zernio's job failed: {errs}")
                posted = True
                notify(f"Trial results of '{name}': version {win['n']} won. I posted it as a normal reel.")
            except (RuntimeError, OSError, KeyError) as e:
                r["note"] = (r.get("note", "") + f"; posting failed: {e}").strip("; ")
                print("posting failed:", e)
    if not posted:
        lead = f"version {r['winner']} leads ({r['verdict'].lower()})" if r.get("winner") else "no clear winner"
        notify(f"Trial results of '{name}' are ready: {lead}. Open your agent and say 'check my trials' to choose.")
    inbox_add(dict(date=now().isoformat(timespec="seconds"), trials=f, video=name, verdict=r["verdict"], winner=r.get("winner"),
                   posted=posted, note=r.get("note", "")))
    done()


def cmd_inbox(a):
    rows = [json.loads(l) for l in open(INBOX, encoding="utf-8") if l.strip()] if os.path.exists(INBOX) else []
    if "--clear" in a:
        if os.path.exists(INBOX):
            os.remove(INBOX)
        print("inbox cleared"); return
    for e in rows:
        w = f"version {e['winner']}" if e.get("winner") else "no winner"
        print(f"RESULT  {e['date'][:16]}  {e['video']}: {e['verdict']}, {w}, {'POSTED as a normal reel' if e.get('posted') else 'waiting for the user'}"
              f"  ({e['trials']})")
    late = []
    for root, _, files in os.walk(paths.config().get("output_dir") or os.path.expanduser("~/Editing Engine Videos")):
        if "trials.json" in files and os.path.basename(root) == "trials":
            p = os.path.join(root, "trials.json")
            try:
                d = load(p)
            except (OSError, ValueError):
                continue
            ca = (d.get("auto") or {}).get("check_at")
            if ca and not d.get("result") and dt.datetime.fromisoformat(ca) < now():
                late.append(p)
    for p in late:
        print(f"LATE    the 24-hour check did not run (the computer was off?): ee trials check \"{p}\"")
    if not rows and not late:
        print("nothing waiting")
