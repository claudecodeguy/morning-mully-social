"""Independent channel progress and safe asynchronous carousel readback."""
import copy
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
import carousel


class History:
    def __init__(self):
        self.data = {'channels': {}}
        self.snapshots = []
    def save(self):
        self.snapshots.append(copy.deepcopy(self.data))


class Api:
    def __init__(self, now):
        self.now, self.items, self.writes = now, [], []
    def channels(self):
        return [{'id': cid, 'service': service} for service, cid in carousel.CHANNELS.items()]
    def posts(self):
        return copy.deepcopy(self.items)
    def create(self, body):
        self.writes.append(copy.deepcopy(body))
        post = {**body, 'id': f'post-{len(self.writes)}', 'createdAt': self.now.isoformat(),
                'status': 'sending' if body['channelId'] == carousel.CHANNELS['instagram'] else 'sent',
                'assets': [{'source': a['image']['url']} for a in body['assets']]}
        self.items.append(post)
        return copy.deepcopy(post)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 30, 17, 20, tzinfo=timezone.utc)
        self.urls = [f'https://example.com/slide{i}.png' for i in range(6)]
        self.api, self.history = Api(self.now), History()
        self.sleep = patch.object(carousel.time, 'sleep')
        self.sleep.start()
        self.addCleanup(self.sleep.stop)
        caption = patch.object(carousel, 'caption_payload', side_effect=lambda data, service: service + ' caption')
        caption.start()
        self.addCleanup(caption.stop)

    def deliver(self, now=None):
        carousel.deliver(self.api, self.history, {}, self.urls, now or self.now)

    def existing_instagram(self, status='sending', age=timedelta(minutes=5), visible=True):
        body = {'channelId': carousel.CHANNELS['instagram'], 'text': 'instagram caption',
                'assets': [{'image': {'url': u}} for u in self.urls]}
        post = {**body, 'id': 'saved-instagram', 'status': status,
                'createdAt': (self.now-age).isoformat(), 'assets': [{'source': u} for u in self.urls]}
        self.history.data['channels']['instagram'] = {'buffer_id': post['id'], 'status': status,
                                                     'payload': body}
        if visible:
            self.api.items.append(post)
        return post

    def test_sending_does_not_fail_or_prevent_facebook_and_rerun_never_recreates(self):
        self.deliver()
        self.assertEqual(len(self.api.writes), 2)
        ig = self.history.data['channels']['instagram']
        self.assertEqual(ig['status'], 'sending')
        self.assertEqual(self.history.data['channels']['facebook']['status'], 'sent')
        accepted_at = ig['accepted_at']
        self.deliver(self.now + timedelta(minutes=5))
        self.assertEqual(len(self.api.writes), 2)
        self.assertEqual(ig['accepted_at'], accepted_at)
        self.api.items[0]['status'] = 'sent'
        self.deliver(self.now + timedelta(minutes=6))
        self.assertEqual(ig['status'], 'sent')
        self.assertEqual(len(self.api.writes), 2)

    def test_legacy_sending_record_uses_original_buffer_creation_time(self):
        post = self.existing_instagram()
        self.deliver()
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.api.writes[0]['channelId'], carousel.CHANNELS['facebook'])
        self.assertEqual(self.history.data['channels']['instagram']['accepted_at'], post['createdAt'])

    def test_stuck_instagram_alerts_after_grace_but_facebook_still_delivers(self):
        self.existing_instagram(age=timedelta(minutes=31))
        with self.assertRaisesRegex(RuntimeError, 'still sending after 30 minutes'):
            self.deliver()
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.history.data['channels']['facebook']['status'], 'sent')
        self.assertEqual(self.history.data['channels']['instagram']['buffer_id'], 'saved-instagram')

    def test_real_buffer_error_is_not_deferred_and_other_channel_still_delivers(self):
        self.existing_instagram(status='error')
        with self.assertRaisesRegex(RuntimeError, 'delivery error'):
            self.deliver()
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.history.data['channels']['facebook']['status'], 'sent')

    def test_unknown_intent_stays_blocked_without_recreating_instagram(self):
        self.existing_instagram(status='pending', visible=False)
        self.history.data['channels']['instagram'].pop('buffer_id')
        with self.assertRaisesRegex(RuntimeError, 'manual reconciliation'):
            self.deliver()
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.api.writes[0]['channelId'], carousel.CHANNELS['facebook'])

    def test_known_id_temporarily_absent_gets_one_durable_grace_period(self):
        self.existing_instagram(status='accepted', visible=False)
        self.deliver()
        record = self.history.data['channels']['instagram']
        self.assertEqual(record['buffer_id'], 'saved-instagram')
        self.assertEqual(record['accepted_at'], self.now.isoformat())
        with self.assertRaisesRegex(RuntimeError, 'after 30 minutes'):
            self.deliver(self.now + timedelta(minutes=30))
        self.assertEqual(len(self.api.writes), 1)

    def test_bad_slide_order_remains_an_error_without_duplicate_creation(self):
        post = self.existing_instagram()
        post['assets'].reverse()
        with self.assertRaisesRegex(RuntimeError, 'ordered carousel slides'):
            self.deliver()
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.history.data['channels']['facebook']['status'], 'sent')
