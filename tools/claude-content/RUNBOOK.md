# Claude daily content runbook

Claude makes Morning Mully's daily image posts here and pushes them to `content/batches/YYYY-MM-DD/` on `main`. GitHub Actions schedules them in Buffer (see `automation/BATCH_PUBLISHING.md`). Claude never creates Buffer posts itself.

Two Claude scheduled tasks run this (on Mike's Claude account, using its GitHub access):
- **Evening run (about 8:40pm ET):** builds the next day's batch.
- **Morning run (about 7:20am ET):** adds that day's news card.

## Daily batch (all times ET)

| Time | Platforms | File | Template |
|---|---|---|---|
| 07:00 | Facebook, Instagram | 0700_quick_tip.png | tip_steps |
| 09:00 | Facebook | 0900_news_card.png | news_split (morning run) |
| 11:30 | Facebook | 1130_one_liner.png | one_liner |
| 13:00 | Facebook, Instagram | 1300_settle_this.png | settle_this |
| 16:00 | Facebook | 1600_golf_deals.png | ball_deals |
| 18:00 | Facebook | 1800_talk_of_golf.png | talk_card |
| 20:00 | Facebook, Instagram | 2000_question.png | question_card |
| 21:00 | Facebook Reel, Instagram Reel, YouTube Short | 2100_rule_or_myth_reel.mp4 | from reels_ready/ |

Rule or myth reel (21:00, every day; moved from 19:00 on Dec 11 because the existing video schedule already posts at 10:00/12:00 and 19:00): take the first entry in `reels_ready/queue.json`, copy its file into the batch as `2100_rule_or_myth_reel.mp4` (row with `"template": null`, the entry's caption and `youtube_title`), then `git rm` that reel file and remove its entry from queue.json in the same commit. If the queue is empty, leave the 21:00 row out and say so in the summary. Then refill the queue (next section).

Newsletter link as the first comment on 2 of the 5 posts (the tip and the deals): `Free golf newsletter, 3 mornings a week: https://greenfeetracker.com/newsletter`

## Making new reels (every evening run, after taking tomorrow's reel)

Keep at least 5 reels in `reels_ready/queue.json`. If fewer than 5 are left, make new ones until there are 5 (usually 1 a night).

1. Clone the private music repo next to this one: add_repo owner `claudecodeguy`, repo `morning-mully-private`, access `read`, then clone it. The tracks are in its `music/` folder. Never copy them into this repo (`tools/claude-content/.gitignore` blocks audio files; don't work around it).
2. Pick 3 rules statements golfers commonly get wrong or argue about, at least one RULE and one MYTH, with a mix of situations (tee, fairway, bunker, green, penalty areas, lost ball, equipment). Check `reels/rules_used.json`: never reuse a statement or the same point of a rule that is already there.
3. Verify each one on randa.org (the R&A Rules of Golf) or usga.org in this run, reading the actual rule page. If a page doesn't clearly confirm it, drop it and pick another. Skip anything that depends on a local rule unless the point is that it needs one.
4. Write a spec like `reels/example_spec.json`:
   - Statement: plain words, written the way a golfer would say it, 80 characters or fewer.
   - Verdict: `RULE` (true) or `MYTH` (false).
   - Explanation: one or two short sentences, 95 characters or fewer, ending with the rule number ("Rule 16.3.").
   - `bgs`: 3 photos from `assets/photos` that fit each statement (prefer the `ai2_r_`, `ai2_rule_`, `ai_rule_` and `ai3_pov_` ones), no repeats within a reel and not the same 3 as the last reel.
   - `music`: rotate `mully_lofi.mp3` (start 10), `mully_acoustic.mp3` (start 25) and `mully_funk.mp3` (start 55) so two reels in a row don't share a track.
5. Render: `python3 reels/mm_reel.py SPEC.json reels_ready/reel_NNN.mp4 --music-dir ../../../morning-mully-private/music --stills` (NNN is one higher than the highest number ever used; check `rules_used.json` and the queue). It takes about a minute. The video must be 32.6 seconds with an audio stream (check with ffprobe).
6. Open the 4 `_still` JPGs and check that no text overflows, is cut off or is hard to read. Fix the wording and render again if needed. Delete the stills before committing.
7. Append the reel to `reels_ready/queue.json` with `file`, `caption` (VOICE.md rules; ask people to keep score and drop their number in the comments), `youtube_title` (under 70 characters, "Rule or Myth?" plus the topics) and `rules` (rule numbers and what was checked). Append the 3 statements to `reels/rules_used.json`.
8. Commit the new mp4, queue.json and rules_used.json with the batch. Never commit the spec, stills or any audio.

## Rules for every post
- Every fact, price, date and rule comes from a page read during that run. Prefer the original source (retailer's own page, USGA or R&A, the news outlet's article). If you can't verify something, leave it out. If a row can't be filled, drop it from the batch or leave it marked `ADDED ...` so it's skipped.
- No GreenFeeTracker price data.
- No real people's photos and no copied images. Use only `assets/photos/` or images generated with an image tool Mike has connected (no real people in generated images).
- Captions follow `VOICE.md`. Read `claude/mike-library.md` through the Projects tool too, if it's available, for anything newer.
- No em dashes, hype words, stacked fragments or rhetorical question openers. `build_batch.py` blocks some of these, and also blocks the name Amado.
- Don't repeat a joke, debate question, tip or deal from the last 30 days. Check the earlier `content/batches/*/schedule.csv` files.
- Photos rotate: check `used.json` and don't reuse a background used in the last 14 days. Make a contact sheet of `assets/photos/` and look at it before you pick, so the photo matches the joke or topic.
- Debate questions must be realistic for golfers (gimme range is 3 to 4 feet, not 8).
- Tips: simple enough to get in one look, three steps of under 12 words each, from a reputable instruction source (PGA of America, Golf Digest, GOLF.com, a PGA pro's article). Mike found a formula-heavy tip too complicated.
- Deals: national offers any U.S. golfer can use (balls, gear, tee-time sites), with per-ball or per-item math and the end date, checked on the retailer's or brand's page that day. Rotate brands and categories. If there's no new verified deal, re-check the current ones and only repeat after 7 days.
- Talk of golf (18:00): the most talked-about golf fact of the last 24 to 48 hours, as our own card (big number or phrase, one-line headline, two-sentence detail, source). It can't repeat the morning news story. Never screenshot or copy another account's post or photo. If a post on X broke the story and a news article you read quotes or names it, credit it with `handle`. The caption is Mike's dry punchline, from VOICE.md lines (e.g. his 90s scores), never a joke lifted from another page.
- Question card (20:00): one short question every golfer has an opinion on, the kind that pulls lots of comments (Fore the Laughs' "Who's the best non-Tiger golfer of all time?" drew 80 comments). Pick a bright, colourful background; the template blurs and darkens it. No caption needed beyond a short line or none at all.
- One-liner cartoons (from Dec 11): Codex turns entries in `cartoons/queue.json` into `cartoons/<id>.png` each morning with built-in image generation and marks them `"done": true`. For the 11:30 one-liner, use the oldest entry that is done, whose png exists, and whose id is not yet in `used.json` under the key `"cartoons"`. Use `one_liner` with `bg` set to `"../../cartoons/<id>.png"` and `text` set to the entry's joke exactly, then add the id to `used.json["cartoons"]`. Never change or remove existing entries in `cartoons/queue.json` or touch the pngs (Codex owns them); appending new entries is fine. If no unused cartoon is ready, use a photo from the library as before. When fewer than 5 queue entries are not done, add 14 new original jokes (same fields, unique ids, `"done": false`) to the end of the queue: relatable amateur self-roasts, equipment buys, inconsistent play, unreasonable confidence and buddy banter for men 25 to 55. Never reuse or reword a joke from another page.
- One-liners: universal golfer setup and punchline, not a claim about Mike. Model: Fore the Laughs' relatable joke posts.
- News card (Mike, Dec 10): use `news_split` (photo on top, solid dark panel, WHITE headline in sentence case, 3 short bullet points of under 18 words each, optional gold `stat` badge like '$2B'). Never put yellow or gold text over a photo, and never use the old `news_card` template. `news_paper` (cream, no photo) is the alternate for stories with no fitting photo. A golf story published that morning or the evening before, with real numbers. Mike's take in the caption only from `VOICE.md`.

## Evening run steps
1. Work out tomorrow's date in America/Toronto. If `content/batches/<tomorrow>/` already exists, stop.
2. Research and write the tip, one-liner, debate question and deals. Pick the photos.
3. Write a spec JSON (format in `build_batch.py`). Put the 09:00 row in as `"template": null` with the caption `ADDED IN THE MORNING FROM THAT DAY'S NEWS`.
4. Run `python3 tools/claude-content/build_batch.py spec.json`. Look at every image (open each PNG) and fix any overflow or bad crop.
5. Run `python3 automation/batch_publisher.py --date <tomorrow>`. Expect the news row to be skipped.
6. Commit only `content/batches/<tomorrow>/`, `tools/claude-content/used.json` and the `reels_ready/` change, then push to `main`.
7. Send Mike a short push notification listing the 4 posts and their captions.

## Morning run steps
1. Today's date in America/Toronto. If the 09:00 row in today's `schedule.csv` isn't `ADDED`, stop. If it's after 08:45, stop and tell Mike the news card was missed.
2. Find a golf story from that morning or the evening before (Golf Monthly news, ESPN golf, GOLF.com, Golf Channel, PGA Tour). Read the article itself.
3. Write `row.json` and run `python3 tools/claude-content/fill_row.py row.json`. Look at the image.
4. Run the batch publisher dry run for today, commit only that batch folder and `used.json`, and push to `main`.
5. Send Mike a push notification with the headline and caption.

## Never
- Push anything outside `content/batches/<date>/` and `tools/claude-content/`.
- Touch existing Buffer posts, the evergreen or video libraries, catalog IDs, ledger history, workflows or repo variables.
