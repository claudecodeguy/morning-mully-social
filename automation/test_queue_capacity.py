"""Regression cases for partial delivery recovery and Buffer Free limits."""
import copy
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import plan
import publish
import rolling_queue
import video_library
from test_publish import Ledger
from test_videos import Buffer


class CapacityTests(unittest.TestCase):
    def setUp(self):
        # These scenarios intentionally exercise Free-plan behavior. Production
        # uses the Essentials ceiling; inject the smaller limit explicitly.
        capacity = patch.object(rolling_queue, 'capacity_limit', return_value=10)
        capacity.start()
        self.addCleanup(capacity.stop)
        self.now = datetime(2026,12,3,14,tzinfo=timezone.utc)
        self.api, self.ledger = Buffer(), Ledger()
        self.videos = [r for r in video_library.read() if r['post_id'] in ('V041','V103','V067')]
        self.original = []
        for row in self.videos:
            entry = {'post_id':row['post_id'], 'kind':'video', 'slot':2,
                     'sha256':row['sha256'], 'channels':{},
                     'due':dict.fromkeys(publish.ALL_CHANNELS, '2026-12-02T00:00:00Z')}
            for service in publish.ALL_CHANNELS:
                if service == 'instagram' or (row['post_id']=='V067' and service=='facebook'):
                    continue
                body = rolling_queue.video_payload(row,service,entry['due'][service])
                post = self.api.create(body)
                post['status']='sent'
                if row['post_id']=='V103' and service=='youtube':
                    post.update(status='error', error={'message':'The daily posting limit for this channel has been reached!'})
                entry['channels'][service]={'id':post['id'],'status':post['status'],'payload':body}
            self.ledger.data['entries'].append(entry)
        self.api.writes=[]
        self.edits=[]
        def edit(pid, body):
            self.edits.append((pid,copy.deepcopy(body)))
            post=next(p for p in self.api.items if p['id']==pid)
            post.update(body,status='scheduled',error=None)
            return post
        self.api.reschedule=edit

    def run_queue(self):
        return rolling_queue.refill(self.api,self.ledger,[],self.videos,self.now,True)

    def test_old_partials_retry_only_missing_channels_and_same_failed_id(self):
        ig=publish.ALL_CHANNELS['instagram']
        self.api.items += [{'id':f'manual-{n}','channelId':ig,'status':'scheduled',
                            'text':'Tiger series','dueAt':f'2026-12-{4+n:02}T16:00:00Z'} for n in range(10)]
        original=copy.deepcopy(self.api.items)
        failed_id=next(p['id'] for p in original if p['status']=='error')
        self.run_queue()
        self.assertFalse(any(p['channelId']==ig for p in self.api.writes))
        self.assertTrue(any(p['channelId']==publish.CHANNELS['facebook'] for p in self.api.writes))
        self.assertEqual([pid for pid,_ in self.edits],[failed_id])
        self.assertGreater(publish.instant(self.edits[0][1]['dueAt']),self.now+timedelta(hours=24))
        # Once actual sends release slots, all three old Instagram deliveries recover.
        for p in self.api.items:
            if p['channelId']==ig:p['status']='sent'
        self.run_queue()
        for entry in self.ledger.data['entries']:
            self.assertEqual(set(entry['channels']),set(publish.ALL_CHANNELS))
        writes=len(self.api.writes),len(self.edits)
        self.run_queue()
        self.assertEqual((len(self.api.writes),len(self.edits)),writes)
        for old in original:
            if old['status']=='scheduled':
                current=next(p for p in self.api.items if p['id']==old['id'])
                self.assertEqual(current['dueAt'],old['dueAt'])
                self.assertEqual(current['text'],old['text'])
        for cid in publish.ALL_CHANNELS.values():
            self.assertLessEqual(publish.occupied(self.api.items,cid),10)
            sources=[next(iter(publish.asset_urls(p))) for p in self.api.items
                     if p['channelId']==cid and publish.asset_urls(p)]
            self.assertEqual(len(sources),len(set(sources)))

    def test_rolling_quota_counts_sent_and_future_tiger_posts(self):
        cid=publish.ALL_CHANNELS['youtube']
        due=self.now+timedelta(hours=12)
        posts=[{'id':'sent','channelId':cid,'status':'sent','sentAt':(due-timedelta(hours=19)).isoformat()},
               {'id':'tiger','channelId':cid,'status':'scheduled','dueAt':(due+timedelta(hours=4)).isoformat()}]
        self.assertFalse(rolling_queue.safe_time('youtube',due,posts,self.now))
        self.assertTrue(rolling_queue.safe_time('facebook',due,posts,self.now))
        # Moving a candidate beyond the old send does not collide with the future post.
        self.assertTrue(rolling_queue.safe_time('youtube',due+timedelta(hours=26),posts,self.now))

    def test_draft_is_preserved_without_blocking_the_last_scheduled_slot(self):
        cid=publish.CHANNELS['facebook']
        self.api.items += [{'id':f'queued-{n}','channelId':cid,'status':'scheduled','text':'existing',
                            'dueAt':f'2026-12-{5+n:02}T16:00:00Z'} for n in range(9)]
        draft={'id':'draft','channelId':cid,'status':'draft','text':'keep me'}
        self.api.items.append(copy.deepcopy(draft))
        self.run_queue()
        self.assertEqual(publish.occupied(self.api.items,cid),10)
        self.assertEqual(next(p for p in self.api.items if p['id']=='draft'),draft)
        self.assertTrue(any(p['channelId']==cid for p in self.api.writes))

    def test_no_fallback_can_overlap_an_existing_tiger_post(self):
        cid=publish.CHANNELS['instagram']
        for hour in range(8,23):
            self.api.items.append({'id':str(hour),'channelId':cid,'status':'scheduled',
                                   'text':'Existing Tiger post', 'dueAt':f'2026-12-03T{hour:02}:00:00Z'})
        original = copy.deepcopy(self.api.items)
        with patch.object(rolling_queue, 'capacity_limit', return_value=100):
            self.run_queue()
        busy = [publish.instant(p['dueAt']) for p in original if p['channelId']==cid]
        for post in self.api.writes:
            if post['channelId']==cid:
                self.assertTrue(all(abs(publish.instant(post['dueAt'])-t) >= timedelta(hours=2) for t in busy))
        for old in original:
            if old['channelId']==cid:
                self.assertEqual(next(p for p in self.api.items if p['id']==old['id']), old)

    def test_blocked_video_does_not_stop_other_channels(self):
        failed=next(p for p in self.api.items if p['status']=='error')
        failed['error']={'message':'Video format invalid'}
        self.run_queue()
        self.assertEqual(self.edits,[])
        self.assertTrue(self.api.writes)
        self.assertTrue(any(r['status']=='blocked' for e in self.ledger.data['entries'] for r in e['channels'].values()))

    def test_explicit_quota_rejection_waits_then_retries_same_id(self):
        edit=self.api.reschedule
        self.api.reschedule=lambda *args: (_ for _ in ()).throw(publish.BufferDeferred('daily limit'))
        self.run_queue()
        entry=next(e for e in self.ledger.data['entries'] if e['post_id']=='V103')
        pid=entry['channels']['youtube']['id']
        self.assertEqual(entry['channels']['youtube']['status'],'retryable')
        self.assertIn('youtube',entry['retry_after'])
        self.api.reschedule=edit
        self.run_queue()
        self.assertEqual(self.edits,[])
        self.now+=timedelta(hours=25)
        self.run_queue()
        self.assertEqual([p for p,b in self.edits],[pid])

    def test_ambiguous_retry_timeout_retains_id_and_never_blindly_repeats(self):
        self.api.reschedule=lambda *args: (_ for _ in ()).throw(RuntimeError('timeout'))
        with self.assertRaisesRegex(RuntimeError,'timeout'):self.run_queue()
        entry=next(e for e in self.ledger.data['entries'] if e['post_id']=='V103')
        self.assertEqual(entry['channels']['youtube']['status'],'pending')
        self.assertTrue(entry['channels']['youtube']['id'])
        with self.assertRaisesRegex(RuntimeError,'Uncertain'):self.run_queue()


if __name__=='__main__':unittest.main()
