"""Morning Mully social cards, 1080x1350 (4:5). One function per post type.
Subtle brand: small sun-on-tee mark + wordmark bottom-right, thin gold strip, Anton + Inter.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mm_lib as lib
from mm_lib import *
from PIL import Image, ImageDraw, ImageFilter

W, H = 1080, 1350
INK = (28, 34, 30)
SOFT = (95, 105, 98)


def photo(name, folder=None, cy=0.5):
    return cover(load(name), W, H, cy=cy).convert('RGB')


def mark(img, dark=True):
    """Subtle brand: small mark bottom-right and a 6px gold strip."""
    d = ImageDraw.Draw(img)
    d.rectangle([0, H - 6, W, H], fill=GOLD)
    brand(img, y=H - 62, dark_bg=dark, size=26)
    return img


def shade(img, top=0, bottom=0, mid=0):
    a = np.zeros((H, W), np.float32)
    y = np.arange(H)
    if top:
        a += (np.clip(1 - y / (H * 0.55), 0, 1) ** 1.3 * top)[:, None]
    if bottom:
        a += (np.clip((y - H * 0.55) / (H * 0.45), 0, 1) ** 1.3 * bottom)[:, None]
    a += mid
    lay = np.zeros((H, W, 4), np.uint8)
    lay[..., 3] = np.clip(a, 0, 235).astype(np.uint8)
    return Image.alpha_composite(img.convert('RGBA'), Image.fromarray(lay, 'RGBA')).convert('RGB')


def pill(d, cx, cy, text, f, fill, color, padx=34, h=74):
    tw = d.textlength(text, font=f)
    d.rounded_rectangle([cx - tw / 2 - padx, cy - h / 2, cx + tw / 2 + padx, cy + h / 2], h // 2, fill=fill)
    d.text((cx, cy), text, font=f, fill=color, anchor='mm')


