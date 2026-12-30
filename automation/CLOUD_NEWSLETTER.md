# Cloud newsletter publisher — active, no Mac required

## Automatic six-slide issue carousel (effective December 4, 2026)

Every Monday, Wednesday and Friday, the newsletter pipeline builds one six-slide carousel
using the unchanged `mully-carousel/template.html`, validates it against that day's issue,
uploads six distinct 1080×1440 PNGs to GitHub, and publishes the ordered images through
Buffer to Instagram and Facebook with platform-specific captions and hashtags. The intended
release is **11:30 a.m. America/Toronto**. If the issue appears later or GitHub is delayed,
it publishes later that same day, but never invents an issue or schedules an expired slot.

Source detection has two independent paths:
- **Beehiiv RSS:** the existing `newsletter-cloud.yml` scheduled and refill-triggered polling.
- **Delivered email:** the separate ChatGPT scheduled Morning Mully carousel intake reads
  today's genuine Morning Mully email in connected Gmail, writes a strictly matching
  `data/newsletter-slides-YYYY-MM-DD.json` first and the sanitized
  `data/newsletter-email-source-YYYY-MM-DD.json` last to `main`. The latter triggers the
  same GitHub Actions publisher. If RSS has the verified permalink, it replaces the
  email fallback's homepage URL. This path also avoids dependency on an interactive
  Copilot login for that issue's slide copy.

All publication uses one date-specific manifest
(`data/newsletter-YYYY-MM-DD-publication.json`). Buffer post IDs and pending intents
are saved before or immediately after creation. Never repost a previously sent
channel, silently reset the manifest, overwrite another issue's content or retry
an uncertain Buffer mutation. Existing video/image queues must remain unchanged.
This new user instruction supersedes the carousel README's old initial draft-only week.

The extra ChatGPT automation is an **independent email intake and publication watchdog**,
not a replacement graphics worker. The Chromium renderer still executes in GitHub Actions.
A GitHub Actions outage can therefore delay publishing even if intake succeeds; alerts must
state that plainly. Chrome extension sessions are interactive, not recurring schedulers.

This supersedes the former Codex heartbeat. That heartbeat is PAUSED to avoid two publishers.

GitHub Actions workflow `newsletter-cloud.yml` polls Monday/Wednesday/Friday hourly from 11:30 a.m. through 6:30 p.m. America/Toronto (UTC cron covers both daylight-saving offsets; Python enforces local hours). It uses the existing `BUFFER_API_KEY` secret and automatic `GITHUB_TOKEN`; no local app, Mac, AI service or new credential is required. Both workflows honor repository variable `PUBLISHING_ENABLED=true`.

Each issue must be published that same Toronto day. Old issues and future-dated issues are rejected. An unavailable feed is retried by the next hourly run; absence at the final check fails visibly. The first eligible run builds a 1080×1350 branded cover from the exact RSS title and a real artwork image from that issue, with the original Morning Mully logo available for fallback. Source artwork is contained rather than cropped. If all source images fail, a fully local branded headline/logo cover is used. There is no generative-AI dependency. This deterministic default is simpler than the custom AI faces montage; generating a fresh bespoke montage unattended would require a separate image-generation API credential/integration. Preprepared custom graphics and captions can be used through the date-specific publication manifest, so the publisher is not limited to the default renderer.

Captions use the actual issue title with five golf hashtags, Instagram's link-in-bio CTA, Facebook's exact issue URL and UTM parameters, and descriptive alt text. It does not independently invent story details, choose a winner, or generate fake faces. No claim is made that the Instagram bio was modified.

Generated PNGs and manifests are stored through GitHub Contents API with SHA compare-and-swap. Buffer receives an immutable public URL pinned to the image-upload commit, so it does not depend on Pages rebuilding. The public bytes are checksum-verified first. This also works for writes made using the Actions token, which do not necessarily trigger a new Pages build.

A pending intent with the exact payload is durably saved before each Buffer mutation. Each channel is created once, immediately, and then read back to confirm sent. The returned ID is saved before readback. Later runs finish missing channels or reconcile known IDs instead of reposting. An uncertain intent can be recovered only if exactly one matching post is visible in Buffer; otherwise it stops and alerts rather than risk duplication. A failed channel never causes the successful channel to be recreated. All cloud/evergreen publishing uses the same non-cancelling workflow concurrency group. With Buffer Essentials, evergreen capacity uses a 100-post operational ceiling and leaves room for newsletter and daily batch posts; it does not use the former 9/10 Free-plan limits.

Failures appear as red Actions runs and create one deduplicated GitHub issue titled `Newsletter publishing needs attention`. GitHub Actions/issue notification delivery depends on the owner's GitHub notification settings. An independent workflow, `newsletter-watchdog.yml`, runs at 23:50 UTC M/W/F (6:50 p.m. Toronto in winter; 7:50 p.m. in summer). It checks both the manifest and actual sent statuses in Buffer, and creates a distinct watchdog issue if delivery is missing. It can detect a publisher that never started, assuming GitHub itself is working. GitHub schedules can be delayed; no same-provider setup can guarantee delivery during a total GitHub outage. This removes Mac and AI/image-host dependencies, but Buffer/social-network outages may still require manual resolution. Close alert issues after resolution so a future failure can create a fresh alert.

## Validation without publication

```
python3 -m pip install -r automation/requirements.txt
python3 -m unittest discover -s automation -p 'test_*.py' -v
python3 automation/cloud_newsletter.py
```

Manual dispatch with `live=false` is read-only: no GitHub/Buffer writes. `live=true` uses the real current feed/time only; simulated clocks and fixture inputs are forbidden in live mode. Tests cover the photo-host outage fallback, rendering, same-day checks, queue full, checkpoint failures, ambiguous results, partial-channel recovery and idempotence. The November 13 issue is already sent on both channels, so a live verification today performs zero post creations. No extra public test post is required.

## Recovery and stop

Set `PUBLISHING_ENABLED=false` to stop all future automatic creation. Existing queued posts still publish unless Buffer itself is paused. Inspect cloud workflow logs, the date-specific JSON manifest and Buffer before retrying failed intents. Never delete successful IDs, reset history, or blindly recreate a timed-out request. Raw GraphQL/auth bodies and tokens are not logged.

### Asynchronous carousel delivery

Buffer can accept an Instagram carousel and return `sending` while processing
its six slides. The publisher retains that post ID and records `accepted_at`;
`accepted`, `sending`, `processing`, and `pending` with a known ID are deferred
for up to 30 minutes, without claiming delivery or creating a replacement.
The original Buffer `createdAt` anchors older manifest entries that lack a
submission timestamp. If a known ID is temporarily absent from readback, the
manifest starts one durable grace period rather than resetting it each run.

Each channel progresses independently. A delayed or failed Instagram readback
cannot prevent Facebook from being submitted or reconciled in the same run.
Confirmed Buffer errors, slide mismatches, unknown intents without an ID, and
processing beyond the grace period still fail after checking the other channel.
The end-of-day watchdog continues to require actual `sent` status on both.

Delivery retries with a saved six-slide carousel skip Chromium and Copilot CLI
installation. Fresh issues still install both tools and follow the full validated
rendering path. The preparation check uses the same Toronto issue date as the
publisher, including date-pinned preview/draft runs.
