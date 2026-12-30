"""Decide whether a newsletter run needs browser rendering or only delivery."""
import json
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('America/Toronto')


def needs_renderer(root, now):
    day = now.astimezone(TZ).date().isoformat()
    path = root / 'data' / f'newsletter-{day}-publication.json'
    try:
        history = json.loads(path.read_text())
        carousel = history.get('carousel') or {}
        urls = carousel.get('image_urls') or []
        ready = (history.get('issue_date') == day and isinstance(carousel.get('slides'), dict)
                 and bool(carousel['slides']) and isinstance(urls, list) and len(urls) == 6
                 and all(isinstance(url, str) and url.startswith('https://') for url in urls)
                 and len(set(urls)) == 6)
        return not ready
    except (OSError, ValueError, AttributeError, TypeError):
        return True


if __name__ == '__main__':
    clock = os.environ.get('PREVIEW_NOW')
    now = datetime.fromisoformat(clock) if clock else datetime.now(TZ)
    print('needed=' + str(needs_renderer(ROOT, now)).lower())
