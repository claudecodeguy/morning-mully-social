import copy
import hashlib
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).parent))
import plan
import publish
import video_library as library
import rolling_queue
from test_publish import FakeBuffer, Ledger

class Buffer(FakeBuffer):
    def create(self,body):
        post=super().create(body)
        self.serial=getattr(self,'serial',0)+1
        post['id']='video-test-'+str(self.serial)
        for asset in post.get('assets',[]):
            asset['__typename']='VideoAsset' if 'video' in asset else 'ImageAsset'
        return post

    def channels(self):
        return super().channels() + [{'id':publish.ALL_CHANNELS['youtube'],'service':'youtube',
          'timezone':'America/Toronto','isDisconnected':False,'isLocked':False,'isQueuePaused':False,
          'postingSchedule':[]}]

class VideoTests(unittest.TestCase):
    def setUp(self):
        self.api, self.ledger = Buffer(), Ledger()
        self.images = publish.validate_library()
        self.videos = library.read()
        for r in self.videos: r['approval_status']='APPROVED'
        self.now = datetime(2026,11,30,12,tzinfo=timezone.utc)  # Monday

    def run_queue(self,live=True):
        return rolling_queue.refill(self.api,self.ledger,self.images,self.videos,self.now,live)

    def test_library_inventory(self):
        self.assertEqual(len(library.validate()),len(library.files()))
        self.assertEqual(len({r['filename'] for r in self.videos}),len(self.videos))

    def test_reels_shorts_and_weekly_dates(self):
        # Exercise mixed image scheduling; separate fact-gate tests ensure legacy stats stay held.
        # Keep this scheduling fixture independent of editorial priority changes.
        with patch.dict(plan.CONFIG, {'video_priority': ['V041']}), \
                patch.object(plan, 'eligible', return_value=True):
            self.run_queue()
        first=next(e for e in self.ledger.data['entries'] if e['kind']=='video')
        self.assertEqual(first['post_id'],'V041')
        self.assertEqual(set(first['channels']),set(publish.ALL_CHANNELS))
        for s,r in first['channels'].items():
            b=r['payload']
            self.assertEqual(b['metadata'][s]['type'],'short' if s=='youtube' else 'reel')
            self.assertEqual(b['schedulingType'],'automatic')
            self.assertIn('video',b['assets'][0])
            self.assertEqual(b['dueAt'],'2026-12-01T00:00:00+00:00')
        video_dates=[publish.instant(e['due']['youtube']).astimezone(ZoneInfo('America/Toronto')).date().isoformat()
                     for e in self.ledger.data['entries'] if e['kind']=='video' and int(e.get('slot',1))==1]
        for e in self.ledger.data['entries']:
            if e['kind']=='video' and int(e.get('slot',1))==2:
                day=publish.instant(next(iter(e['due'].values()))).astimezone(ZoneInfo('America/Toronto')).date()
                self.assertEqual('youtube' in e['due'],day>=date(2026,12,2))
        self.assertEqual(video_dates[:3],['2026-11-30','2026-12-01','2026-12-02'])
        for s,cid in publish.ALL_CHANNELS.items():
            self.assertLessEqual(publish.occupied(self.api.items,cid),100)
        image_kinds=[e['kind'] for e in self.ledger.data['entries'] if e['kind']!='video']
        self.assertEqual(image_kinds[:2],['meme','stat'])

    def test_rerun_and_published_never_repeat(self):
        self.run_queue(); n=len(self.api.writes)
        self.run_queue(); self.assertEqual(len(self.api.writes),n)
        for p in self.api.items: p['status']='sent'
        self.run_queue()
        ids=[e['post_id'] for e in self.ledger.data['entries']]
        self.assertEqual(len(ids),len(set(ids)))
        self.assertTrue(all(r['published_confirmed_at'] for e in self.ledger.data['entries'][:3] for r in e['channels'].values()))

    def test_hold_and_dry_run(self):
        before=copy.deepcopy(self.ledger.data)
        self.run_queue(False)
        self.assertEqual(self.api.writes,[]); self.assertEqual(self.ledger.data,before)
        for r in self.videos: r['approval_status']='NEEDS_REVIEW'
        self.run_queue()
        self.assertTrue(all('video' not in b['assets'][0] for b in self.api.writes))

    def test_timeout_intent_never_retried(self):
        self.api.fail=True
        with self.assertRaises(RuntimeError): self.run_queue()
        self.assertEqual(self.ledger.snapshots[-1]['entries'][0]['channels']['instagram']['status'],'pending')
        with self.assertRaisesRegex(RuntimeError,'Uncertain'): self.run_queue()
        self.assertEqual(len(self.api.writes),1)

    def test_partial_three_channels(self):
        self.run_queue()
        entry=copy.deepcopy(next(e for e in self.ledger.data['entries'] if e['kind']=='video'))
        del entry['channels']['youtube']
        self.ledger.data['entries']=[entry]
        ids={r['id'] for r in entry['channels'].values()}
        self.api.items=[p for p in self.api.items if p['id'] in ids];self.api.writes=[]
        self.run_queue()
        self.assertEqual(self.api.writes[0]['channelId'],publish.ALL_CHANNELS['youtube'])
        same=[p for p in self.api.writes if p['text']==library.captions(self.videos[0])['instagram']]
        self.assertEqual(same,[])

    def test_checkpoint_failure_prevents_mutation(self):
        self.ledger.save=lambda: (_ for _ in ()).throw(RuntimeError('denied'))
        with self.assertRaises(RuntimeError): self.run_queue()
        self.assertEqual(self.api.writes,[])

    def test_preserve_existing_queue_and_start_after_it(self):
        original=[{'id':'manual','channelId':publish.CHANNELS['instagram'],'text':'existing',
                   'status':'scheduled','dueAt':'2026-12-08T22:00:00Z'}]
        self.api.items=copy.deepcopy(original)
        self.run_queue()
        self.assertEqual(self.api.items[0],original[0])
        self.assertTrue(all(publish.instant(b['dueAt'])>self.now+timedelta(minutes=15) for b in self.api.writes))
        self.assertTrue(all(abs(publish.instant(b['dueAt'])-publish.instant(original[0]['dueAt']))>=timedelta(hours=2)
                            for b in self.api.writes if b['channelId']==original[0]['channelId']))
        video=next(p for p in self.api.writes if 'video' in p['assets'][0])
        self.assertEqual(video['dueAt'],'2026-12-01T00:00:00+00:00')

    def test_late_video_can_fill_today_without_moving_existing_queue(self):
        self.now=datetime(2026,11,25,1,tzinfo=timezone.utc)
        self.api.items=[{'id':'future-'+str(i),'channelId':cid,'text':'existing',
                        'status':'scheduled','dueAt':'2026-12-09T00:51:00Z'}
                       for cid in publish.CHANNELS.values() for i in range(8)]
        original=copy.deepcopy(self.api.items)
        self.run_queue()
        self.assertEqual(self.api.items[:16],original)
        self.assertGreaterEqual(len(self.api.writes),3)
        video_writes=[p for p in self.api.writes if 'video' in p['assets'][0]]
        self.assertGreaterEqual(len(video_writes),3)
        self.assertTrue(all(p['dueAt']=='2026-11-25T02:00:00+00:00' for p in video_writes[:3]))
        self.assertEqual({p['channelId'] for p in self.api.writes},set(publish.ALL_CHANNELS.values()))

    def test_full_youtube_stops_video_without_touching_posts(self):
        self.api.items=[{'id':str(i),'channelId':publish.ALL_CHANNELS['youtube'],'text':'manual',
                         'status':'scheduled','dueAt':None} for i in range(100)]
        self.run_queue()
        self.assertTrue(self.api.writes)
        self.assertTrue(any('video' in p['assets'][0] for p in self.api.writes))
        self.assertTrue(all(p['channelId']!=publish.ALL_CHANNELS['youtube'] for p in self.api.writes))
        self.assertEqual(publish.occupied(self.api.items,publish.ALL_CHANNELS['youtube']),100)

    def test_matching_requires_the_same_media_asset(self):
        row=next(r for r in self.videos if r['post_id']=='V041')
        body=rolling_queue.video_payload(row,'instagram','2026-12-01T00:00:00+00:00')
        different={'channelId':body['channelId'],'text':body['text'],
                   'assets':[{'source':'https://example.com/other.mp4'}]}
        same={'channelId':body['channelId'],'text':body['text'],
              'assets':[{'source':row['public_url']}]}
        self.assertFalse(publish.matching(different,body))
        self.assertTrue(publish.matching(same,body))

    def test_external_duplicate_source_blocks_even_with_new_caption(self):
        priority=next(r for r in self.videos if r['post_id']=='V041')
        self.api.items=[{'id':'old','channelId':publish.CHANNELS['instagram'],'text':'different',
                         'status':'sent','assets':[{'source':priority['public_url']}]}]
        self.run_queue()
        self.assertFalse(any(a.get('video',{}).get('url')==priority['public_url']
                            for post in self.api.writes for a in post.get('assets',[])))

    def test_confirmed_sent_history_survives_buffer_archival(self):
        self.run_queue()
        for e in self.ledger.data['entries']:
            for r in e['channels'].values(): r['status']='sent'
        self.api.items=[]
        self.run_queue()

    def test_sync_stable_ids_and_auto_approves_uploads_and_replacements(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'videos').mkdir();(root/'data').mkdir()
            p=root/'videos/a.mp4';p.write_bytes(b'0000ftyporiginal')
            with patch.object(plan,'ROOT',root):
                a=library.sync();self.assertEqual(a[0]['post_id'],'V001')
                a[0]['approval_status']='APPROVED';a[0]['facebook_caption']='Original approved caption';library.write(a)
                p.write_bytes(b'0000ftypchanged')
                b=library.sync();self.assertEqual(b[0]['post_id'],'V001')
                self.assertEqual(b[0]['approval_status'],'APPROVED')
                self.assertTrue(b[0]['instagram_caption'])
                self.assertEqual(b[0]['facebook_caption'], 'Original approved caption')
                (root/'videos/b.mp4').write_bytes(b'0000ftypsecond')
                self.assertEqual(library.sync()[1]['post_id'],'V002')

    def test_approved_nested_video_uses_full_path_on_all_channels(self):
        row = next(r for r in self.videos if r.get('category') == 'myth')
        self.videos = [row]
        self.assertEqual(row['approval_status'], 'APPROVED')
        self.run_queue()
        bodies = [body for body in self.api.writes if 'video' in body['assets'][0]]
        self.assertEqual({b['channelId'] for b in bodies}, set(publish.ALL_CHANNELS.values()))
        self.assertTrue(all(b['assets'][0]['video']['url'] == row['public_url'] for b in bodies))
        self.assertIn('/videos/myth/', row['public_url'])
        writes = len(self.api.writes)
        for post in self.api.items:
            post['status'] = 'sent'
        self.run_queue()
        self.assertFalse(any('video' in body['assets'][0] for body in self.api.writes[writes:]))

    def test_video_live_preview_cannot_bypass_gate(self):
        with patch.dict('os.environ',{'PUBLISHING_ENABLED':'true','GITHUB_REF':'refs/heads/main'},clear=True),patch.object(sys,'argv',['publish.py','--live','--video-preview']):
            with self.assertRaisesRegex(RuntimeError,'cannot be combined'): publish.main()

    def test_youtube_two_short_slots_and_historical_safety(self):
        now=datetime.fromisoformat('2026-12-01T18:00:00+00:00')
        with patch.object(rolling_queue,'newsletter_deadline',return_value=datetime.fromisoformat('2026-12-05T16:00:00+00:00')):
            first,_=rolling_queue.video_slots(date(2026,12,2),now,[],
                {'youtube':publish.ALL_CHANNELS['youtube']},slot=1)
            second,_=rolling_queue.video_slots(date(2026,12,2),now,[],
                {'youtube':publish.ALL_CHANNELS['youtube']},slot=2)
        self.assertEqual(first['youtube'],'2026-12-02T17:00:00+00:00')
        self.assertEqual(second['youtube'],'2026-12-03T00:00:00+00:00')
        self.assertNotIn('youtube',rolling_queue.video_services(date(2026,12,1),2))
        self.assertIn('youtube',rolling_queue.video_services(date(2026,12,2),2))

    def test_future_existing_second_reel_is_backfilled_once_on_youtube(self):
        self.now=datetime.fromisoformat('2026-12-01T21:00:00+00:00')
        video=next(row for row in self.videos if row['post_id']=='V041')
        due='2026-12-03T00:00:00+00:00'
        e={'post_id':video['post_id'],'kind':'video','slot':2,
           'due':{'instagram':due,'facebook':due},'channels':{},'sha256':video['sha256']}
        for service in publish.CHANNELS:
            body=rolling_queue.video_payload(video,service,due)
            post=self.api.create(body)
            e['channels'][service]={'id':post['id'],'status':'scheduled','payload':body}
        self.ledger.data['entries']=[e]
        prior=len(self.api.writes)
        self.run_queue()
        added=[p for p in self.api.writes[prior:] if 'video' in p['assets'][0] and
               p['assets'][0]['video']['url']==video['public_url']]
        self.assertEqual(len(added),1)
        self.assertEqual(added[0]['channelId'],publish.ALL_CHANNELS['youtube'])
        self.assertEqual(e['due']['youtube'],'2026-12-03T00:00:00+00:00')
        ids=[p['id'] for p in self.api.items if p['assets'][0].get('video',{}).get('url')==video['public_url']]
        self.assertEqual(len(ids),3)
        self.run_queue()
        ids2=[p['id'] for p in self.api.items if p['assets'][0].get('video',{}).get('url')==video['public_url']]
        self.assertEqual(ids2,ids)

    def test_platform_schedule_effective_december_two(self):
        now = datetime(2026,12,1,18,tzinfo=timezone.utc)
        with patch.object(rolling_queue,'newsletter_deadline',return_value=datetime(2026,12,5,16,tzinfo=timezone.utc)):
            old,_ = rolling_queue.video_slots(date(2026,12,1),now,[],publish.ALL_CHANNELS,slot=1)
            primary,_ = rolling_queue.video_slots(date(2026,12,2),now,[],publish.ALL_CHANNELS,slot=1)
            secondary,_ = rolling_queue.video_slots(date(2026,12,2),now,[],publish.CHANNELS,slot=2)
        self.assertEqual(set(old.values()),{'2026-12-02T00:00:00+00:00'})
        self.assertEqual(primary,{'instagram':'2026-12-02T17:00:00+00:00',
                                  'facebook':'2026-12-02T15:00:00+00:00',
                                  'youtube':'2026-12-02T17:00:00+00:00'})
        self.assertEqual(secondary,{'instagram':'2026-12-03T00:00:00+00:00',
                                    'facebook':'2026-12-03T00:00:00+00:00'})

    def test_evening_reel_change_is_effective_december_twenty_three(self):
        now = datetime(2026,12,21,12,tzinfo=timezone.utc)
        for service,cid in publish.ALL_CHANNELS.items():
            with self.subTest(service=service):
                before,_ = rolling_queue.video_slots(date(2026,12,22),now,[],{service:cid},slot=2)
                after,_ = rolling_queue.video_slots(date(2026,12,23),now,[],{service:cid},slot=2)
                self.assertEqual(before[service], '2026-12-23T00:00:00+00:00')
                self.assertEqual(after[service], '2026-12-23T22:00:00+00:00')
                self.assertEqual(plan.video_clocks(date(2026,12,22),service)[-1], '19:00')
                self.assertEqual(plan.video_clocks(date(2026,12,23),service)[-1], '17:00')
                self.assertEqual(plan.video_clocks(date(2026,12,22),service)[0],
                                 plan.video_clocks(date(2026,12,23),service)[0])

    def test_toronto_dst(self):
        self.now=datetime(2027,3,13,12,tzinfo=timezone.utc)
        self.run_queue()
        dates=[e['due']['youtube'] for e in self.ledger.data['entries']
               if e['kind']=='video' and int(e.get('slot',1))==1]
        self.assertEqual(dates[:2],['2027-03-13T17:00:00+00:00','2027-03-14T16:00:00+00:00'])

    def test_capacity_race_retains_partial_without_overfilling(self):
        original=self.api.create
        def create(body):
            result=original(body)
            if body['channelId']==publish.CHANNELS['instagram'] and not any(p['id'].startswith('manual-') for p in self.api.items):
                self.api.items.extend({'id':'manual-'+str(i),'channelId':publish.CHANNELS['facebook'],
                    'text':'manual','status':'scheduled'} for i in range(100))
            return result
        self.api.create=create
        self.run_queue()
        self.assertTrue(all(p['channelId']!=publish.CHANNELS['facebook'] for p in self.api.writes))
        self.assertEqual(publish.occupied(self.api.items,publish.CHANNELS['facebook']),100)
        entry=next(e for e in self.ledger.data['entries'] if e['kind'] in ('meme','stat'))
        self.assertEqual(set(entry['channels']),{'instagram'})
        self.api.items=[p for p in self.api.items if p['channelId']!=publish.CHANNELS['facebook']]
        self.api.create=original
        self.run_queue()
        first_id=entry['channels']['instagram']['id']
        self.assertEqual(entry['channels']['facebook']['status'],'scheduled')
        self.assertTrue(any(p['id']==first_id for p in self.api.items))

    def test_accepted_readback_failure_never_recreates_video(self):
        original=self.api.create
        def create(body):
            result=original(body)
            self.api.items[-1]['assets']=[]
            return result
        self.api.create=create
        with self.assertRaisesRegex(RuntimeError,'readback'): self.run_queue()
        self.assertEqual(self.ledger.data['entries'][0]['channels']['instagram']['status'],'accepted')
        self.api.items[0]['status']='error'
        with self.assertRaisesRegex(RuntimeError,'failed'): self.run_queue()
        self.assertEqual(len(self.api.writes),1)

    def test_partial_replaced_video_requires_manual_review(self):
        self.run_queue()
        video_entry=next(e for e in self.ledger.data['entries'] if e['kind']=='video')
        self.ledger.data['entries']=[video_entry]
        del video_entry['channels']['youtube']
        scheduled_id=video_entry['post_id']
        next(r for r in self.videos if r['post_id']==scheduled_id)['sha256']='changed'
        with self.assertRaisesRegex(RuntimeError,'bytes changed'): self.run_queue()

    def test_duplicate_video_bytes_cannot_be_reintroduced_under_new_id(self):
        self.run_queue()
        old_hash=self.videos[0]['sha256']
        self.now=datetime(2026,12,15,12,tzinfo=timezone.utc)
        for p in self.api.items: p['status']='sent'
        for row in self.videos:
            if row['post_id'] not in {e['post_id'] for e in self.ledger.data['entries']}:
                row['sha256']=old_hash
        with self.assertRaisesRegex(RuntimeError,'already used'): self.run_queue()

    def test_proposed_calendar_includes_newsletters_and_video_days(self):
        from datetime import date
        items=plan.create_video_plan(date(2026,11,30),7,[],'Offline')
        self.assertEqual(sum(i['type']=='newsletter' for i in items),3)
        self.assertEqual(sum(i['type']=='video' for i in items),7)
        self.assertEqual(sum(i['type']=='meme' for i in items),2)
        self.assertEqual(sum(i['type']=='stat' for i in items),2)
        self.assertTrue(all(i['platforms']==['instagram','facebook','youtube'] for i in items if i['type']=='video'))

    def test_daily_videos_survive_rolling_replenishment(self):
        from datetime import timedelta
        start = self.now
        for n in range(7):
            self.now = start + timedelta(days=n)
            for post in self.api.items:
                if publish.instant(post['dueAt']) < self.now:
                    post['status'] = 'sent'
            self.run_queue()
            for cid in publish.ALL_CHANNELS.values():
                self.assertLessEqual(publish.occupied(self.api.items,cid),100)
        # Channel delivery dates can diverge when a partial is recovered. Check
        # actual platform schedules, rather than assuming all three stay paired.
        for service,cid in publish.ALL_CHANNELS.items():
            posts=[p for p in self.api.items if p['channelId']==cid and 'video' in p['assets'][0]]
            for n in range(7):
                day=(start+timedelta(days=n)).astimezone(ZoneInfo('America/Toronto')).date()
                daily=[p for p in posts if publish.instant(p['dueAt']).astimezone(ZoneInfo('America/Toronto')).date()==day]
                self.assertGreaterEqual(len(daily),1,f'{day} {service}')
                self.assertLessEqual(len(daily),2,f'{day} {service}')
            if service=='youtube':
                times=sorted(publish.instant(p['dueAt']) for p in posts)
                for t in times:
                    self.assertLessEqual(sum(t <= other < t+timedelta(hours=24) for other in times),2)

    def test_new_image_slot_avoids_daily_video_even_when_held(self):
        for row in self.videos: row['approval_status']='NEEDS_REVIEW'
        original = self.api.channels
        def channels():
            data = original()
            for c in data:
                for slot in c['postingSchedule']: slot['times']=['19:51']
            return data
        self.api.channels=channels
        self.run_queue()
        self.assertTrue(self.api.writes)
        from zoneinfo import ZoneInfo
        self.assertTrue(all(abs(publish.instant(p['dueAt']).astimezone(ZoneInfo('America/Toronto')).hour-19)>=2
                            for p in self.api.writes))

    def test_images_respect_earlier_evening_reservation_even_without_approved_reels(self):
        self.now = datetime(2026,12,23,12,tzinfo=timezone.utc)
        for row in self.videos:
            row['approval_status']='NEEDS_REVIEW'
        with patch.object(plan, 'eligible', return_value=True):
            self.run_queue()
        self.assertTrue(self.api.writes)
        tz = ZoneInfo('America/Toronto')
        for body in self.api.writes:
            due = publish.instant(body['dueAt']).astimezone(tz)
            service = next(s for s,cid in publish.CHANNELS.items() if cid==body['channelId'])
            for clock in plan.video_clocks(due.date(),service):
                reserved = datetime.fromisoformat(due.date().isoformat()+'T'+clock).replace(tzinfo=tz)
                self.assertGreaterEqual(abs(due-reserved),timedelta(hours=2))

    def test_recent_sent_post_blocks_close_video_slot(self):
        self.api.items=[{'id':'recent','channelId':publish.CHANNELS['instagram'],
            'text':'newsletter','status':'sent','dueAt':None,'sentAt':'2026-11-30T23:30:00Z'}]
        self.run_queue()
        self.assertTrue(all(p['dueAt']!='2026-12-01T00:00:00+00:00' for p in self.api.writes))

    def test_root_upload_sync_preserves_existing_ids_and_approvals(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'videos').mkdir();(root/'data').mkdir()
            (root/'videos/a.mp4').write_bytes(b'0000ftyporiginal')
            with patch.object(plan,'ROOT',root):
                rows=library.sync();rows[0]['approval_status']='APPROVED'
                for field in ['instagram_caption','facebook_caption','youtube_title','youtube_description']:
                    rows[0][field]='Reviewed copy'
                library.write(rows)
                (root/'new.mp4').write_bytes(b'0000ftypnew')
                rows=library.sync()
                self.assertEqual(rows[0]['post_id'],'V001')
                self.assertEqual(rows[0]['approval_status'],'APPROVED')
                self.assertEqual(rows[1]['post_id'],'V002')
                self.assertEqual(rows[1]['approval_status'],'APPROVED')
                self.assertTrue(rows[1]['instagram_caption'])
                self.assertTrue(rows[1]['public_url'].endswith('/new.mp4'))
                self.assertEqual(library.sync(),rows)
                library.validate()

if __name__=='__main__': unittest.main()
