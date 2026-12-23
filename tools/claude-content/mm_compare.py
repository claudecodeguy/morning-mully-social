"""Comparison posts (Dec 23): head-to-head career stats and "pick one" polls, 1080x1350.

No player photos (we never use real people's photos or AI likenesses). Names, stats and a golf photo
background carry the card. Two call-to-action styles:
  cta="reactions"  Facebook: LIKE for one, HEART for the other (third option: COMMENT)
  cta="comment"    Instagram and YouTube: "Comment FALDO or SEVE" (no heart reaction there)
"""
import math, io
import cairocffi as cairo
from mm_base import *


def save(img, key, dark=True):
    import mm_cards
    mark(img, dark).save(mm_cards.OUT2 + key + '.png')

NAVY = (16, 38, 28)
BLUE = (24, 119, 242)
RED = (243, 66, 94)
GREYC = (88, 96, 92)
ROW_A = (255, 255, 255)
ROW_B = (233, 238, 234)


def icon(kind, size):
    """Round reaction icon drawn with cairo: like (blue thumb), heart (red), comment (dark speech bubble)."""
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    c = cairo.Context(s)
    k = size / 100.0
    c.scale(k, k)
    bg = {'like': BLUE, 'heart': RED, 'comment': GREYC}[kind]
    c.arc(50, 50, 48, 0, 2 * math.pi); c.set_source_rgb(*[v / 255 for v in bg]); c.fill()
    c.arc(50, 50, 48, 0, 2 * math.pi); c.set_source_rgb(1, 1, 1); c.set_line_width(4); c.stroke()
    c.set_source_rgb(1, 1, 1)
    if kind == 'like':
        c.rectangle(22, 47, 13, 30); c.fill()                       # cuff
        c.new_sub_path()
        c.move_to(39, 47); c.line_to(49, 24); c.curve_to(52, 17, 61, 19, 60, 27)
        c.line_to(57, 41); c.line_to(73, 41)
        c.curve_to(81, 41, 82, 50, 77, 52); c.curve_to(82, 55, 80, 62, 75, 63)
        c.curve_to(79, 66, 77, 72, 72, 73); c.curve_to(75, 77, 72, 81, 67, 81)
        c.line_to(45, 81); c.curve_to(41, 81, 39, 79, 39, 76); c.close_path(); c.fill()
    elif kind == 'heart':
        c.move_to(50, 78)
        c.curve_to(20, 58, 18, 38, 30, 30); c.curve_to(40, 23, 48, 29, 50, 36)
        c.curve_to(52, 29, 60, 23, 70, 30); c.curve_to(82, 38, 80, 58, 50, 78); c.close_path(); c.fill()
    else:
        c.new_sub_path()
        c.move_to(28, 30); c.line_to(72, 30); c.curve_to(78, 30, 80, 33, 80, 38); c.line_to(80, 58)
        c.curve_to(80, 63, 78, 66, 72, 66); c.line_to(48, 66); c.line_to(34, 78); c.line_to(36, 66)
        c.line_to(28, 66); c.curve_to(22, 66, 20, 63, 20, 58); c.line_to(20, 38); c.curve_to(20, 33, 22, 30, 28, 30)
        c.close_path(); c.fill()
    buf = io.BytesIO(); s.write_to_png(buf); buf.seek(0)
    return Image.open(buf).convert('RGBA')


def _bg(bg, cy=0.5, blur=10, dark=150):
    base = photo(bg, None, cy).filter(ImageFilter.GaussianBlur(blur))
    return shade(base, top=40, bottom=40, mid=dark)


def _title(d, text, y=95, maxw=W - 80, size=84):
    f = font('anton', size)
    while d.textlength(text, font=f) > maxw and f.size > 48:
        f = font('anton', f.size - 2)
    d.text((W / 2, y), text, font=f, fill=WHITE, anchor='mm', stroke_width=4, stroke_fill=DGREEN)
    tw = d.textlength(text, font=f)
    d.rectangle([W / 2 - tw / 2, y + f.size * 0.62, W / 2 + tw / 2, y + f.size * 0.62 + 6], fill=GOLD)


def _num(v):
    try:
        return float(str(v).replace(',', '').replace('$', '').split()[0])
    except ValueError:
        return None


