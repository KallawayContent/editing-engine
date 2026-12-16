"""pinterest.py -- a LOGGED-OUT Pinterest search and download (no account, no API key, no cookies). Python standard library only.

    ee pinterest search "content creator aesthetic" [n] [--videos]     one JSON line per pin
    ee pinterest get "content creator aesthetic" OUT_DIR N [--videos]   downloads up to N files into OUT_DIR

Never send a login or cookies: an account that runs many searches in an hour gets limited. A human pace: 2-4 s between result pages.
Videos: Pinterest gives logged-out visitors an HLS stream; it is one fragmented MP4 file behind the playlist (fetched in one request),
else the /720p/ MP4, else ffmpeg copies the stream. Videos from Pinterest have no sound (muted B-roll).
"""
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.0 Safari/605.1.15")
ENDPOINT = "https://www.pinterest.com/resource/BaseSearchResource/get/"
MEDIA_HOSTS = ("i.pinimg.com", "v.pinimg.com", "v1.pinimg.com")


class Blocked(Exception):
    pass


def _get(url, headers, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def search(query, n=25, bookmark=None, scope="pins"):
    """One page of results (about 25). scope "videos" = video pins only."""
    opts = {"query": query, "scope": scope, "page_size": n, "bookmarks": [bookmark] if bookmark else []}
    params = {"source_url": f"/search/{scope}/?q=" + urllib.parse.quote(query), "data": json.dumps({"options": opts, "context": {}})}
    status, body = _get(ENDPOINT + "?" + urllib.parse.urlencode(params), {
        "Accept": "application/json", "X-Requested-With": "XMLHttpRequest", "X-Pinterest-PWS-Handler": "www/search/[scope].js"})
    if status in (403, 429):
        raise Blocked(f"HTTP {status}")
    if status != 200:
        raise RuntimeError(f"HTTP {status}")
    data = json.loads(body)["resource_response"]
    pins = []
    for p in data.get("data", {}).get("results", []):
        im = p.get("images") or {}
        if p.get("type") != "pin" or "236x" not in im or p.get("is_promoted"):
            continue
        orig = im.get("orig") or im.get("736x") or im["236x"]
        pins.append({"id": p.get("id"), "thumb": im["236x"]["url"], "orig": orig["url"], "w": orig.get("width"), "h": orig.get("height"),
                     "video_url": _video_url(p), "title": (p.get("grid_title") or p.get("title") or "")[:120]})
    return pins, data.get("bookmark")


def _mp4(video_list):
    if not video_list:
        return None
    for k in ("V_HLSV3_MOBILE", "V_HLSV4", "V_720P", "V_EXP7", "V_EXP6", "V_EXP5", "V_EXP4"):
        u = (video_list.get(k) or {}).get("url")
        if u:
            return u
    for v in video_list.values():
        u = (v or {}).get("url")
        if u:
            return u
    return None


def _video_url(p):
    u = _mp4((p.get("videos") or {}).get("video_list"))
    if u:
        return u
    for pg in (p.get("story_pin_data") or {}).get("pages") or []:
        for bl in pg.get("blocks") or []:
            u = _mp4((bl.get("video") or {}).get("video_list"))
            if u:
                return u
    return None


def _best_variant(u):
    try:
        status, body = _get(u, {"Accept": "*/*"})
        if status != 200:
            return u
        best, size = None, -1
        lines = body.decode("utf-8", "replace").splitlines()
        for k, line in enumerate(lines):
            m = re.search(r"RESOLUTION=(\d+)x(\d+)", line)
            if line.startswith("#EXT-X-STREAM-INF") and m and k + 1 < len(lines):
                px = int(m.group(1)) * int(m.group(2))
                if px > size:
                    best, size = lines[k + 1].strip(), px
        return urllib.parse.urljoin(u, best) if best else u
    except Exception:
        return u


def _hls_file(u):
    """The one fragmented-MP4 file behind Pinterest's HLS playlist (video only)."""
    v = _best_variant(u)
    try:
        status, body = _get(v, {"Accept": "*/*"})
        if status != 200:
            return None
        text = body.decode("utf-8", "replace")
        m = re.search(r'#EXT-X-MAP:URI="([^"]+)"', text)
        parts = {x.strip() for x in text.splitlines() if x.strip() and not x.startswith("#")}
        if m and parts == {m.group(1)}:
            return urllib.parse.urljoin(v, m.group(1))
    except Exception:
        pass
    return None


def download_video(u, dst):
    """Save a Pinterest video as an MP4 at dst. True when it worked."""
    tries = []
    if u.endswith(".m3u8"):
        tries.append(_hls_file(u))
        tries.append(u.replace("/hls/", "/720p/").replace(".m3u8", ".mp4"))
    else:
        tries.append(u)
    for t in tries:
        if not t:
            continue
        try:
            status, body = _get(t, {"Accept": "*/*"}, timeout=60)
            if status == 200 and len(body) > 5000:
                tmp = dst + ".part"
                with open(tmp, "wb") as f:
                    f.write(body)
                # a .cmfv fragment plays everywhere once it is remuxed to a plain MP4
                r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-an", "-c", "copy", "-movflags", "+faststart", dst], capture_output=True)
                os.remove(tmp)
                if r.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 5000:
                    return True
        except Exception:
            pass
    if u.endswith(".m3u8"):
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", _best_variant(u), "-an", "-c", "copy", "-movflags", "+faststart", dst],
                           capture_output=True, timeout=240)
        return r.returncode == 0 and os.path.exists(dst) and os.path.getsize(dst) > 5000
    return False


