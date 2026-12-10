#!/usr/bin/env python3
"""Preview or schedule dated Morning Mully content batches in Buffer."""
import argparse
import csv
import hashlib
import json
import os
import sys
import urllib.request
from datetime import date, datetime, time, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import plan
import publish

TZ = ZoneInfo("America/Toronto")
CHANNELS = {
    "Facebook": ("facebook", publish.CHANNELS["facebook"]),
    "Instagram": ("instagram", publish.CHANNELS["instagram"]),
    "Facebook Reel": ("facebook", publish.CHANNELS["facebook"]),
    "Instagram Reel": ("instagram", publish.CHANNELS["instagram"]),
    "YouTube Short": ("youtube", publish.ALL_CHANNELS["youtube"]),
}
DISPLAY_NAMES = {"facebook": "Facebook", "instagram": "Instagram", "youtube": "YouTube"}
REQUIRED_FIELDS = {"time_et", "platforms", "file", "caption", "first_comment"}
OPTIONAL_FIELDS = {"youtube_title"}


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
        if not reader.fieldnames or not REQUIRED_FIELDS.issubset(set(reader.fieldnames)):
            raise ValueError("schedule.csv must include: " + ", ".join(sorted(REQUIRED_FIELDS)))
        for line, raw in enumerate(reader, start=2):
            row = {key: (raw.get(key) or "") for key in REQUIRED_FIELDS | OPTIONAL_FIELDS}
            for key in ("time_et", "platforms", "file", "youtube_title"):
                row[key] = row[key].strip()
            if row["caption"].lstrip().startswith("ADDED"):
                skipped.append(f"row {line}: caption is still an ADDED placeholder")
                continue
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
            row.update(line=line, row_index=line - 1, media_path=media,
                       due_at=datetime.combine(batch_date, post_time, TZ),
                       services=parse_platforms(row["platforms"]))
            identity = row["media_path"].read_bytes() + b"\0" + row["caption"].encode("utf-8")
            row["batch_id"] = "B" + hashlib.sha256(identity).hexdigest()[:24]
            rows.append(row)
    return rows, skipped


def asset_url(row):
    relative = row["media_path"].relative_to(plan.ROOT).as_posix()
    return plan.CONFIG["pages_base_url"].rstrip("/") + "/" + quote(relative, safe="/")


def batch_channel_entry(entries, batch_date, row, service):
    """Find an already scheduled batch row across content edits and legacy ledger entries."""
    date_key = batch_date.isoformat()
    for entry in entries:
        if entry.get("kind") != "batch" or entry.get("batch_date") != date_key:
            continue
        recorded_row = entry.get("batch_row")
        if recorded_row is not None:
            if recorded_row == row["row_index"]:
                return entry, entry.get("channels", {}).get(service)
            continue

    due_at = row["due_at"].astimezone(timezone.utc)
    for entry in entries:
        if entry.get("kind") != "batch" or entry.get("batch_date") != date_key:
            continue
        if entry.get("batch_row") is not None:
            continue
        if entry.get("batch_file") == row["file"]:
            return entry, entry.get("channels", {}).get(service)
        recorded_times = list(entry.get("due", {}).values())
        for channel in entry.get("channels", {}).values():
            payload = channel.get("payload") or {}
            if payload.get("dueAt"):
                recorded_times.append(payload["dueAt"])
        for value in recorded_times:
            try:
                if datetime.fromisoformat(value).astimezone(timezone.utc) == due_at:
                    return entry, entry.get("channels", {}).get(service)
            except (TypeError, ValueError):
                continue
    return None, None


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
        metadata = {"youtube": {"type": "short", "title": row.get("youtube_title") or row["caption"], "categoryId": "17",
                                "privacy": "public", "madeForKids": False, "notifySubscribers": True}}
        if row["first_comment"]:
            raise ValueError("Buffer first comments are supported for Facebook and Instagram, not YouTube Shorts")
    else:
        kind = "reel" if reel or (service == "instagram" and is_video) else "post"
        service_metadata = {"type": kind}
        if service == "instagram":
            service_metadata["shouldShareToFeed"] = True
        if row["first_comment"]:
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
    ledger_entries = ledger.get("entries", [])
    for row in rows:
        if row["due_at"] <= now:
            skipped.append(f"row {row['line']}: scheduled time {row['time_et']} ET has passed")
            continue
        for service, channel_id in row["services"]:
            previous_entry, previous = batch_channel_entry(ledger_entries, batch_date, row, service)
            if previous and previous.get("id"):
                skipped.append(f"row {row['line']}: {row['file']} already recorded for {DISPLAY_NAMES[service]}")
                continue
            body = payload(row, service, channel_id)
            planned.append({"time_et": row["due_at"].strftime("%Y-%m-%d %H:%M"),
                            "batch_date": batch_date.isoformat(), "batch_row": row["row_index"],
                            "channel": DISPLAY_NAMES[service], "caption": row["caption"],
                            "first_comment": row["first_comment"],
                            "youtube_title": row.get("youtube_title") or row["caption"],
                            "file": row["file"], "payload": body, "batch_id": row["batch_id"]})
    return planned, skipped


