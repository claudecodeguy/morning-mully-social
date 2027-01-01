"""Photographic comparison cards with a centered, square-safe content area.

Feed exports are 1080x1350. Comparison videos use the dedicated no-zoom
1080x1920 renderer; names, votes and faces stay clear of social app controls.
"""
from PIL import Image, ImageDraw
from mm_base import *
import comparison_assets as assets

NAVY = (13, 36, 27)
BLUE = (24, 119, 242)
RED = (224, 54, 82)
SAFE = (96, 180, 984, 1180)
LAST_BOUNDS = []


def text(draw, value, box, style='black', size=40, color=WHITE, align='center', minimum=18):
    """Fit every line, and fail instead of silently drawing outside its box."""
    value = str(value)
    x0, y0, x1, y1 = box
    for sz in range(size, minimum - 1, -1):
        f = font(style, sz)
        lines = wrap(draw, value, f, x1-x0)
        heights = [draw.textbbox((0, 0), line, font=f, anchor='lt')[3] for line in lines]
        height = sum(heights) + max(0, len(lines)-1)*int(sz*.22)
        if height <= y1-y0 and all(draw.textlength(line, font=f) <= x1-x0 for line in lines):
            break
    else:
        raise ValueError('Comparison text does not fit: ' + value)
    y = y0 + (y1-y0-height)/2
    for line, height in zip(lines, heights):
        width = draw.textlength(line, font=f)
        x = x0 + ((x1-x0-width)/2 if align == 'center' else 0)
        draw.text((x, y), line, font=f, fill=color, anchor='lt')
        bounds = draw.textbbox((x, y), line, font=f, anchor='lt')
        if not (SAFE[0] <= bounds[0] <= bounds[2] <= SAFE[2]
                and SAFE[1] <= bounds[1] <= bounds[3] <= SAFE[3]):
            raise ValueError('Comparison content outside the safe area: ' + value)
        LAST_BOUNDS.append((value, bounds))
        y += height + int(sz*.22)


def canvas(bg, cy):
    LAST_BOUNDS.clear()
    img = shade(photo(bg, None, cy), top=30, bottom=20, mid=150)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([70, 150, 1010, 1210], radius=32, fill=NAVY, outline=GOLD, width=2)
    return img, draw


def header(draw, title):
    text(draw, title.upper(), (116, 196, 964, 302), style='anton', size=64, minimum=36)
    draw.rounded_rectangle([420, 315, 660, 320], 2, fill=GOLD)


def photos(img, keys, box):
    if not keys:
        raise ValueError('Comparison photo groups cannot be empty')
    x0, y0, x1, y1 = map(int, box)
    tile = Image.new('RGB', (x1-x0, y1-y0), NAVY)
    for i, key in enumerate(keys):
        a = round(i*tile.width/len(keys)); b = round((i+1)*tile.width/len(keys))
        tile.paste(assets.image(key, (b-a, tile.height)), (a, 0))
    mask = Image.new('L', tile.size)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, tile.width-1, tile.height-1], 20, fill=255)
    img.paste(tile, (x0, y0), mask)


def footer(img):
    # Branding stays inside the central square too; full credits travel in captions.
    draw = ImageDraw.Draw(img)
    draw.text((W/2, 1200), 'MORNING MULLY', font=font('black', 23), fill=GOLD, anchor='mm')
    draw.text((W/2, 1270), 'Photo credits and licenses in caption.', font=font('reg', 18), fill=CREAM, anchor='mm')


def save(img, key):
    import mm_cards
    footer(img)
    img.save(mm_cards.OUT2 + key + '.png')


def _num(value):
    try:
        return float(str(value).replace(',', '').replace('$', '').split()[0])
    except (ValueError, IndexError):
        return None


def stat_rows(left, right):
    """Show four useful comparisons at readable phone sizes; retain full bank data."""
    pairs = list(zip(left['stats'], right['stats']))
    priority = ['Major titles', 'PGA Tour wins', 'The Open', 'Masters', 'U.S. Open',
                'PGA Championship', 'European Tour wins', 'Weeks at world No. 1']
    ranked = sorted(range(len(pairs)), key=lambda i: (
        pairs[i][0][1] == pairs[i][1][1],
        priority.index(pairs[i][0][0]) if pairs[i][0][0] in priority else len(priority)))
    selected = set(ranked[:4])
    return [pair for i, pair in enumerate(pairs) if i in selected]


