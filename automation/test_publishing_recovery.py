"""Regression cases for rejected reels and uncertain batch writes."""
import copy
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch
import batch_publisher as batch
import publish


class RecoveryTests(unittest.TestCase):
    def setup_run(self, status=None):
        body = dict(channelId=publish.CHANNELS['facebook'], text='Caption',
                    dueAt='2026-12-10T19:00:00-05:00', assets=[{'video': {'id': 'asset'}}])
        item = dict(batch_id='Btest', time_et='2026-12-10 19:00', file='rule.mp4',
                    channel='Facebook', payload=body)
        ledger, api = MagicMock(), MagicMock()
        entry = dict(post_id='Btest', kind='batch', due={}, channels={})
        if status:
            entry['channels']['facebook'] = dict(status=status, payload=copy.deepcopy(body))
        ledger.data = dict(version=1, entries=[entry])
        api.posts.return_value = []
        return body, item, ledger, api

    def run_batch(self, item, ledger, api):
        with patch.dict(batch.os.environ, PUBLISHING_ENABLED='true', GITHUB_REF='refs/heads/main'), \
             patch.object(batch.publish, 'Buffer', return_value=api), \
             patch.object(batch.publish, 'Ledger', return_value=ledger), \
             patch.object(batch, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 10, 6, tzinfo=batch.TZ)
            return batch.live_publish([item])

    def test_pending_without_matching_post_retries_after_complete_fresh_read(self):
        body, item, ledger, api = self.setup_run('pending')
        post = dict(copy.deepcopy(body), id='retried', status='scheduled')
        post['assets'] = [{'id': 'asset'}]
        api.create.return_value = post
        api.posts.side_effect = [[], [], [post]]
        log = self.run_batch(item, ledger, api)
        api.create.assert_called_once_with(body)
        self.assertEqual(api.posts.call_count, 3)
        self.assertTrue(any(line.startswith('SCHEDULED') for line in log))
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'scheduled')

    def test_explicit_rejection_is_saved_and_not_retried_unchanged(self):
        _, item, ledger, api = self.setup_run()
        api.create.side_effect = publish.BufferRejected('firstComment is unsupported for reels')
        self.run_batch(item, ledger, api)
        record = ledger.data['entries'][0]['channels']['facebook']
        self.assertEqual(record['status'], 'rejected')
        self.assertIn('firstComment', record['error'])
        self.run_batch(item, ledger, api)
        api.create.assert_called_once()

    def test_timeout_remains_pending_and_next_run_reconciles_before_retry(self):
        _, item, ledger, api = self.setup_run()
        api.create.side_effect = RuntimeError('uncertain timeout')
        log = self.run_batch(item, ledger, api)
        self.assertTrue(any('FAILED' in line and 'timeout' in line for line in log))
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'pending')
        self.run_batch(item, ledger, api)
        self.assertEqual(api.create.call_count, 2)
        self.assertEqual(api.posts.call_count, 3)
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'pending')

    def test_batch_hold_does_not_block_unrelated_delivery_reconciliation(self):
        body, _, ledger, _ = self.setup_run('pending')
        ledger.data['entries'].append(dict(post_id='Vtest', kind='video', channels={
            'facebook': dict(id='confirmed', status='scheduled', payload=body)}))
        publish.reconcile(ledger, [dict(id='confirmed', status='sent', sentAt='2026-12-10T23:00:00Z')])
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'pending')
        self.assertEqual(ledger.data['entries'][1]['channels']['facebook']['status'], 'sent')

    def test_uploaded_asset_id_reconciles_without_a_url(self):
        body, _, _, _ = self.setup_run()
        post = dict(channelId=body['channelId'], text=body['text'], assets=[{'id': 'asset'}])
        self.assertTrue(publish.matching(post, body))
        post['assets'][0]['id'] = 'different'
        self.assertFalse(publish.matching(post, body))

    def test_buffer_preserves_definite_rejection_message(self):
        api = publish.Buffer('test')
        with patch.object(api, 'query', return_value={'createPost': {'message': 'firstComment unsupported'}}):
            with self.assertRaisesRegex(publish.BufferRejected, 'firstComment unsupported'):
                api.create({})

    def test_rolling_refill_skips_pending_batch_partial_and_reports_hold(self):
        import rolling_queue
        from test_videos import Buffer
        body, _, ledger, _ = self.setup_run('pending')
        ledger.data['entries'][0]['due'] = {'facebook': body['dueAt']}
        api = Buffer()
        log = rolling_queue.refill(api, ledger, [], [], datetime(2026, 12, 30, tzinfo=batch.TZ), True)
        self.assertTrue(any('HELD BATCH' in line for line in log))
        self.assertEqual(api.writes, [])
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'pending')