def download_image(u, dst):
    status, body = _get(u, {"Accept": "image/*"})
    if status != 200 or len(body) < 2000:
        return False
    with open(dst, "wb") as f:
        f.write(body)
    return True


def pause(lo=2.0, hi=4.0):
    time.sleep(random.uniform(lo, hi))


def get(query, out_dir, n, videos=False, seen=None, max_pages=12, on_block="wait"):
    """Download up to n videos (videos=True) or pictures of a search into out_dir, in Pinterest's order. Names: NNN_pinterest_<id>.ext.
    seen = a set of pin ids to skip (and it is filled). Returns the list of files."""
    os.makedirs(out_dir, exist_ok=True)
    seen = set() if seen is None else seen
    files, bookmark, k = [], None, 0
    for page in range(max_pages):
        try:
            pins, bookmark = search(query, 25, bookmark, scope="videos" if videos else "pins")
        except Blocked as e:
            if on_block == "raise":   # the caller has a fallback source (engine/broll/stock.py)
                raise
            print(f"pinterest: {e}; waiting 60 s", flush=True); time.sleep(60); continue
        for p in pins:
            if len(files) >= n:
                return files
            if not p["id"] or p["id"] in seen:
                continue
            if videos and not p["video_url"]:
                continue
            if not videos and p["video_url"]:
                continue
            k += 1
            ext = ".mp4" if videos else os.path.splitext(urllib.parse.urlparse(p["orig"]).path)[1].lower() or ".jpg"
            dst = os.path.join(out_dir, f"{k:03d}_pinterest_{p['id']}{ext}")
            ok = download_video(p["video_url"], dst) if videos else download_image(p["orig"], dst)
            if ok:
                seen.add(p["id"]); files.append(dst)
        if not bookmark or len(files) >= n:
            break
        pause()
    return files


if __name__ == "__main__":
    a = sys.argv[1:]
    vids = "--videos" in a
    a = [x for x in a if x != "--videos"]
    if a and a[0] == "search":
        ps, _ = search(a[1], int(a[2]) if len(a) > 2 else 25, scope="videos" if vids else "pins")
        for p in ps:
            print(json.dumps(p))
    elif a and a[0] == "get":
        fs = get(a[1], a[2], int(a[3]), videos=vids)
        print(f"{len(fs)} files in {a[2]}")
    else:
        print(__doc__)
