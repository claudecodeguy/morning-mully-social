"""Round 2 samples, built from Mike's Dec 9 feedback."""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mm_base import *

OUT2 = './'
RED = (176, 42, 42)
YELLOW = (255, 212, 59)


def save(img, key, dark=True):
    mark(img, dark).save(OUT2 + key + '.png')


# 1. Settle this (same layout Mike liked, custom button labels)
def debate2(key, bg, folder, question, a, b, cy=0.5):
    img = shade(photo(bg, folder, cy), mid=95, top=60, bottom=90)
    d = ImageDraw.Draw(img)
    pill(d, W / 2, 330, 'SETTLE THIS', font('black', 38), GOLD, DGREEN)
    f, lines, lh = fit(d, question, 'anton', W - 160, 470, 130, spacing=1.08)
    top = 430 + (470 - len(lines) * lh) / 2
    draw_lines(d, lines, f, lh, 80, top, WHITE, align='center', width=W - 160)
    fb = font('anton', 60)
    for cx, lab, col in [(W / 2 - 200, a, GREEN), (W / 2 + 200, b, RED)]:
        d.rounded_rectangle([cx - 175, 960, cx + 175, 1060], 26, fill=col)
        d.text((cx, 1010), lab, font=fb, fill=WHITE, anchor='mm')
    d.text((W / 2, 1120), 'Pick one in the comments', font=font('semi', 34), fill=CREAM, anchor='mm')
    save(img, key)


# 2. One-liner, meme layout: white caption band on top, photo below
def meme(key, bg, folder, text, cy=0.45):
    tmp = Image.new('RGB', (W, H), WHITE)
    d = ImageDraw.Draw(tmp)
    f, lines, lh = fit(d, text, 'black', W - 120, 330, 66, spacing=1.16)
    band = int(len(lines) * lh + 110)
    img = Image.new('RGB', (W, H), WHITE)
    ph = cover(load(bg), W, H - band, cy=cy).convert('RGB')
    img.paste(ph, (0, band))
    d = ImageDraw.Draw(img)
    draw_lines(d, lines, f, lh, 60, 55, INK, align='center', width=W - 120)
    save(img, key)


