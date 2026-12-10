"""Fill one row of an existing batch (used for the morning news card).

Usage:
  python3 tools/claude-content/fill_row.py row.json

row.json:
{"date": "2026-12-11", "time": "09:00", "template": "news_card",
 "args": {"bg": "ai4_t_trophy.jpg", "kicker": "GOLF NEWS  |  DEC 11", "headline": "...", "body": "...",
          "source": "Golf Monthly, Dec. 11, 2026", "highlight": "..."},
 "caption": "...", "first_comment": ""}

Renders the file named in that row's schedule.csv entry and replaces its caption.
"""
import csv, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mm_cards as C
from build_batch import REPO, check_text


def main(path):
    r = json.load(open(path))
    out = os.path.join(REPO, 'content', 'batches', r['date']) + os.sep
    rows = list(csv.reader(open(out + 'schedule.csv')))
    header, body = rows[0], rows[1:]
    idx = [i for i, row in enumerate(body) if row[0] == r['time']]
    if not idx:
        raise SystemExit('no row at ' + r['time'])
    row = body[idx[0]]
    if not row[3].startswith('ADDED'):
        raise SystemExit('row already filled; nothing to do')
    check_text('caption', r['caption'])
    check_text('args', json.dumps(r['args']))
    C.OUT2 = out
    getattr(C, r['template'])(os.path.splitext(row[2])[0], **r['args'])
    row[3] = r['caption']
    row[4] = r.get('first_comment', '')
    used_path = os.path.join(HERE, 'used.json')
    used = json.load(open(used_path)) if os.path.exists(used_path) else {}
    if r['args'].get('bg'):
        used.setdefault(r['args']['bg'], []).append(r['date'])
        json.dump(used, open(used_path, 'w'), indent=1, sort_keys=True)
    with open(out + 'schedule.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(body)
    print('filled', row[2])


if __name__ == '__main__':
    main(sys.argv[1])
