"""Morning Mully short videos (1080x1920, 30fps), for Facebook Reels, Instagram Reels and YouTube Shorts.

Three formats:
  card_video(png, out, dur, music, start)       an existing 1080x1350 card as a short video (slow push-in, music)
  meme_video(out, caption, image, music, start)  caption box on top, cartoon or photo below, about 8 seconds
  myth_short(out, statement, verdict, explanation, bg, music, start)   one rule or myth in 9 seconds

Music comes from the private repo (claudecodeguy/morning-mully-private, music/). Pass music_dir or set
MM_MUSIC_DIR; the default is ../../../morning-mully-private/music next to this repo. Never copy tracks here.

CLI (for testing):
  python3 reels/mm_video.py card  in.png out.mp4 [--dur 10] [--music mm_lite_rock.mp3] [--start 12]
  python3 reels/mm_video.py meme  out.mp4 "caption" image.png [--music ...]
  python3 reels/mm_video.py myth  out.mp4 "statement" MYTH "explanation. Rule 13.1c." bg.jpg [--music ...]
"""
import os, sys, json, subprocess, wave, tempfile, random, argparse
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFilter
import mm_lib
from mm_lib import font, fit, draw_lines, brand, cover, GREEN, DGREEN, CREAM, GOLD, WHITE
import mm_reel as R

W, H, FPS, SR = 1080, 1920, 30, 44100
RED = R.RED
INK = R.INK
MUSIC_DIR = os.environ.get('MM_MUSIC_DIR') or os.path.abspath(os.path.join(HERE, '..', '..', '..', '..', 'morning-mully-private', 'music'))


# Copy of the private repo's music/tracks.json (names, feel and usable seconds only, no audio), so the
# music choice can be made and recorded even when the private repo isn't reachable.
TRACKS_FALLBACK = os.path.join(HERE, 'tracks.json')


def music_available():
    return os.path.exists(os.path.join(MUSIC_DIR, 'tracks.json'))


def tracks():
    p = os.path.join(MUSIC_DIR, 'tracks.json')
    return json.load(open(p if os.path.exists(p) else TRACKS_FALLBACK))


def pick_music(seed=None):
    t = tracks()
    rnd = random.Random(seed)
    x = rnd.choice(t)
    return x['file'], rnd.uniform(x['start'], max(x['start'], x['end'] - 15))


# ---------------------------------------------------------------- output helpers
def _writer(path):
    return subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                             '-r', str(FPS), '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
                             '-pix_fmt', 'yuv420p', path], stdin=subprocess.PIPE)


def _audio(total, music, start, cues, out_wav, gain=0.7):
    if not music:
        music, start = pick_music()
    path = music if os.path.isabs(music) else os.path.join(MUSIC_DIR, music)
    N = int(total * SR)
    if os.path.exists(path):
        raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-ss', str(start), '-i', path, '-t', str(total + 1),
                                       '-ac', '2', '-ar', str(SR), '-af', 'loudnorm=I=-16:TP=-2', '-f', 'f32le', '-'])
        m = np.frombuffer(raw, np.float32).reshape(-1, 2).copy()
        seg = np.tile(m, (N // max(1, len(m)) + 2, 1))[:N].copy() * gain
    else:
        # Private music repo not reachable: sound effects only. build_batch records the intended track in
        # music.json so the publisher can mix the music in from the private repo before posting.
        print(f'note: {music} not found, video gets sound effects only', file=sys.stderr)
        seg = np.zeros((N, 2), np.float32)
    fi, fo = int(0.05 * SR), int(0.8 * SR)
    seg[:fi] *= np.linspace(0, 1, fi)[:, None]
    seg[-fo:] *= np.linspace(1, 0, fo)[:, None]
    S = {'ding': R.sfx_ding() * 0.32, 'tick': R.sfx_tick() * 0.3, 'whoosh': R.sfx_whoosh() * 0.22}
    for t0, kind in cues:
        s = S[kind]; a = int(t0 * SR); b = min(N, a + len(s))
        if a < N:
            seg[a:b] += s[:b - a, None]
    seg = np.clip(seg, -0.98, 0.98)
    with wave.open(out_wav, 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((seg * 32767).astype(np.int16).tobytes())


def _mux(v, a, out):
    tmp = out + '.part.mp4'
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', v, '-i', a, '-map', '0:v', '-map', '1:a', '-c:v', 'copy',
                    '-af', 'loudnorm=I=-14:TP=-1.5:LRA=11', '-c:a', 'aac', '-b:a', '160k', '-shortest',
                    '-movflags', '+faststart', tmp], check=True)
    os.replace(tmp, out)


def _rounded(img, r):
    m = Image.new('L', img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, img.width - 1, img.height - 1], r, fill=255)
    out = img.convert('RGBA'); out.putalpha(m)
    return out


