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

## Private music at publishing time

Both 13:00 comparison rows are supported: `1300_comparison.png` targets Facebook and `1301_comparison_video.mp4` targets Instagram Reel and YouTube Short. The publisher keeps both rows' 13:00 ET time.

A batch may include `music.json`, keyed by video filename, with `track`, `start` (seconds), and `mixed_in`. For an entry with `mixed_in: false`, the publisher reads the named track from the private music repository, trims it to the video duration starting at the specified offset, normalizes the music to approximately -16 LUFS, applies a 0.05-second fade in and 0.8-second fade out, and lowers the bed to 70% while retaining the video's audio. A video without an audio stream is also supported.

Finished videos exist only in temporary runner storage and are uploaded directly to Buffer. The ledger stores the resulting asset ID for reuse across platforms and retries. Source videos and music.json are never modified. Tracks and mixed media are never committed or uploaded as workflow artifacts. Missing tracks, invalid manifest entries, and upload failures stop the affected publishing run before it can schedule an unmixed video.

Setup: add a read-only deploy key to `claudecodeguy/morning-mully-private` and save the private key as the public repository's Actions secret `MUSIC_DEPLOY_KEY`. The publishing job clones the private repository into runner temporary storage and removes it and the key in an always-run cleanup step. Buffer's `BUFFER_API_KEY` must include `assets:write` as well as its existing post scopes. Buffer documents direct uploads at https://developers.buffer.com/guides/hosting-media.html . No private credentials are exposed to pull-request preview jobs.


### Facebook Reel validation and uncertain writes

Buffer rejects `metadata.facebook.firstComment` for Reels and Stories
([API contract](https://developers.buffer.com/types/FacebookPostMetadataInput.html)).
The publisher omits that unsupported field for Facebook Reels; Instagram Reel
comments and regular Facebook post comments remain supported. Source CSV copy
is preserved.

`waiting_media` means no publishing request has been sent, so a later run may
retry the media check. `pending` means a request may have reached Buffer: only
one exact match by channel, caption, and asset can be adopted; an absent or
ambiguous match stays held without another create call. Explicit API rejections
are stored as `rejected` with the validation message. Unchanged rejected copy
is held; a corrected caption or metadata can be submitted on a later run.
Other eligible batch items continue after a definite rejection or held intent.

Dated batches own their ledger entries. The evergreen refill excludes those
entries from reconciliation and partial-pair repair, and reports uncertain batch
holds in its run summary. Old batch holds therefore cannot stop unrelated
video/image delivery. Existing pending history is never cleared by this fix.

GitHub SSH host keys are fetched from the authenticated metadata endpoint using
the job's existing `GITHUB_TOKEN`. This avoids the shared runner's anonymous API
rate limit. The key file must be nonempty and strict SSH host verification stays
enabled for the private music checkout.


## Recovery and delivery alerts

Every workflow trigger previews and publishes **today and tomorrow in America/Toronto**. A `workflow_dispatch` `batch_date` adds that date to the window, so Claude's 06:23 and 12:23 ET backup dispatches continue working. The same selection is available locally with `--window --date YYYY-MM-DD`. An absent tomorrow batch is normal and does not block today's rows.

CSV validation, music preparation/upload, Pages availability, Buffer rejection and readback errors are isolated to each channel attempt. Other channels and dates continue; failed live attempts make the run fail only after all attempts finish. A ledger checkpoint failure stops further writes because durable duplicate protection is unavailable. Pages checks wait at most 30 seconds per asset, then leave a retryable intent.

Before retrying a pending intent, the publisher reads all Buffer pages and adopts matching scheduled/sent posts. If no post exists it retries; an incomplete Buffer read blocks that attempt. Pending intents are recovered even outside the selected date window. Confirmed sent records remain permanent. Existing six-hour expiry remains: an expired unresolved intent is reconciled first, then marked missed rather than replaying stale content. Recent overdue slots retain the existing spacing/rescheduling policy.

The writer lock covers the batch publish job, leaving preview/tests outside it. All workflows sharing the Buffer writer group use FIFO `queue: max`, preventing new runs from replacing waiting hourly jobs. Ledger checkpoint pushes are excluded before preview starts; the push path filter also excludes ledger-only changes.

`batch-watchdog.yml` independently checks yesterday, today and tomorrow every 15 minutes and after publisher completion. It checks expected CSV rows, including missing assets/placeholders, against Buffer, alerts on failed/missing delivery or scheduling/delivery more than 30 minutes late, and maintains an issue assigned to and mentioning Mike (`@claudecodeguy`). Changed problems create a fresh notification comment; a healthy check closes the issue. Checks run independently of the writer lock. Detection follows the next check after the threshold; GitHub schedule delays can add latency. Delivery alerts use GitHub issue notifications.


## Publisher exit status

A newly recorded missed delivery or a new failed publishing attempt still fails the run after the other rows finish. Once a channel is durably marked `missed`, later runs emit a GitHub warning and do not rewrite that checkpoint or fail for the same miss. Unchanged, already-rejected payloads also warn while awaiting correction; a new rejection still fails. New upload/music failures, media-readiness failures, and infrastructure errors retain failing status. Known warnings never mask a new failure elsewhere in the run.

Delivery monitoring is independent of the publisher exit status. Missed and late rows remain in Mike's assigned alert issue until the watchdog's delivery checks are healthy.
