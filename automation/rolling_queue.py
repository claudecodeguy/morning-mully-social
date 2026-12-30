"""Activation-gated mixed media queue, sharing the existing durable ledger."""
import copy
import json
from datetime import datetime, timedelta, timezone, time
from zoneinfo import ZoneInfo
import plan
import video_library


def video_payload(row, service, due):
    import publish
    metadata = {'instagram': {'type':'reel','shouldShareToFeed':True},
                'facebook': {'type':'reel'},
                'youtube': {'type':'short','title':row['youtube_title'], 'categoryId':'17',
                            'privacy':'public','madeForKids':False,'notifySubscribers':True}}
    return {'channelId':publish.ALL_CHANNELS[service], 'text':video_library.captions(row)[service],
            'needsApproval':False, 'schedulingType':'automatic','mode':'customScheduled','dueAt':due,
            'assets':[{'video':{'url':row['public_url']}}], 'metadata':{service:metadata[service]}}


def newsletter_deadline(service, now):
    """First possible newsletter slot still needing capacity on this channel."""
    tz = ZoneInfo(plan.CONFIG['timezone'])
    for n in range(8):
        day = now.astimezone(tz).date() + timedelta(days=n)
        if plan.CONFIG['calendar'][day.strftime('%A')] != 'newsletter':
            continue
        path = plan.ROOT / 'data' / f'newsletter-{day}-publication.json'
        history = json.loads(path.read_text()) if path.exists() else {}
        if history.get('channels', {}).get(service, {}).get('status') == 'sent':
            continue
        return datetime.combine(day, time(11), tz)
    raise RuntimeError('No newsletter deadline found')


def capacity_limit(service, kind, due, posts, now):
    # Buffer Essentials removed the Free-plan post cap. Keep a generous operational ceiling.
    return 100

def video_services(day, slot):
    """Choose channel targets while retaining the pre-rollout one-Short history."""
    import publish
    targets = plan.CONFIG.get('video_posts_per_day', {})
    short_rollout = plan.CONFIG.get('youtube_second_short_from', '9999-12-31')
    return {service: cid for service, cid in publish.ALL_CHANNELS.items()
            if slot <= int(targets.get(service, 1)) and not (
                service == 'youtube' and slot > 1 and day.isoformat() < short_rollout)}


def safe_time(service, due, posts, now, exclude_id=None):
    """Reserve against every live post, including external Tiger posts and actual sends."""
    import publish
    if due <= now + timedelta(minutes=15):
        return False
    if any(p['channelId'] == publish.ALL_CHANNELS[service] and p['status'] == 'sending'
           and not (p.get('sentAt') or p.get('dueAt')) for p in posts):
        return False  # An in-flight post with no timestamp cannot be safely placed.
    busy = [publish.instant(p.get('sentAt') or p['dueAt']) for p in posts
            if p['channelId'] == publish.ALL_CHANNELS[service] and p.get('id') != exclude_id
            and p['status'] in ('scheduled', 'sending', 'sent')
            and (p.get('sentAt') or p.get('dueAt'))]
    if any(abs(due-t) < timedelta(hours=2) for t in busy):
        return False
    if service == 'youtube':
        # Free plan: two Shorts per rolling 24h. Add a grace margin for late sends.
        limit = min(2, max(1, int(plan.CONFIG.get('youtube_rolling_24h_limit', 2))))
        window = timedelta(hours=24, minutes=5)
        times = sorted([t for t in busy if abs(due-t) <= window] + [due])
        for start in times:
            if start <= due <= start + window and sum(start <= t <= start + window for t in times) > limit:
                return False
    return True