def compare_h2h(key, title, left, right, bg='ai4_t_trophy.jpg', source='', cta='reactions',
                cy=.5, higher_is_better=True):
    if [s[0] for s in left['stats']] != [s[0] for s in right['stats']]:
        raise ValueError('Comparison stat rows must match')
    n = len(left['stats'])
    if not 3 <= n <= 7:
        raise ValueError('Comparisons need 3 to 7 matching stats')
    img, draw = canvas(bg, cy)
    header(draw, title)
    for side, box in [(left, (108, 340, 526, 588)), (right, (554, 340, 972, 588))]:
        photos(img, [side.get('photo') or assets.player_key(side['name'])], box)
        x0, _, x1, _ = box
        text(draw, side['name'], (x0, 602, x1, 648), style='anton', size=44, color=WHITE, minimum=25)
        text(draw, side.get('fact', ''), (x0+10, 657, x1-10, 709), style='semi', size=24, color=CREAM)
    top, rh = 734, 72
    for i, ((label, a), (_, b)) in enumerate(stat_rows(left, right)):
        y = top+i*rh
        draw.rounded_rectangle([108, y, 972, y+rh-3], 8, fill=(242, 237, 220) if i%2 == 0 else (221, 230, 219))
        av, bv = _num(a), _num(b)
        win_a = av is not None and bv is not None and av != bv and ((av>bv) == higher_is_better)
        win_b = av is not None and bv is not None and av != bv and not win_a
        for val, box, win in [(a, (128, y+3, 330, y+rh-6), win_a), (b, (750, y+3, 952, y+rh-6), win_b)]:
            if win:
                draw.rounded_rectangle([box[0]+36, y+2, box[2]-36, y+rh-5], 8, fill=GOLD)
            text(draw, val, box, style='anton', size=48, color=NAVY)
        text(draw, label.upper(), (340, y+4, 740, y+rh-7), style='black', size=33, color=NAVY)
    if source:
        text(draw, 'Source: '+source, (124, 1047, 956, 1082), style='reg', size=21, color=CREAM, minimum=17)
    for side, x0, x1, action, col in [(left,108,526,'LIKE',BLUE),(right,554,972,'HEART',RED)]:
        draw.rounded_rectangle([x0, 1100, x1, 1172], 22, fill=col if cta == 'reactions' else GOLD)
        label = f"{action} FOR {side['vote']}" if cta == 'reactions' else f"COMMENT {side['vote']}"
        text(draw, label, (x0+14, 1110, x1-14, 1162), size=31,
             color=WHITE if cta == 'reactions' else NAVY)
    save(img, key)


def pick_one(key, title, options, bg='ai4_t_fairway.jpg', cta='reactions', sub=None, cy=.5,
             option_images=None):
    n = len(options)
    if not 2 <= n <= 4:
        raise ValueError('Choice cards need 2 to 4 options')
    img, draw = canvas(bg, cy)
    header(draw, title)
    groups = assets.groups('pick_one', dict(options=options, option_images=option_images, bg=bg))
    labels = ['LIKE', 'HEART', 'COMMENT']
    colors = [BLUE, RED, GREEN]
    top, gap = 346, 22
    rh = int((1080-top-(n-1)*gap)/n)
    for i, option in enumerate(options):
        y = top+i*(rh+gap)
        draw.rounded_rectangle([108, y, 972, y+rh], 22, fill=(239, 235, 220))
        photo_w = 378 if n == 2 else 290
        photos(img, groups[i], (108, y, 108+photo_w, y+rh))
        tx = 108+photo_w+22
        vote = (labels[i] if n <= 3 else str(i+1)) if cta == 'reactions' else 'COMMENT '+str(i+1)
        col = colors[i] if cta == 'reactions' and n <= 3 else GOLD
        draw.rounded_rectangle([tx, y+20, 948, y+70], 16, fill=col)
        text(draw, vote, (tx+8, y+26, 940, y+64), size=26,
             color=NAVY if col == GOLD else WHITE)
        text(draw, option, (tx, y+92, 948, y+rh-18), size=42 if n==2 else 34,
             color=NAVY, minimum=24)
    foot = 'REACT TO PICK YOUR SIDE' if cta == 'reactions' and n <= 3 else 'COMMENT YOUR NUMBER'
    text(draw, foot, (128, 1110, 952, 1168), size=31, color=GOLD)
    save(img, key)
