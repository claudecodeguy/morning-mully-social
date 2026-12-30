#!/usr/bin/env python3
"""Preview or schedule dated Morning Mully content batches in Buffer."""
import argparse
import csv
import hashlib
import json
import os
import sys
import time as clock
import urllib.request
from datetime import date, datetime, time, timezone, timedelta
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import plan
import publish
import batch_music

TZ = ZoneInfo("America/Toronto")
CHANNELS = {
    "Facebook": ("facebook", publish.CHANNELS["facebook"]),
    "Instagram": ("instagram", publish.CHANNELS["instagram"]),
    "Facebook Reel": ("facebook", publish.CHANNELS["facebook"]),
    "Instagram Reel": ("instagram", publish.CHANNELS["instagram"]),
    "YouTube Short": ("youtube", publish.ALL_CHANNELS["youtube"]),
}
DISPLAY_NAMES = {"facebook": "Facebook", "instagram": "Instagram", "youtube": "YouTube"}
FIELDS = {"time_et", "platforms", "file", "caption", "first_comment"}


def matches(post, body):
    if publish.matching(post, body):
        return True
    expected = {value['id'] for asset in body.get('assets', []) for value in asset.values()
                if isinstance(value, dict) and value.get('id')}
    return (post['channelId'] == body['channelId'] and post['text'] == body['text']
            and bool(expected.intersection(a.get('id') for a in post.get('assets', []))))


def parse_platforms(value):
    names = [part.strip() for part in value.replace(";", ",").replace("|", ",").split(",") if part.strip()]
    if not names or any(name not in CHANNELS for name in names):
        raise ValueError("Unsupported platform list: " + value)
    services = [CHANNELS[name] for name in names]
    ids = [channel_id for _, channel_id in services]
    if len(ids) != len(set(ids)):
        raise ValueError("A row cannot target the same channel more than once")
    return services


def batch_rows(batch_dir, batch_date):
    batch_dir = Path(batch_dir).resolve()
    expected_dir = (plan.ROOT / "content" / "batches" / batch_date.isoformat()).resolve()
    if batch_dir != expected_dir:
        raise ValueError("Batch directory must be content/batches/<date>")
    schedule = batch_dir / "schedule.csv"
    if not schedule.is_file():
        raise FileNotFoundError("Missing batch schedule: " + str(schedule.relative_to(plan.ROOT)))
    rows, skipped = [], []
    with schedule.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not FIELDS.issubset(set(reader.fieldnames)):
            raise ValueError("schedule.csv must include: " + ", ".join(sorted(FIELDS)))
        for line, raw in enumerate(reader, start=2):
            row = {key: (raw.get(key) or "") for key in FIELDS}
            row["youtube_title"] = (raw.get("youtube_title") or "").strip()
            for key in ("time_et", "platforms", "file"):
                row[key] = row[key].strip()
            if row["caption"].lstrip().startswith("ADDED"):
                skipped.append(f"row {line}: caption is still an ADDED placeholder")
                continue
            try:
                relative = Path(row["file"])
                if not row["file"] or relative.is_absolute() or ".." in relative.parts:
                    raise ValueError(f"row {line}: unsafe or empty file path")
                media = (batch_dir / relative).resolve()
                if not media.is_relative_to(batch_dir):
                    raise ValueError(f"row {line}: file escapes the batch directory")
                if not media.is_file():
                    skipped.append(f"row {line}: missing file {row['file']}")
                    continue
                if not row["caption"]:
                    raise ValueError(f"row {line}: caption is empty")
                try:
                    post_time = time.fromisoformat(row["time_et"])
                except ValueError:
                    raise ValueError(f"row {line}: time_et must be HH:MM") from None
                if post_time.second or post_time.microsecond or post_time.tzinfo:
                    raise ValueError(f"row {line}: time_et must be a local HH:MM time")
                row.update(line=line, media_path=media, due_at=datetime.combine(batch_date, post_time, TZ),
                           services=parse_platforms(row["platforms"]))
                row['music'] = batch_music.music_entry(media) if media.suffix.lower() in {'.mp4', '.mov', '.m4v'} else None
                identity = row["media_path"].read_bytes() + b"\0" + row["caption"].encode("utf-8")
                row["batch_id"] = "B" + hashlib.sha256(identity).hexdigest()[:24]
                rows.append(row)
            except Exception as exc:
                skipped.append(f"row {line}: {exc}")

    return rows, skipped


