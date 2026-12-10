from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps
import numpy as np, os

HERE = os.path.dirname(os.path.abspath(__file__))
AI = os.path.join(HERE, 'assets', 'photos') + os.sep

GREEN = (24, 66, 40)
DGREEN = (14, 40, 24)
CREAM = (243, 234, 210)
GOLD = (201, 162, 39)
WHITE = (255, 255, 255)
BLACK = (15, 15, 15)

_FD = os.path.join(HERE, 'assets', 'fonts')
F = {
    'anton': os.path.join(_FD, 'Anton-Regular.ttf'),
    'bold': os.path.join(_FD, 'Inter-Bold.otf'),
    'black': os.path.join(_FD, 'Inter-Black.otf'),
    'semi': os.path.join(_FD, 'Inter-SemiBold.otf'),
    'reg': os.path.join(_FD, 'Inter-Regular.otf'),
    'med': os.path.join(_FD, 'Inter-Medium.otf'),
}


def font(name, size):
    return ImageFont.truetype(F[name], size)


def load(name):
    im = Image.open(AI + name).convert('RGB')
    a = np.asarray(im).astype(int).sum(axis=2)
    cols = np.where(a.mean(axis=0) > 30)[0]
    rows = np.where(a.mean(axis=1) > 30)[0]
    return im.crop((cols[0] + 2, rows[0] + 2, cols[-1] - 2, rows[-1] - 2))


def cover(im, w, h, cx=0.5, cy=0.5):
    s = max(w / im.width, h / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x = int((im.width - w) * cx)
    y = int((im.height - h) * cy)
    return im.crop((x, y, x + w, y + h))


def wrap(draw, text, fnt, maxw):
    lines = []
    for para in text.split('\n'):
        words, cur = para.split(' '), ''
        for w in words:
            t = (cur + ' ' + w).strip()
            if draw.textlength(t, font=fnt) <= maxw:
                cur = t
            else:
                if cur:
                    lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def fit(draw, text, fname, maxw, maxh, start, minsize=20, spacing=1.15):
    size = start
    while size >= minsize:
        f = font(fname, size)
        lines = wrap(draw, text, f, maxw)
        lh = size * spacing
        if len(lines) * lh <= maxh and all(draw.textlength(l, font=f) <= maxw for l in lines):
            return f, lines, lh
        size -= 2
    f = font(fname, minsize)
    return f, wrap(draw, text, f, maxw), minsize * spacing


def draw_lines(draw, lines, f, lh, x, y, fill, align='left', width=None, stroke=0, stroke_fill=None, shadow=False):
    for i, l in enumerate(lines):
        lx = x
        if align == 'center':
            lx = x + (width - draw.textlength(l, font=f)) / 2
        if shadow:
            draw.text((lx + 3, y + i * lh + 3), l, font=f, fill=(0, 0, 0))
        draw.text((lx, y + i * lh), l, font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    return y + len(lines) * lh


def gradient(w, h, top_alpha=0, bottom_alpha=230, color=(0, 0, 0), start=0.0):
    g = Image.new('L', (1, h))
    for y in range(h):
        t = y / (h - 1)
        if t < start:
            a = top_alpha
        else:
            tt = (t - start) / (1 - start)
            a = int(top_alpha + (bottom_alpha - top_alpha) * tt)
        g.putpixel((0, y), a)
    g = g.resize((w, h))
    layer = Image.new('RGBA', (w, h), color + (0,))
    layer.putalpha(g)
    return layer


def brand(img, x=None, y=None, dark_bg=True, size=30):
    """Small Morning Mully wordmark: sun-on-tee mark + name."""
    d = ImageDraw.Draw(img)
    f = font('black', size)
    text = 'Morning Mully'
    tw = d.textlength(text, font=f)
    mark = int(size * 1.15)
    total = mark + 12 + tw
    if x is None:
        x = img.width - total - 36
    if y is None:
        y = img.height - mark - 34
    col = WHITE if dark_bg else GREEN
    # sun rays + ball on tee
    cx, cy = x + mark / 2, y + mark / 2
    for i in range(9):
        ang = np.pi * (i / 8)
        r1, r2 = mark * 0.36, mark * 0.52
        d.line([(cx - np.cos(ang) * r1, cy - np.sin(ang) * r1 + 2),
                (cx - np.cos(ang) * r2, cy - np.sin(ang) * r2 + 2)], fill=GOLD, width=3)
    r = mark * 0.24
    d.ellipse([cx - r, cy - r + 2, cx + r, cy + r + 2], fill=WHITE, outline=GREEN if not dark_bg else None, width=2)
    d.polygon([(cx - r * 0.7, cy + r + 2), (cx + r * 0.7, cy + r + 2), (cx + 2, cy + mark * 0.5 + 2), (cx - 2, cy + mark * 0.5 + 2)], fill=GOLD)
    d.text((x + mark + 12, y + (mark - size * 1.2) / 2), text, font=f, fill=col)
    return img


def rounded(draw, box, r, fill, outline=None, width=1):
    draw.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)
