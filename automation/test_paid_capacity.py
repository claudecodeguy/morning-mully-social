"""Paid-plan queues must recover content above the old ten-post cap."""
import copy
import unittest
from datetime import datetime, timedelta, timezone
import publish
import rolling_queue
import video_library
from test_publish import Ledger
from test_videos import Buffer


class PaidCapacityTests(unittest.TestCase):
    def setUp(self):
        self.api, self.ledger = Buffer(), Ledger()
        self.now = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
        self.video = next(v for v in video_library.read() if v['post_id'] == 'V041')
        self.video['approval_status'] = 'APPROVED'
    def seed_future(self, services):
        for service in services:
            for index in range(11):
                due = datetime(2027, 2, 1, 22, tzinfo=timezone.utc) + timedelta(days=index)
                self.api.items.append(dict(id=f'existing-{service}-{index}', channelId=publish.ALL_CHANNELS[service],
                                           status='scheduled', text='Existing approved post', dueAt=due.isoformat()))
    def refill(self, images=None):
        return rolling_queue.refill(self.api, self.ledger, images or [], [self.video], self.now, True)
    def test_new_video_is_reserved_and_sent_above_ten_existing_posts(self):
        self.seed_future(publish.ALL_CHANNELS)
        before = copy.deepcopy(self.api.items)
        self.refill()
        self.assertEqual(self.api.items[:len(before)], before)
        self.assertEqual({p['channelId'] for p in self.api.writes}, set(publish.ALL_CHANNELS.values()))
        for cid in publish.ALL_CHANNELS.values():
            self.assertLessEqual(publish.occupied(self.api.items, cid), 100)
    def test_partial_youtube_recovers_without_recreating_other_channels(self):
        self.seed_future(['youtube'])
        due = '2026-11-30T22:00:00+00:00'
        entry = dict(post_id=self.video['post_id'], kind='video', slot=1, sha256=self.video['sha256'],
                     due=dict.fromkeys(publish.ALL_CHANNELS, due), channels={})
        for service in ['instagram', 'facebook']:
            body = rolling_queue.video_payload(self.video, service, due)
            post = dict(body, id='saved-'+service, status='scheduled')
            self.api.items.append(post)
            entry['channels'][service] = dict(id=post['id'], status='scheduled', payload=body)
        self.ledger.data['entries'].append(entry)
        before = copy.deepcopy(self.api.items)
        self.refill()
        self.assertEqual(self.api.items[:len(before)], before)
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.api.writes[0]['channelId'], publish.ALL_CHANNELS['youtube'])
        self.assertEqual(entry['channels']['instagram']['id'], 'saved-instagram')
        self.assertEqual(entry['channels']['facebook']['id'], 'saved-facebook')
        self.assertEqual(entry['channels']['youtube']['status'], 'scheduled')

    def test_daily_images_continue_above_the_old_nine_post_reservation(self):
        self.seed_future(publish.ALL_CHANNELS)
        self.refill(publish.validate_library())
        image_channels = {post['channelId'] for post in self.api.writes if 'image' in post['assets'][0]}
        self.assertEqual(image_channels, set(publish.CHANNELS.values()))