def live_publish(planned):
    if os.environ.get("PUBLISHING_ENABLED") != "true" or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise RuntimeError("Live batch publishing requires PUBLISHING_ENABLED=true on main")
    api = publish.Buffer(os.environ.get("BUFFER_API_KEY"))
    ledger = publish.Ledger()
    publish.validate_state(ledger.data)
    posts = api.posts()
    known = {entry["post_id"]: entry for entry in ledger.data["entries"]}
    log = []
    for item in planned:
        service = item["channel"].lower().replace(" ", "_")
        # Platform labels map directly to the ledger service names.
        service = {"facebook_reel": "facebook", "instagram_reel": "instagram", "youtube_short": "youtube"}.get(service, service)
        row = {"row_index": item["batch_row"], "file": item["file"],
               "due_at": datetime.fromisoformat(item["payload"]["dueAt"])}
        entry = known.get(item["batch_id"])
        if entry is None:
            entry, _ = batch_channel_entry(
                ledger.data["entries"], date.fromisoformat(item["batch_date"]), row, service)
        if entry is None:
            entry = {"post_id": item["batch_id"], "kind": "batch", "batch_date": item["batch_date"],
                     "batch_row": item["batch_row"], "batch_file": item["file"], "due": {}, "channels": {}}
            ledger.data["entries"].append(entry)
        known[item["batch_id"]] = entry
        record = entry["channels"].get(service)
        body = item["payload"]
        if record:
            if record.get("status") == "pending":
                raise RuntimeError(f"Uncertain Buffer write for {item['batch_id']}/{service}; reconcile manually")
            if record.get("id"):
                log.append(f"ALREADY RECORDED {item['batch_id']} {service} {item['time_et']}")
                continue
        duplicate = next((post for post in posts if publish.matching(post, body)), None)
        if duplicate:
            raise RuntimeError(f"Matching Buffer post already exists without a ledger record: {item['batch_id']}/{service}")
        if datetime.fromisoformat(body["dueAt"]) <= datetime.now(TZ):
            log.append(f"MISSED {item['batch_id']} {service}: scheduled time passed")
            continue
        entry["due"][service] = body["dueAt"]
        entry["channels"][service] = {"status": "pending", "payload": body}
        ledger.save()
        created = api.create(body)
        entry["channels"][service] = {"id": created["id"], "status": "accepted", "payload": body}
        ledger.save()
        check = next((post for post in api.posts() if post["id"] == created["id"]), None)
        if (not check or check.get("status") != "scheduled" or not publish.matching(check, body)
                or publish.instant(check["dueAt"]) != publish.instant(body["dueAt"])):
            raise RuntimeError("Batch Buffer scheduling readback failed; recorded ID retained")
        entry["channels"][service]["status"] = "scheduled"
        ledger.save()
        posts.append(check)
        log.append(f"SCHEDULED {item['batch_id']} {service} {item['time_et']}")
    return log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", help="Batch date in YYYY-MM-DD (defaults to today in America/Toronto)")
    parser.add_argument("--live", action="store_true", help="Create Buffer posts; requires the main-branch activation gate")
    args = parser.parse_args()
    batch_date = date.fromisoformat(args.date) if args.date else datetime.now(TZ).date()
    batch_dir = plan.ROOT / "content" / "batches" / batch_date.isoformat()
    planned, skipped = preview(batch_date, batch_dir)
    for item in planned:
        display = {key: item[key] for key in ("time_et", "channel", "caption", "first_comment", "file")}
        if item["channel"] == "YouTube":
            display["youtube_title"] = item["youtube_title"]
        print(json.dumps(display, ensure_ascii=False))
    for message in skipped:
        print("SKIPPED " + message)
    if args.live:
        for line in live_publish(planned):
            print(line)
    else:
        print(f"DRY RUN: {len(planned)} Buffer post(s) planned; zero Buffer writes")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("::error::" + str(exc), file=sys.stderr)
        sys.exit(1)
