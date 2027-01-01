# Claude daily content runbook

Claude makes Morning Mully's daily posts here and pushes them to `content/batches/YYYY-MM-DD/` on `main`. GitHub Actions schedules them in Buffer (see `automation/BATCH_PUBLISHING.md`). Claude never creates Buffer posts itself.

Two Claude scheduled tasks run this (on Mike's Claude account, using its GitHub access):
- **Evening run (about 8:40pm ET):** builds the next day's batch.
- **Morning run (about 7:20am ET):** adds that day's news video.

## Daily batch (all times ET, changed Dec 16)

Buffer data Dec 7 to 16: short videos reached thousands of people on Facebook, image cards reached 2 to 13 (Facebook only shows images to the page's few followers), and the 33 second myth reel lost most viewers by second 14. So almost everything is now a short vertical video, images go to Facebook only, and Instagram and YouTube get videos only.

| Time | Platforms | File | Template |
|---|---|---|---|
| 07:00 | Facebook Reel, Instagram Reel, YouTube Short | 0700_quick_tip.mp4 | tip_steps, `"video": {"dur": 12}` |
| 09:00 | Facebook Reel, Instagram Reel, YouTube Short | 0900_news.mp4 | news_split as a video (morning run) |
| 11:30 | Facebook Reel, Instagram Reel, YouTube Short | 1130_meme.mp4 | meme_video |
| 13:00 | Facebook | 1300_comparison.png | comparison, `cta: reactions` (see below) |
| 13:00 | Instagram Reel, YouTube Short | 1301_comparison_video.mp4 | same comparison, `cta: comment`, `"video": {"dur": 10}` |
| 16:00 | Facebook Reel, Instagram Reel, YouTube Short | 1600_golf_deals.mp4 | ball_deals, `"video": {"dur": 10}` |
| 18:00 | Facebook Reel, Instagram Reel, YouTube Short | 1800_meme.mp4 | meme_video |
| 20:00 | Facebook | 2000_question.png | question_card |
| 21:00 | Facebook Reel, Instagram Reel, YouTube Short | 2100_rule_or_myth.mp4 | myth_short |

Every video row needs a `youtube_title` (under 70 characters, plain words, no hashtags). Codex's own posts keep their slots (10:00, 12:00, 15:00, 17:00); don't schedule anything of ours at those times. The talk of golf card is retired. The settle this card was retired Dec 23 (lowest reach of every slot, 8 to 25 people) and replaced by the comparison post.

Newsletter link as the first comment on 4 posts: the tip (07:00), the comparison (13:00, both rows), the deals (16:00) and the question (20:00). Use the post's template name as utm_campaign, for example: `Cheap golf, 3 mornings a week: https://www.greenfeetracker.com/newsletter?utm_source=social&utm_medium=first_comment&utm_campaign=comparison`. `automation/batch_publisher.py` keeps first comments on Facebook and Instagram and leaves them off YouTube Shorts, so video rows can carry one too.

## Setup for videos (both runs)

- Clone the private music repo next to this one: add_repo owner `claudecodeguy`, repo `morning-mully-private`, access `read`, then clone it into the same parent folder. Tracks and their usable start/end seconds are in its `music/tracks.json`. Never copy tracks into this repo (`tools/claude-content/.gitignore` blocks audio files; don't work around it). If the private repo can't be attached or cloned, still build every video row: the videos get sound effects only and `build_batch.py` writes `music.json` in the batch folder with the track each video should have, so the publisher can mix the music in. Say in the summary that music wasn't available. Never leave video rows out because of music (that's what happened Dec 18 to 23: only the 2 image posts went out each day).
- `pip install --break-system-packages opencv-python-headless pillow numpy` and make sure `ffmpeg` exists (`apt-get install -y ffmpeg` if not).
- `build_batch.py` turns any row whose file ends in `.mp4` into a video and rotates music so no track repeats within a day. It takes about 20 seconds per video.
- Check every video: `python3 -c "import sys; sys.path.insert(0,'tools/claude-content/reels'); import mm_video as V; V.stills('FILE.mp4',[0.2, DUR-0.5],'/tmp/x')"` (for myth shorts use `[0.2, 2.5, 4.8, 8.5]`), then open the stills and check that nothing overflows, gets cut off or is hard to read. Fix and rebuild if needed. Never commit stills.

## Comparison post (13:00, every day, from Dec 24)

Mike, Dec 23: "be very thoughtful about making good comparisons and ensuring the stats are accurate." Use real, credited player photos for head-to-heads and player matchups, and relevant golf photos for choice posts (Mike, Jan 1: add faces and pictures). Do not generate fake player likenesses.
- Take the first entry in `comparisons/bank.json` whose `used` is null. Build it twice: row 1300_comparison.png for Facebook with `cta: "reactions"` and `caption_fb`, and row 1301_comparison_video.mp4 for Instagram Reel and YouTube Short with `cta: "comment"`, `caption_ig`, `youtube_title` and `"video": {"dur": 10}`. Template and args come from the entry (`compare_h2h` or `pick_one`); add `cta`. Then set that entry's `used` to the batch date and commit `comparisons/bank.json`.
- **Image and video layout (updated Jan 1):** comparison feed images are 1080x1350 (4:5), with all key text, faces and vote prompts inside x=96..984, y=180..1180 so a centered square preview stays readable. Reels and Shorts use the dedicated `comparison_video` renderer at 1080x1920 (9:16), with no zoom or crop of the text card. Do not route comparisons through `card_video` or crop the card to fill a vertical frame. The same frame must read correctly at the start and end of the video.
- **Photos:** select photo IDs from `comparisons/photos.json`. Head-to-head sides use `photo`; choice cards use `option_images` (one photo ID or a list of player photo IDs for each option). Every new bank entry must include these. Add a real, reusable photo with the photographer, source page, license and license URL before introducing an unregistered player. Check that the crop shows the correct player and their whole face. Keep photographs as separate panels and retain their listed licenses. `build_batch.py` adds full photo credits, source/license links and the crop disclosure to each caption automatically; keep `youtube_title` short and separate.
- Show four useful career statistics at phone-readable sizes; the full verified record remains in the bank. Avoid rows where both players have zero when a more useful comparison exists. Captions and CTAs still match each platform: Facebook reactions, Instagram/YouTube comments.
- **Preview check:** inspect the full 4:5 card, a center-square crop, and the fixed 9:16 video with simulated right/bottom app overlays. Confirm the complete headline, faces, names and vote labels are visible. Use `python3 -m unittest discover -s tools/claude-content/tests -v` before committing generator changes. Past published posts keep their original media.
- Keep the bank stocked: when fewer than 4 unused entries are left, add 4 new ones to the end (alternate `h2h` and `pick`), same fields as the existing entries.
- Head-to-head (`h2h`) rules:
  - Pick matchups people will actually argue about: famous rivals, the same era, or a close call (Watson vs Trevino, Norman vs Price, Koepka vs Spieth). Not lopsided ones.
  - Use career stats that won't change (retired players), or active players with "as of <Mon YYYY>" in `source`.
  - Every number must be confirmed in this run on two pages: the player's official profile (pgatour.com, europeantour.com, lpga.com, owgr.com, or the majors' own sites) plus their Wikipedia page. If the two disagree or a page doesn't clearly state it, drop that stat row; if that leaves fewer than 4 rows, pick another matchup.
  - Both sides list the same 4 to 7 stat rows in the same order. Use "European Tour wins" (not DP World Tour) for players before 2022. `fact` is one verified line per player that isn't already in the table, 40 characters or fewer.
  - List the pages you read in the entry's `sources`.
- Pick-one (`pick`) rules: 2 or 3 genuinely tough choices every amateur has an opinion on, each under 40 characters. No facts needed. Never claim anything about Mike.
- Captions: plain and short, the two sides plus the vote ("Like for Jack, heart for Tiger." on Facebook, "Comment JACK or TIGER." on Instagram and YouTube). No hype words, no em dashes.

## Meme videos (11:30 and 18:00)

Modeled on the page's best Facebook posts (7 to 11 second videos with one relatable line, 2K to 57K reach): a white caption box on top and a picture below with a slow push-in, about 8 seconds.
- `caption`: one relatable line about amateur golf, 95 characters or fewer, in the formats that work: "When your buddy...", "Me after...", "The guy who...", "Every group has...". Universal golfer life, never a claim about Mike.
- `image`: use the oldest Codex cartoon in `cartoons/queue.json` that is `"done": true`, whose png exists and whose id is not in `used.json["cartoons"]`; set `image` to `"../../cartoons/<id>.png"` and `caption` to that entry's joke exactly, then add the id to `used.json["cartoons"]`. If no cartoon is ready, write a new joke and pick a fitting photo from `assets/photos/` (not used in the last 14 days).
- Post caption: one short line plus a tag or question ("Tag the guy who does this."). No hashtag walls; 2 or 3 hashtags at most.
- Cartoon supply: Codex makes the cartoons. When fewer than 10 queue entries are `"done": false`, add 14 new original jokes to the end of the queue (same fields, unique ids, `"done": false`): relatable amateur self-roasts, equipment buys, inconsistent play, unreasonable confidence and buddy banter for men 25 to 55. Never change or remove existing entries or touch the pngs (Codex owns them). Never reuse or reword a joke from another page.

## Rule or myth short (21:00, every day)

One rule in 9 seconds: the question and RULE/MYTH buttons are on screen from the first frame, a 3 second countdown, the answer at 4.3 seconds, then the explanation. Long multi-question reels are retired (people left by second 14).
1. Pick one rules statement golfers commonly get wrong or argue about. Alternate RULE and MYTH day to day. Check `reels/rules_used.json`: never reuse a statement or the same point of a rule that's already there.
2. Verify it on randa.org (the R&A Rules of Golf) or usga.org in this run, reading the actual rule page. If the page doesn't clearly confirm it, pick another. Skip anything that depends on a local rule unless the point is that it needs one.
3. Row: `"template": "myth_short"`, args `statement` (the way a golfer would say it, 70 characters or fewer), `verdict` (`RULE` or `MYTH`), `explanation` (one or two short sentences, 95 characters or fewer, ending with the rule number like "Rule 16.3."), `bg` (a fitting photo from `assets/photos`, prefer `ai2_r_`, `ai2_rule_`, `ai_rule_`, `ai3_pov_`).
4. Caption: "Rule or myth? Answer before it flips." plus one short line. `youtube_title`: "Rule or Myth? " plus the topic.
5. Append `{"reel": "<date>", "statement", "verdict", "rule"}` to `reels/rules_used.json` and commit it with the batch.
6. If no rule can be verified, leave the 21:00 row out and say so in the summary.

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
- Talk of golf (retired Dec 16, kept for reference): the most talked-about golf fact of the last 24 to 48 hours, as our own card (big number or phrase, one-line headline, two-sentence detail, source). It can't repeat the morning news story. Never screenshot or copy another account's post or photo. If a post on X broke the story and a news article you read quotes or names it, credit it with `handle`. The caption is Mike's dry punchline, from VOICE.md lines (e.g. his 90s scores), never a joke lifted from another page.
- Question card (20:00): one short question every golfer has an opinion on, the kind that pulls lots of comments (Fore the Laughs' "Who's the best non-Tiger golfer of all time?" drew 80 comments). Pick a bright, colourful background; the template blurs and darkens it. No caption needed beyond a short line or none at all.
- Meme and one-liner jokes: universal golfer setup and punchline, not a claim about Mike.
- News (Mike, Dec 10; video from Dec 16): use `news_split` (photo on top, solid dark panel, WHITE headline in sentence case, 3 short bullet points of under 18 words each, optional gold `stat` badge like '$2B'). Never put yellow or gold text over a photo, and never use the old `news_card` template. `news_paper` (cream, no photo) is the alternate for stories with no fitting photo. A golf story published that morning or the evening before, with real numbers. Mike's take in the caption only from `VOICE.md`.

## Evening run steps
1. Work out tomorrow's date in America/Toronto. If `content/batches/<tomorrow>/` already exists, stop.
2. Setup for videos (above).
3. Research and write the tip, two meme captions (or cartoon jokes), deals, question and the rule or myth short, and take the next comparison from the bank. Pick the photos and cartoons.
4. Write a spec JSON (format in `build_batch.py`) with the 9 rows in the table. Put the 09:00 row in as `"template": null`, file `0900_news.mp4`, platforms `Facebook Reel, Instagram Reel, YouTube Short`, caption `ADDED IN THE MORNING FROM THAT DAY'S NEWS`.
5. Run `python3 tools/claude-content/build_batch.py spec.json`. Check every PNG and every video's stills, and fix anything that overflows or is hard to read.
6. Run `python3 automation/batch_publisher.py --date <tomorrow>`. Expect the news row to be skipped.
7. Commit only `content/batches/<tomorrow>/`, `tools/claude-content/used.json`, `tools/claude-content/reels/rules_used.json`, `tools/claude-content/comparisons/bank.json` and any new cartoon queue entries, then push to `main`.
8. Send Mike a short summary listing the posts and their captions, plus anything skipped and why.

## Morning run steps
1. Today's date in America/Toronto. If the 09:00 row in today's `schedule.csv` isn't `ADDED`, stop. If it's after 08:45, stop and tell Mike the news post was missed.
2. Setup for videos (above).
3. Find a golf story from that morning or the evening before (Golf Monthly news, ESPN golf, GOLF.com, Golf Channel, PGA Tour). Read the article itself.
4. Write `row.json` with `"template": "news_split"` and run `python3 tools/claude-content/fill_row.py row.json`. If the row's file ends in `.mp4` it becomes a 10 second video. Include `youtube_title` (under 70 characters) in `row.json`. Check the video's stills.
5. Run the batch publisher dry run for today, commit only that batch folder and `used.json`, and push to `main`.
6. Send Mike a push notification with the headline and caption.

## Never
- Push anything outside `content/batches/<date>/` and `tools/claude-content/`.
- Touch existing Buffer posts, the evergreen or video libraries, catalog IDs, ledger history, workflows or repo variables.

