"""siglip_rank.py CANDIDATES_DIR BEATS.json OUT_DIR [--top 8] [--model google/siglip2-so400m-patch14-384]

Ranks B-roll candidates against each beat's line with SigLIP 2 (the rule: the model sorts the pile, then the agent's eye picks).
- CANDIDATES_DIR/<beat id>/**/<file>: images (.jpg .jpeg .png .webp) and videos (.mp4 .mov .webm .m4v).
- BEATS.json: {"beats": [{"id", "text", "needs"}, ...]} (beats with needs "none" are skipped).
- A video is scored on 4 frames (10 %, 35 %, 60 %, 85 % of its length); its score = the best frame, its sheet frame = that frame.
- The text side: 3 queries per beat (the line, the "needs" sentence, "a photo of <needs>"); score = the mean SigLIP sigmoid probability of
  the best query (SigLIP is trained with a sigmoid, so the scores are comparable across beats).
- OUT_DIR/rank.json: per beat, every candidate with its score, best frame time; OUT_DIR/sheet_<beat>_top.jpg: the top N, numbered, with scores;
  OUT_DIR/sheet_<beat>_all.jpg: every candidate in the folder's own order (for an "agent's eye only" comparison).
Model: SigLIP 2 (Google), Apache-2.0 code and weights: OK in a paid product. Runs on the GPU (Apple MPS or NVIDIA CUDA) or the CPU.
Python: the Editing Engine Python (torch + transformers). Run: ee rank CANDIDATES_DIR BEATS.json OUT_DIR
"""
import argparse, json, os, subprocess, sys, glob, math
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import paths  # noqa: E402
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ap = argparse.ArgumentParser()
ap.add_argument('cands'); ap.add_argument('beats'); ap.add_argument('out')
ap.add_argument('--top', type=int, default=8); ap.add_argument('--model', default='google/siglip2-so400m-patch14-384')
ap.add_argument('--only', default=''); ap.add_argument('--sub', default='', help='only this subfolder of each beat (e.g. footage, real)')
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
IMG = ('.jpg', '.jpeg', '.png', '.webp'); VID = ('.mp4', '.mov', '.webm', '.m4v')

def dur(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', p], capture_output=True, text=True)
    try: return float(r.stdout.strip())
    except ValueError: return 0.0

def frames(p):
    if p.lower().endswith(IMG):
        try: return [(0.0, Image.open(p).convert('RGB'))]
        except Exception: return []
    d = dur(p); out = []
    for q in (0.10, 0.35, 0.60, 0.85):
        t = max(0.0, d * q)
        r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', p, '-frames:v', '1', '-vf', 'scale=640:-2', '-f', 'image2pipe', '-vcodec', 'png', '-'],
                           capture_output=True)
        if r.stdout:
            import io
            out.append((t, Image.open(io.BytesIO(r.stdout)).convert('RGB')))
    return out

def sheet(items, path, title):
    """items: [(label, PIL image, score or None)] -> a numbered contact sheet, 4 across."""
    if not items: return
    cw, ch, cols = 360, 270, 4
    rows = math.ceil(len(items) / cols)
    S = Image.new('RGB', (cols * cw, rows * ch + 40), (24, 24, 24)); d = ImageDraw.Draw(S)
    fnt = paths.ui_font(22)
    d.text((10, 8), title, fill=(255, 255, 255), font=fnt)
    for i, (lab, im, sc) in enumerate(items):
        x, y = (i % cols) * cw, 40 + (i // cols) * ch
        t = im.copy(); t.thumbnail((cw - 8, ch - 36)); S.paste(t, (x + 4 + (cw - 8 - t.width) // 2, y + 4))
        txt = f'{i + 1}. {lab[:26]}' + (f'  {sc:.3f}' if sc is not None else '')
        d.rectangle([x + 4, y + ch - 32, x + cw - 4, y + ch - 4], fill=(0, 0, 0)); d.text((x + 8, y + ch - 30), txt, fill=(255, 230, 80), font=fnt)
    S.save(path, quality=88)

def main():
    import torch
    from transformers import AutoModel, AutoProcessor
    dev = paths.device_name()
    model = AutoModel.from_pretrained(a.model, dtype=torch.float16 if dev in ('mps', 'cuda') else torch.float32).to(dev).eval()
    proc = AutoProcessor.from_pretrained(a.model)
    beats = json.load(open(a.beats))['beats']
    result = {}
    for b in beats:
        if b.get('needs', 'none').startswith('none'): continue
        if a.only and b['id'] not in a.only.split(','): continue
        files = sorted(f for f in glob.glob(os.path.join(a.cands, b['id'], a.sub, '**', '*'), recursive=True) if f.lower().endswith(IMG + VID) and '/_' not in f.replace(os.sep, '/'))
        if not files: continue
        queries = [b['text'], b['needs'], 'a photo of ' + b['needs']]
        with torch.no_grad():
            ti = proc(text=queries, padding='max_length', max_length=64, truncation=True, return_tensors='pt').to(dev)
            te = model.get_text_features(**ti); te = getattr(te, 'pooler_output', te); te = te / te.norm(dim=-1, keepdim=True)
        rows, allitems = [], []
        for f in files:
            fr = frames(f)
            if not fr: continue
            with torch.no_grad():
                ii = proc(images=[im for _, im in fr], return_tensors='pt').to(dev)
                ie = model.get_image_features(pixel_values=ii['pixel_values'].to(model.dtype)); ie = getattr(ie, 'pooler_output', ie); ie = ie / ie.norm(dim=-1, keepdim=True)
                logits = (ie @ te.T) * model.logit_scale.exp() + model.logit_bias
                pr = torch.sigmoid(logits.float()).cpu().numpy()      # frames x queries
            fi = int(pr.max(axis=1).argmax()); score = float(pr.max())
            rel = os.path.relpath(f, os.path.join(a.cands, b['id']))  # relative to the beat folder (includes the subfolder)
            rows.append(dict(file=rel, score=round(score, 4), best_t=round(fr[fi][0], 2), per_query=[round(float(x), 4) for x in pr.max(axis=0)]))
            allitems.append((rel, fr[fi][1], score))
        order = sorted(range(len(rows)), key=lambda i: -rows[i]['score'])
        result[b['id']] = dict(text=b['text'], ranked=[rows[i] for i in order])
        sheet([(os.path.basename(allitems[i][0]), allitems[i][1], allitems[i][2]) for i in order[:a.top]], os.path.join(a.out, f'sheet_{b["id"]}_top.jpg'),
              f'{b["id"]} SigLIP 2 top {a.top} of {len(rows)}: {b["text"][:70]}')
        sheet([(os.path.basename(x[0]), x[1], None) for x in allitems], os.path.join(a.out, f'sheet_{b["id"]}_all.jpg'), f'{b["id"]} all {len(rows)} (folder order)')
        print(b['id'], len(rows), 'top:', [(rows[i]['file'], rows[i]['score']) for i in order[:3]], flush=True)
    json.dump(result, open(os.path.join(a.out, 'rank.json'), 'w'), indent=1)

if __name__ == '__main__':
    main()
