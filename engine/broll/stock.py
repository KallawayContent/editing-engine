"""stock.py -- the B-roll sources NEXT TO Pinterest, so a Pinterest block never stops the work.
  ee keys                       which keys are saved
  ee keys pixabay [KEY]         save your free Pixabay key (no KEY = a hidden box asks for it)
  ee keys apify [TOKEN]         save your Apify token
Keys live in .local/config.json ("pixabay_key", "apify_token"; never in git) or env EDITING_ENGINE_PIXABAY_KEY / EDITING_ENGINE_APIFY_TOKEN.

  apify(term, folder, n)    Pinterest VIDEO pins through Apify's servers. THE ACTOR = shahidirfan/Pinterest-Search-Scraper
                            (https://apify.com/shahidirfan/pinterest-search-scraper): $0.001 a result + $0.0005 a run. A search asks for at
                            most APIFY_MAX results (env, default 100) = about $0.10 a search, about 25-60 videos (tested 2026-12-17:
                            "robot arm laboratory" = 12 videos for $0.02 in 19 s). `ee picks` uses it when Pinterest blocks this connection.
                            THE COST: Apify's FREE plan = $5 of use a month = about 50 searches (one video's B-roll = about 20-30 searches);
                            the STARTER plan = $19 a month (check https://apify.com/pricing) = about 190 searches = about 6-10 videos a
                            month. On a paid plan, SET A LIMIT: Billing -> Limits -> "maximum monthly usage" = the plan price, so Apify never
                            charges more than the plan. (The old actor fatihtahta/pinterest-scraper-search costs about 4x more: env
                            APIFY_ACTOR=fatihtahta. Before the cap, one search took 125 results = $0.50, and the free $5 ran out in a day.)
  pixabay(term, folder, n)  Pixabay videos (free key, 100 searches a minute, free for commercial use). `ee picks` fills a folder that is
                            still under 8 videos with it, and uses it when Pinterest blocks and there is no Apify token.
How to get the keys (tell the user):
  Pixabay: make an account at https://pixabay.com/accounts/register/ , open https://pixabay.com/api/docs/ while logged in; the key is in
           the "key (required)" row of the parameter table.
  Apify:   make an account at https://console.apify.com/sign-up (no card), open https://console.apify.com/settings/integrations ,
           "Create a new token", Expiration "No expiration", Create, copy it (it is shown once).
Files: "NNN_apify_apf-<pin>.mp4" / "NNN_pixabay_pxb-<id>.mp4" -> in the picks folder "v012_apf-<pin>.mp4" / "v012_pxb-<id>.mp4" (the source
shows). Every use prints a "FALLBACK:" line, so the agent can tell the user when a fallback source is in use."""
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); import paths  # noqa: E402

ACTOR = "shahidirfan~Pinterest-Search-Scraper"   # the cheap one (2026-12-16): ~4x cheaper; no videos-only mode, so the search adds " video"
OLD_ACTOR = "fatihtahta~pinterest-scraper-search"  # 40 of 40 videos, ~$0.004 a result: env APIFY_ACTOR=fatihtahta
APIFY_MAX = int(os.environ.get("APIFY_MAX", "100"))  # results asked for in one search: 100 = about $0.10
NAMES = {"pixabay": "pixabay_key", "apify": "apify_token"}


def key(name):
    v = os.environ.get("EDITING_ENGINE_" + name.upper())
    return v or (paths.config() or {}).get(name) or None