def asset_url(row):
    relative = row["media_path"].relative_to(plan.ROOT).as_posix()
    return plan.CONFIG["pages_base_url"].rstrip("/") + "/" + quote(relative, safe="/")


def wait_for_media(url, timeout=30, interval=15, opener=urllib.request.urlopen):
    """Wait for GitHub Pages to serve a batch asset before Buffer fetches it."""
    deadline = clock.monotonic() + timeout
    while True:
        try:
            request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "MorningMullyPublisher/1.0"})
            with opener(request, timeout=20) as response:
                if response.status == 200:
                    return True
        except Exception:
            pass
        if clock.monotonic() >= deadline:
            return False
        clock.sleep(min(interval, max(0, deadline - clock.monotonic())))


def payload(row, service, channel_id):
    is_video = row["media_path"].suffix.lower() in {".mp4", ".mov", ".m4v"}
    if row["media_path"].suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".m4v"}:
        raise ValueError(f"Unsupported batch media type: {row['file']}")
    reel = row["platforms"] == "Facebook Reel, Instagram Reel, YouTube Short"
    if reel and not is_video:
        raise ValueError("Reel rows require video files")
    asset = {"video": {"url": asset_url(row)}} if is_video else {"image": {"url": asset_url(row)}}
    platform = {"facebook": "Facebook" if service == "facebook" else "", "instagram": "Instagram"}.get(service)
    if service == "youtube":
        title = row.get("youtube_title") or row["caption"]
        if len(title) > 100:
            raise ValueError("YouTube title exceeds 100 characters; supply a shorter youtube_title")
        metadata = {"youtube": {"type": "short", "title": title, "categoryId": "17",
                                "privacy": "public", "madeForKids": False, "notifySubscribers": True}}
        # Buffer does not expose first comments for Shorts; keep them on FB/IG only.
    else:
        kind = "reel" if reel or (service == "instagram" and is_video) else "post"
        service_metadata = {"type": kind}
        if service == "instagram":
            service_metadata["shouldShareToFeed"] = True
        # Buffer rejects first comments on Facebook Reels and Stories.
        if row["first_comment"] and not (service == "facebook" and kind in {"reel", "story"}):
            service_metadata["firstComment"] = row["first_comment"]
        metadata = {service: service_metadata}
    return {"channelId": channel_id, "text": row["caption"], "schedulingType": "automatic",
            "mode": "customScheduled", "dueAt": row["due_at"].isoformat(), "assets": [asset],
            "metadata": metadata}


def preview(batch_date, batch_dir):
    rows, skipped = batch_rows(batch_dir, batch_date)
    planned = []
    now = datetime.now(TZ)
    ledger_path = plan.ROOT / "data" / "publication-ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else {"entries": []}
    published = {entry["post_id"]: entry for entry in ledger.get("entries", [])}
    for row in rows:
        if (row["due_at"] <= now and now - row["due_at"] >= timedelta(hours=6)
                and row["batch_id"] not in published):
            skipped.append(f"row {row['line']}: scheduled time {row['time_et']} ET passed more than 6 hours ago")
            continue
        for service, channel_id in row["services"]:
            previous = published.get(row["batch_id"], {}).get("channels", {}).get(service)
            if previous and previous.get("id") and previous.get("status") == "sent":
                skipped.append(f"row {row['line']}: {row['file']} already recorded for {DISPLAY_NAMES[service]}")
                continue
            try:
                body = payload(row, service, channel_id)
            except Exception as exc:
                skipped.append(f"row {row['line']} {service}: {exc}")
                continue
            planned.append({"time_et": row["due_at"].strftime("%Y-%m-%d %H:%M"), "channel": DISPLAY_NAMES[service],
                            "caption": row["caption"], "first_comment": row["first_comment"],
                            "file": row["file"], "payload": body, "batch_id": row["batch_id"],
                            "media_path": row['media_path'], "music": row['music']})
    return planned, skipped


class LedgerWriteError(RuntimeError):
    pass


def save_checkpoint(ledger):
    try:
        ledger.save()
    except Exception as exc:
        raise LedgerWriteError("Ledger checkpoint failed; stopping writes until next run") from exc


