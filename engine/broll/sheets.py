"""sheets.py CANDIDATES_DIR OUT_DIR [--sub footage|real] [--only B1,B3] -- numbered contact sheets of every candidate of each beat, in folder
order, with no scores (the agent looks at the whole pile, not only the model's top picks). One frame per candidate (40 % into a video).
Also writes OUT_DIR/index_<beat>[_<sub>].json = the number -> file map, so a pick by number can be traced back.
Python: the Editing Engine Python (Pillow; ffmpeg for frames). Run: ee sheets CANDIDATES_DIR OUT_DIR"""
import glob, io, json, math, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402
from PIL import Image, ImageDraw, ImageFont
IMG = ('.jpg', '.jpeg', '.png', '.webp'); VID = ('.mp4', '.mov', '.webm', '.m4v')

def frame(p):
    if p.lower().endswith(IMG): return Image.open(p).convert('RGB')
    d = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], capture_output=True, text=True).stdout.strip()
    t = float(d or 1) * 0.4
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.2f}', '-i', p, '-frames:v', '1', '-vf', 'scale=480:-2', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True).stdout
    return Image.open(io.BytesIO(r)).convert('RGB') if r else None

def main():
    a = sys.argv; cands, out = a[1], a[2]; os.makedirs(out, exist_ok=True)
    sub = a[a.index('--sub') + 1] if '--sub' in a else ''
    only = a[a.index('--only') + 1].split(',') if '--only' in a else None
    fnt = paths.ui_font(24)
    for bd in sorted(glob.glob(os.path.join(cands, 'B*'))):
        b = os.path.basename(bd)
        if only and b not in only: continue
        files = sorted(f for f in glob.glob(os.path.join(bd, sub, '**', '*') if sub else os.path.join(bd, '**', '*'), recursive=True)
                       if f.lower().endswith(IMG + VID) and '/_' not in f.replace(os.sep, '/'))
        if not files: continue
        items = [(f, frame(f)) for f in files]; items = [x for x in items if x[1] is not None]
        cw, ch, cols = 300, 260, 5; rows = math.ceil(len(items) / cols)
        S = Image.new('RGB', (cols * cw, rows * ch), (24, 24, 24)); d = ImageDraw.Draw(S)
        for i, (f, im) in enumerate(items):
            x, y = (i % cols) * cw, (i // cols) * ch
            t = im.copy(); t.thumbnail((cw - 8, ch - 8)); S.paste(t, (x + 4 + (cw - 8 - t.width) // 2, y + 4))
            d.rectangle([x + 4, y + 4, x + 52, y + 34], fill=(0, 0, 0)); d.text((x + 8, y + 6), str(i + 1), fill=(255, 230, 80), font=fnt)
        tag = f'{b}_{sub}' if sub else b
        S.save(os.path.join(out, f'all_{tag}.jpg'), quality=85)
        json.dump({str(i + 1): os.path.relpath(f, bd) for i, (f, _) in enumerate(items)}, open(os.path.join(out, f'index_{tag}.json'), 'w'), indent=0)
        print(tag, len(items))

if __name__ == '__main__':
    main()
