#!/usr/bin/env python3
"""Read-only batch delivery monitor, independent of the publisher's writer lock."""
import csv
import json
import os
from datetime import datetime, timedelta, time

import batch_publisher as batch
import plan
import publish


def check(posts, ledger, now=None):
    now = now or datetime.now(batch.TZ)
    entries = {e['post_id']: e for e in ledger.get('entries', [])}
    by_id = {p['id']: p for p in posts}
    issues = []
    # Yesterday stays visible across midnight, including late-night posts.
    for offset in (-1, 0, 1):
        day = now.date() + timedelta(days=offset)
        directory = plan.ROOT / 'content' / 'batches' / day.isoformat()
        schedule = directory / 'schedule.csv'
        if not schedule.is_file():
            if offset <= 0 and now.hour >= 7:
                issues.append(f'{day}: missing batch schedule')
            continue
        rows, skipped = batch.batch_rows(directory, day)
        by_line = {r['line']: r for r in rows}
        with schedule.open(encoding='utf-8-sig', newline='') as handle:
            for line, raw in enumerate(csv.DictReader(handle), 2):
                label = f"{day} row {line} ({raw.get('file', '')})"
                try:
                    due = datetime.combine(day, time.fromisoformat(raw['time_et']), batch.TZ)
                except (ValueError, KeyError):
                    issues.append(label + ': invalid time; row cannot be scheduled')
                    continue
                late = now - due > timedelta(minutes=30)
                row = by_line.get(line)
                if row is None:
                    if late:
                        reason = next((s for s in skipped if s.startswith(f'row {line}:')), 'invalid row')
                        issues.append(label + ': MISSED / over 30 minutes late: ' + reason)
                    continue
                entry = entries.get(row['batch_id'], {})
                for service, channel in row['services']:
                    record = entry.get('channels', {}).get(service, {})
                    post = by_id.get(record.get('id'))
                    if post is None:
                        try:
                            body = record.get('payload') or batch.payload(row, service, channel)
                            post = next((p for p in posts if p.get('status') in {'scheduled', 'sent'} and batch.matches(p, body)), None)
                        except Exception as exc:
                            issues.append(f'{label} {service}: cannot schedule: {exc}')
                            continue
                    status = post.get('status') if post else record.get('status')
                    if status == 'sent':
                        sent = (post or {}).get('sentAt') or record.get('published_at')
                        if sent and publish.instant(sent) - due > timedelta(minutes=30):
                            issues.append(f'{label} {service}: delivered over 30 minutes late ({sent})')
                    elif late:
                        issues.append(f'{label} {service}: MISSED / over 30 minutes late (Buffer: {status or "missing"})')
                    elif status in {'error', 'failed', 'rejected', 'draft', 'needs_approval'}:
                        issues.append(f'{label} {service}: Buffer {status}')
                    elif post and post.get('dueAt') and publish.instant(post['dueAt']) - due > timedelta(minutes=30):
                        issues.append(f'{label} {service}: queued over 30 minutes late ({post["dueAt"]})')
    return {'checked_at': now.isoformat(), 'healthy': not issues, 'issues': issues}


if __name__ == '__main__':
    try:
        api = publish.Buffer(os.environ.get('BUFFER_API_KEY'))
        report = check(api.posts(), publish.Ledger().data)
    except Exception as exc:
        report = {'healthy': False, 'issues': ['Batch delivery check failed: ' + str(exc)]}
    print(json.dumps(report, indent=2))