def live_publish(planned):
    if os.environ.get("PUBLISHING_ENABLED") != "true" or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise RuntimeError("Live batch publishing requires PUBLISHING_ENABLED=true on main")
    api = publish.Buffer(os.environ.get("BUFFER_API_KEY"))
    ledger = publish.Ledger()
    publish.validate_state(ledger.data)
    posts = api.posts()
    known = {entry["post_id"]: entry for entry in ledger.data["entries"]}
    log = []
    planned = list(planned)
    covered = {(item['batch_id'], item['channel'].lower()) for item in planned}
    # Interrupted intents must be recovered even when their batch is no longer in the window.
    for entry in ledger.data['entries']:
        if entry.get('kind') != 'batch':
            continue
        for service, record in entry.get('channels', {}).items():
            if record.get('status') == 'pending' and record.get('payload') and (entry['post_id'], service) not in covered:
                body = record['payload']
                planned.append(dict(batch_id=entry['post_id'], channel=DISPLAY_NAMES[service],
                                    file=entry.get('batch_file', ''), time_et=entry['batch_date'] + ' 00:00',
                                    payload=body))
    for item in planned:
        try:
            if item["batch_id"] in known:
                entry = known[item["batch_id"]]
            else:
                entry = {"post_id": item["batch_id"], "kind": "batch", "batch_date": item["time_et"][:10],
                         "batch_file": item["file"], "due": {}, "channels": {}}
                ledger.data["entries"].append(entry)
                known[item["batch_id"]] = entry
            service = item["channel"].lower().replace(" ", "_")
            # Platform labels map directly to the ledger service names.
            service = {"facebook_reel": "facebook", "instagram_reel": "instagram", "youtube_short": "youtube"}.get(service, service)
            record = entry["channels"].get(service)
            body = item["payload"]
            if record:
                if record.get("status") == "sent":
                    if record.get("id"):
                        log.append(f"ALREADY RECORDED {item['batch_id']} {service} {item['time_et']}")
                        continue
                    continue
                # Refresh only uncertain writes; all other records use the complete run snapshot.
                previous_body = record.get('payload', body)
                if record.get('status') in {'pending', 'accepted'}:
                    posts = api.posts()
                candidates = [post for post in posts if post.get('id') == record.get('id')
                              or matches(post, previous_body) or matches(post, body)]
                prior = next((post for post in candidates if post.get('status') in {'scheduled', 'sent', 'sending'}), None)
                if prior and prior.get('id'):
                    updates = dict(id=prior['id'], status=prior['status'], published_at=prior.get('sentAt'))
                    if any(record.get(key) != value for key, value in updates.items()):
                        record.update(updates)
                        save_checkpoint(ledger)
                    action = 'HELD' if prior['status'] == 'sending' else 'RECONCILED'
                    log.append(f"{action} {item['batch_id']} {service} {prior['id']} ({prior['status']})")
                    continue
                if any(post.get('status') not in {'error', 'failed', 'rejected'} for post in candidates):
                    log.append(f"HELD {item['batch_id']} {service}: matching Buffer post is not terminal")
                    continue
                if record.get('id') and not candidates and record.get('status') != 'pending':
                    log.append(f"HELD {item['batch_id']} {service}: recorded Buffer ID is absent; awaiting readback")
                    continue
                if record.get("status") == "rejected" and all(
                        previous_body.get(key) == body.get(key) for key in ("channelId", "text", "metadata")):
                    log.append(f"WARNING KNOWN_REJECTION {item['batch_id']} {service}: unchanged payload needs correction")
                    continue
            previous_body = (record or {}).get('payload', body)
            candidates = [post for post in posts if matches(post, body) or matches(post, previous_body)]
            duplicate = next((post for post in candidates if post.get("status") in {"scheduled", "sent", "sending"}),
                             next(iter(candidates), None))
            if duplicate and duplicate.get("status") in {"scheduled", "sent", "sending"}:
                entry["channels"][service] = {"id": duplicate["id"], "status": duplicate["status"], "payload": body, "published_at": duplicate.get("sentAt")}
                save_checkpoint(ledger)
                action = "HELD" if duplicate["status"] == "sending" else "RECONCILED"
                log.append(f"{action} {item['batch_id']} {service} {duplicate['id']}")
                continue
            if duplicate and duplicate.get("status") not in {"error", "failed", "rejected"}:
                raise RuntimeError(f"Matching Buffer post already exists without a ledger record: {item['batch_id']}/{service}")
            due = datetime.fromisoformat(body["dueAt"])
            now = datetime.now(TZ)
            if due <= now:
                if now - due >= timedelta(hours=6):
                    if record and record.get("status") == "missed":
                        log.append(f"WARNING KNOWN_MISSED {item['batch_id']} {service}: already recorded as missed; alert remains active")
                        continue
                    entry["channels"][service] = {"status": "missed", "payload": body}
                    save_checkpoint(ledger)
                    log.append(f"MISSED {item['batch_id']} {service}: more than 6 hours late")
                    continue
                due = now.replace(second=0, microsecond=0) + timedelta(minutes=30)
                occupied = [publish.instant(p["dueAt"]).astimezone(TZ) for p in posts
                            if p.get("dueAt") and p.get("status") == "scheduled" and p.get("channelId") == body["channelId"]
                            and "/content/batches/" in " ".join(publish.asset_urls(p))]
                while any(abs((slot - due).total_seconds()) < 3600 for slot in occupied):
                    due += timedelta(minutes=30)
                body["dueAt"] = due.isoformat()
                log.append(f"RESCHEDULED {item['batch_id']} {service} to {body['dueAt']}")
            if item.get('music'):
                if not entry.get('mixed_asset_id'):
                    entry['mixed_asset_id'] = batch_music.prepare(
                        item['media_path'], item['music'], api.token, publish.ORG)
                    save_checkpoint(ledger)
                body['assets'] = [{'video': {'id': entry['mixed_asset_id']}}]
            asset = body['assets'][0]
            media_url = next(iter(asset.values())).get('url')
            entry["due"][service] = body["dueAt"]
            entry["channels"][service] = {"status": "waiting_media", "payload": body}
            save_checkpoint(ledger)
            if media_url and not wait_for_media(media_url):
                log.append(f"PENDING {item['batch_id']} {service}: Pages media not ready after media check; retry next run")
                continue
            entry["channels"][service]["status"] = "pending"
            save_checkpoint(ledger)
            try:
                created = api.create(body)
            except publish.BufferRejected as exc:
                entry["channels"][service].update(status="rejected", error=str(exc))
                save_checkpoint(ledger)
                log.append(f"FAILED {item['batch_id']} {service}: Buffer rejected: {exc}")
                continue
            entry["channels"][service] = {"id": created["id"], "status": "accepted", "payload": body}
            save_checkpoint(ledger)
            check = next((post for post in api.posts() if post["id"] == created["id"]), None)
            if (not check or check.get("status") != "scheduled" or not matches(check, body)
                    or publish.instant(check["dueAt"]) != publish.instant(body["dueAt"])):
                raise RuntimeError("Batch Buffer scheduling readback failed; recorded ID retained")
            entry["channels"][service]["status"] = "scheduled"
            save_checkpoint(ledger)
            posts.append(check)
            log.append(f"SCHEDULED {item['batch_id']} {service} {item['time_et']}")
        except LedgerWriteError:
            raise
        except Exception as exc:
            log.append(f"FAILED {item['batch_id']} {item['channel']}: {exc}")
    return log


