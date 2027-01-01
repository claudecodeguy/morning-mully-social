# Morning Mully social content automation

This repository contains the Morning Mully social library and Buffer scheduler. Existing IDs, captions, publication ledger entries and posts already in Buffer are preserved.

## Automatic media intake

Uploading media to GitHub triggers the media intake workflow. No CSV edits or individual approvals are needed for valid, unused assets.

- Unique videos receive stable V-series IDs, conservative captions and YouTube titles based on their names and folders. Supplied copy is retained. Valid videos are marked `APPROVED`; corrupt, incompatible and duplicate files are blocked.
- Unique JPEG/PNG memes and statistics are registered with stable IDs. OCR supplies visible meme text when available; otherwise copy uses the filename. Valid assets are marked `APPROVED`.
- Statistics are owner-approved for intake, but publishing requires an independent fact-check record: `fact_check_status=VERIFIED`, a check date, a note describing the claim comparison, and an authoritative HTTPS source. A dated source URL by itself is not verification. Legacy statistics without that record are set to `FACT_CHECK_REQUIRED` and cannot enter the queue.
- The fact-check content fingerprint binds verification to the exact image bytes, captions, title, alt text, hashtags and cited source. Changing any of them requires another review. Intake preserves correction findings and review dates instead of erasing the evidence when it places an asset on hold.
- Invalid image files and byte-for-byte duplicates are moved to `assets/quarantine/images`; existing catalog records and history are retained.

## Publishing plan

The 14-day content test targets two reels daily on Facebook and Instagram, one image daily on each, and one YouTube Short daily. It prioritizes V041 Mulligan Hypocrite, Too Late Gimme, Putt It Out, the rules series, then a mix of myth, POV, rankings, Tiger and trivia. The daily queue continues replenishing after the test window while unused eligible content remains.

Monday/Wednesday/Friday newsletter posts retain their current workflow. Buffer’s free-plan limit is respected: up to nine queued Facebook/Instagram posts leave a slot for the newsletter, and YouTube stays at or below ten. The hourly refill only adds posts; it does not edit or delete existing scheduled posts. Media already present in Buffer is skipped.

The expanded video schedule uses the existing publishing gates. Video posts require `VIDEO_PUBLISHING_ENABLED=true`; all live publishing requires `PUBLISHING_ENABLED=true` on `main`. The workflows never change these variables.

## Checks

The December 2, 2026 audit reviewed all 70 statistic graphics and catalog entries: 53 are `VERIFIED` (checked), six require corrections, and 11 remain `UNVERIFIABLE` for the full claim set. Each row has a review date and comparison note; [the audit record](data/statistics-fact-check.json) records the visible claims, evidence URLs and exact image fingerprints. An unresolved claim is not necessarily false. Supporting a headline alone does not verify every assertion in its image or caption.

This audit preserves every existing publication state, approval, ledger entry and schedule. Verification alone does not release an existing publishing hold. Images with corrections remain unchanged and held; correcting only a caption cannot verify an inaccurate graphic. Original planner workbooks remain source archives, not publishing inputs.

```sh
python3 -m pip install -r automation/requirements.txt
python3 -m unittest discover -s automation -p 'test_*.py' -v
python3 automation/video_library.py verify
python3 automation/publish.py
```

The automated media workflow runs intake, file validation, catalog checks and regression tests before saving catalog updates. The Buffer refill workflow runs the tests and library audits before any live mutation. See [video operations](automation/VIDEO_PUBLISHING.md) and [cloud newsletter operations](automation/CLOUD_NEWSLETTER.md).
