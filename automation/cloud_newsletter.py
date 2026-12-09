#!/usr/bin/env python3
"""Mac-independent, no-AI-key newsletter publishing with durable Buffer intents."""
import argparse
import base64
import hashlib
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
import newsletter
import plan
import publish

REPO = 'claudecodeguy/morning-mully-social'
ROOT = plan.ROOT



def email_issue_fallback(now):
    """Use an explicitly date-pinned, sanitized delivered issue if RSS is late.

    This is only a recovery path for an actual issue, never an invitation to
    synthesize today's newsletter from a previous issue or general golf news.
    """
    date = now.astimezone(newsletter.TZ).date().isoformat()
    path = ROOT / 'data' / f'newsletter-email-source-{date}.json'
    if not path.exists():
        return None
    item = json.loads(path.read_text(encoding='utf-8'))
    required = ('title', 'issue_date', 'issue_url', 'text', 'source_kind')
    if (any(not item.get(field) for field in required)
            or item['issue_date'] != date
            or item['source_kind'] != 'delivered_email'
            or not item['issue_url'].startswith('https://morningmully.beehiiv.com/')
            or len(item['text']) < 400):
        raise RuntimeError('Invalid date-pinned newsletter email recovery source')
    return item


def fetch(url, limit=12_000_000):
    req = urllib.request.Request(url, headers={'User-Agent': 'MorningMullyCloud/1.0'})
    with urllib.request.urlopen(req, timeout=30) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError('Download exceeded size limit')
    return body


class Store:
    def __init__(self, token):
        if not token or os.environ.get('GITHUB_REPOSITORY') != REPO:
            raise RuntimeError('Cloud writes require the intended GitHub Actions repository')
        self.token = token

    def get(self, path):
        url = f'https://api.github.com/repos/{REPO}/contents/{path}?ref=main'
        req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + self.token,
            'Accept': 'application/vnd.github+json', 'User-Agent': 'MorningMullyCloud'})
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                record = json.load(response)
            return base64.b64decode(record['content']), record['sha']
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None, None
            raise RuntimeError('GitHub state read failed; no Buffer creation permitted') from None

    def put(self, path, body, sha=None):
        payload = {'message': 'Record newsletter checkpoint [skip ci]', 'branch': 'main',
                   'content': base64.b64encode(body).decode()}
        if sha:
            payload['sha'] = sha
        return publish.request(f'https://api.github.com/repos/{REPO}/contents/{path}', self.token, payload, 'PUT')


class History:
    def __init__(self, issue, store=None):
        self.path = 'data/newsletter-' + issue['issue_date'] + '-publication.json'
        self.store, self.sha = store, None
        if store:
            raw, self.sha = store.get(self.path)
            self.data = json.loads(raw) if raw else {'issue_date': issue['issue_date'], 'channels': {}}
        else:
            self.data = newsletter.load_history(issue['issue_date'])
        if self.data['issue_date'] != issue['issue_date'] or not isinstance(self.data['channels'], dict):
            raise RuntimeError('Invalid newsletter history')
        if self.data.get('issue_url') not in (None, issue['issue_url']):
            # A delivered-email fallback may later acquire its canonical Beehiiv URL.
            # Do not repost if it is the same date and exact headline.
            if not (self.data.get('source_kind') == 'delivered_email'
                    and self.data.get('issue_title') == issue['title']):
                raise RuntimeError('Another issue already used this date; manual review required')
        self.data['issue_url'] = issue['issue_url']
        self.data['issue_title'] = issue['title']
        if issue.get('source_kind') == 'delivered_email':
            self.data['source_kind'] = 'delivered_email'

    def save(self):
        if not self.store:
            raise RuntimeError('A durable remote store is required before publishing')
        result = self.store.put(self.path, (json.dumps(self.data, indent=2, ensure_ascii=False) + '\n').encode(), self.sha)
        self.sha = result['content']['sha']


def font(size, bold=False):
    from PIL import ImageFont
    paths = ['/usr/share/fonts/truetype/dejavu/DejaVuSans' + ('-Bold' if bold else '') + '.ttf',
             '/System/Library/Fonts/Supplemental/Arial' + (' Bold' if bold else '') + '.ttf']
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    raise RuntimeError('Newsletter font missing')