def _blur_bg(img):
    bg = cover(img.convert('RGB'), W // 4, H // 4).filter(ImageFilter.GaussianBlur(10)).resize((W, H), Image.BILINEAR)
    return Image.blend(bg, Image.new('RGB', (W, H), (0, 0, 0)), 0.45)


def _zoom_frames(base, layer, box, z0, z1, dur, over=None):
    """base: RGB np array (H,W,3). layer: RGBA PIL placed centered in box=(cx,cy,w,h), scaled z0->z1."""
    lay = np.asarray(layer.convert('RGBA'))
    rgb, alpha = lay[:, :, :3], lay[:, :, 3]
    cx, cy, bw, bh = box
    ov = np.asarray(over) if over is not None else None
    n = int(dur * FPS)
    for i in range(n):
        k = i / max(1, n - 1)
        z = z0 + (z1 - z0) * (1 - (1 - k) ** 2)
        sx, sy = bw * z / lay.shape[1], bh * z / lay.shape[0]
        M = np.float32([[sx, 0, cx - lay.shape[1] * sx / 2], [0, sy, cy - lay.shape[0] * sy / 2]])
        c = cv2.warpAffine(rgb, M, (W, H), flags=cv2.INTER_LINEAR)
        a = cv2.warpAffine(alpha, M, (W, H), flags=cv2.INTER_LINEAR)
        a3 = cv2.merge([a, a, a])
        fr = (base.astype(np.uint16) * (255 - a3) + c.astype(np.uint16) * a3) // 255
        fr = fr.astype(np.uint8)
        if ov is not None:
            oa = ov[:, :, 3:4].astype(np.uint16)
            fr = ((fr.astype(np.uint16) * (255 - oa) + ov[:, :, :3].astype(np.uint16) * oa) // 255).astype(np.uint8)
        yield fr


# ---------------------------------------------------------------- formats
def comparison_frame(png):
    """Contain the whole card without zoom; keep its square-safe core clear of UI.

    Critical content maps to x=155..866, y=444..1244. It survives centered
    square and 4:5 previews and avoids the right/bottom Reels/Shorts controls.
    """
    card = Image.open(png).convert('RGB')
    if card.size != (1080, 1350):
        raise ValueError('Comparison cards must be 1080x1350')
    frame = _blur_bg(card)
    frame.paste(card.resize((864, 1080), Image.LANCZOS), (78, 300))
    return frame


def comparison_video(png, out, dur=10.0, music=None, start=None):
    """Native 9:16 comparison video with a fixed, fully contained card."""
    with tempfile.TemporaryDirectory(prefix='mmcompare_') as tmpd:
        frame = os.path.join(tmpd, 'frame.png')
        video = os.path.join(tmpd, 'v.mp4')
        audio = os.path.join(tmpd, 'a.wav')
        comparison_frame(png).save(frame)
        subprocess.run(['ffmpeg', '-nostdin', '-y', '-v', 'error', '-loop', '1',
                        '-framerate', str(FPS), '-i', frame, '-t', str(dur),
                        '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
                        '-pix_fmt', 'yuv420p', video], check=True)
        if music is None:
            music, start = pick_music(png)
        _audio(dur, music, start if start is not None else 0, [(0.0, 'whoosh')], audio)
        _mux(video, audio, out)
    return dur


def card_video(png, out, dur=10.0, music=None, start=None):
    """Existing 1080x1350 card -> vertical video. Card is fully readable from the first frame."""
    card = Image.open(png).convert('RGB')
    base = np.asarray(_blur_bg(card))
    lay = _rounded(card.resize((960, 1200), Image.LANCZOS), 36)
    tmpd = tempfile.mkdtemp(prefix='mmv_')
    p = _writer(os.path.join(tmpd, 'v.mp4'))
    for fr in _zoom_frames(base, lay, (W // 2, 860, 960, 1200), 1.0, 1.045, dur):
        p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait()
    if music is None:
        music, start = pick_music(png)
    _audio(dur, music, start if start is not None else 0, [(0.0, 'whoosh')], os.path.join(tmpd, 'a.wav'))
    _mux(os.path.join(tmpd, 'v.mp4'), os.path.join(tmpd, 'a.wav'), out)
    return dur


def meme_video(out, caption, image, music=None, start=None, dur=8.0):
    """Caption box on top (white, black bold text), picture below with a slow push-in. Modeled on the
    page's best Facebook videos (7 to 11 seconds, one relatable line)."""
    src = Image.open(image if os.path.isabs(image) or os.path.exists(image) else mm_lib.AI + image).convert('RGB')
    base_img = _blur_bg(src)
    over = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    f, lines, lh = fit(d, caption, 'bold', W - 200, 330, 66, minsize=40, spacing=1.18)
    bh = int(len(lines) * lh + 70)
    y0 = 200
    d.rounded_rectangle([60, y0, W - 60, y0 + bh], 30, fill=(255, 255, 255, 255), outline=(30, 30, 30, 255), width=3)
    draw_lines(d, lines, f, lh, 100, y0 + 35, (15, 15, 15), align='center', width=W - 200)
    brand(over, x=W - 330, y=H - 150, size=30)
    top = y0 + bh + 40
    avail = int(1780 - top)
    iw = 960
    ih = int(iw * src.height / src.width)
    if ih > avail:
        ih = avail
        crop_h = int(src.width * ih / iw)
        src2 = src.crop((0, (src.height - crop_h) // 2, src.width, (src.height - crop_h) // 2 + crop_h))
    else:
        src2 = src
    lay = _rounded(src2.resize((iw, ih), Image.LANCZOS), 30)
    base = np.asarray(base_img)
    tmpd = tempfile.mkdtemp(prefix='mmv_')
    p = _writer(os.path.join(tmpd, 'v.mp4'))
    for fr in _zoom_frames(base, lay, (W // 2, top + ih // 2, iw, ih), 1.0, 1.06, dur, over=over):
        p.stdin.write(fr.tobytes())
    p.stdin.close(); p.wait()
    if music is None:
        music, start = pick_music(caption)
    _audio(dur, music, start if start is not None else 0, [], os.path.join(tmpd, 'a.wav'))
    _mux(os.path.join(tmpd, 'v.mp4'), os.path.join(tmpd, 'a.wav'), out)
    return dur


REVEAL = 4.3
SHORT_DUR = 9.0


def myth_short(out, statement, verdict, explanation, bg, music=None, start=None):
    """One rule or myth in 9 seconds: question and buttons on screen from frame 1, countdown, reveal at 4.3s,
    explanation until the end (loops cleanly back to the question)."""
    verdict = verdict.upper()
    assert verdict in ('RULE', 'MYTH')
    bgl = R.bg_layer(bg)
    col = GREEN if verdict == 'RULE' else RED

    def head(d, L):
        d.text((W / 2, 300), 'RULE OR MYTH?', font=font('anton', 110), fill=GOLD, anchor='mm', stroke_width=5, stroke_fill=DGREEN)
    head_l = R.text_layer(head)

    def card(d, L):
        d.rounded_rectangle([60, 400, W - 60, 880], 40, fill=(255, 255, 255, 245))
        f, lines, lh = fit(d, '“' + statement + '”', 'black', W - 220, 380, 84, spacing=1.15)
        draw_lines(d, lines, f, lh, 110, 640 - len(lines) * lh / 2, INK, align='center', width=W - 220)
    card_l = R.text_layer(card)

    def btns(d, L):
        for x0, lab, c in [(80, 'RULE', GREEN), (W / 2 + 20, 'MYTH', RED)]:
            d.rounded_rectangle([x0, 1130, x0 + (W - 200) / 2, 1300], 34, fill=c)
            d.text((x0 + (W - 200) / 4, 1215), lab, font=font('anton', 100), fill=WHITE, anchor='mm')
    btn_l = R.text_layer(btns)

    def reveal(d, L):
        fw, lw, hw = fit(d, explanation, 'semi', W - 220, 300, 56, spacing=1.25)
        hh = len(lw) * hw
        d.rounded_rectangle([60, 1230, W - 60, 1230 + hh + 80], 34, fill=(14, 40, 24, 235))
        draw_lines(d, lw, fw, hw, 110, 1270, WHITE, align='center', width=W - 220)
    rev_l = R.text_layer(reveal)

    def foot(d, L):
        d.text((W / 2, 1600), 'New one every day. Follow so you know.', font=font('semi', 40), fill=CREAM, anchor='mm')
    foot_l = R.text_layer(foot)

    stamp = Image.new('RGBA', (760, 300), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stamp)
    sd.rounded_rectangle([10, 10, 750, 290], 40, fill=col + (255,), outline=WHITE, width=10)
    sd.text((380, 150), verdict + ('!' if verdict == 'MYTH' else ''), font=font('anton', 200), fill=WHITE, anchor='mm')
    stamp = stamp.rotate(-6, resample=Image.BICUBIC, expand=True)
    brand_l = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    brand(brand_l, x=(W - 380) / 2, y=1680, size=40)

    tmpd = tempfile.mkdtemp(prefix='mmv_')
    p = _writer(os.path.join(tmpd, 'v.mp4'))
    n = int(SHORT_DUR * FPS)
    cd0, cd1 = 0.8, REVEAL
    for fi in range(n):
        t = fi / FPS
        fr = R.pan(bgl, t, SHORT_DUR).convert('RGBA')
        fr.alpha_composite(head_l)
        fr.alpha_composite(card_l)
        d = ImageDraw.Draw(fr)
        if t < REVEAL:
            fr.alpha_composite(btn_l)
            if t >= cd0:
                k = (t - cd0) / (cd1 - cd0)
                d.rounded_rectangle([110, 960, W - 110, 1000], 20, fill=(255, 255, 255, 70))
                x1 = 110 + (W - 220) * (1 - k)
                if x1 > 130:
                    d.rounded_rectangle([110, 960, x1, 1000], 20, fill=GOLD)
                left = min(3, int(3 - k * 3) + 1)
                d.text((W / 2, 1060), str(left), font=font('anton', 90), fill=WHITE, anchor='mm', stroke_width=4, stroke_fill=DGREEN)
        else:
            rt = t - REVEAL
            if rt < 0.12:
                fr.alpha_composite(Image.new('RGBA', (W, H), col + (int(150 * (1 - rt / 0.12)),)))
            sc = 1.5 - 0.5 * R.ease(rt / 0.18)
            st = stamp.resize((int(stamp.width * sc), int(stamp.height * sc)), Image.BILINEAR)
            fr.alpha_composite(st, ((W - st.width) // 2, 1055 - st.height // 2))
            if rt > 0.3:
                rr = rev_l.copy(); rr.putalpha(rr.split()[3].point(lambda a, rt=rt: int(a * R.ease((rt - 0.3) / 0.2))))
                fr.alpha_composite(rr)
            if rt > 1.8:
                fr.alpha_composite(foot_l)
        fr.alpha_composite(brand_l)
        p.stdin.write(fr.convert('RGB').tobytes())
    p.stdin.close(); p.wait()
    cues = [(0.0, 'whoosh')] + [(cd0 + k * (cd1 - cd0) / 3, 'tick') for k in range(3)] + [(REVEAL, 'ding')]
    if music is None:
        music, start = pick_music(statement)
    _audio(SHORT_DUR, music, start if start is not None else 0, cues, os.path.join(tmpd, 'a.wav'), gain=0.6)
    _mux(os.path.join(tmpd, 'v.mp4'), os.path.join(tmpd, 'a.wav'), out)
    return SHORT_DUR


def stills(mp4, times, prefix):
    outs = []
    for i, t in enumerate(times):
        o = f'{prefix}_still{i + 1}.jpg'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', str(t), '-i', mp4, '-frames:v', '1', '-q:v', '3', o], check=True)
        outs.append(o)
    return outs


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('kind', choices=['card', 'meme', 'myth'])
    ap.add_argument('args', nargs='+')
    ap.add_argument('--dur', type=float, default=None)
    ap.add_argument('--music'); ap.add_argument('--start', type=float)
    ap.add_argument('--music-dir')
    a = ap.parse_args()
    if a.music_dir:
        MUSIC_DIR = a.music_dir
    if a.kind == 'card':
        card_video(a.args[0], a.args[1], a.dur or 10, a.music, a.start)
    elif a.kind == 'meme':
        meme_video(a.args[0], a.args[1], a.args[2], a.music, a.start, a.dur or 8)
    else:
        myth_short(a.args[0], a.args[1], a.args[2], a.args[3], a.args[4], a.music, a.start)

