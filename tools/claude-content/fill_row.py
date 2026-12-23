"""Fill one row of an existing batch (used for the morning news card).

Usage:
  python3 tools/claude-content/fill_row.py row.json

row.json:
{"date": "2026-12-11", "time": "09:00", "template": "news_card",
 "args": {"bg": "ai4_t_trophy.jpg", "kicker": "GOLF NEWS  |  DEC 11", "headline": "...", "body": "...",
          "source": "Golf Monthly, Dec. 11, 2026", "highlight": "..."},
 "caption": "...", "first_comment": "", "youtube_title": "... (needed when the file is an .mp4)"}

If the row's file is an .mp4, the card is rendered and turned into a 10 second video (reels/mm_video.py,
music from the private repo). Optional "dur" and "music".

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
    key = os.path.splitext(row[2])[0]
    getattr(C, r['template'])(key, **r['args'])
    if row[2].endswith('.mp4'):
        import random
        sys.path.insert(0, os.path.join(HERE, 'reels'))
        import mm_video as V
        t = [x for x in V.tracks() if x['file'] != r.get('avoid_music')]
        x = random.Random(r['date'] + r['time']).choice(t)
        music = r.get('music') or x['file']
        st = x['start'] + random.random() * max(0, x['end'] - x['start'] - 15)
        V.card_video(out + key + '.png', out + row[2], float(r.get('dur', 10)), music, st)
        mp = out + 'music.json'
        log = json.load(open(mp)) if os.path.exists(mp) else {}
        log[row[2]] = {'track': music, 'start': round(st, 2), 'mixed_in': V.music_available()}
        json.dump(log, open(mp, 'w'), indent=1)
        os.remove(out + key + '.png')
    row[3] = r['caption']
    row[4] = r.get('first_comment', '')
    if r.get('youtube_title'):
        check_text('youtube_title', r['youtube_title'])
        while len(row) < 6:
            row.append('')
        row[5] = r['youtube_title']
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
