"""Render a Morning Mully daily batch from a spec file.

Usage:
  python3 tools/claude-content/build_batch.py spec.json

spec.json:
{
  "date": "2026-12-11",
  "rows": [
    {"time": "07:00", "platforms": "Facebook, Instagram", "file": "0700_quick_tip.png",
     "template": "tip_steps", "args": {"title": "...", "steps": ["...", "...", "..."], "bg": "ai2_r_potbunker.jpg", "note": "..."},
     "caption": "...", "first_comment": "", "youtube_title": ""},
    {"time": "09:00", "platforms": "Facebook", "file": "0900_news_card.png", "template": null,
     "caption": "ADDED IN THE MORNING FROM THAT DAY'S NEWS", "first_comment": ""}
  ]
}

Templates: news_card, tip_steps, settle_this, one_liner, ball_deals, question_card, talk_card, news_split, news_paper (see mm_cards.py).
A row with template null is written to schedule.csv as-is (use for ADDED placeholders or files you made yourself).
Files go to content/batches/<date>/. Photos used are logged in used.json so they rotate.
"""
import csv, json, os, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import mm_cards as C

BANNED = ['—', '–', 'game-changer', 'elevate', 'unlock', 'unleash', 'level up', 'delve', 'seamless',
          'robust', 'curated', 'journey', 'next-level', 'must-have', 'epic', 'insane', "let's dive in",
          'buckle up', 'without further ado', 'Amado']


def check_text(label, text):
    low = text.lower()
    hits = [b for b in BANNED if b.lower() in low]
    if hits:
        raise SystemExit(f'{label}: banned text {hits}')


def main(spec_path):
    spec = json.load(open(spec_path))
    date = spec['date']
    datetime.date.fromisoformat(date)
    out = os.path.join(REPO, 'content', 'batches', date) + os.sep
    os.makedirs(out, exist_ok=True)
    C.OUT2 = out
    used_path = os.path.join(HERE, 'used.json')
    used = json.load(open(used_path)) if os.path.exists(used_path) else {}
    rows = []
    for r in spec['rows']:
        for field in ('caption', 'first_comment', 'youtube_title'):
            check_text(f"{r['file']} {field}", r.get(field, '') or '')
        tpl = r.get('template')
        if tpl:
            args = dict(r.get('args', {}))
            for k, v in args.items():
                check_text(f"{r['file']} {k}", json.dumps(v))
            key = os.path.splitext(r['file'])[0]
            getattr(C, tpl)(key, **args)
            bg = args.get('bg')
            if bg:
                used.setdefault(bg, []).append(date)
        rows.append([r['time'], r['platforms'], r['file'], r['caption'], r.get('first_comment', ''), r.get('youtube_title', '')])
    with open(out + 'schedule.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['time_et', 'platforms', 'file', 'caption', 'first_comment', 'youtube_title'])
        w.writerows(rows)
    json.dump(used, open(used_path, 'w'), indent=1, sort_keys=True)
    missing = [r[2] for r in rows if not r[3].startswith('ADDED') and not os.path.exists(out + r[2])]
    if missing:
        raise SystemExit(f'missing files: {missing}')
    print('batch written to', out)


if __name__ == '__main__':
    main(sys.argv[1])
