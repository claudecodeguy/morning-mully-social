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

Videos (Dec 16): a row whose file ends in .mp4 becomes a 1080x1920 video.
  - Any card template with an .mp4 file: the card is rendered, then turned into a short video
    (optional "video": {"dur": 10, "music": "mm_lite_rock.mp3", "start": 12}).
  - "meme_video": args {"caption": "...", "image": "../../cartoons/c001.png" or a photo name}, about 8 seconds.
  - "myth_short": args {"statement", "verdict", "explanation", "bg"}, 9 seconds.
  Music comes from the private repo (see reels/mm_video.py); tracks rotate so none repeats within a day.

Templates: news_card, tip_steps, settle_this, one_liner, ball_deals, question_card, talk_card, news_split, news_paper, compare_h2h and pick_one (see mm_cards.py). Comparisons use real credited photography and a fixed, crop-safe video frame.
A row with template null is written to schedule.csv as-is (use for ADDED placeholders or files you made yourself).
Files go to content/batches/<date>/. Photos used are logged in used.json so they rotate.
"""
import csv, json, os, sys, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import mm_cards as C
import comparison_assets

BANNED = ['—', '–', 'game-changer', 'elevate', 'unlock', 'unleash', 'level up', 'delve', 'seamless',
          'robust', 'curated', 'journey', 'next-level', 'must-have', 'epic', 'insane', "let's dive in",
          'buckle up', 'without further ado', 'Amado']


def check_text(label, text):
    low = text.lower()
    hits = [b for b in BANNED if b.lower() in low]
    if hits:
        raise SystemExit(f'{label}: banned text {hits}')


MUSIC_LOG = {}


def _music_rotation(date):
    import random
    sys.path.insert(0, os.path.join(HERE, 'reels'))
    import mm_video as V
    t = V.tracks()
    random.Random(date).shuffle(t)
    return V, t


def make_video(V, rot, i, r, out, key, args):
    v = r.get('video') or {}
    tr = rot[i % len(rot)]
    music = v.get('music') or tr['file']
    if 'start' in v:
        start = v['start']
    else:
        x = next((x for x in rot if x['file'] == music), tr)
        start = x['start'] + (hash(key) % 1000) / 1000 * max(0, x['end'] - x['start'] - 15)
    dest = out + r['file']
    tpl = r['template']
    MUSIC_LOG[r['file']] = {'track': music, 'start': round(start, 2), 'mixed_in': V.music_available()}
    if tpl == 'meme_video':
        V.meme_video(dest, args['caption'], args['image'], music, start, args.get('dur', 8.0))
    elif tpl == 'myth_short':
        V.myth_short(dest, args['statement'], args['verdict'], args['explanation'], args['bg'], music, start)
    else:
        png = out + key + '.png'
        render = V.comparison_video if tpl in ('compare_h2h', 'pick_one') else V.card_video
        render(png, dest, float(v.get('dur', 10)), music, start)
        os.remove(png)
    return music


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
    V = rot = None
    nvid = 0
    for r in spec['rows']:
        for field in ('caption', 'first_comment', 'youtube_title'):
            check_text(f"{r['file']} {field}", r.get(field, '') or '')
        tpl = r.get('template')
        if tpl:
            args = dict(r.get('args', {}))
            if tpl in ('compare_h2h', 'pick_one'):
                args['cta'] = 'comment' if r['file'].endswith('.mp4') else 'reactions'
            for k, v in args.items():
                check_text(f"{r['file']} {k}", json.dumps(v))
            key = os.path.splitext(r['file'])[0]
            if tpl not in ('meme_video', 'myth_short'):
                getattr(C, tpl)(key, **args)
            if r['file'].endswith('.mp4'):
                if V is None:
                    V, rot = _music_rotation(date)
                m = make_video(V, rot, nvid, r, out, key, args)
                nvid += 1
                print(r['file'], 'music', m)
            bg = args.get('bg') or args.get('image')
            if bg:
                used.setdefault(bg, []).append(date)
        credits = comparison_assets.credits(tpl, r.get('args', {})) if tpl else ''
        rows.append([r['time'], r['platforms'], r['file'], r['caption'] + credits,
                     r.get('first_comment', ''), r.get('youtube_title', '')])
    with open(out + 'schedule.csv', 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['time_et', 'platforms', 'file', 'caption', 'first_comment', 'youtube_title'])
        w.writerows(rows)
    json.dump(used, open(used_path, 'w'), indent=1, sort_keys=True)
    if MUSIC_LOG:
        json.dump(MUSIC_LOG, open(out + 'music.json', 'w'), indent=1)
    missing = [r[2] for r in rows if not r[3].startswith('ADDED') and not os.path.exists(out + r[2])]
    if missing:
        raise SystemExit(f'missing files: {missing}')
    print('batch written to', out)


if __name__ == '__main__':
    main(sys.argv[1])