def video_slots(day, now, posts, services, slot=1):
    """Use per-platform local times from the effective date, with safe same-day fallbacks."""
    import publish
    tz = ZoneInfo(plan.CONFIG['timezone'])
    cutoff = plan.CONFIG.get('posting_times_effective_from', '9999-12-31')
    new_schedule = day.isoformat() >= cutoff
    legacy = list(dict.fromkeys([plan.CONFIG['video_time'], '18:00', '17:30',
                                 '20:00', '21:00', '16:30', '15:00', '12:00',
                                 '09:00', '08:00', '10:00']))
    alternatives = {
        'facebook': {1: ['09:00','11:00','08:00','12:00','14:00','16:00'],
                     2: ['20:00','21:00','18:00','17:00']},
        'instagram': {1: ['11:00','13:00','10:00','14:00','09:00','15:00'],
                      2: ['20:00','21:00','18:00','17:00']},
        'youtube': {1: ['11:00','13:00','10:00','14:00','09:00','15:00'],
                    2: ['20:00','21:00','18:00','17:00']}
    }

    def clock_times(service):
        if not new_schedule:
            return legacy
        configured = plan.video_clocks(day, service)
        index = min(slot - 1, len(configured) - 1)
        return list(dict.fromkeys([configured[index]] +
                    alternatives[service][index + 1]))

    def possible(t, service):
        cid = services[service]
        return (safe_time(service, t, posts, now)
                and publish.occupied(posts,cid) < capacity_limit(service,'video',t,posts,now)
                )

    # Preserve the original same-time, all-channel behavior before December 2.
    if not new_schedule:
        for value in legacy:
            t = datetime.combine(day, time.fromisoformat(value), tz)
            if all(possible(t, service) for service in services):
                iso = t.astimezone(timezone.utc).isoformat()
                return {service:iso for service in services}, False

    result = {}
    reduced_spacing = False
    for service in services:
        candidates = [datetime.combine(day, time.fromisoformat(value), tz)
                      for value in clock_times(service)]
        chosen = next((t for t in candidates if possible(t, service)), None)
        preferred = candidates[0]
        planned = chosen or preferred  # Keep an intent if the channel is temporarily full.
        result[service] = planned.astimezone(timezone.utc).isoformat()
    return result, reduced_spacing


def reserved_campaign_defer_until(entry, ledger, now):
    """The publisher and monitor must agree on explicit campaign holds."""
    batch = ledger.get('dec16_batch', {})
    sequence = batch.get('sequence', [])
    start, end = batch.get('start', ''), batch.get('end', '')
    today = now.astimezone(ZoneInfo(plan.CONFIG['timezone'])).date().isoformat()
    if (entry.get('kind') == 'video' and sequence and start and end
            and entry['post_id'] not in sequence and start <= today <= end):
        return end
    return None


