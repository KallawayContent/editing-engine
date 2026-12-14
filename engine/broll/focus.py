"""focus.py IMAGE OUT.png --aspect W/H --words "the line + what it must show" [--min-text 34] [--card-w 840] [--margin 1.145] [--json]

Crops a page screenshot to the part that matters for the line, so its words are large enough to read in the card (a good reference crops every page
to its key section; in a test, whole desktop pages in a card were unreadable).
- OCR (engine/ocr/visionscan.py: Apple Vision on a Mac, RapidOCR on Windows) gives every text line with its box.
- Each line gets a score: the words it shares with --words (stopwords out, a light stem), + a bonus for a money number ($, %, k) when --words has
  money words, + a little for big text (a heading). The best line is the anchor.
- The crop window has the card's aspect. Its zoom makes the anchor's text at least --min-text px tall in a card --card-w px wide, but the anchor line
  must still fit in the width (zoom 1.0-2.0). The anchor sits in the upper third of the window. The window is clamped inside the image.
- --margin: the saved crop is this much bigger than the window (same centre), so the card can push in to the window later (a measured
  14.5 % page push in a reference video: scale 0.874 -> 1.0 = 1 -> 1.145).
Prints (and with --json writes OUT.json) the anchor line, the zoom and the window. With no OCR text, the crop is the top of the page.
"""
import argparse, json, os, re, subprocess, sys
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402
VS = os.path.join(paths.ENGINE, 'ocr', 'visionscan.py')
STOP = set('a an the to of and or in on for is are be being you your i me my it that this with from as at by was were will have has do does just now so if but not can'.split())
MONEY = {'money', 'pay', 'pays', 'paid', 'earn', 'earnings', 'income', 'rate', 'rates', 'dollars', 'broke', 'salary', 'price'}

def stem(w): return re.sub(r'(ing|ers|er|es|s)$', '', w) if len(w) > 4 else w
def toks(s): return {stem(w) for w in re.findall(r"[a-z0-9$%]+", s.lower()) if w not in STOP and len(w) > 1}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument('img'); ap.add_argument('out')
    ap.add_argument('--aspect', required=True); ap.add_argument('--words', required=True)
    ap.add_argument('--min-text', type=float, default=34); ap.add_argument('--card-w', type=float, default=840)
    ap.add_argument('--margin', type=float, default=1.145); ap.add_argument('--json', action='store_true')
    a = ap.parse_args()
    asp = eval(a.aspect.replace('/', '/1.0/')) if '/' in a.aspect else float(a.aspect)
    im = Image.open(a.img).convert('RGB'); W, H = im.size
    r = subprocess.run([sys.executable, VS, '--no-faces', a.img], capture_output=True, text=True)
    lines = json.loads(r.stdout.strip().splitlines()[0]).get('text', []) if r.stdout.strip() else []
    want = toks(a.words); money = bool(want & {stem(m) for m in MONEY})
    best, bs = None, 0.0
    hs = sorted(l['box'][3] - l['box'][1] for l in lines) or [1]
    med = hs[len(hs) // 2]
    for ln in lines:
        x0, y0, x1, y1 = ln['box']; h = y1 - y0
        s = len(toks(ln['s']) & want) * 1.0
        if money and re.search(r'\$\s?\d', ln['s']): s += 1.5
        if len(ln['s']) > 60: s *= 0.5                             # body text: a headline or a number reads better in a card
        s *= 0.6 + 0.4 * min(h / max(med, 1), 3.0)                 # a heading counts more (a good crop goes to the page title)
        s -= (y0 / H) * 0.3                                        # higher on the page counts a little more
        if s > bs: best, bs = ln, s
    if best is None or bs < 0.6:
        z = 1.0; ww = W; wh = ww / asp
        if wh > H: wh = H; ww = wh * asp
        cx, cy = W / 2, wh / 2; why = 'no matching text: the top of the page'
    else:
        x0, y0, x1, y1 = best['box']; th = y1 - y0; lw = x1 - x0
        z = a.min_text * W / max(th, 1) / a.card_w
        z = min(max(z, 1.0), 2.0, W / (lw * 1.12))
        z = max(z, 1.0)
        ww = W / z; wh = ww / asp
        if wh > H: wh = H; ww = wh * asp; z = W / ww
        cx = (x0 + x1) / 2; cy = y0 + wh * 0.30
        why = f'anchor "{best["s"][:70]}" (score {bs:.1f}, text {th}px)'
    mw, mh = min(ww * a.margin, W), min(wh * a.margin, H)
    cx = min(max(cx, mw / 2), W - mw / 2); cy = min(max(cy, mh / 2), H - mh / 2)
    box = [int(cx - mw / 2), int(cy - mh / 2), int(cx + mw / 2), int(cy + mh / 2)]
    im.crop(box).save(a.out)
    info = dict(zoom=round(z, 3), crop=box, window=[round(ww), round(wh)], why=why)
    print(json.dumps(info))
    if a.json: json.dump(info, open(os.path.splitext(a.out)[0] + '.json', 'w'))

if __name__ == '__main__':
    main()
