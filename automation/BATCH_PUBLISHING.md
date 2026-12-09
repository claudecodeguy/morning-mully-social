# Daily batch publishing

Claude can place a finished batch in `content/batches/YYYY-MM-DD/` with a `schedule.csv` containing `time_et,platforms,file,caption,first_comment`. Captions and first comments are used as written. Times are interpreted in `America/Toronto`.

Run a read-only preview with:

```sh
python3 automation/batch_publisher.py --date 2026-12-10
```

Missing media files and captions beginning with `ADDED` are skipped and reconsidered by the next hourly run. Batch images replace the evergreen image for that date. The existing video schedule continues independently. Batches use the existing publication ledger and asset/caption duplicate checks.

The publisher is triggered by changes under `content/batches/**` and runs hourly. Live Buffer writes still require `PUBLISHING_ENABLED=true` on `main`. It schedules the rows' exact ET times; missed times are skipped rather than published immediately. Batch posts use the Buffer Essentials first-comment field on Facebook and Instagram. YouTube Shorts use the caption as the title; YouTube first comments are rejected because the connected Buffer API does not expose that field for Shorts.

Evergreen and video queue refills use a 100-post operational ceiling instead of the former 9/10 Free-plan limits. No existing Buffer posts are moved or deleted.