def refill(api, ledger, images, videos, now, live=False):
    import publish
    publish.validate_state(ledger.data)
    if not live:
        ledger = copy.deepcopy(ledger)
    posts = api.posts()
    channels = {c['id']:c for c in api.channels()}
    for service,cid in publish.ALL_CHANNELS.items():
        c = channels.get(cid)
        if not c or c['service'] != service or any(c[k] for k in ('isDisconnected','isLocked','isQueuePaused')):
            raise RuntimeError('Channel unavailable: ' + service)
    publish.reconcile(ledger, posts, recover_videos=True, persist=live)
    # Preserve the historical boundary as metadata, but place new posts into free
    # slots around the existing queue instead of waiting behind its final date.
    boundary = ledger.data.get('video_schedule_after')
    if boundary is None:
        boundary = max([now] + [publish.instant(p['dueAt']) for p in posts
            if p.get('dueAt') and p['status'] != 'sent']).isoformat()
        ledger.data['video_schedule_after'] = boundary
    floor = now + timedelta(minutes=15)
    tz = ZoneInfo(plan.CONFIG['timezone'])
    rows = {r['post_id']:r for r in images + videos}
    used = {e['post_id'] for e in ledger.data['entries']}
    banks = {kind:[r for r in images if r['content_type'] == kind and plan.eligible(r)
                         and r['post_id'] not in used] for kind in ('meme','stat')}
    existing_video_urls = {url for post in posts for url in publish.asset_urls(post)}
    banks['video'] = [r for r in videos if r['approval_status'] == 'APPROVED'
                      and not r.get('duplicate_of') and r['post_id'] not in used
                      and r['public_url'] not in existing_video_urls]
    priorities = {pid:index for index,pid in enumerate(plan.CONFIG.get('video_priority', []))}
    banks['video'].sort(key=lambda row:(priorities.get(row['post_id'],len(priorities)),int(row['post_id'][1:])))
    test_days = int(plan.CONFIG.get('content_test_days',14))
    test_dates = set(ledger.data.get('content_test_dates', []))
    for item in ledger.data['entries']:
        if item.get('content_test') and item.get('due'):
            test_dates.update(publish.instant(t).astimezone(tz).date().isoformat() for t in item['due'].values())
    ledger.data['content_test_dates'] = sorted(test_dates)
    log = [f'HELD BATCH {e["post_id"]}/{service}: uncertain write requires review; no retry'
           for e in ledger.data['entries'] if e.get('kind') == 'batch'
           for service, record in e['channels'].items() if record.get('status') == 'pending']
    if len(test_dates) >= test_days:
        log.append('14-day content test complete; continuing regular rolling queue.')


    def services(entry):
        if entry['kind'] != 'video':
            return publish.CHANNELS
        if 'target_services' in entry:
            return {s:publish.ALL_CHANNELS[s] for s in entry['target_services']}
        local_day = min(publish.instant(t).astimezone(tz).date()
                        for t in entry['due'].values())
        return {service: cid for service, cid in {**video_services(local_day, int(entry.get('slot', 1))),
                                                **{s:publish.ALL_CHANNELS[s] for s in entry['due']}}.items()
                if service not in entry.get('excluded_services', [])}

    def priority_predecessors(entry, service):
        # A manually reserved batch must be delivered in its explicit per-channel order.
        # Outside such a batch this is a no-op; published history remains untouched.
        sequence = ledger.data.get('batch6_reorder_history', {}).get('sequence', [])
        pid = entry['post_id']
        preceding = sequence[:sequence.index(pid)] if pid in sequence else sequence
        lookup = {e['post_id']: e for e in ledger.data['entries']}
        times = []
        for prior in preceding:
            item = lookup.get(prior, {})
            record = item.get('channels', {}).get(service, {})
            if record.get('status') == 'sent':
                continue
            if record.get('status') != 'scheduled' or not item.get('due', {}).get(service):
                return False, None
            times.append(publish.instant(item['due'][service]))
        return True, max(times, default=None)


    def send(entry, recovery=True):
        if entry['kind'] == 'video':
            entry.setdefault('schedule_day', min(publish.instant(t).astimezone(tz).date()
                for t in entry['due'].values()).isoformat())
        row = rows.get(entry['post_id'])
        if not row or (entry['kind'] == 'video' and (row['approval_status'] != 'APPROVED' or row.get('duplicate_of'))) or (
                entry['kind'] != 'video' and not plan.eligible(row)):
            raise RuntimeError('Partial content missing or approval revoked: ' + entry['post_id'])
        if entry['kind'] == 'video' and entry.get('sha256') != row['sha256']:
            raise RuntimeError('Partial video bytes changed; manual review required')
        complete = True
        for service,cid in services(entry).items():
            record = entry['channels'].get(service)
            retry_id = record['id'] if record and record['status'] == 'retryable' else None
            if record and not retry_id:
                continue  # scheduled/sent/accepted IDs are NEVER recreated
            order_floor = None
            if entry['kind'] == 'video':
                ready, order_floor = priority_predecessors(entry, service)
                if not ready:
                    log.append(f'WAITING: {entry["post_id"]}/{service}; earlier priority batch delivery')
                    complete = False
                    continue
            not_before = entry.get('retry_after', {}).get(service)
            if not_before and now < publish.instant(not_before):
                log.append(f'WAITING: {entry["post_id"]}/{service}; Buffer limit cooldown')
                complete = False
                continue
            fresh = api.posts() if live else posts
            if publish.occupied(fresh,cid) - bool(retry_id) >= capacity_limit(service, entry['kind'], now, fresh, now):
                log.append(f'WAITING: {entry["post_id"]}/{service}; channel at capacity')
                complete = False
                continue
            if retry_id:
                failed = next((p for p in fresh if p['id'] == retry_id), None)
                if not failed or not publish.quota_failure(failed) or not publish.matching(failed, record['payload']):
                    log.append(f'BLOCKED: {entry["post_id"]}/{service}; failed ID needs review')
                    complete = False
                    continue
            if service not in entry['due']:
                # Safely backfill the newly enabled YouTube channel on a future
                # second-slot entry; never retroactively publish a past slot.
                day = min(publish.instant(t).astimezone(tz).date()
                          for t in entry['due'].values())
                if day < now.astimezone(tz).date():
                    log.append(f'MISSED: {entry["post_id"]}/{service}; past slot retained')
                    complete = False
                    continue
                new_times, _ = video_slots(day, now, fresh, {service:cid},
                                           slot=int(entry.get('slot',1)))
                entry['due'][service] = new_times[service]
            due = entry['due'][service]
            if entry['kind'] == 'video':
                day = publish.instant(due).astimezone(tz).date()
                candidates = [publish.instant(due)]
                start = max(day, now.astimezone(tz).date(),
                            order_floor.astimezone(tz).date() if order_floor else day)
                # Missing deliveries can move forward independently; successful
                # channels and all existing scheduled posts remain untouched.
                for offset in range(15 if recovery else 1):
                    slots, _ = video_slots(start + timedelta(days=offset), now, fresh,
                                          {service:cid}, slot=int(entry.get('slot',1)))
                    candidates.append(publish.instant(slots[service]))
                chosen = next((t for t in candidates if safe_time(service,t,fresh,now,retry_id)
                    and (order_floor is None or t > order_floor)
                    and (not retry_id or t > now + timedelta(hours=24))
                    and publish.occupied(fresh,cid) - bool(retry_id) <
                        capacity_limit(service,'video',t,fresh,now)), None)
                if chosen is None:
                    log.append(f'WAITING: {entry["post_id"]}/{service}; capacity or safe slot unavailable')
                    complete = False
                    continue
                due = chosen.astimezone(timezone.utc).isoformat()
                entry['due'][service] = due
            elif not safe_time(service, publish.instant(due), fresh, now):
                candidates = [datetime.combine(now.astimezone(tz).date() + timedelta(days=n),
                    time.fromisoformat(clock), tz) for n in range(15)
                    for clock in (plan.CONFIG.get('daily_image_time','15:00'),'16:00','14:00','09:00')]
                chosen = next((t for t in candidates if safe_time(service,t,fresh,now)), None)
                if chosen is None:
                    log.append(f'WAITING: {entry["post_id"]}/{service}; safe image slot unavailable')
                    complete = False
                    continue
                due = chosen.astimezone(timezone.utc).isoformat()
                entry['due'][service] = due
            if publish.instant(due) <= now + timedelta(minutes=15):
                if entry['kind'] != 'video':
                    raise RuntimeError('Partial schedule expired; manual review required')
                log.append(f'BLOCKED: {entry["post_id"]}/{service}; no remaining same-day slot')
                complete = False
                continue
            body = ({**record['payload'], 'dueAt':due} if retry_id else
                    video_payload(row,service,due) if entry['kind'] == 'video'
                    else publish.payload(row,service,due))
            limit = capacity_limit(service,entry['kind'],publish.instant(due),fresh,now)
            if publish.occupied(fresh,cid) - bool(retry_id) >= limit:
                log.append('CAPACITY: ' + service + '; partial retained for next run')
                complete = False
                continue
            if any(p.get('id') != retry_id and (publish.matching(p,body) or (entry['kind'] == 'video' and p['channelId'] == cid
                   and row['public_url'] in publish.asset_urls(p))) for p in fresh):
                raise RuntimeError('Unrecorded duplicate detected for ' + row['post_id'] + '/' + service + '; reconcile before creating')
            log.append(f"{'SCHEDULE' if live else 'WOULD SCHEDULE'} {row['post_id']} {service} "
                       f"{publish.instant(due).astimezone(tz).isoformat()}")
            if live:
                entry['channels'][service] = {'status':'pending','payload':body,
                    **({'id':retry_id, 'operation':'reschedule'} if retry_id else {})}
                ledger.save()  # durable intent BEFORE mutation; ambiguity is never retried
                try:
                    post = api.reschedule(retry_id,body) if retry_id else api.create(body)
                except publish.BufferDeferred:
                    if retry_id:
                        entry['channels'][service] = record
                    else:
                        del entry['channels'][service]
                    entry.setdefault('retry_after', {})[service] = (now + timedelta(hours=24,minutes=5)).isoformat()
                    ledger.save()
                    log.append(f'WAITING: {entry["post_id"]}/{service}; explicit Buffer limit rejection')
                    complete = False
                    continue
                entry['channels'][service] = {'id':post['id'],'status':'accepted','payload':body,
                                             'scheduled_at':now.isoformat()}
                ledger.save()
                check = next((p for p in api.posts() if p['id'] == post['id']),None)
                if not check or check['status'] != 'scheduled' or not publish.matching(check,body) or not check.get('assets') or publish.instant(check['dueAt']) != publish.instant(due):
                    raise RuntimeError('Scheduling readback failed; saved ID retained')
                if entry['kind'] == 'video' and not all(a.get('__typename') == 'VideoAsset' for a in check['assets']):
                    raise RuntimeError('Video asset readback failed; saved ID retained')
                entry['channels'][service]['status'] = 'scheduled'
                ledger.save()
                posts[:] = [p for p in posts if p['id'] != check['id']] + [check]
            else:
                posts.append({**body,'id':'preview-'+row['post_id']+service,'status':'scheduled'})
                entry['channels'][service] = {'status':'scheduled','id':'preview','payload':body}
        return complete

    # Restore any missing channel, without resending completed channels.
    def refill_priority(entry):
        day = min(publish.instant(t).astimezone(tz).date() for t in entry['due'].values())
        if entry['kind'] == 'video':
            priority = 0 if int(entry.get('slot', 1)) == 1 else 2
        else:
            priority = 1
        return day, priority

    # Keep the explicitly reserved Dec 16 batch isolated from older reaction reels.
    reserved_batch = ledger.data.get('dec16_batch', {})
    reserved_ids = set(reserved_batch.get('sequence', []))
    reserved_start = reserved_batch.get('start', '')
    reserved_end = reserved_batch.get('end', '')

    # Fill each date's required video/image pair before optional second reels.
    for entry in sorted((e for e in ledger.data['entries'] if e.get('kind') != 'batch'), key=refill_priority):
        if reserved_campaign_defer_until(entry, ledger.data, now):
            continue  # Resume older partial deliveries after the reserved batch.
        if set(entry['channels']) != set(services(entry)) or any(
                r['status'] == 'retryable' for r in entry['channels'].values()):
            row = rows.get(entry['post_id'])
            approved = bool(row and (row['approval_status'] == 'APPROVED' if entry['kind'] == 'video'
                                     else plan.eligible(row)))
            if not approved:
                log.append('BLOCKED PARTIAL ' + entry['post_id'] + ': content missing or approval revoked; existing channel posts preserved')
                continue
            send(entry)
    daily_targets = plan.CONFIG.get('video_posts_per_day', {'instagram':1,'facebook':1,'youtube':1})
    default_slots = max(int(daily_targets.get(service,1)) for service in publish.ALL_CHANNELS)
    for queue_pass in ('daily_image', 'primary_video', 'extra_video'):
        for n in range(15):
            day = now.astimezone(tz).date() + timedelta(days=n)
            if queue_pass in ('primary_video', 'extra_video'):
                if reserved_ids and reserved_start <= day.isoformat() <= reserved_end:
                    continue  # The daily batch slot is already reserved in the ledger.
                if n > int(plan.CONFIG.get('video_queue_days',3)):
                    continue
                required_slots = default_slots
                slots = [1] if queue_pass == 'primary_video' else range(2, required_slots + 1)
                existing = [e for e in ledger.data['entries'] if e['kind'] == 'video'
                            and e.get('schedule_day', min(publish.instant(t).astimezone(tz).date()
                                for t in e['due'].values()).isoformat()) == day.isoformat()]
                for slot in slots:
                    if any(int(e.get('slot',1)) == slot for e in existing):
                        continue
                    services_for_kind = video_services(day, slot)
                    if not services_for_kind:
                        continue
                    if all(publish.occupied(posts,cid) >= capacity_limit(service, 'video', floor, posts, now)
                           for service, cid in services_for_kind.items()):
                        continue
                    due_map, reduced = video_slots(day,now,posts,services_for_kind,slot=slot)
                    if all(publish.instant(t) <= now + timedelta(minutes=15) for t in due_map.values()):
                        continue
                    if reduced:
                        log.append(f'{day} VIDEO PRIORITY: two-hour spacing unavailable; existing posts preserved')
                    if any(publish.instant(t).astimezone(tz).strftime('%H:%M') !=
                           plan.video_clocks(day, service)[min(slot-1,len(plan.video_clocks(day, service))-1)]
                           for service,t in due_map.items()):
                        log.append(f'{day} VIDEO PRIORITY: using alternate times to preserve daily coverage')
                    if not banks['video']:
                        log.append(f'{day} BLOCKED: no approved unused video')
                        break
                    row = banks['video'][0]
                    if any(e.get('sha256') == row['sha256'] for e in ledger.data['entries']):
                        raise RuntimeError('Video bytes already used; renamed duplicate blocked')
                    is_test_day = day.isoformat() in test_dates or len(test_dates) < test_days
                    entry = {'post_id':row['post_id'],'kind':'video','slot':slot,'due':due_map,
                             'channels':{},'sha256':row['sha256'],'content_test':is_test_day,
                             'target_services':list(services_for_kind), 'schedule_day':day.isoformat()}
                    ledger.data['entries'].append(entry)
                    existing.append(entry)
                    banks['video'].pop(0)
                    if is_test_day:
                        test_dates.add(day.isoformat())
                        ledger.data['content_test_dates'] = sorted(test_dates)
                    send(entry, recovery=False)
                continue

            if n > int(plan.CONFIG.get('video_queue_days', 2)):
                continue  # Reserve the rolling window for a daily video-and-image pair first.
            kind = plan.CONFIG['calendar'][day.strftime('%A')]
            # Keep one image post on every day, including newsletter days.
            previous_image = next((e['kind'] for e in reversed(ledger.data['entries'])
                                   if e['kind'] in ('meme','stat')),None)
            image_kind = 'stat' if previous_image == 'meme' else 'meme'
            if not banks.get(image_kind):
                image_kind = 'meme' if image_kind == 'stat' else 'stat'
            if not banks.get(image_kind) or any(e['kind'] in ('meme','stat')
                    and any(publish.instant(t).astimezone(tz).date() == day for t in e['due'].values())
                    for e in ledger.data['entries']):
                continue
            dues = {}
            for service,cid in publish.CHANNELS.items():
                c = channels[cid]
                if day.isoformat() >= plan.CONFIG.get('posting_times_effective_from','9999-12-31'):
                    clocks = [plan.CONFIG.get('daily_image_time','15:00'), '16:00',
                              '14:00', '13:00', '09:00']
                else:
                    clocks = [t for sched in c['postingSchedule']
                              if sched['day'] == day.strftime('%a').lower() and not sched['paused']
                              for t in sched['times']]
                candidates = [datetime.combine(day,time.fromisoformat(t),ZoneInfo(c['timezone']))
                              for t in clocks]
                busy = [publish.instant(p.get('sentAt') or p['dueAt']) for p in posts
                    if p['channelId'] == cid and (p.get('sentAt') or p.get('dueAt'))]
                reserved_times = plan.video_clocks(day, service)
                video_slots_to_avoid = [datetime.combine(day,time.fromisoformat(v),ZoneInfo(c['timezone']))
                                       for v in reserved_times]
                chosen = [t for t in candidates if t > now + timedelta(minutes=15)
                    and all(abs(t-v) >= timedelta(hours=2) for v in video_slots_to_avoid)
                    and not any(abs(t-b) < timedelta(hours=2) for b in busy)]
                if not chosen:
                    fallback = [datetime.combine(day,time.fromisoformat(t),ZoneInfo(c['timezone']))
                                for t in ('15:00','14:00','16:00','13:00','09:00','08:00')]
                    chosen = [t for t in fallback if t > now + timedelta(minutes=15)
                              and all(abs(t-v) >= timedelta(hours=2) for v in video_slots_to_avoid)
                              and not any(abs(t-b) < timedelta(hours=2) for b in busy)]
                if chosen:
                    dues[service] = min(chosen).astimezone(timezone.utc).isoformat()
            if len(dues) != len(publish.CHANNELS):
                continue
            if all(publish.occupied(posts,cid) >= max(0, capacity_limit(service, image_kind,
                    publish.instant(dues[service]), posts, now) - 1)
                   for service, cid in publish.CHANNELS.items()):
                log.append(f'{day} image CAPACITY: waiting for queue space')
                continue
            row = banks[image_kind][0]
            is_test_day = day.isoformat() in test_dates or len(test_dates) < test_days
            entry = {'post_id':row['post_id'],'kind':image_kind,'due':dues,'channels':{},
                     'content_test':is_test_day}
            ledger.data['entries'].append(entry)
            banks[image_kind].pop(0)
            if is_test_day:
                test_dates.add(day.isoformat())
                ledger.data['content_test_dates'] = sorted(test_dates)
            send(entry)
    if live:
        ledger.save()  # Persist fully deferred entries as well as completed writes.
    return log
