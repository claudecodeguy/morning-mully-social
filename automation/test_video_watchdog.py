import copy
import sys
import unittest
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import publish
import video_watchdog


class WatchdogTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime.fromisoformat('2026-11-27T01:45:00+00:00')  # 20:45 Toronto
        self.ledger = {'version':1, 'entries':[]}
        self.posts = []
        self.channels = [{'id':cid, 'service':s, 'isDisconnected':False,
                          'isLocked':False, 'isQueuePaused':False}
                         for s,cid in publish.ALL_CHANNELS.items()]
        self.videos = [{'post_id':f'V{i:03}', 'approval_status':'APPROVED'} for i in range(1,30)]
        for n, due, status in [(1,'2026-11-27T00:00:00Z','sent'),
                               (2,'2026-11-28T00:00:00Z','scheduled')]:
            entry = {'post_id':f'V{n:03}', 'kind':'video', 'due':{}, 'channels':{}}
            for s,cid in publish.ALL_CHANNELS.items():
                pid = f'{n}-{s}'
                entry['due'][s] = due
                entry['channels'][s] = {'id':pid, 'status':status}
                self.posts.append({'id':pid,'channelId':cid,'status':status,'dueAt':due})
            self.ledger['entries'].append(entry)

    def check(self):
        return video_watchdog.inspect(self.posts,self.channels,self.ledger,self.videos,self.now)

    def test_sent_today_and_queued_tomorrow_are_healthy(self):
        self.assertTrue(self.check()['healthy'])

    def test_missing_delivery_on_one_platform_is_detected(self):
        self.ledger['entries'][0]['channels']['youtube']['status']='accepted'
        self.posts[2]['status']='sending'
        issues=self.check()['issues']
        self.assertEqual(len(issues),1)
        self.assertIn('MISSING DELIVERY',issues[0])
        self.assertIn('youtube',issues[0])

    def test_successful_refill_with_empty_next_day_is_not_healthy(self):
        self.ledger['entries'].pop()
        self.posts=self.posts[:3]
        self.assertEqual(sum('SCHEDULE GAP' in i for i in self.check()['issues']),3)

    def test_ledger_schedule_alone_does_not_prove_it_is_queued(self):
        self.posts.pop()
        issues=self.check()['issues']
        self.assertTrue(any('SCHEDULE GAP' in i and 'youtube' in i for i in issues))
        self.assertTrue(any('POST:' in i for i in issues))

    def test_buffer_sent_status_can_precede_ledger_reconciliation(self):
        self.ledger['entries'][0]['channels']['youtube']['status']='accepted'
        self.assertTrue(self.check()['healthy'])

    def test_archived_confirmed_delivery_remains_valid(self):
        self.posts=self.posts[3:]
        self.assertTrue(self.check()['healthy'])

    def test_disconnected_channel_and_uncertain_partial_are_reported(self):
        self.channels[0]['isDisconnected']=True
        entry=self.ledger['entries'][1]
        entry['channels']['facebook']['status']='pending'
        del entry['channels']['youtube']
        issues=self.check()['issues']
        self.assertTrue(any('CHANNEL:' in i for i in issues))
        self.assertTrue(any('UNCERTAIN:' in i for i in issues))
        self.assertTrue(any('PARTIAL:' in i for i in issues))

    def test_second_youtube_short_is_monitored_after_rollout(self):
        self.now=datetime.fromisoformat('2026-12-02T18:00:00+00:00')
        issues=self.check()['issues']
        self.assertTrue(any('youtube second Short is not queued' in x for x in issues))
        due='2026-12-03T00:00:00Z'
        self.ledger['entries'].append({
            'post_id':'V099','kind':'video','slot':2,
            'due':{'youtube':due},
            'channels':{'youtube':{'id':'second-short','status':'scheduled'}}})
        self.posts.append({'id':'second-short','channelId':publish.ALL_CHANNELS['youtube'],
                           'status':'scheduled','dueAt':due})
        self.assertFalse(any('youtube second Short' in x for x in self.check()['issues']))

    def test_legacy_second_reel_has_no_missing_youtube_channel(self):
        self.ledger['entries'].append({
            'post_id':'V098','kind':'video','slot':2,
            'due':{'instagram':'2026-11-27T02:00:00Z','facebook':'2026-11-27T02:00:00Z'},
            'channels':{'facebook':{'id':'legacy-fb','status':'sent'},
                        'instagram':{'id':'legacy-ig','status':'sent'}}})
        self.assertFalse(any('PARTIAL: V098/youtube' in x for x in self.check()['issues']))

    def test_low_stock_warns_before_exhaustion(self):
        self.videos=self.videos[:9]  # two in ledger, seven unused
        self.assertTrue(any('LOW STOCK: 7' in i for i in self.check()['issues']))

    def test_safe_alternate_time_satisfies_daily_coverage(self):
        for post in self.posts[3:]:post['dueAt']='2026-11-27T14:00:00Z'
        self.ledger['entries'][1]['due']=dict.fromkeys(publish.ALL_CHANNELS,'2026-11-27T14:00:00Z')
        self.assertTrue(self.check()['healthy'])

    def test_early_delivery_is_healthy_and_missing_early_delivery_alerts(self):
        self.now=datetime.fromisoformat('2026-11-27T16:00:00+00:00')
        self.ledger['entries'][1]['due']=dict.fromkeys(publish.ALL_CHANNELS,'2026-11-27T14:00:00Z')
        for post in self.posts[3:]:post.update(dueAt='2026-11-27T14:00:00Z',status='sent')
        self.assertTrue(self.check()['healthy'])
        self.posts[-1]['status']='sending'
        self.assertTrue(any('MISSING DELIVERY' in x and 'youtube' in x for x in self.check()['issues']))

    def test_wrong_time_does_not_satisfy_daily_coverage(self):
        for post in self.posts[3:]:post['dueAt']='2026-11-28T01:00:00Z'
        self.assertEqual(sum('SCHEDULE GAP' in i for i in self.check()['issues']),3)

    def test_reads_do_not_mutate_posts_or_publication_history(self):
        original=copy.deepcopy((self.posts,self.channels,self.ledger,self.videos))
        self.check()
        self.assertEqual((self.posts,self.channels,self.ledger,self.videos),original)

    def test_drafts_do_not_trigger_a_scheduled_capacity_alarm(self):
        cid=publish.CHANNELS['instagram']
        self.posts=[p for p in self.posts if p['channelId']!=cid]+[
            {'id':str(i),'channelId':cid,'status':'scheduled','dueAt':'2026-12-01T17:00:00Z'} for i in range(10)]
        self.posts.append({'id':'draft','channelId':cid,'status':'draft'})
        self.assertFalse(any('CAPACITY:' in issue for issue in self.check()['issues']))

    def test_existing_youtube_overbooking_is_reported_without_changes(self):
        cid=publish.ALL_CHANNELS['youtube']
        self.posts.extend({'id':str(i),'channelId':cid,'status':'scheduled',
                           'dueAt':f'2026-11-28T{hour:02}:00:00Z'} for i,hour in enumerate((2,4)))
        before=copy.deepcopy(self.posts)
        self.assertTrue(any('YOUTUBE LIMIT:' in issue for issue in self.check()['issues']))
        self.assertEqual(self.posts,before)

    def test_completed_youtube_burst_does_not_keep_a_quota_alert_open(self):
        cid=publish.ALL_CHANNELS['youtube']
        self.posts=[p for p in self.posts if p['channelId']!=cid]
        self.posts.extend({'id':str(i),'channelId':cid,'status':'sent',
                           'sentAt':f'2026-11-27T{hour:02}:00:00Z'} for i,hour in enumerate((0,1,2)))
        self.assertFalse(any('YOUTUBE LIMIT:' in issue for issue in self.check()['issues']))

    def test_legacy_and_new_evening_delivery_grace(self):
        self.ledger['entries']=[];self.posts=[]
        self.now=datetime.fromisoformat('2026-12-22T23:30:00+00:00')
        self.assertFalse(any('MISSING DELIVERY: 2026-12-22' in i for i in self.check()['issues']))
        self.now=datetime.fromisoformat('2026-12-23T01:30:00+00:00')
        self.assertTrue(any('MISSING DELIVERY: 2026-12-22' in i for i in self.check()['issues']))
        self.now=datetime.fromisoformat('2026-12-23T23:29:00+00:00')
        self.assertFalse(any('MISSING DELIVERY: 2026-12-23' in i for i in self.check()['issues']))
        self.now=datetime.fromisoformat('2026-12-23T23:30:00+00:00')
        self.assertTrue(any('MISSING DELIVERY: 2026-12-23' in i for i in self.check()['issues']))

    def test_toronto_summer_time_and_delivery_grace(self):
        self.now=datetime.fromisoformat('2027-03-14T22:29:00+00:00')  # 18:29 EDT
        self.ledger['entries']=[];self.posts=[]
        issues=self.check()['issues']
        self.assertFalse(any('MISSING DELIVERY' in i for i in issues))
        self.assertTrue(all('2027-03-15' in i for i in issues))
        self.now=datetime.fromisoformat('2027-03-14T22:30:00+00:00')
        self.assertTrue(any('MISSING DELIVERY: 2027-03-14' in i for i in self.check()['issues']))


    def deferred_entry(self):
        self.ledger['dec16_batch'] = {'sequence': ['V001', 'V002'],
                                    'start': '2026-11-26', 'end': '2026-12-02'}
        entry = {'post_id': 'V099', 'kind': 'video',
                 'due': dict.fromkeys(publish.ALL_CHANNELS, '2026-11-25T22:00:00Z'),
                 'channels': {service: {'id': 'old-'+service, 'status': 'sent'}
                              for service in ('instagram', 'facebook')}}
        self.ledger['entries'].append(entry)
        return entry

    def test_explicit_campaign_hold_is_reported_without_a_false_partial_alert(self):
        self.deferred_entry()
        before = copy.deepcopy(self.ledger)
        report = self.check()
        self.assertTrue(report['healthy'], report['issues'])
        self.assertTrue(any('V099/youtube' in note and '2026-12-02' in note for note in report['deferred']))
        self.assertEqual(self.ledger, before)
        self.now = datetime.fromisoformat('2026-12-03T12:00:00+00:00')
        report = self.check()
        self.assertTrue(any('PARTIAL: V099/youtube' in issue for issue in report['issues']))
        self.assertEqual(report['deferred'], [])

    def test_campaign_hold_never_hides_uncertain_writes_or_missing_reserved_posts(self):
        entry = self.deferred_entry()
        entry['channels']['youtube'] = {'status': 'pending', 'payload': {}}
        self.assertTrue(any('UNCERTAIN: V099/youtube' in issue for issue in self.check()['issues']))
        del self.ledger['entries'][1]['channels']['youtube']
        self.assertTrue(any('PARTIAL: V002/youtube' in issue for issue in self.check()['issues']))


if __name__ == '__main__':
    unittest.main()