def compare_h2h(key, title, left, right, bg='ai4_t_trophy.jpg', source='', cta='reactions', cy=0.5,
                higher_is_better=True):
    """Head-to-head career card.
    left/right: {"name": "NICK FALDO", "sub": "England  |  Majors 1987 to 1996",
                 "stats": [["Major titles", "6"], ["Masters", "3"], ...], "fact": "97 weeks at world No. 1",
                 "vote": "FALDO"}
    Both sides must list the same stat labels in the same order (4 to 7 rows). The higher number in each
    row gets a gold chip. source: e.g. "PGA Tour, DP World Tour, Official World Golf Ranking"."""
    assert [s[0] for s in left['stats']] == [s[0] for s in right['stats']], 'stat rows must match'
    n = len(left['stats'])
    assert 3 <= n <= 7
    img = _bg(bg, cy)
    d = ImageDraw.Draw(img)
    _title(d, title)
    colw, gap, x0 = 490, 20, 40
    top = 190
    for side, sx, kind in [(left, x0, 'like'), (right, x0 + colw + gap, 'heart')]:
        other = right if side is left else left
        # name header
        d.rounded_rectangle([sx, top, sx + colw, top + 150], 26, fill=NAVY)
        fn = font('anton', 74)
        while d.textlength(side['name'], font=fn) > colw - 40 and fn.size > 36:
            fn = font('anton', fn.size - 2)
        d.text((sx + colw / 2, top + 62), side['name'], font=fn, fill=WHITE, anchor='mm')
        if side.get('sub'):
            fs = font('semi', 26)
            while d.textlength(side['sub'], font=fs) > colw - 30 and fs.size > 18:
                fs = font('semi', fs.size - 1)
            d.text((sx + colw / 2, top + 118), side['sub'], font=fs, fill=CREAM, anchor='mm')
        # vote pill
        vy = top + 175
        if cta == 'reactions':
            label = ('LIKE FOR ' if kind == 'like' else 'HEART FOR ') + side['vote']
            ic = kind
        else:
            label = 'COMMENT ' + side['vote']
            ic = 'comment'
        d.rounded_rectangle([sx, vy, sx + colw, vy + 78], 39, fill=(255, 255, 255))
        icn = icon(ic, 66)
        img.paste(icn, (int(sx + 8), int(vy + 6)), icn)
        fl = font('black', 34)
        while d.textlength(label, font=fl) > colw - 110 and fl.size > 20:
            fl = font('black', fl.size - 1)
        d.text((sx + 82 + (colw - 92) / 2, vy + 39), label, font=fl, fill=NAVY, anchor='mm')
        # stat table
        ty = vy + 100
        rh = min(96, int(560 / n))
        d.rounded_rectangle([sx, ty, sx + colw, ty + rh * n + 16], 22, fill=ROW_A)
        for i, (lab, val) in enumerate(side['stats']):
            ry = ty + 8 + i * rh
            if i % 2:
                d.rectangle([sx + 8, ry, sx + colw - 8, ry + rh], fill=ROW_B)
            fl2 = font('black', 33)
            while d.textlength(lab.upper(), font=fl2) > colw - 150 and fl2.size > 18:
                fl2 = font('black', fl2.size - 1)
            d.text((sx + 24, ry + rh / 2), lab.upper(), font=fl2, fill=INK, anchor='lm')
            a, b = _num(val), _num(other['stats'][i][1])
            win = a is not None and b is not None and a != b and ((a > b) == higher_is_better)
            fv = font('anton', 58)
            vw = d.textlength(str(val), font=fv)
            if win:
                d.rounded_rectangle([sx + colw - 30 - vw - 22, ry + rh / 2 - 34, sx + colw - 18, ry + rh / 2 + 34], 16, fill=GOLD)
            d.text((sx + colw - 30, ry + rh / 2), str(val), font=fv, fill=NAVY if win else INK, anchor='rm')
        # fact band
        fy = ty + rh * n + 34
        d.rounded_rectangle([sx, fy, sx + colw, fy + 96], 22, fill=NAVY)
        ff, flines, flh = fit(d, side['fact'], 'black', colw - 40, 84, 36, minsize=20, spacing=1.1)
        draw_lines(d, flines, ff, flh, sx + 20, fy + 48 - len(flines) * flh / 2, GOLD, align='center', width=colw - 40)
    if source:
        d.text((W / 2, H - 100), 'Source: ' + source, font=font('med', 24), fill=(225, 230, 225), anchor='mm')
    save(img, key)


def pick_one(key, title, options, bg='ai4_t_fairway.jpg', cta='reactions', sub=None, cy=0.5):
    """"You can only pick one" poll. options: 2 to 4 short strings (under 40 characters).
    cta="reactions": 2 options = LIKE / HEART, 3 = LIKE / HEART / COMMENT, 4 = numbered, comment the number.
    cta="comment": numbered, comment the number."""
    n = len(options)
    assert 2 <= n <= 4
    img = _bg(bg, cy, blur=6, dark=120)
    d = ImageDraw.Draw(img)
    ft, tl, th = fit(d, title.upper(), 'anton', W - 140, 300, 96, minsize=56, spacing=1.05)
    y = draw_lines(d, tl, ft, th, 70, 70, WHITE, align='center', width=W - 140)
    d.rectangle([W / 2 - 160, y + 14, W / 2 + 160, y + 22], fill=GOLD)
    if sub:
        d.text((W / 2, y + 66), sub, font=font('semi', 36), fill=CREAM, anchor='mm')
    use_icons = cta == 'reactions' and n <= 3
    kinds = ['like', 'heart', 'comment']
    area_top = y + (110 if sub else 70)
    area_bot = H - 210
    rh = min(190, (area_bot - area_top) / n - 30)
    block = n * rh + (n - 1) * 30
    start = area_top + (area_bot - area_top - block) / 2
    for i, opt in enumerate(options):
        ry = start + i * (rh + 30)
        d.rounded_rectangle([60, ry, W - 60, ry + rh], int(rh / 2), fill=NAVY, outline=GOLD, width=4)
        if use_icons:
            ic = icon(kinds[i], int(rh - 26))
            img.paste(ic, (73, int(ry + 13)), ic)
        else:
            r = (rh - 26) / 2
            d.ellipse([73, ry + 13, 73 + 2 * r, ry + 13 + 2 * r], fill=GOLD)
            d.text((73 + r, ry + rh / 2), str(i + 1), font=font('anton', int(r * 1.3)), fill=NAVY, anchor='mm')
        fo, ol, oh = fit(d, opt, 'black', W - 60 - (rh + 40) - 90, rh - 30, 56, minsize=28, spacing=1.1)
        draw_lines(d, ol, fo, oh, 60 + rh + 30, ry + rh / 2 - len(ol) * oh / 2, WHITE, align='left')
    if use_icons:
        foot = 'React to vote.' if n == 2 else 'React to vote. Comment for the third.'
    else:
        foot = 'Comment your number.'
    pill(d, W / 2, H - 140, foot.upper(), font('black', 32), GOLD, NAVY, padx=30, h=66)
    save(img, key)