def batch_dates(requested=None, window=False, now=None):
    today = (now or datetime.now(TZ)).date()
    days = {today, today + timedelta(days=1)} if window else set()
    if requested:
        days.add(date.fromisoformat(requested))
    return sorted(days or {today})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", help="Additional explicit batch date (YYYY-MM-DD)")
    parser.add_argument("--window", action="store_true", help="Process today and tomorrow, plus --date")
    parser.add_argument("--live", action="store_true", help="Create Buffer posts; requires main activation gate")
    args = parser.parse_args()
    planned, skipped = [], []
    for batch_date in batch_dates(args.date, args.window):
        batch_dir = plan.ROOT / "content" / "batches" / batch_date.isoformat()
        if args.window and not (batch_dir / "schedule.csv").is_file():
            print(f"No daily batch for {batch_date}")
            continue
        try:
            items, messages = preview(batch_date, batch_dir)
            planned.extend(items)
            skipped.extend(f"{batch_date} {message}" for message in messages)
        except Exception as exc:
            if not args.window:
                raise
            skipped.append(f"{batch_date}: {exc}")
    for item in planned:
        print(json.dumps({key: item[key] for key in ("time_et", "channel", "caption", "first_comment", "file")}, ensure_ascii=False))
    for message in skipped:
        print("SKIPPED " + message)
    if args.live:
        log = live_publish(planned)
        for line in log:
            print("::warning::" + line if line.startswith("WARNING ") else line)
        if any(line.startswith(("FAILED ", "MISSED ", "PENDING ")) for line in log):
            return 1
    else:
        print(f"DRY RUN: {len(planned)} Buffer post(s) planned; zero Buffer writes")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("::error::" + str(exc), file=sys.stderr)
        sys.exit(1)

