#!/usr/bin/env python3
"""Morning Mully Story scheduler: deterministic, independent, ahead-of-time.

Reads the existing Buffer account and only reuses previously sent owned assets.
A separate CAS-backed ledger guards ambiguous writes, never touching feed posts.
"""
import argparse
import base64
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Toronto")
ORG = "6af5e859fc6295e47dd61383"
REPO = "claudecodeguy/morning-mully-social"
CHANNELS = {"facebook": "6af7463d62b70b94b01dd7b0",
            "instagram": "6af61a2f62b70b94b00da2ab"}
HOURS = (8, 11, 14, 19, 20)
MAX_DAILY = 5
LOOKAHEAD = timedelta(hours=3)
MIN_LEAD = timedelta(minutes=2)
STATE_PATH = "stories/state.json"
NEWSLETTER_LINK = "https://greenfeetracker.com/newsletter?utm_source=instagram&utm_medium=story&utm_campaign=morning_mully"
FIELDS = """id channelId text dueAt sentAt createdAt status shareMode via
 error { message } metadata { ... on FacebookPostMetadata { type }
 ... on InstagramPostMetadata { type shouldShareToFeed } }
 assets { id __typename ... on ImageAsset { source } ... on VideoAsset { source } }"""
METRICS = "metrics { type value }"
POSTS = """query($input: PostsInput!, $after: String) {
 posts(input: $input, first: 100, after: $after) {
 edges { node { %s } } pageInfo { endCursor hasNextPage } } }"""
CREATE = """mutation($input: CreatePostInput!) { createPost(input: $input) {
 ... on PostActionSuccess { post { %s } } ... on MutationError { message } } }""" % FIELDS
CHANNEL_QUERY = """query { channels(input: {organizationId: "%s"}) {
 id service isDisconnected isLocked isQueuePaused } }""" % ORG


class Rejected(RuntimeError):
    """An explicit Buffer mutation rejection: no new post was returned."""


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def stamp(value):
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def request(url, token, body=None, method=None, read=False):
    """Retry only idempotent reads (including GraphQL queries). Never retry writes."""
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json",
                 "Accept": "application/json", "User-Agent": "MorningMullyStories"}, method=method)
    for attempt in range(3 if read else 1):
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as exc:
            if not read or exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise RuntimeError(f"HTTP {exc.code}; {'read failed' if read else 'write outcome requires reconciliation'}") from None
        except (OSError, ValueError):
            if not read or attempt == 2:
                raise RuntimeError("Request failed; " + ("read incomplete" if read else "write outcome requires reconciliation")) from None
        time.sleep(2 ** attempt)
    raise AssertionError("unreachable")


class Buffer:
    def __init__(self, token):
        if not token:
            raise RuntimeError("BUFFER_API_KEY missing")
        self.token = token

    def query(self, query, variables=None, read=True):
        response = request("https://api.buffer.com", self.token,
                           {"query": query, "variables": variables or {}}, read=read)
        if response.get("errors") or not response.get("data"):
            messages = "; ".join(str(e.get("message", ""))[:180] for e in response.get("errors", []))
            raise RuntimeError("Buffer GraphQL error: " + messages)
        return response["data"]

    def channels(self):
        return self.query(CHANNEL_QUERY)["channels"]

    def posts(self, channel, start, end, with_metrics=True):
        records, cursor, seen = [], None, set()
        query = POSTS % (FIELDS + (" " + METRICS if with_metrics else ""))
        while True:
            page = self.query(query, {"input": {"organizationId": ORG,
                "filter": {"channelIds": [channel], "status": ["sent", "scheduled", "sending", "error"],
                           "dueAt": {"start": stamp(start), "end": stamp(end)}},
                "sort": [{"field": "dueAt", "direction": "desc"}]}, "after": cursor})["posts"]
            records.extend(row["node"] for row in page["edges"])
            if not page["pageInfo"]["hasNextPage"]:
                return records
            cursor = page["pageInfo"]["endCursor"]
            if not cursor or cursor in seen:
                raise RuntimeError("Invalid Buffer pagination; refusing incomplete scan")
            seen.add(cursor)

    def create(self, payload):
        mutation = self.query(CREATE, {"input": payload}, read=False)["createPost"]
        if not mutation.get("post"):
            raise Rejected(str(mutation.get("message") or "Buffer rejected Story")[:250])
        return mutation["post"]


