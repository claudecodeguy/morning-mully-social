"""Morning Mully "Rule or Myth" reel maker (1080x1920, 30fps, about 32.6s for 3 items).

Usage:
  python3 reels/mm_reel.py SPEC.json OUT.mp4 --music-dir /path/to/morning-mully-private/music [--preview]

SPEC.json:
  {"items": [["statement", "RULE" or "MYTH", "explanation with Rule number"], x3],
   "bgs": ["ai2_r_nudge.jpg", ...3 photos from assets/photos],
   "music": "mully_lofi.mp3", "music_start": 10}

Music is licensed (Pixabay) and must never be committed to this public repo; it lives in the
private repo claudecodeguy/morning-mully-private under music/.
--stills also writes 4 JPG frames (hook, question, reveal, end) next to OUT for checking.
"""
import sys, subprocess, wave, os, math, json, argparse, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import numpy as np
import mm_lib as lib
from mm_lib import *
from PIL import Image, ImageDraw, ImageFilter

SR = 44100
MUSIC_DIR = None


def sfx_ding():
    t = np.arange(int(0.6 * SR)) / SR
    return (np.sin(2 * np.pi * 1318 * t) * 0.6 + np.sin(2 * np.pi * 1976 * t) * 0.3) * np.exp(-t * 7)


def sfx_tick():
    t = np.arange(int(0.08 * SR)) / SR
    return np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 60)


def sfx_whoosh():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    noise = np.random.default_rng(3).standard_normal(n)
    y = np.zeros(n); prev = 0.0
    for i in range(n):
        prev = 0.05 * noise[i] + 0.95 * prev
        y[i] = prev
    return y * np.sin(np.pi * t / t[-1]) * 3


class R3:
    sfx_ding = staticmethod(sfx_ding)
    sfx_tick = staticmethod(sfx_tick)
    sfx_whoosh = staticmethod(sfx_whoosh)


W, H, FPS = 1080, 1920, 30
RED = (190, 45, 45)
INK = (28, 34, 30)
OUT = ''
TMP = tempfile.mkdtemp(prefix='mmreel_') + os.sep

HOOK, Q_READ, Q_COUNT, Q_REVEAL, END = 2.4, 2.4, 3.0, 3.6, 3.2


def bg_layer(name, folder=None):
    im = cover(load(name), int(W * 1.12), int(H * 1.12)).convert('RGB')
    dark = Image.new('RGB', im.size, (0, 0, 0))
    return Image.blend(im, dark, 0.45)


def pan(bg, t, dur):
    k = min(1, t / dur)
    x = int((bg.width - W) * (0.2 + 0.6 * k)); y = int((bg.height - H) * 0.5)
    return bg.crop((x, y, x + W, y + H))


def ease(x):
    x = max(0, min(1, x))
    return 1 - (1 - x) ** 3


