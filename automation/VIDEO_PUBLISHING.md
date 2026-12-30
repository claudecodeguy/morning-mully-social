# Morning Mully media publishing

All media the owner uploads to this repository is approved for publication. The intake workflow automatically registers valid, unique media, preserves existing IDs/copy/history, prepares conservative captions and schedules eligible unused assets. Per-asset approvals and CSV edits are not part of the workflow.

## Intake and safety

- Videos may be uploaded to the repository root or anywhere under `videos/`. New entries receive a stable V-series ID and copy derived from the filename/category; existing captions and titles are kept. Video files must be portrait H.264 MP4s between 3 and 60 seconds.
- Images belong under `images/memes/` or `images/statistics/`. OCR uses text visible in memes where available; fallback copy uses the filename. Supported images are single-frame JPEG/PNG within the supported feed aspect range.
- Valid unused media is marked `APPROVED`. Corrupt, incompatible and duplicate files are blocked. Corrupt/unsupported/duplicate images are moved to quarantine; existing catalog IDs and history remain.
- Statistical images are approved into the library, but new or unverified statistics stay `FACT_CHECK_REQUIRED` and are excluded from publishing until a dated authoritative source is recorded. Existing statistics are eligible only with a dated source from an established golf organization.
- Generated copy uses visible text and filenames/categories. It does not invent dialogue, scenes or factual claims.

## 14-day test and ongoing cadence

The first 14 test dates use this cadence:

| Channel | Daily posts |
| --- | --- |
| Facebook | 2 reels + 1 image |
| Instagram | 2 reels + 1 image |
| YouTube | 1 Short |

The initial video order is V041 Mulligan Hypocrite, Too Late Gimme (V107), Putt It Out (V103), rules series V067–V071, then myth, POV, rankings, Tiger and trivia formats. Meme and source-checked statistical images rotate. After the test window, the same rolling schedule continues while valid unused content remains.

Monday/Wednesday/Friday newsletter posts retain their existing workflow. The refill runs hourly and uses a 100-post operational ceiling on each channel, leaving room for newsletter and daily batch posts. It reads all channel queues, skips assets already present in Buffer, and never moves or deletes existing posts.

## Activation and history

Live posting is controlled by the existing repository variables: `PUBLISHING_ENABLED=true` and `VIDEO_PUBLISHING_ENABLED=true` on `main`. The media workflow does not change them. Tests and media/catalog audits run before any scheduler mutation.

`data/publication-ledger.json` is extended in place. Confirmed Buffer IDs and sent history are permanent. Pending or uncertain writes stop for reconciliation; they are never retried blindly. Renaming a used file does not allow it to be published again.

## Verification

```sh
python3 -m pip install -r automation/requirements.txt
python3 -m unittest discover -s automation -p 'test_*.py' -v
python3 automation/video_library.py verify
python3 automation/video_library.py probe
python3 automation/publish.py
```

## Buffer plan capacity and recovery

The hourly refill checks every channel independently before each write. Its hard ceiling
is 100 queue reservations on the current Essentials plan, conservatively including approvals and failed posts.
Sent posts release reservations; drafts have a separate allowance and stay untouched. The watchdog reports the actual
scheduled/sending count, so 10 scheduled posts plus a draft is not an overflow alarm.
Newsletter capacity reservations still apply on Instagram and Facebook.

Every existing scheduled post, including the external Tiger series, keeps its ID,
caption, assets, and time. New videos keep two hours of spacing from live posts;
there is no fallback that relaxes this spacing. YouTube additionally permits at most
two posts in any rolling 24-hour window, with a five-minute scheduling margin,
counting actual sends and future scheduled posts across calendar dates and DST.
This can reduce the number of Shorts on a calendar day below the configured target.
Existing schedules can already violate that limit; the watchdog flags them without
moving or removing content.

Missing channel deliveries (including V041, V103, and V067) get priority over new
content and can move independently into safe slots in the next 15 days. Their
original planned day remains recorded so recovery cannot consume another day's
content allocation. Successful channels are never recreated. A confirmed YouTube
daily-limit failure is rescheduled using the same Buffer ID and saved payload,
at least 24 hours ahead. Explicit queue/daily-limit mutation rejections defer for
24 hours and five minutes. Timeouts remain uncertain durable intents and require
review before another mutation. Other failed/missing IDs stay blocked and visible
in the watchdog, while unrelated video deliveries can continue.

Both newsletter and refill workflows retain their shared Buffer writer concurrency
group. Manual edits and other integrations do not participate in that lock: the
fresh API count and Buffer's own plan enforcement remain the final capacity checks.
YouTube can impose additional account upload limits, and Buffer's temporary fair
use allowance can change. Do not promise an exact daily delivery count under
those constraints.

### Temporary fetch failures and recurring alerts

Image/video verification and GitHub ledger GETs retry temporary HTTP 408/429/5xx
responses, timeouts, connection failures, and incomplete reads up to four times,
with 1/2/4-second pauses. Checksums still must match. Permanent failures stop the
run. Buffer mutations never enter this retry helper: uncertain publishing intents
still require reconciliation rather than a blind retry.

The video watchdog also triggers the capacity-aware refill when its run completes
on main, providing recovery independently of the hourly refill schedule. The shared
writer lock and activation gates remain in force. This trigger is one-way, so it
cannot form a watchdog/refill loop.

Delivery issues stay in the open GitHub alert and workflow summary. New or worsening
issues fail the watchdog run once; partial recovery updates the issue quietly; an unchanged, already reported issue is a
successful monitoring check with a notice, not another failure email. A missing or
unreadable health report remains a failed check. A healthy report closes the issue.
Completed YouTube bursts are historical events rather than active quota conflicts;
windows containing scheduled/in-flight posts remain actionable.

Queue admission and partial-channel recovery both use `capacity_limit`, the same
100-post operational ceiling as final scheduling. The old ten-post free-plan
checks no longer prevent filling an Essentials queue or completing a missing
YouTube channel. YouTube's separate rolling 24-hour limit and spacing checks
still apply, and existing scheduled or successful posts are preserved.

The monitor shares the publisher's reserved-campaign hold rule. Missing channels
for older content held behind an explicit dated campaign appear as `DEFERRED`
notes until that campaign ends, then become actionable partial-delivery alerts.
Uncertain writes, actual failed posts, missing campaign posts and daily coverage
gaps are still monitored during the hold. No dates or existing posts are changed.