class Ledger:
    """A write-ahead slot ledger; never clear unresolved intent just to retry."""
    def __init__(self, live=False):
        self.live = live
        self.data = {"version": 1, "entries": {}}
        self.token = os.environ.get("GITHUB_TOKEN", "")
        self.url = f"https://api.github.com/repos/{REPO}/contents/{STATE_PATH}"
        if live:
            if not self.token or os.environ.get("GITHUB_REPOSITORY") != REPO:
                raise RuntimeError("Live scheduling requires this GitHub repository")
            record = request(self.url + "?ref=main", self.token, read=True)
            self.sha = record["sha"]
            self.data = json.loads(base64.b64decode(record["content"]))
            if self.data.get("version") != 1 or not isinstance(self.data.get("entries"), dict):
                raise RuntimeError("Invalid Story ledger; refusing writes")

    @property
    def entries(self):
        return self.data["entries"]

    def set(self, key, value):
        self.entries[key] = value
        if self.live:
            body = base64.b64encode((json.dumps(self.data, indent=2, sort_keys=True) + "\n").encode()).decode()
            result = request(self.url, self.token, {"message": "Record Morning Mully Story checkpoint [skip ci]",
                "branch": "main", "sha": self.sha, "content": body}, method="PUT")
            self.sha = result["content"]["sha"]


def slot_key(service, due):
    return f"{due.astimezone(TZ):%Y-%m-%dT%H}:{service}"


def date_of(post):
    for key in ("dueAt", "sentAt", "createdAt"):
        if post.get(key):
            return instant(post[key]).astimezone(TZ)
    return None


def story(post):
    kind = (post.get("metadata") or {}).get("type")
    return kind == "story" or bool(post.get("assets") and (
        post.get("shareMode") == "shareNow" or not (post.get("text") or "").strip()))


def keys(url):
    """Match renamed URL hosts/refs and filenames, ignoring encoding and queries."""
    if not url:
        return set()
    parsed = urlsplit(url)
    path = unquote(parsed.path).rstrip("/").lower()
    if not path:
        return set()
    path = re.sub(r"^/claudecodeguy/morning-mully-social/[^/]+/", "/", path)
    path = re.sub(r"^/morning-mully-social/", "/", path)
    return {path, path.rsplit("/", 1)[-1]}


def approved(url):
    """Previously sent, directly reusable Morning Mully repository / Buffer assets."""
    if not url:
        return False
    p = urlsplit(url)
    if p.scheme != "https":
        return False
    return ((p.hostname == "claudecodeguy.github.io" and p.path.startswith("/morning-mully-social/"))
            or (p.hostname == "raw.githubusercontent.com" and p.path.startswith("/claudecodeguy/morning-mully-social/"))
            or (p.hostname == "buffer-media-uploads.s3.amazonaws.com" and p.path.startswith("/" + ORG + "/")))


def asset_kind(asset):
    kind = asset.get("__typename")
    return {"ImageAsset": "image", "VideoAsset": "video"}.get(kind)


def newsletter(url):
    return bool(re.search(r"/assets/newsletters/carousel-\d{4}-\d{2}-\d{2}-slide6\.(png|jpe?g)$",
                          unquote(urlsplit(url).path), re.I))


def metric(post, typ):
    for row in post.get("metrics") or []:
        if row.get("type") == typ and isinstance(row.get("value"), (int, float)):
            return row["value"]
    return -1


def rank(candidates, service, hour):
    main = "impressions" if service == "facebook" else "views"
    def score(pair):
        post, _ = pair
        recency = date_of(post).timestamp()
        if hour in (19, 20):
            return (recency,)
        return (metric(post, main), metric(post, "shares"), metric(post, "reactions"), recency)
    return sorted(candidates, key=score, reverse=True)