def pop(layer, scale):
    if abs(scale - 1) < 0.01:
        return layer
    w, h = layer.size
    l2 = layer.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    out.alpha_composite(l2, ((w - l2.width) // 2, (h - l2.height) // 2)) if scale < 1 else None
    if scale >= 1:
        out = l2.crop(((l2.width - w) // 2, (l2.height - h) // 2, (l2.width - w) // 2 + w, (l2.height - h) // 2 + h))
    return out


def text_layer(draw_fn):
    L = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(L), L)
    return L


def build(key, items, end_line, bgs, music='mully_funk.mp3', music_start=0.0):
    frames_dir = TMP
    total = HOOK + len(items) * (Q_READ + Q_COUNT + Q_REVEAL) + END
    n = int(total * FPS)
    cues = []

    # hook layers
    hook_bg = bg_layer(*bgs[0])

    def hook_draw(d, L):
        d.text((W / 2, 520), 'RULE', font=font('anton', 250), fill=WHITE, anchor='mm', stroke_width=6, stroke_fill=DGREEN)
        d.text((W / 2, 760), 'OR', font=font('anton', 120), fill=CREAM, anchor='mm')
        d.text((W / 2, 1000), 'MYTH?', font=font('anton', 250), fill=GOLD, anchor='mm', stroke_width=6, stroke_fill=DGREEN)
    hook_t = text_layer(hook_draw)

    def hook_sub(d, L):
        d.rounded_rectangle([110, 1190, W - 110, 1370], 34, fill=(255, 255, 255, 240))
        d.text((W / 2, 1245), '3 rulings that start fights', font=font('black', 50), fill=INK, anchor='mm')
        d.text((W / 2, 1315), 'Keep score. Comment it at the end.', font=font('semi', 38), fill=GREEN, anchor='mm')
    hook_s = text_layer(hook_sub)

    qlayers = []
    for qi, (stmt, verdict, why) in enumerate(items):
        bg = bg_layer(*bgs[qi % len(bgs)])

        def card(d, L, stmt=stmt, qi=qi):
            d.rounded_rectangle([60, 330, W - 60, 820], 40, fill=(255, 255, 255, 245))
            f, lines, lh = fit(d, '“' + stmt + '”', 'black', W - 220, 380, 84, spacing=1.15)
            y0 = 575 - len(lines) * lh / 2
            draw_lines(d, lines, f, lh, 110, y0, INK, align='center', width=W - 220)
        c = text_layer(card)

        def btns(d, L):
            for x0, lab, col in [(80, 'RULE', GREEN), (W / 2 + 20, 'MYTH', RED)]:
                d.rounded_rectangle([x0, 1120, x0 + (W - 200) / 2, 1290], 34, fill=col)
                d.text((x0 + (W - 200) / 4, 1205), lab, font=font('anton', 100), fill=WHITE, anchor='mm')
        b = text_layer(btns)

        def reveal(d, L, verdict=verdict, why=why):
            col = GREEN if verdict == 'RULE' else RED
            fw, lw, hw = fit(d, why, 'semi', W - 220, 300, 56, spacing=1.25)
            hh = len(lw) * hw
            d.rounded_rectangle([60, 1110, W - 60, 1110 + hh + 80], 34, fill=(14, 40, 24, 235))
            draw_lines(d, lw, fw, hw, 110, 1150, WHITE, align='center', width=W - 220)
        r = text_layer(reveal)

        stamp = Image.new('RGBA', (760, 300), (0, 0, 0, 0))
        sd = ImageDraw.Draw(stamp)
        col = GREEN if verdict == 'RULE' else RED
        sd.rounded_rectangle([10, 10, 750, 290], 40, fill=col + (255,), outline=WHITE, width=10)
        sd.text((380, 150), verdict + ('!' if verdict == 'MYTH' else ' ✓'.replace(' ✓', '')), font=font('anton', 200), fill=WHITE, anchor='mm')
        stamp = stamp.rotate(-6, resample=Image.BICUBIC, expand=True)
        qlayers.append((bg, c, b, r, stamp, verdict))

    end_bg = Image.new('RGB', (W, H), DGREEN)

    def end_draw(d, L):
        f, lines, lh = fit(d, 'How many did you get?', 'anton', W - 160, 400, 150, spacing=1.05)
        draw_lines(d, lines, f, lh, 80, 470, WHITE, align='center', width=W - 160)
        for i, nn in enumerate(['0', '1', '2', '3']):
            cx = 225 + i * 210
            d.ellipse([cx - 80, 900 - 80, cx + 80, 900 + 80], fill=GOLD)
            d.text((cx, 900), nn, font=font('anton', 110), fill=DGREEN, anchor='mm')
        d.text((W / 2, 1080), 'Drop your number in the comments', font=font('semi', 48), fill=CREAM, anchor='mm')
        d.text((W / 2, 1180), end_line, font=font('semi', 40), fill=GOLD, anchor='mm')
    end_t = text_layer(end_draw)
    brand_l = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    brand(brand_l, x=(W - 380) / 2, y=1500, size=40)

    def dots(d, active, done):
        for i in range(len(items)):
            cx = W / 2 + (i - 1) * 70
            v = done.get(i)
            fill = (GREEN if v == 'RULE' else RED) if v else ((255, 255, 255) if i == active else (255, 255, 255, 90))
            d.ellipse([cx - 20, 230 - 20, cx + 20, 230 + 20], fill=fill, outline=WHITE, width=3)
        d.text((W / 2, 290), f'{active + 1} of {len(items)}', font=font('black', 34), fill=WHITE, anchor='mm')

    proc = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                             '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18',
                             '-pix_fmt', 'yuv420p', TMP + key + '_v.mp4'], stdin=subprocess.PIPE)
    seg_q = Q_READ + Q_COUNT + Q_REVEAL
    cues.append((0.0, 'whoosh'))
    for qi in range(len(items)):
        t0 = HOOK + qi * seg_q
        cues.append((t0, 'whoosh'))
        for k in range(3):
            cues.append((t0 + Q_READ + k * Q_COUNT / 3, 'tick'))
        cues.append((t0 + Q_READ + Q_COUNT, 'ding'))
    for fi in range(n):
        t = fi / FPS
        if t < HOOK:
            fr = pan(hook_bg, t, HOOK).convert('RGBA')
            fr.alpha_composite(pop(hook_t, 0.8 + 0.2 * ease(t / 0.25)))
            if t > 0.45:
                s = hook_s.copy(); s.putalpha(s.split()[3].point(lambda a: int(a * ease((t - 0.45) / 0.2))))
                fr.alpha_composite(s)
        elif t < HOOK + len(items) * seg_q:
            qi = int((t - HOOK) // seg_q)
            lt = (t - HOOK) - qi * seg_q
            bg, c, b, r, stamp, verdict = qlayers[qi]
            fr = pan(bg, lt, seg_q).convert('RGBA')
            done = {i: qlayers[i][5] for i in range(qi)}
            if lt >= Q_READ + Q_COUNT:
                done[qi] = verdict
            # card pops in
            fr.alpha_composite(pop(c, 0.85 + 0.15 * ease(lt / 0.22)))
            d = ImageDraw.Draw(fr)
            dots(d, qi, done)
            if lt < Q_READ + Q_COUNT:
                fr.alpha_composite(b)
                if lt >= Q_READ:
                    k = (lt - Q_READ) / Q_COUNT
                    left = int(3 - k * 3) + 1 if k < 1 else 0
                    d.rounded_rectangle([110, 880, W - 110, 920], 20, fill=(255, 255, 255, 70))
                    x1 = 110 + (W - 220) * (1 - k)
                    if x1 > 130:
                        d.rounded_rectangle([110, 880, x1, 920], 20, fill=GOLD)
                    d.text((W / 2, 1010), str(min(3, left)), font=font('anton', 120), fill=WHITE, anchor='mm',
                           stroke_width=5, stroke_fill=DGREEN)
                else:
                    d.text((W / 2, 960), 'Rule or myth?', font=font('black', 56), fill=WHITE, anchor='mm',
                           stroke_width=4, stroke_fill=DGREEN)
            else:
                rt = lt - Q_READ - Q_COUNT
                if rt < 0.12:  # flash
                    col = (GREEN if verdict == 'RULE' else RED) + (int(160 * (1 - rt / 0.12)),)
                    fr.alpha_composite(Image.new('RGBA', (W, H), col))
                sc = 1.5 - 0.5 * ease(rt / 0.18)
                st = stamp.resize((int(stamp.width * sc), int(stamp.height * sc)), Image.BILINEAR)
                fr.alpha_composite(st, ((W - st.width) // 2, 960 - st.height // 2))
                if rt > 0.3:
                    rr = r.copy(); rr.putalpha(rr.split()[3].point(lambda a, rt=rt: int(a * ease((rt - 0.3) / 0.2))))
                    fr.alpha_composite(rr)
        else:
            et = t - HOOK - len(items) * seg_q
            fr = end_bg.convert('RGBA')
            fr.alpha_composite(pop(end_t, 0.9 + 0.1 * ease(et / 0.25)))
            fr.alpha_composite(brand_l)
        if t < HOOK + len(items) * seg_q:
            fr.alpha_composite(brand_l.transform(brand_l.size, Image.AFFINE, (1, 0, 0, 0, 1, -60)))
        proc.stdin.write(fr.convert('RGB').tobytes())
    proc.stdin.close(); proc.wait()

    # audio
    SR = 44100
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-ss', str(music_start), '-i', os.path.join(MUSIC_DIR, music),
                                   '-ac', '2', '-ar', str(SR), '-af', 'loudnorm=I=-16:TP=-2', '-f', 'f32le', '-'])
    m = np.frombuffer(raw, np.float32).reshape(-1, 2).copy()
    N = int(total * SR)
    seg = np.tile(m, (N // len(m) + 2, 1))[:N].copy() * 0.7
    fi_, fo = int(0.1 * SR), int(1.2 * SR)
    seg[:fi_] *= np.linspace(0, 1, fi_)[:, None]; seg[-fo:] *= np.linspace(1, 0, fo)[:, None]
    SFX = {'ding': R3.sfx_ding() * 0.32, 'tick': R3.sfx_tick() * 0.3, 'whoosh': R3.sfx_whoosh() * 0.24}
    for t0, kind in cues:
        sfx = SFX[kind]; a = int(t0 * SR); bb = min(N, a + len(sfx))
        seg[a:bb] += sfx[:bb - a, None]
    seg = np.clip(seg, -0.98, 0.98)
    with wave.open(TMP + 'a.wav', 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((seg * 32767).astype(np.int16).tobytes())
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', TMP + key + '_v.mp4', '-i', TMP + 'a.wav', '-map', '0:v', '-map', '1:a',
                    '-c:v', 'copy', '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '160k',
                    '-shortest', '-movflags', '+faststart', OUT + key + '.mp4'], check=True)
    return total


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('spec'); ap.add_argument('out')
    ap.add_argument('--music-dir', required=True)
    ap.add_argument('--stills', action='store_true')
    a = ap.parse_args()
    MUSIC_DIR = a.music_dir
    spec = json.load(open(a.spec))
    items = [tuple(x) for x in spec['items']]
    bgs = [(b, None) for b in spec['bgs']]
    od = os.path.dirname(os.path.abspath(a.out)) + os.sep
    key = os.path.splitext(os.path.basename(a.out))[0]
    OUT = od
    total = (build(key, items, spec.get('end_line', 'Follow Morning Mully for more'), bgs,
                music=spec.get('music', 'mully_lofi.mp3'), music_start=float(spec.get('music_start', 10))))
    print(round(total, 2))
    if a.stills:
        q = HOOK + Q_READ
        for i, t in enumerate([1.2, q - 0.5, q + Q_COUNT + 1.0, total - 1.0]):
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', str(t), '-i', a.out, '-frames:v', '1',
                            '-q:v', '3', od + key + '_still%d.jpg' % (i + 1)], check=True)