# 3. News card: novelty check over the trophy photo, headline panel below
def money_check(w=900, h=420):
    s = 2
    c = Image.new('RGBA', (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    d.rounded_rectangle([0, 0, w * s, h * s], 26 * s, fill=(250, 248, 240), outline=(200, 190, 160), width=3 * s)
    for i in range(0, h * s, 14 * s):  # faint security lines
        d.line([(30 * s, 30 * s + i), (w * s - 30 * s, 30 * s + i)], fill=(232, 238, 228), width=s)
    d.rectangle([0, 0, w * s, 64 * s], fill=GREEN)
    d.text((34 * s, 32 * s), 'THE 2026 PGA TOUR MONEY LIST', font=font('black', 26 * s), fill=CREAM, anchor='lm')
    d.text((w * s - 34 * s, 32 * s), 'No. 2026', font=font('semi', 24 * s), fill=GOLD, anchor='rm')
    d.text((40 * s, 120 * s), 'PAY TO THE', font=font('semi', 22 * s), fill=SOFT, anchor='ls')
    d.text((40 * s, 148 * s), 'ORDER OF', font=font('semi', 22 * s), fill=SOFT, anchor='ls')
    d.text((175 * s, 146 * s), 'The Average PGA Tour Pro', font=font('black', 38 * s), fill=INK, anchor='ls')
    d.line([(175 * s, 158 * s), (w * s - 40 * s, 158 * s)], fill=(150, 150, 140), width=2 * s)
    d.rounded_rectangle([w * s - 360 * s, 190 * s, w * s - 40 * s, 270 * s], 12 * s, fill=WHITE, outline=GREEN, width=4 * s)
    d.text((w * s - 200 * s, 230 * s), '$2,554,464', font=font('anton', 62 * s), fill=GREEN, anchor='mm')
    d.text((40 * s, 250 * s), 'Two million, five hundred', font=font('reg', 26 * s), fill=INK, anchor='ls')
    d.text((40 * s, 286 * s), 'fifty-four thousand and change', font=font('reg', 26 * s), fill=INK, anchor='ls')
    d.line([(40 * s, 300 * s), (w * s - 400 * s, 300 * s)], fill=(150, 150, 140), width=2 * s)
    d.text((40 * s, 370 * s), 'MEMO  for one year of golf', font=font('semi', 24 * s), fill=SOFT, anchor='ls')
    d.line([(w * s - 360 * s, 372 * s), (w * s - 40 * s, 372 * s)], fill=(150, 150, 140), width=2 * s)
    d.text((w * s - 200 * s, 360 * s), 'Not bad', font=font('semi', 34 * s), fill=(60, 80, 140), anchor='ms')
    c = c.resize((w, h), Image.LANCZOS)
    return c


def news2(key, bg, folder, kicker, headline, body, source, cy=0.5):
    img = shade(photo(bg, folder, cy), top=90, bottom=330, mid=70)
    chk = money_check().rotate(4, resample=Image.BICUBIC, expand=True)
    sh = Image.new('RGBA', chk.size, (0, 0, 0, 0))
    sh.putalpha(chk.split()[3].point(lambda a: int(a * 0.55)))
    sh = sh.filter(ImageFilter.GaussianBlur(18))
    img = img.convert('RGBA')
    x = (W - chk.width) // 2
    img.alpha_composite(sh, (x + 10, 120 + 24))
    img.alpha_composite(chk, (x, 120))
    img = img.convert('RGB')
    d = ImageDraw.Draw(img)
    pill(d, 70 + d.textlength(kicker, font=font('black', 30)) / 2 + 26, 70, kicker, font('black', 30), GOLD, DGREEN, padx=26, h=58)
    f, lines, lh = fit(d, headline, 'anton', W - 140, 260, 104, spacing=1.04)
    y = draw_lines(d, lines, f, lh, 70, 700, YELLOW, align='left', width=W - 140)
    fb, lb, hb = fit(d, body, 'semi', W - 140, 1235 - y - 40, 46, spacing=1.3)
    draw_lines(d, lb, fb, hb, 70, y + 30, WHITE, align='left', width=W - 140)
    d.text((70, H - 48), 'Source: ' + source, font=font('reg', 26), fill=(190, 200, 190), anchor='lm')
    save(img, key)


# 4. National deals: golf balls, with per-ball math
def ball_icon(img, cx, cy, r):
    S = 4; R = r * S
    b = Image.new('RGBA', (2 * R + 8 * S, 2 * R + 8 * S), (0, 0, 0, 0))
    bd = ImageDraw.Draw(b)
    c = R + 4 * S
    bd.ellipse([c - R + 3 * S, c - R + 6 * S, c + R + 3 * S, c + R + 6 * S], fill=(0, 0, 0, 40))
    bd.ellipse([c - R, c - R, c + R, c + R], fill=(250, 250, 248))
    step = R * 0.24
    for j in range(-5, 6):
        for i in range(-5, 6):
            x = c + i * step + (j % 2) * step / 2; y = c + j * step * 0.87
            dd = math.hypot(x - c, y - c)
            if dd < R * 0.86:
                rr = R * 0.075 * (1 - 0.5 * (dd / R) ** 2)
                shade_ = int(225 + 20 * (x - c) / R)
                bd.ellipse([x - rr, y - rr, x + rr, y + rr], fill=(shade_ - 12, shade_ - 12, shade_ - 16))
    grad = Image.new('L', b.size, 0); gd = ImageDraw.Draw(grad)
    for k in range(30):
        gd.ellipse([c - R + k * R / 30 + R * 0.3, c - R + k * R / 30 + R * 0.3, c + R, c + R], outline=int(k * 2.2), width=int(R / 30) + 2)
    dark = Image.new('RGBA', b.size, (60, 60, 50, 0)); dark.putalpha(grad)
    m = Image.new('L', b.size, 0); ImageDraw.Draw(m).ellipse([c - R, c - R, c + R, c + R], fill=255)
    b.paste(Image.alpha_composite(b, dark), (0, 0), m)
    b = b.resize((b.width // S, b.height // S), Image.LANCZOS)
    img.paste(b, (int(cx - b.width / 2), int(cy - b.height / 2)), b)


def deals2(key, title, sub, rows, note, bg, folder):
    img = Image.new('RGB', (W, H), CREAM)
    top = photo(bg, folder, 0.55).crop((0, 600, W, 960))
    img.paste(top, (0, 0))
    ov = Image.new('RGBA', (W, 360), (14, 40, 24, 150))
    img.paste(ov, (0, 0), ov)
    d = ImageDraw.Draw(img)
    pill(d, W / 2, 92, sub, font('black', 30), GOLD, DGREEN, padx=26, h=58)
    d.text((W / 2, 225), title, font=font('anton', 130), fill=WHITE, anchor='mm')
    y = 395
    for brand_, deal, per, detail in rows:
        d.rounded_rectangle([50, y, W - 50, y + 235], 30, fill=WHITE, outline=(225, 215, 190), width=2)
        ball_icon(img, 128, y + 117, 52); d = ImageDraw.Draw(img)
        d.text((205, y + 62), brand_, font=font('black', 44), fill=INK, anchor='lm')
        d.text((205, y + 120), deal, font=font('semi', 34), fill=GREEN, anchor='lm')
        d.text((205, y + 178), detail, font=font('reg', 25), fill=SOFT, anchor='lm')
        d.text((W - 85, y + 100), per, font=font('anton', 92), fill=GREEN, anchor='rm')
        d.text((W - 85, y + 170), 'a ball', font=font('semi', 28), fill=SOFT, anchor='rm')
        y += 260
    f, lines, lh = fit(d, note, 'reg', W - 140, 100, 27, spacing=1.3)
    draw_lines(d, lines, f, lh, 70, y + 5, SOFT, align='center', width=W - 140)
    save(img, key, dark=False)


# 5. Tip: Rule of 12 chipping infographic
def tip_rule12(key):
    s = 2
    w, h = W * s, H * s
    img = Image.new('RGB', (w, h), DGREEN)
    d = ImageDraw.Draw(img)
    # scene panel
    sx0, sy0, sx1, sy1 = 50 * s, 250 * s, w - 50 * s, 760 * s
    sky = Image.new('RGB', (sx1 - sx0, sy1 - sy0))
    sd = ImageDraw.Draw(sky)
    for i in range(sy1 - sy0):
        t = i / (sy1 - sy0)
        sd.line([(0, i), (sx1 - sx0, i)], fill=(int(150 + 80 * t), int(200 + 40 * t), int(240 - 10 * t)))
    mask = Image.new('L', sky.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, sky.width, sky.height], 34 * s, fill=255)
    img.paste(sky, (sx0, sy0), mask)
    d = ImageDraw.Draw(img)
    # tree line
    for i in range(14):
        cx = sx0 + 40 * s + i * 72 * s
        r = (38 + (i * 37) % 22) * s
        if cx + r > sx1 - 12 * s: continue
        d.ellipse([cx - r, sy0 + 300 * s - r, cx + r, sy0 + 300 * s + r], fill=(46, 104, 62))
    ground = sy0 + 320 * s
    # fringe (left) and green (right)
    pts_f = [(sx0, ground), (sx0 + 230 * s, ground), (sx0 + 230 * s, sy1), (sx0, sy1)]
    d.polygon(pts_f, fill=(70, 140, 70))
    d.rectangle([sx0 + 230 * s, ground, sx1, sy1], fill=(98, 178, 92))
    for i in range(0, sx1 - sx0 - 230 * s, 60 * s):  # mowing stripes
        if (i // (60 * s)) % 2:
            d.rectangle([sx0 + 230 * s + i, ground, sx0 + 230 * s + i + 60 * s, sy1], fill=(108, 188, 100))
    d.rounded_rectangle([sx0, sy0, sx1, sy1], 34 * s, outline=DGREEN, width=10 * s)
    # hole + flag
    hx = sx1 - 110 * s
    d.ellipse([hx - 26 * s, ground - 8 * s, hx + 26 * s, ground + 8 * s], fill=(20, 30, 20))
    d.line([(hx, ground), (hx, ground - 230 * s)], fill=WHITE, width=6 * s)
    d.polygon([(hx, ground - 230 * s), (hx - 95 * s, ground - 200 * s), (hx, ground - 170 * s)], fill=GOLD)
    # ball
    bx = sx0 + 110 * s
    # shots: club, air fraction (1/(1+roll))
    shots = [('PW', 2, (255, 255, 255)), ('9i', 3, (255, 212, 59)), ('8i', 4, (255, 150, 60)), ('7i', 5, (240, 80, 80))]
    total = hx - bx
    peaks = {'PW': 200, '9i': 150, '8i': 112, '7i': 82}
    for name, roll, col in shots:
        land = bx + total / (1 + roll)
        peak = peaks[name] * s
        prev = None
        for k in range(0, 61):
            t = k / 60
            x = bx + (land - bx) * t
            y = ground - 16 * s - 4 * peak * t * (1 - t)
            if prev and k % 2 == 0:
                d.line([prev, (x, y)], fill=col, width=7 * s)
            prev = (x, y)
        d.ellipse([land - 12 * s, ground - 12 * s, land + 12 * s, ground + 12 * s], fill=col, outline=DGREEN, width=3 * s)
    # roll arrows under the ground, one row per club
    for i, (name, roll, col) in enumerate(shots):
        land = bx + total / (1 + roll)
        yy = ground + 42 * s + i * 40 * s
        d.line([(land, yy), (hx - 34 * s, yy)], fill=col, width=7 * s)
        d.polygon([(hx - 34 * s, yy - 12 * s), (hx - 8 * s, yy), (hx - 34 * s, yy + 12 * s)], fill=col)
        d.ellipse([land - 9 * s, yy - 9 * s, land + 9 * s, yy + 9 * s], fill=col)
        for xx in range(int(sx0 + 95 * s), int(land - 14 * s), 16 * s):
            d.line([(xx, yy), (xx + 7 * s, yy)], fill=col, width=3 * s)
        d.text((sx0 + 80 * s, yy), name, font=font('black', 30 * s), fill=col, anchor='rm', stroke_width=4 * s, stroke_fill=DGREEN)
    d.text((hx + 60 * s, ground + 93 * s), 'ROLL', font=font('black', 24 * s), fill=DGREEN, anchor='mm') if False else None
    d.text((bx + 140 * s, sy0 + 40 * s), 'AIR', font=font('black', 26 * s), fill=DGREEN, anchor='mm')
    d.ellipse([bx - 17 * s, ground - 34 * s, bx + 17 * s, ground], fill=WHITE, outline=(170, 170, 160), width=2 * s)
    outside = Image.new('L', (w, h), 255)
    ImageDraw.Draw(outside).rounded_rectangle([sx0, sy0, sx1, sy1], 34 * s, fill=0)
    img.paste(DGREEN, (0, 0, w, h), outside)
    ImageDraw.Draw(img).rounded_rectangle([sx0, sy0, sx1, sy1], 34 * s, outline=(30, 70, 40), width=4 * s)
    img = img.resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(img)
    pill(d, W / 2, 75, 'QUICK TIP', font('black', 32), GOLD, DGREEN, padx=28, h=62)
    d.text((W / 2, 170), 'WHICH CLUB DO I CHIP WITH?', font=font('anton', 84), fill=WHITE, anchor='mm')
    # formula
    d.rounded_rectangle([50, 790, W - 50, 900], 26, fill=GOLD)
    d.text((W / 2, 845), 'LESS LOFT = LESS AIR, MORE ROLL', font=font('anton', 62), fill=DGREEN, anchor='mm')
    # table
    cols = [('PW', '2x'), ('9 IRON', '3x'), ('8 IRON', '4x'), ('7 IRON', '5x')]
    cw = (W - 100 - 3 * 20) / 4
    for i, (c, r) in enumerate(cols):
        x0 = 50 + i * (cw + 20)
        d.rounded_rectangle([x0, 930, x0 + cw, 1110], 22, fill=CREAM)
        d.text((x0 + cw / 2, 975), c, font=font('black', 34), fill=GREEN, anchor='mm')
        d.text((x0 + cw / 2, 1040), r, font=font('anton', 64), fill=INK, anchor='mm')
        d.text((x0 + cw / 2, 1090), 'rolls this much', font=font('reg', 22), fill=SOFT, anchor='mm')
    steps = 'Land it just onto the green. A long way to roll? Grab less loft. Same easy stroke with every club.'
    f, lines, lh = fit(d, steps, 'semi', W - 140, 110, 34, spacing=1.28)
    draw_lines(d, lines, f, lh, 70, 1135, WHITE, align='center', width=W - 140)
    d.text((70, H - 48), "Roll is compared to how far it flies. A guide, not gospel.", font=font('reg', 23), fill=(170, 190, 175), anchor='lm')
    save(img, key)




# ---------- generic templates for the daily batch ----------

def news_card(key, bg, kicker, headline, body, source, cy=0.45, highlight=None):
    """Fore the Laughs style: full photo, dark bottom, yellow caps headline, white detail paragraph.
    highlight: optional phrase from body drawn in yellow."""
    img = shade(photo(bg, None, cy), top=70, bottom=420, mid=25)
    d = ImageDraw.Draw(img)
    kf = font('black', 30)
    pill(d, 70 + d.textlength(kicker, font=kf) / 2 + 26, 70, kicker, kf, GOLD, DGREEN, padx=26, h=58)
    fb, lb, hb = fit(d, body, 'semi', W - 140, 330, 44, spacing=1.3)
    body_h = len(lb) * hb
    fh, lh_, hh = fit(d, headline.upper(), 'anton', W - 140, 240, 92, spacing=1.04)
    head_h = len(lh_) * hh
    y = H - 90 - body_h - 26 - head_h
    # darken behind the text block so the yellow headline reads on bright photos
    y0 = int(max(0, y - 220))
    ramp = gradient(W, H - y0, 0, 225, (0, 0, 0), 0.0)
    solid_from = int(min(H - y0, 200))
    img = img.convert('RGBA')
    img.alpha_composite(ramp, (0, y0))
    img.alpha_composite(Image.new('RGBA', (W, H - y0 - solid_from), (0, 0, 0, 150)), (0, y0 + solid_from))
    img = img.convert('RGB')
    d = ImageDraw.Draw(img)
    y = draw_lines(d, lh_, fh, hh, 70, y, YELLOW, width=W - 140)
    y += 26
    for i, line in enumerate(lb):
        x = 70
        if highlight and highlight in line:
            a, b2 = line.split(highlight, 1)
            d.text((x, y + i * hb), a, font=fb, fill=WHITE); x += d.textlength(a, font=fb)
            d.text((x, y + i * hb), highlight, font=fb, fill=YELLOW); x += d.textlength(highlight, font=fb)
            d.text((x, y + i * hb), b2, font=fb, fill=WHITE)
        else:
            d.text((x, y + i * hb), line, font=fb, fill=WHITE)
    d.text((70, H - 48), 'Source: ' + source, font=font('reg', 24), fill=(190, 200, 190), anchor='lm')
    save(img, key)


def tip_steps(key, title, steps, bg, note='', cy=0.5, kicker='QUICK TIP'):
    """Photo on top, title, up to 3 numbered steps in cream cards. Keep each step under ~12 words."""
    img = Image.new('RGB', (W, H), DGREEN)
    top = photo(bg, None, cy).crop((0, 0, W, 560))
    img.paste(top, (0, 0))
    img = shade(img, top=0, bottom=0, mid=0)
    g = gradient(W, 560, 0, 240, DGREEN, 0.35)
    img = img.convert('RGBA'); img.alpha_composite(g, (0, 0)); img = img.convert('RGB')
    d = ImageDraw.Draw(img)
    pill(d, W / 2, 70, kicker, font('black', 32), GOLD, DGREEN, padx=28, h=62)
    f, lines, lh = fit(d, title.upper(), 'anton', W - 120, 200, 96, spacing=1.04)
    y = draw_lines(d, lines, f, lh, 60, 540 - len(lines) * lh, WHITE, align='center', width=W - 120)
    y = 580
    for i, s in enumerate(steps[:3]):
        d.rounded_rectangle([50, y, W - 50, y + 170], 26, fill=CREAM)
        d.ellipse([80, y + 40, 170, y + 130], fill=GOLD)
        d.text((125, y + 85), str(i + 1), font=font('anton', 60), fill=DGREEN, anchor='mm')
        fs, ls, hs = fit(d, s, 'bold', W - 330, 130, 42, spacing=1.2)
        draw_lines(d, ls, fs, hs, 200, y + 85 - len(ls) * hs / 2, INK, width=W - 330)
        y += 190
    if note:
        d.text((70, H - 48), note, font=font('reg', 23), fill=(170, 190, 175), anchor='lm')
    save(img, key)


def settle_this(key, bg, question, a='GIMME', b='PUTT IT', cy=0.4):
    debate2(key, bg, None, question, a, b, cy)


def one_liner(key, bg, text, cy=0.45):
    meme(key, bg, None, text, cy)


def ball_deals(key, rows, note, bg='ai4_t_tee.jpg', title='BALL DEALS', sub='GOLF DEALS THIS WEEK'):
    """rows: [(product, deal, per_unit, detail)], max 3. per_unit is e.g. '$1.28' (shown with 'a ball')."""
    deals2(key, title, sub, rows, note, bg, None)


def question_card(key, bg, question, cy=0.5, kicker='ANSWER IN THE COMMENTS'):
    """Big comment-bait question over a blurred, darkened golf photo (Fore the Laughs' black text post, with a better background)."""
    base = photo(bg, None, cy).filter(ImageFilter.GaussianBlur(14))
    img = shade(base, top=60, bottom=60, mid=120)
    # smooth radial vignette
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
    a = (np.clip(r, 0, 1.4) / 1.4) ** 2 * 200
    lay = np.zeros((H, W, 4), np.uint8); lay[..., 3] = a.astype(np.uint8)
    img = Image.alpha_composite(img.convert('RGBA'), Image.fromarray(lay, 'RGBA')).convert('RGB')
    d = ImageDraw.Draw(img)
    f, lines, lh = fit(d, question, 'black', W - 180, 620, 112, spacing=1.12)
    top = (H - len(lines) * lh) / 2 - 30
    draw_lines(d, lines, f, lh, 90, top, WHITE, align='center', width=W - 180)
    kf = font('black', 30)
    pill(d, W / 2, top + len(lines) * lh + 90, kicker, kf, GOLD, DGREEN, padx=28, h=62)
    save(img, key)


def talk_card(key, bg, big, headline, detail, source, handle=None, cy=0.5, kicker='THE TALK OF GOLF'):
    """The day's most talked-about golf fact as our own card (no screenshots of other people's posts).
    big: the number or short phrase everyone's talking about (e.g. '$155,000'). handle: '@account' if an X post broke it."""
    img = shade(photo(bg, None, cy).filter(ImageFilter.GaussianBlur(3)), top=120, bottom=200, mid=110)
    d = ImageDraw.Draw(img)
    pill(d, W / 2, 150, kicker, font('black', 32), GOLD, DGREEN, padx=30, h=64)
    fbig = font('anton', 260)
    while d.textlength(big, font=fbig) > W - 120 and fbig.size > 120:
        fbig = font('anton', fbig.size - 10)
    d.text((W / 2, 390), big, font=fbig, fill=YELLOW, anchor='mm')
    fh, lh_, hh = fit(d, headline, 'black', W - 160, 330, 66, spacing=1.15)
    y = draw_lines(d, lh_, fh, hh, 80, 590, WHITE, align='center', width=W - 160)
    fd, ld, hd = fit(d, detail, 'semi', W - 200, 260, 38, spacing=1.3)
    draw_lines(d, ld, fd, hd, 100, y + 40, CREAM, align='center', width=W - 200)
    credit = ('via ' + handle + ' on X  |  ' if handle else '') + 'Source: ' + source
    d.text((W / 2, H - 70), credit, font=font('reg', 25), fill=(200, 210, 200), anchor='mm')
    save(img, key)


# ---------- news card v2 (Dec 10): readable, digestible ----------

def _wrap_fit(d, text, fname, maxw, maxh, start, minsize=24, spacing=1.15):
    return fit(d, text, fname, maxw, maxh, start, minsize=minsize, spacing=spacing)


def news_split(key, bg, kicker, headline, points, source, cy=0.5, stat=None, stat_label=None):
    """Photo on top, solid dark panel below. White headline, up to 3 short bullet points.
    stat: optional big number shown in a gold badge over the photo (e.g. '$2B')."""
    PH = 600
    img = Image.new('RGB', (W, H), (16, 32, 22))
    top = photo(bg, None, cy).crop((0, int((H - PH) * 0.45), W, int((H - PH) * 0.45) + PH))
    img.paste(top, (0, 0))
    # fade photo into panel
    g = Image.new('RGBA', (W, 160))
    gd = ImageDraw.Draw(g)
    for i in range(160):
        gd.line([(0, i), (W, i)], fill=(16, 32, 22, int(255 * (i / 160) ** 1.4)))
    img = img.convert('RGBA'); img.alpha_composite(g, (0, PH - 160)); img = img.convert('RGB')
    d = ImageDraw.Draw(img)
    kf = font('black', 30)
    pill(d, 60 + d.textlength(kicker, font=kf) / 2 + 26, 64, kicker, kf, GOLD, DGREEN, padx=26, h=58)
    if stat:
        sf = font('anton', 120)
        tw = d.textlength(stat, font=sf)
        bx1 = W - 60; bx0 = bx1 - tw - 70
        d.rounded_rectangle([bx0, 380, bx1, 540], 28, fill=GOLD)
        d.text(((bx0 + bx1) / 2, 450), stat, font=sf, fill=DGREEN, anchor='mm')
        if stat_label:
            d.text(((bx0 + bx1) / 2, 520), stat_label.upper(), font=font('black', 22), fill=DGREEN, anchor='mm')
    fh, lh_, hh = fit(d, headline, 'anton', W - 120, 250, 86, spacing=1.06)
    y = draw_lines(d, lh_, fh, hh, 60, PH - 10, WHITE, width=W - 120)
    y += 38
    d.rectangle([60, y, 140, y + 8], fill=GOLD)
    y += 36
    fb = font('semi', 38)
    for p in points[:3]:
        f2, l2, h2 = fit(d, p, 'semi', W - 170, 140, 38, minsize=28, spacing=1.25)
        d.ellipse([64, y + h2 / 2 - 9, 82, y + h2 / 2 + 9], fill=GOLD)
        y = draw_lines(d, l2, f2, h2, 104, y, (236, 240, 232), width=W - 170) + 18
    d.text((60, H - 48), 'Source: ' + source, font=font('reg', 24), fill=(160, 180, 165), anchor='lm')
    save(img, key)


def news_paper(key, kicker, headline, points, source, stat=None, stat_label=None):
    """No photo: cream 'front page' card. Dark green headline, numbered takeaways. Max readability."""
    img = Image.new('RGB', (W, H), CREAM)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 150], fill=DGREEN)
    d.text((60, 75), kicker, font=font('black', 38), fill=GOLD, anchor='lm')
    y = 200
    if stat:
        d.text((60, y), stat, font=font('anton', 190), fill=GREEN, anchor='la')
        sw = d.textlength(stat, font=font('anton', 190))
        if stat_label:
            fl, ll, hl = fit(d, stat_label, 'bold', W - 120 - sw - 30, 160, 36, spacing=1.2)
            draw_lines(d, ll, fl, hl, 60 + sw + 30, y + 95 - len(ll) * hl / 2, SOFT, width=W - 120 - sw - 30)
        y += 230
    fh, lh_, hh = fit(d, headline, 'anton', W - 120, 280, 92, spacing=1.06)
    y = draw_lines(d, lh_, fh, hh, 60, y, INK, width=W - 120) + 30
    d.line([(60, y), (W - 60, y)], fill=(210, 200, 175), width=3)
    y += 34
    for i, p in enumerate(points[:3]):
        d.ellipse([60, y, 112, y + 52], fill=GREEN)
        d.text((86, y + 26), str(i + 1), font=font('anton', 34), fill=WHITE, anchor='mm')
        f2, l2, h2 = fit(d, p, 'semi', W - 200, 160, 42, minsize=28, spacing=1.25)
        y = draw_lines(d, l2, f2, h2, 134, y + 4, INK, width=W - 200) + 40
    d.text((60, H - 48), 'Source: ' + source, font=font('reg', 24), fill=SOFT, anchor='lm')
    save(img, key, dark=False)


# Comparison posts (Dec 23)
from mm_compare import compare_h2h, pick_one  # noqa: E402
