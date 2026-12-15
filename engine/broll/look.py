"""look.py -- measure a look and move footage toward it (the rule: the B-roll is graded to the references' look).

  ee look measure OUT.json VIDEO[@t1,t2,...] ...      the target look of a set of reference frames (Lab mean + spread, saturation)
  ee look grade CLIP OUT.mp4 TARGET.json [--strength 0.7] [--fps 30] [--max-w 1080]
  ee look stats CLIP                                   the look of one clip (to check a graded clip against its target)

THE METHOD: a Reinhard colour transfer in Lab. For each channel, out = (x - clip_mean) * (target_sd / clip_sd) + target_mean, then blended with
the original by --strength (0.7 default: the clip keeps some of its own colour, so a red object stays red). The clip's mean and spread are
measured once on 8 frames of the clip, so the grade does not flicker. The L spread ratio is limited to 0.7-1.5 and the a/b ratio to 0.6-1.3
(no extreme pushes on a flat clip).
A target JSON: {"L": [mean, sd], "a": [mean, sd], "b": [mean, sd]} in OpenCV Lab units (L 0-255, a/b 0-255 centred on 128).
Python: the Editing Engine Python (numpy + opencv). ffmpeg reads and writes (libx264, no audio).
Licences: numpy, OpenCV (Apache-2.0); the method is a published algorithm (Reinhard et al. 2001), no weights.
"""
import json, subprocess, sys
import numpy as np, cv2

def probe(p):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height:format=duration', '-of', 'json', p],
                       capture_output=True, text=True)
    j = json.loads(r.stdout); s = j['streams'][0]
    return s['width'], s['height'], float(j['format'].get('duration', 0) or 0)

def grab(p, t, w=480):
    r = subprocess.run(['ffmpeg', '-v', 'error', '-ss', f'{t:.3f}', '-i', p, '-frames:v', '1', '-vf', f'scale={w}:-2', '-f', 'image2pipe', '-vcodec', 'png', '-'],
                       capture_output=True).stdout
    return cv2.imdecode(np.frombuffer(r, np.uint8), cv2.IMREAD_COLOR) if r else None

def lab_stats(frames):
    px = np.concatenate([cv2.cvtColor(f, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32) for f in frames])
    return {k: [float(px[:, i].mean()), float(px[:, i].std())] for i, k in enumerate('Lab')}

def clip_frames(p, n=8):
    if p.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
        return [cv2.imread(p)]
    _, _, d = probe(p)
    return [f for f in (grab(p, d * (i + 0.5) / n) for i in range(n)) if f is not None]

def transfer(img, src, tgt, strength):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    out = lab.copy()
    for i, k in enumerate('Lab'):
        lo, hi = (0.7, 1.5) if k == 'L' else (0.6, 1.3)
        r = np.clip(tgt[k][1] / max(src[k][1], 1e-3), lo, hi)
        out[..., i] = (lab[..., i] - src[k][0]) * r + tgt[k][0]
    out = lab + (out - lab) * strength
    return cv2.cvtColor(np.clip(out, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)

def grade(clip, outp, tgt, strength=0.7, fps=None, max_w=1080):
    src = lab_stats(clip_frames(clip))
    if clip.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
        cv2.imwrite(outp, transfer(cv2.imread(clip), src, tgt, strength)); return src
    w, h, _ = probe(clip)
    if w > max_w: h = int(round(h * max_w / w / 2)) * 2; w = max_w
    w -= w % 2; h -= h % 2
    vf = f'scale={w}:{h}' + (f',fps={fps}' if fps else '')
    rd = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', clip, '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-'], stdout=subprocess.PIPE)
    wr = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{w}x{h}', '-r', str(fps or 30), '-i', '-',
                           '-an', '-c:v', 'libx264', '-crf', '16', '-preset', 'medium', '-pix_fmt', 'yuv420p', outp], stdin=subprocess.PIPE)
    while True:
        b = rd.stdout.read(w * h * 3)
        if len(b) < w * h * 3: break
        wr.stdin.write(transfer(np.frombuffer(b, np.uint8).reshape(h, w, 3), src, tgt, strength).tobytes())
    rd.stdout.close(); wr.stdin.close(); wr.wait()
    return src

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'measure':
        frames = []
        for spec in sys.argv[3:]:
            p, _, ts = spec.partition('@')
            if ts: frames += [grab(p, float(t)) for t in ts.split(',')]
            else: frames += clip_frames(p)
        json.dump(lab_stats([f for f in frames if f is not None]), open(sys.argv[2], 'w'), indent=1); print(open(sys.argv[2]).read())
    elif cmd == 'grade':
        a = sys.argv
        st = float(a[a.index('--strength') + 1]) if '--strength' in a else 0.7
        fps = a[a.index('--fps') + 1] if '--fps' in a else None
        mw = int(a[a.index('--max-w') + 1]) if '--max-w' in a else 1080
        print(json.dumps(grade(a[2], a[3], json.load(open(a[4])), st, fps, mw)))
    elif cmd == 'stats':
        print(json.dumps(lab_stats(clip_frames(sys.argv[2]))))
