# Buffer video ingestion and Instagram media errors

On December 1, 2026 an Instagram Reel initially failed with Buffer's generic media error, then succeeded on a retry of the SAME original post. This alone does not prove that its encoding was invalid.

## New upload protection

- automation/media_preflight.py normalize-new runs before video-library sync and checksum registration.
- It inspects only unregistered MP4s, including nested videos folders and root uploads.
- Convertible portrait clips (3–60 seconds) are normalized to H.264, 8-bit yuv420p, AAC or silent AAC, bounded bitrate, and MP4 faststart using FFmpeg.
- Re-encoding happens in a temporary file and is atomically installed. Failed conversions stop intake before approval.
- Landscape or unsupported-duration content is not auto-cropped; the existing probe blocks it.
- Registered videos are NEVER modified: Buffer may reference their public URLs and the ledger tracks their SHA256 identity.
- GitHub Actions commits normalized MP4s and the updated catalog before the publisher can use them.

## Recovery procedure

1. Check the exact Buffer post ID and status on the affected channel; other channels may have succeeded.
2. Treat sending/pending as uncertain. Never automatically create a duplicate post.
3. For a confirmed error, inspect the media and attempt at most one controlled retry on that original Buffer post. Verify a sent status.
4. If it fails again, normalize a new, separately named media file and retry only the failed channel after checking the ledger. Do not change files at URLs used by scheduled or sent posts.
5. The video watchdog reports failed/unscheduled IDs. Do not clear ledger entries or force-push history to bypass safety checks.

The profile is a conservative common denominator; passing it does not guarantee that Instagram will accept a post. Transient Buffer/Meta errors can still occur.
