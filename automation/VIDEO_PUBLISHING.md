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

Monday/Wednesday/Friday newsletter posts retain their existing workflow. The refill runs hourly and respects the Buffer free-plan cap: no more than nine queued posts on Facebook or Instagram so a newsletter can use the remaining slot, and no more than ten on YouTube. It reads all channel queues, skips assets already present in Buffer, and never moves or deletes existing posts.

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