def choose(posts, used, service, hour):
    videos, images, newsletters = [], [], []
    for post in posts:
        if post.get("status") != "sent" or story(post) or not date_of(post):
            continue
        for asset in post.get("assets") or []:
            url = asset.get("source")
            kind = asset_kind(asset)
            if not kind or not approved(url) or used.intersection(keys(url)):
                continue
            if newsletter(url):
                newsletters.append((post, asset))
                continue
            if len(post["assets"]) != 1:  # never split a non-newsletter carousel
                continue
            if kind == "video":
                videos.append((post, asset))
            elif kind == "image":
                images.append((post, asset))
    if hour == 20:
        pool = newsletters
    elif hour == 11:
        # Prefer memes/statistics/comparisons over question/news cards where visible.
        specific = [x for x in images if re.search(r"meme|stat|comparison|compare", x[1]["source"], re.I)]
        pool = specific or images or videos
    elif hour == 19:
        pool = videos or images
    else:
        pool = videos or images
    return rank(pool, service, hour)


def payload(service, asset, due):
    md = {"type": "story"}
    if service == "instagram":
        md["shouldShareToFeed"] = False
        if due.hour == 20:
            # Buffer's link field is Shop Grid metadata, NOT a native link sticker.
            md["link"] = NEWSLETTER_LINK
    return {"channelId": CHANNELS[service], "text": "", "schedulingType": "automatic",
            "mode": "customScheduled", "dueAt": stamp(due),
            "assets": [{asset_kind(asset): {"url": asset["source"]}}], "metadata": {service: md}}


def upcoming(now):
    now = now.astimezone(TZ)
    slots = []
    for day in (now.date(), (now + timedelta(days=1)).date()):
        for hour in HOURS:
            due = datetime.combine(day, datetime.min.time(), TZ).replace(hour=hour)
            if now + MIN_LEAD <= due <= now + LOOKAHEAD:
                slots.append(due)
    return slots


def same_slot(post, due):
    at = date_of(post)
    return at is not None and abs(at - due) < timedelta(minutes=30)


def reconcile(ledger, service, posts, now):
    """Recover a pending or scheduled ledger entry from an actual Buffer object."""
    for key, entry in list(ledger.entries.items()):
        if not key.endswith(":" + service):
            continue
        due = instant(entry["dueAt"]).astimezone(TZ)
        if due < now - timedelta(days=8):
            continue
        matches = [p for p in posts if p.get("id") == entry.get("id") and entry.get("id")]
        if not matches and entry["status"] == "pending":
            matches = [p for p in posts if story(p) and same_slot(p, due)
                       and any(keys(a.get("source")) & keys(entry["source"]) for a in p.get("assets") or [])]
        if len(matches) == 1:
            p = matches[0]
            updated = {**entry, "id": p["id"], "status": p["status"]}
            if updated != entry:
                ledger.set(key, updated)
            if p["status"] == "error":
                print(f"::warning::Story delivery error {key} {p['id']}: {(p.get('error') or {}).get('message','unknown')}")
        elif entry["status"] in {"pending", "scheduled", "sending"}:
            print(f"::warning::Unresolved Story intent {key}; no duplicate submission")