def _get(url, data=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json", "User-Agent": "editing-engine/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.URLError as e:
        if "CERTIFICATE" not in str(e):
            raise
    # some Python installs have no certificates: curl (Mac, Windows 10+) has its own
    cmd = ["curl", "-sS", "--fail-with-body", "-m", str(timeout), "-A", "editing-engine/1.0"]
    if data is not None:
        cmd += ["-H", "Content-Type: application/json", "--data-binary", json.dumps(data)]
    r = subprocess.run(cmd + [url], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip()[:200])
    return json.loads(r.stdout)


def _mp4(src, out):
    """any video URL (an mp4 or an HLS playlist) -> a muted mp4"""
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-c", "copy", "-movflags", "+faststart", out], capture_output=True)
    if r.returncode or not os.path.exists(out) or os.path.getsize(out) < 20000:
        if os.path.exists(out):
            os.remove(out)
        return None
    return out


def pixabay(term, folder, n, seen=()):
    k = key("pixabay_key")
    if not k:
        return []
    os.makedirs(folder, exist_ok=True)
    try:
        j = _get("https://pixabay.com/api/videos/?" + urllib.parse.urlencode(
            {"key": k, "q": term[:100], "per_page": max(3, min(200, n)), "safesearch": "true"}))
    except Exception as e:
        print(f"FALLBACK: Pixabay failed for \"{term}\" ({e})", flush=True); return []
    jobs = []
    for i, h in enumerate(j.get("hits", [])[:n], 1):
        if f"pxb-{h['id']}" in seen:
            continue
        v = sorted([x for x in h.get("videos", {}).values() if x.get("url")], key=lambda x: min(x["width"], x["height"]))
        if v:
            pick = next((x for x in v if min(x["width"], x["height"]) >= 1080), v[-1])   # the smallest file that is still 1080p
            jobs.append((pick["url"], os.path.join(folder, f"{i:03d}_pixabay_pxb-{h['id']}.mp4")))
    got = [p for p in ThreadPoolExecutor(4).map(lambda a: _mp4(*a), jobs) if p]
    print(f"FALLBACK: Pixabay \"{term}\": {len(got)} videos ({j.get('totalHits', 0)} found)", flush=True)
    return got


def apify(term, folder, n, seen=()):
    t = key("apify_token")
    if not t:
        return []
    os.makedirs(folder, exist_ok=True)
    try:
        if os.environ.get("APIFY_ACTOR") == "fatihtahta":
            items = _get(f"https://api.apify.com/v2/acts/{OLD_ACTOR}/run-sync-get-dataset-items?token={t}",
                         {"queries": [term], "type": "videos", "limit": max(1, min(APIFY_MAX, n))}, timeout=300)
        else:
            items = _get(f"https://api.apify.com/v2/acts/{ACTOR}/run-sync-get-dataset-items?token={t}",
                         {"keyword": term + " video", "results_wanted": max(1, min(APIFY_MAX, int(n * 2.5))), "max_pages": 5}, timeout=300)
    except Exception as e:
        print(f"FALLBACK: Apify failed for \"{term}\" ({e})", flush=True); return []
    jobs = []
    for i, it in enumerate(items if isinstance(items, list) else [], 1):
        pid = str(it.get("node_id") or it.get("id") or "")
        url = it.get("video_url") or ((it.get("media") or {}).get("video") or {}).get("hls_url")
        if url and pid and pid not in seen and f"apf-{pid}" not in seen:
            jobs.append((url, os.path.join(folder, f"{i:03d}_apify_apf-{pid}.mp4")))
    got = [p for p in ThreadPoolExecutor(4).map(lambda a: _mp4(*a), jobs) if p]
    print(f"FALLBACK: Apify (Pinterest through Apify) \"{term}\": {len(got)} videos", flush=True)
    return got


def save_key(which, value=None):
    if which not in NAMES:
        sys.exit("ee keys pixabay|apify [KEY]")
    if not value:
        import getpass
        value = getpass.getpass(f"Paste your {which} key (it stays hidden): ").strip()
    p = os.path.join(paths.LOCAL, "config.json"); os.makedirs(paths.LOCAL, exist_ok=True)
    c = paths.config() or {}; c[NAMES[which]] = value
    with open(p, "w", encoding="utf-8") as f:
        json.dump(c, f, indent=1)
    print(f"saved the {which} key in {p}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a:
        save_key(a[0].lower(), a[1] if len(a) > 1 else None)
    else:
        for w, k in NAMES.items():
            print(f"{w}: {'saved' if key(k) else 'not saved'}")