def lines(draw, text, face, width):
    output, current = [], ''
    for word in text.split():
        candidate = (current + ' ' + word).strip()
        if draw.textlength(candidate, font=face) > width and current:
            output.append(current)
            current = word
        else:
            current = candidate
    if current:
        output.append(current)
    return output


def render(issue, output, download=fetch):
    """Deterministic branded template: remote artwork failure becomes a text-only cover."""
    from PIL import Image, ImageDraw, ImageOps
    green, cream, gold = '#1e5631', '#f7f0df', '#b29438'
    image = Image.new('RGB', (1080, 1350), cream)
    draw = ImageDraw.Draw(image)
    draw.text((55, 45), 'MORNING MULLY', font=font(52, True), fill=green)
    draw.line((55, 120, 1025, 120), fill=gold, width=3)
    day = datetime.fromisoformat(issue['issue_date'])
    draw.text((55, 155), day.strftime('%A, %B %d, %Y').upper(), font=font(25, True), fill=green)
    title = issue['title'].strip()
    if not title or len(title) > 300:
        raise RuntimeError('Missing or excessively long newsletter title')
    for size in range(70, 27, -2):
        face = font(size, True)
        wrapped = lines(draw, title, face, 970)
        if len(wrapped) * (size + 12) <= 295 and all(draw.textlength(x, font=face) <= 970 for x in wrapped):
            break
    else:
        raise RuntimeError('Headline cannot fit safely')
    y = 220
    for line in wrapped:
        draw.text((55, y), line, font=face, fill=green)
        y += size + 12
    # Reuse real artwork from this issue only; skip recurring labels/banner/footer.
    artwork, source = None, None
    for candidate in issue.get('images', []):
        url = candidate['url']
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname != 'media.beehiiv.com':
            continue
        if any(t in url.lower() for t in ('mm-label', 'mm-banner', 'mm-divider', '/logo/')):
            continue
        try:
            candidate_image = Image.open(io.BytesIO(download(url)))
            if candidate_image.width < 600 or candidate_image.height < 250:
                continue
            candidate_image.load()
            artwork = ImageOps.contain(candidate_image.convert('RGB'), (970, 430))
            source = url
            break
        except Exception:
            continue
    if artwork:
        image.paste(artwork, ((1080-artwork.width)//2, 555+(430-artwork.height)//2))
        kind = 'newsletter_artwork'
    else:
        # Entirely local fallback; no hosted photo or image-generation service required.
        draw.rectangle((55, 555, 1025, 985), fill=green)
        logo = Image.open(ROOT/'assets/newsletters/templates/morning-mully-logo.png').convert('RGB')
        logo.thumbnail((325, 325))
        image.paste(logo, ((1080-logo.width)//2, 570))
        draw.text((120, 915), 'GOLF NEWS. GOOD DEALS. A FEW LAUGHS.', font=font(29, True), fill=cream)
        kind = 'local_fallback'
    draw.line((55, 1020, 1025, 1020), fill=gold, width=3)
    draw.text((55, 1050), 'IN TODAY’S MORNING MULLY', font=font(35, True), fill=green)
    draw.text((55, 1110), 'The latest stories, picks and golf worth sharing.', font=font(29), fill=green)
    draw.rectangle((0, 1190, 1080, 1350), fill=green)
    draw.text((55, 1220), 'Read the full issue', font=font(43, True), fill=cream)
    draw.text((55, 1280), 'Link in bio  •  morningmully.beehiiv.com', font=font(25), fill=cream)
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, 'PNG', optimize=True)
    return {'renderer': kind, 'source_artwork': source, 'sha256': hashlib.sha256(output.read_bytes()).hexdigest()}


def captions(issue):
    title = issue['title'].strip()
    base = f"Today's Morning Mully is out.\n\n{title}\n\nGolf news, a few laughs, and something to send your foursome."
    tags = '#MorningMully #GolfNews #WeekendGolfer #GolfLife #Golf'
    url = issue['issue_url'] + '?utm_source=facebook&utm_medium=social&utm_campaign=newsletter_' + issue['issue_date']
    return {'instagram': base + '\n\nRead the full issue through the link in bio.\n\n' + tags,
            'facebook': base + '\n\nRead today’s issue: ' + url + '\n\n' + tags}


def confirm(post, body):
    if not publish.matching(post, body) or not post.get('assets'):
        raise RuntimeError('Buffer readback does not match the saved newsletter payload')
    if post['status'] == 'error':
        raise RuntimeError('Buffer reports delivery error; do not create a replacement automatically')
    return post['status']


def deliver(api, history, issue):
    """At most one mutation per missing channel; all ambiguous outcomes stop safely."""
    channels = {c['id']: c for c in api.channels()}
    posts = api.posts()
    for service, cid in publish.CHANNELS.items():
        channel = channels[cid]
        if channel['service'] != service or any(channel[k] for k in ('isDisconnected','isLocked','isQueuePaused')):
            raise RuntimeError('Channel unavailable: ' + service)
        old = history.data['channels'].get(service)
        if old:
            if old.get('status') == 'sent':
                print(service + ': already sent; no creation')
                continue
            post = next((p for p in posts if p['id'] == old.get('buffer_id')), None)
            if not post and old.get('status') == 'pending':
                matches = [p for p in posts if publish.matching(p, old['payload'])]
                post = matches[0] if len(matches) == 1 else None
            if not post:
                raise RuntimeError('Uncertain/missing newsletter intent; manual reconciliation required: ' + service)
            status = confirm(post, old['payload'])
            old.update(buffer_id=post['id'], status=status)
            if status == 'sent':
                old['sent_at'] = datetime.now(newsletter.TZ).isoformat()
            history.save()
            if status != 'sent':
                raise RuntimeError('Newsletter still pending delivery: ' + service)
            continue
        posts = api.posts()
        body = {'channelId': cid, 'mode': 'shareNow', 'schedulingType': 'automatic',
            'text': history.data['captions'][service], 'assets': [{'image': {
                'url': history.data['image_url'], 'metadata': {'altText': history.data['alt_text']}}}],
            'metadata': {service: {'type': 'post', **({'shouldShareToFeed': True} if service == 'instagram' else {})}}}
        if any(publish.matching(p, body) for p in posts):
            raise RuntimeError('Unrecorded matching post detected; reconcile before creation')
        if publish.occupied(posts, cid) >= 100:
            raise RuntimeError('Queue is full: ' + service + '; wait for later retry, never remove queued content')
        history.data['channels'][service] = {'status': 'pending', 'payload': body}
        history.save()  # Durable checkpoint before the irreversible mutation.
        post = api.create(body)
        old = history.data['channels'][service]
        old.update(buffer_id=post['id'], status='accepted')
        history.save()
        check = None
        for attempt in range(4):
            check = next((p for p in api.posts() if p['id'] == post['id']), None)
            if check and check['status'] in ('sent', 'error'):
                break
            if attempt < 3:
                time.sleep(5)
        if not check:
            raise RuntimeError('Accepted post not yet visible; keep ID and retry readback only')
        status = confirm(check, body)
        old['status'] = status
        if status == 'sent':
            old['sent_at'] = datetime.now(newsletter.TZ).isoformat()
        history.save()
        if status != 'sent':
            raise RuntimeError('Post accepted, awaiting delivery; next run will read back the same ID')
        print(service + ': sent ' + post['id'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--feed-file')
    parser.add_argument('--output-dir', default='reports/cloud-newsletter')
    parser.add_argument('--now', help='Offline dry-run clock only')
    parser.add_argument('--watchdog', action='store_true')
    parser.add_argument('--draft', action='store_true', help='Create a Buffer draft from a date-pinned issue; never schedule or publish')
    args = parser.parse_args()
    if args.live and (args.feed_file or args.now or args.draft or os.environ.get('PUBLISHING_ENABLED') != 'true'
                      or os.environ.get('GITHUB_REF') != 'refs/heads/main'):
        raise RuntimeError('Live mode requires enabled main and real current RSS/time')
    if args.draft and (not args.now or os.environ.get('GITHUB_REF') != 'refs/heads/main'):
        raise RuntimeError('Draft mode requires a date-pinned issue and the main branch')
    now = datetime.fromisoformat(args.now) if args.now and (not args.live or args.draft) else datetime.now(newsletter.TZ)
    local = now.astimezone(newsletter.TZ)
    if not args.draft and (local.weekday() not in (0,2,4) or (args.live and not args.watchdog and not 11 <= local.hour <= 18)):
        print('Outside newsletter publishing window; no writes')
        return
    store = Store(os.environ.get('GITHUB_TOKEN')) if args.live or args.draft else None
    if args.watchdog:
        path = 'data/newsletter-' + str(local.date()) + '-publication.json'
        raw, _ = store.get(path) if store else (None,None)
        data = json.loads(raw) if raw else newsletter.load_history(str(local.date()))
        if any(data['channels'].get(s,{}).get('status') != 'sent' for s in publish.CHANNELS):
            raise RuntimeError('Newsletter delivery incomplete for ' + str(local.date()))
        if args.live:
            actual = {p['id']: p for p in publish.Buffer(os.environ.get('BUFFER_API_KEY')).posts()}
            for service in publish.CHANNELS:
                record = data['channels'][service]
                post = actual.get(record.get('buffer_id'))
                if not post or post['status'] != 'sent':
                    raise RuntimeError('Watchdog cannot confirm Buffer delivery: ' + service)
        print('Watchdog: both channels sent today’s newsletter')
        return
    recovery = email_issue_fallback(now) if not args.feed_file else None
    try:
        xml = Path(args.feed_file).read_bytes() if args.feed_file else fetch(plan.CONFIG['feed_url'],3_000_000)
        issue = newsletter.select_issue(xml, now)
    except (urllib.error.URLError, TimeoutError, OSError):
        if recovery is None:
            raise
        issue = None
    issue = issue or recovery
    if not issue:
        if local.hour >= 18:
            raise RuntimeError('No same-day newsletter by final retry; alert required')
        print('No same-day issue yet; a later cloud run will retry')
        return
    history = History(issue, store)
    if all(history.data['channels'].get(s,{}).get('status') == 'sent' for s in publish.CHANNELS):
        print('Both channels already sent this issue; zero Buffer writes')
        return
    # Delivery monitoring needs only the standard library. Rendering dependencies
    # belong to the publishing path, after the watchdog has returned.
    import carousel
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    carousel_dir = out / 'carousel'
    if not history.data.get('carousel'):
        data, files = carousel.build(issue, carousel_dir)
        if args.live or args.draft:
            urls = carousel.host(files, issue['issue_date'], store, fetch)
            history.data['carousel'] = {'slides': data, 'image_urls': urls}
            history.save()
        else:
            history.data['carousel'] = {'slides': data, 'image_urls': []}
            (out/'preview.json').write_text(json.dumps(history.data,indent=2,ensure_ascii=False)+'\n')
            print('DRY RUN: validated and rendered six slides; zero Buffer or GitHub writes')
            return
    if not args.live and not args.draft:
        (out/'preview.json').write_text(json.dumps(history.data,indent=2,ensure_ascii=False)+'\n')
        print('DRY RUN: carousel already prepared; zero Buffer or GitHub writes')
        return
    # A durable carousel manifest and all six public, checksum-verified URLs exist before Buffer is called.
    # Rendering and GitHub image hosting may take past 11:30 ET. Decide
    # shareNow vs customScheduled using the actual delivery time, never the
    # clock captured before image generation and remote uploads began.
    delivery_now = datetime.now(newsletter.TZ) if args.live else now
    carousel.deliver(publish.Buffer(os.environ.get('BUFFER_API_KEY')), history,
                     history.data['carousel']['slides'], history.data['carousel']['image_urls'],
                     delivery_now, draft=args.draft)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('::error::' + str(exc), file=sys.stderr)
        sys.exit(1)