def schedule_channel(api, ledger, service, posts, now, live):
    failures = False
    reconcile(ledger, service, posts, now)
    for due in upcoming(now):
        key = slot_key(service, due)
        day_stories = [p for p in posts if story(p) and date_of(p) and date_of(p).date() == due.date()]
        # Reserve pending ledger intents not yet visible in Buffer.
        intents = [e for k, e in ledger.entries.items() if k.endswith(":" + service)
                   and instant(e["dueAt"]).astimezone(TZ).date() == due.date()
                   and e["status"] != "rejected" and not any(p["id"] == e.get("id") for p in day_stories)]
        if len(day_stories) + len(intents) >= MAX_DAILY:
            print(f"SKIP {key}: daily Story limit")
            continue
        prior = ledger.entries.get(key)
        if prior and prior["status"] != "rejected":
            print(f"SKIP {key}: existing ledger {prior['status']} {prior.get('id','')}")
            if prior["status"] in {"pending", "error"}:
                failures = True
            continue
        if any(same_slot(p, due) for p in day_stories):
            print(f"SKIP {key}: existing Buffer Story in slot")
            continue
        used = set()
        for post in posts:
            if story(post) and date_of(post) and date_of(post) >= due - timedelta(days=7):
                for asset in post.get("assets") or []:
                    used.update(keys(asset.get("source")))
        for k, entry in ledger.entries.items():
            if k.endswith(":" + service) and entry["status"] != "rejected" and instant(entry["dueAt"]) >= due - timedelta(days=7):
                used.update(keys(entry["source"]))
        # Explicit rejection is safe to retry with another eligible creative, not the same.
        if prior:
            for source in prior.get("rejectedSources", []) + [prior["source"]]:
                used.update(keys(source))
        candidates = choose(posts, used, service, due.hour)
        if not candidates:
            print(f"SKIP {key}: no eligible previously sent unused creative")
            continue
        for post, asset in candidates[:3]:
            # An earlier slot in this same run may have reserved this creative.
            if keys(asset["source"]) & used:
                continue
            entry = {"dueAt": stamp(due), "source": asset["source"], "originalId": post["id"], "status": "pending",
                     "rejectedSources": prior.get("rejectedSources", []) + [prior["source"]] if prior else []}
            print(f"{'SCHEDULE' if live else 'PREVIEW'} {key} {asset['source']} from {post['id']}")
            if not live:
                ledger.set(key, {**entry, "status": "preview"})
                break
            # Persist intent before mutation. If this fails, don't submit.
            ledger.set(key, entry)
            try:
                created = api.create(payload(service, asset, due))
            except Rejected as exc:
                prior = {**entry, "status": "rejected", "reason": str(exc)}
                ledger.set(key, prior)
                used.update(keys(asset["source"]))
                print(f"::warning::Rejected {key}: {exc}; trying alternate eligible creative")
                failures = True
                continue
            except RuntimeError as exc:
                print(f"::error::Unknown write outcome {key}: {exc}; will reconcile before any further attempt")
                failures = True
                break
            # The response's exact ID/status is durable; later runs verify actual delivery.
            updated = {**entry, "id": created["id"], "status": created["status"]}
            ledger.set(key, updated)
            posts.append(created)
            print(f"RESULT {key} {created['id']} {created['status']}")
            if (not story(created) or not same_slot(created, due)
                    or created["status"] not in {"scheduled", "sending", "sent"}):
                failures = True
                print(f"::error::Unexpected result for {key}; no duplicate submission")
            break
    return failures


def run(api, ledger, now, live):
    start = datetime.combine(now.astimezone(TZ).date() - timedelta(days=7), datetime.min.time(), TZ)
    end = datetime.combine(now.astimezone(TZ).date() + timedelta(days=2), datetime.min.time(), TZ)
    channels = {c["id"]: c for c in api.channels()}
    failed = False
    for service, cid in CHANNELS.items():
        try:
            channel = channels.get(cid)
            if not channel or channel["service"] != service or any(channel.get(k) for k in ("isDisconnected", "isLocked", "isQueuePaused")):
                raise RuntimeError("channel not connected/unlocked")
            try:
                posts = api.posts(cid, start, end)
            except RuntimeError as exc:
                # Some credentials may not expose metrics; complete a safe scan without them.
                print(f"::warning::{service} metrics scan failed ({exc}); retrying read without metrics")
                posts = api.posts(cid, start, end, with_metrics=False)
            print(f"{service}: {len(posts)} posts read, {sum(story(p) for p in posts)} possible Stories")
            failed |= schedule_channel(api, ledger, service, posts, now, live)
        except Exception as exc:
            failed = True
            print(f"::error::{service}: {type(exc).__name__} {str(exc)[:250]}; other channel continues")
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    if args.live and os.environ.get("PUBLISHING_ENABLED") != "true":
        sys.exit("Live publishing gate is not enabled")
    sys.exit(run(Buffer(os.environ.get("BUFFER_API_KEY")), Ledger(args.live), datetime.now(TZ), args.live))
