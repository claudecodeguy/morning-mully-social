# Daily batch publishing

Claude can put a finished batch in `content/batches/YYYY-MM-DD/` with a `schedule.csv` containing `time_et,platforms,file,caption,first_comment`. Add the optional `youtube_title` column to override the YouTube Short title; when blank or absent, the caption is used. Captions and first comments are used as written. Times are interpreted in `America/Toronto`.

Run a read-only preview with:

```sh
python3 automation/batch_publisher.py --date 2026-12-10
```

Missing media files and captions beginning with `ADDED` are skipped and reconsidered by the next hourly run. Batch images replace the evergreen image for that date. The existing video schedule continues independently. Batches use the existing publication ledger and asset/caption duplicate checks.

The batch workflow runs on pushes under `content/batches/**` and hourly. Its publishing job runs only on `main` when `PUBLISHING_ENABLED=true`. It schedules rows for their exact ET times; missed times are skipped rather than published immediately. Batch posts use Buffer Essentials first comments on Facebook and Instagram. The connected Buffer API does not expose YouTube Shorts first comments. A shared reel row keeps `first_comment` on Facebook and Instagram and omits it on YouTube, without failing the batch.

Keep Claude's generator source in `tools/claude-content/`. No media-intake, video-library, or batch-publisher workflow watches that directory. The batch publisher consumes only `content/batches/YYYY-MM-DD/`; generating code there does not run automatically and cannot register media in the evergreen libraries. Commit finished batch media and its schedule under the dated `content/batches/` path to trigger preview and, on `main`, scheduling.

Queue capacity guards are raised to 100 so existing and batch scheduling is not blocked by the former Free-plan caps. The evergreen refill target stays at 9, preserving its existing cadence. No existing Buffer posts are moved or deleted.
