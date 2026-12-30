import csv
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

import batch_publisher as batch


class BatchPublisherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.root_patch = patch.object(batch.plan, "ROOT", self.root)
        self.root_patch.start()
        self.day = date(2026, 12, 10)
        # Preview intentionally ignores old slots. Keep fixtures independent of
        # the runner's date without weakening that production safeguard.
        self.clock_patch = patch.object(batch, "datetime", wraps=datetime)
        self.clock = self.clock_patch.start()
        self.addCleanup(self.clock_patch.stop)
        self.clock.now.return_value = datetime(2026, 12, 10, 6, 0, tzinfo=batch.TZ)
        self.batch_dir = self.root / "content" / "batches" / self.day.isoformat()
        self.batch_dir.mkdir(parents=True)
        (self.batch_dir / "tip.png").write_bytes(b"fixture image")
        (self.batch_dir / "rule.mp4").write_bytes(b"fixture video")
        self.write_rows([
            {"time_et": "07:00", "platforms": "Facebook, Instagram", "file": "tip.png",
             "caption": "Caption stays exactly as Claude wrote it.  ", "first_comment": "Read Morning Mully: https://example.com"},
            {"time_et": "19:00", "platforms": "Facebook Reel, Instagram Reel, YouTube Short", "file": "rule.mp4",
             "caption": "Golf rules are weirder than you think.", "first_comment": ""},
            {"time_et": "11:30", "platforms": "Instagram", "file": "later.png", "caption": "Not uploaded yet", "first_comment": ""},
            {"time_et": "13:00", "platforms": "Facebook", "file": "tip.png", "caption": "ADDED: fill later", "first_comment": ""},
        ])

    def tearDown(self):
        self.root_patch.stop()
        self.tmp.cleanup()

    def write_rows(self, rows):
        fields = ["time_et", "platforms", "file", "caption", "first_comment", "youtube_title"]
        with (self.batch_dir / "schedule.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)

    def test_preview_maps_posts_and_preserves_caption_first_comment_and_et_time(self):
        planned, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(len(planned), 5)
        self.assertEqual([x["channel"] for x in planned[:2]], ["Facebook", "Instagram"])
        self.assertEqual(planned[0]["caption"], "Caption stays exactly as Claude wrote it.  ")
        self.assertEqual(planned[0]["first_comment"], "Read Morning Mully: https://example.com")
        self.assertEqual(planned[0]["payload"]["metadata"]["facebook"]["firstComment"], planned[0]["first_comment"])
        self.assertEqual(planned[1]["payload"]["metadata"]["instagram"]["firstComment"], planned[1]["first_comment"])
        self.assertEqual(planned[0]["payload"]["dueAt"], "2026-12-10T07:00:00-05:00")
        reels = planned[2:]
        self.assertEqual([x["channel"] for x in reels], ["Facebook", "Instagram", "YouTube"])
        self.assertEqual(reels[0]["payload"]["metadata"]["facebook"]["type"], "reel")
        self.assertEqual(reels[1]["payload"]["metadata"]["instagram"]["type"], "reel")
        self.assertEqual(reels[2]["payload"]["metadata"]["youtube"]["title"], reels[2]["caption"])
        self.assertEqual(len(skipped), 2)
        self.assertIn("missing file", skipped[0])
        self.assertIn("ADDED placeholder", skipped[1])

    def test_duplicate_channel_in_row_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "same channel more than once"):
            batch.parse_platforms("Facebook, Facebook Reel")

    def test_both_comparison_rows_schedule_at_1300(self):
        for name in ('1300_comparison.png', '1301_comparison_video.mp4'):
            (self.batch_dir / name).write_bytes(b'fixture')
        self.write_rows([
            dict(time_et='13:00', platforms='Facebook', file='1300_comparison.png',
                 caption='Like for Jack', first_comment='Newsletter'),
            dict(time_et='13:00', platforms='Instagram Reel, YouTube Short',
                 file='1301_comparison_video.mp4', caption='Comment JACK or TIGER',
                 first_comment='Newsletter', youtube_title='Jack vs Tiger')])
        posts, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(skipped, [])
        self.assertEqual([p['channel'] for p in posts], ['Facebook', 'Instagram', 'YouTube'])
        self.assertTrue(all(p['payload']['dueAt'] == '2026-12-10T13:00:00-05:00' for p in posts))
        self.assertEqual(posts[1]['payload']['metadata']['instagram']['type'], 'reel')
        self.assertEqual(posts[2]['payload']['metadata']['youtube']['type'], 'short')

    def test_uploaded_asset_matches_by_id(self):
        body = dict(channelId='ig', text='Caption', assets=[{'video': {'id': 'asset1'}}])
        post = dict(channelId='ig', text='Caption', assets=[{'id': 'asset1', 'source': 'https://buffer/clip'}])
        self.assertTrue(batch.matches(post, body))
        post['assets'][0]['id'] = 'other'
        self.assertFalse(batch.matches(post, body))

    def test_music_upload_is_reused_for_platforms_and_pending_retry_is_reconciled(self):
        from copy import deepcopy
        from unittest.mock import MagicMock
        rows, _ = batch.batch_rows(self.batch_dir, self.day)
        row = rows[1]
        items = [dict(batch_id=row['batch_id'], time_et='2026-12-10 19:00', file=row['file'],
                      channel=batch.DISPLAY_NAMES[service], payload=batch.payload(row, service, channel),
                      media_path=row['media_path'], music=dict(track='song.mp3', start=41.3, mixed_in=False))
                 for service, channel in row['services']]
        ledger, api = MagicMock(), MagicMock()
        ledger.data = {'entries': []}
        saved = []
        api.posts.side_effect = lambda: saved[:]
        def create(body):
            post = deepcopy(body)
            post.update(id=str(len(saved)), status='scheduled', assets=[{'id': 'mixed-asset'}])
            saved.append(post)
            return post
        api.create.side_effect = create
        with patch.dict(batch.os.environ, PUBLISHING_ENABLED='true', GITHUB_REF='refs/heads/main'), \
             patch.object(batch.publish, 'Buffer', return_value=api), \
             patch.object(batch.publish, 'Ledger', return_value=ledger), \
             patch.object(batch.publish, 'validate_state'), \
             patch.object(batch.batch_music, 'prepare', return_value='mixed-asset') as prepare, \
             patch.object(batch, 'wait_for_media') as wait:
            batch.live_publish(items)
            self.assertEqual(api.create.call_count, 3)
            prepare.assert_called_once()
            wait.assert_not_called()
            entry = ledger.data['entries'][0]
            entry['channels']['instagram']['status'] = 'pending'
            entry['channels']['instagram'].pop('id')
            log = batch.live_publish(items)
            self.assertTrue(any('RECONCILED' in line for line in log))
            self.assertEqual(api.create.call_count, 3)
            prepare.assert_called_once()

    def test_2100_rule_reel_maps_to_all_three_platforms(self):
        self.day = date(2026, 12, 12)
        self.batch_dir = self.root / "content" / "batches" / self.day.isoformat()
        self.batch_dir.mkdir(parents=True)
        name = "2100_rule_or_myth_reel.mp4"
        (self.batch_dir / name).write_bytes(b"fixture video")
        self.write_rows([{"time_et": "21:00",
                          "platforms": "Facebook Reel, Instagram Reel, YouTube Short",
                          "file": name, "caption": "Rule or myth?", "first_comment": ""}])
        planned, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(skipped, [])
        self.assertEqual([item["channel"] for item in planned], ["Facebook", "Instagram", "YouTube"])
        for item in planned:
            self.assertEqual(item["file"], name)
            self.assertEqual(item["payload"]["dueAt"], "2026-12-12T21:00:00-05:00")
            due = datetime.fromisoformat(item["payload"]["dueAt"])
            self.assertEqual(due.astimezone(timezone.utc).isoformat(), "2026-12-13T02:00:00+00:00")
            self.assertTrue(item["payload"]["assets"][0]["video"]["url"].endswith(name))
        self.assertEqual(planned[0]["payload"]["metadata"]["facebook"]["type"], "reel")
        self.assertEqual(planned[1]["payload"]["metadata"]["instagram"]["type"], "reel")
        self.assertEqual(planned[2]["payload"]["metadata"]["youtube"]["type"], "short")

    def test_short_youtube_title_preserves_the_full_caption(self):
        caption = "Rule or myth? " + "A detailed explanation for the video description. " * 4
        self.write_rows([{"time_et": "21:00",
                          "platforms": "Facebook Reel, Instagram Reel, YouTube Short",
                          "file": "rule.mp4", "caption": caption,
                          "first_comment": "", "youtube_title": "Rule or Myth? Golf rulings"}])
        planned, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(skipped, [])
        self.assertEqual(len(planned), 3)
        self.assertTrue(all(item["payload"]["text"] == caption for item in planned))
        self.assertEqual(planned[2]["payload"]["metadata"]["youtube"]["title"], "Rule or Myth? Golf rulings")

    def test_overlong_youtube_title_is_rejected_before_buffer_writes(self):
        rows, _ = batch.batch_rows(self.batch_dir, self.day)
        row = next(item for item in rows if item["file"] == "rule.mp4")
        for explicit in (False, True):
            with self.subTest(explicit=explicit):
                row["caption"] = "Long description. " * 10 if not explicit else "Short description"
                row["youtube_title"] = "x" * 101 if explicit else ""
                with self.assertRaisesRegex(ValueError, "YouTube title exceeds 100"):
                    batch.payload(row, "youtube", batch.publish.ALL_CHANNELS["youtube"])

    def test_preview_keeps_recent_slots_but_skips_six_hour_old_slots(self):
        self.write_rows([{"time_et": "07:00", "platforms": "Instagram", "file": "tip.png",
                          "caption": "Ready caption", "first_comment": ""}])
        self.clock.now.return_value = datetime(2026, 12, 10, 12, 59, tzinfo=batch.TZ)
        planned, _ = batch.preview(self.day, self.batch_dir)
        self.assertEqual(len(planned), 1)
        self.clock.now.return_value = datetime(2026, 12, 10, 13, 0, tzinfo=batch.TZ)
        planned, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(planned, [])
        self.assertIn("passed more than 6 hours ago", skipped[0])

    def test_reel_first_comment_is_only_sent_to_instagram(self):
        rows, _ = batch.batch_rows(self.batch_dir, self.day)
        row = next(x for x in rows if x["file"] == "rule.mp4")
        row["first_comment"] = "comment"
        for service, channel in row["services"]:
            body = batch.payload(row, service, channel)
            if service in {"youtube", "facebook"}:
                self.assertNotIn("firstComment", body["metadata"][service])
            else:
                self.assertEqual(body["metadata"][service]["firstComment"], "comment")

    def test_missing_schedule_fails_without_buffer_access(self):
        (self.batch_dir / "schedule.csv").unlink()
        with self.assertRaisesRegex(FileNotFoundError, "Missing batch schedule"):
            batch.batch_rows(self.batch_dir, self.day)

    def test_ready_batch_image_replaces_evergreen_image_but_reel_does_not(self):
        self.assertTrue(batch.publish.batch_has_image_post(self.day))
        self.write_rows([{"time_et": "19:00", "platforms": "Facebook Reel, Instagram Reel, YouTube Short",
                          "file": "rule.mp4", "caption": "Rule reel", "first_comment": ""}])
        self.assertFalse(batch.publish.batch_has_image_post(self.day))

    def test_placeholder_is_picked_up_after_caption_is_filled(self):
        self.write_rows([{"time_et": "07:00", "platforms": "Instagram", "file": "tip.png",
                          "caption": "ADDED: later today", "first_comment": ""}])
        before, _ = batch.preview(self.day, self.batch_dir)
        self.assertEqual(before, [])
        self.write_rows([{"time_et": "07:00", "platforms": "Instagram", "file": "tip.png",
                          "caption": "Ready caption", "first_comment": ""}])
        after, _ = batch.preview(self.day, self.batch_dir)
        self.assertEqual(len(after), 1)
        self.assertEqual(after[0]["caption"], "Ready caption")

    def test_pages_race_waits_for_media_to_return_200(self):
        calls = []
        class Response:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *args): pass
        def fetch(request, timeout):
            calls.append(request.full_url)
            if len(calls) == 1:
                raise OSError("Pages deployment still in progress")
            return Response()
        with patch.object(batch.clock, "sleep"):
            self.assertTrue(batch.wait_for_media("https://pages.test/image.png", timeout=30, interval=1, opener=fetch))
        self.assertEqual(len(calls), 2)

    def test_pages_timeout_returns_pending_without_buffer_write(self):
        with patch.object(batch.clock, "monotonic", side_effect=[0, 1]), patch.object(batch.clock, "sleep"):
            self.assertFalse(batch.wait_for_media("https://pages.test/image.png", timeout=0, interval=1,
                                                  opener=lambda *a, **k: (_ for _ in ()).throw(OSError())))


    def test_video_first_day_and_news_placeholder(self):
        self.day = date(2026, 12, 17)
        self.batch_dir = self.root / "content" / "batches" / self.day.isoformat()
        self.batch_dir.mkdir(parents=True)
        rows = []
        for slot in ("07:00", "09:00", "11:30", "16:00", "18:00", "21:00"):
            name = slot.replace(":", "") + "_news.mp4"
            (self.batch_dir / name).write_bytes(name.encode())
            rows.append(dict(time_et=slot, platforms="Facebook Reel, Instagram Reel, YouTube Short",
                             file=name, caption="ADDED news" if slot == "09:00" else "Video " + slot,
                             first_comment="Newsletter link", youtube_title="Golf " + slot))
        for slot in ("13:00", "20:00"):
            name = slot.replace(":", "") + ".png"
            (self.batch_dir / name).write_bytes(name.encode())
            rows.append(dict(time_et=slot, platforms="Facebook", file=name, caption="Image " + slot,
                             first_comment="", youtube_title=""))
        self.write_rows(rows)
        planned, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(len(planned), 17)
        self.assertIn("ADDED placeholder", skipped[0])
        rows[1]["caption"] = "Fresh morning news"
        self.write_rows(rows)
        planned, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(skipped, [])
        self.assertEqual(len(planned), 20)
        for row in rows:
            posts = [p for p in planned if p["file"] == row["file"]]
            self.assertEqual(len(posts), 1 if row["platforms"] == "Facebook" else 3)
            self.assertTrue(all(p["payload"]["dueAt"] == "2026-12-17T" + row["time_et"] + ":00-05:00" for p in posts))

    def test_live_publish_does_not_create_before_pages_is_ready(self):
        from unittest.mock import MagicMock
        rows, _ = batch.batch_rows(self.batch_dir, self.day)
        row = rows[1]
        body = batch.payload(row, "youtube", batch.publish.ALL_CHANNELS["youtube"])
        item = dict(batch_id=row["batch_id"], time_et="2026-12-10 19:00", file=row["file"],
                    channel="YouTube", payload=body)
        ledger = MagicMock()
        ledger.data = {"entries": []}
        api = MagicMock()
        api.posts.return_value = []
        with patch.dict(batch.os.environ, PUBLISHING_ENABLED="true", GITHUB_REF="refs/heads/main"), \
             patch.object(batch.publish, "Buffer", return_value=api), \
             patch.object(batch.publish, "Ledger", return_value=ledger), \
             patch.object(batch.publish, "validate_state"), \
             patch.object(batch, "wait_for_media", return_value=False) as wait:
            log = batch.live_publish([item])
        wait.assert_called_once_with(body["assets"][0]["video"]["url"])
        api.create.assert_not_called()
        self.assertIn("Pages media not ready", log[0])
        self.assertEqual(ledger.data["entries"][0]["channels"]["youtube"]["status"], "waiting_media")


    def test_window_includes_today_tomorrow_and_dispatch_date(self):
        now = datetime(2026, 12, 31, 23, 59, tzinfo=batch.TZ)
        self.assertEqual(batch.batch_dates('2026-12-24', True, now),
                         [date(2026, 12, 24), date(2026, 12, 31), date(2027, 1, 1)])

    def test_bad_row_and_invalid_music_do_not_block_other_rows(self):
        self.write_rows([
            dict(time_et='bad', platforms='Facebook', file='tip.png', caption='bad', first_comment=''),
            dict(time_et='08:00', platforms='Facebook', file='rule.mp4', caption='music', first_comment=''),
            dict(time_et='09:00', platforms='Instagram', file='tip.png', caption='good', first_comment='')])
        with patch.object(batch.batch_music, 'music_entry', side_effect=ValueError('invalid music')):
            items, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['caption'], 'good')
        self.assertEqual(len(skipped), 2)

    def live_fixture(self):
        from unittest.mock import MagicMock
        from copy import deepcopy
        items, _ = batch.preview(self.day, self.batch_dir)
        ledger, api = MagicMock(), MagicMock()
        ledger.data = {'entries': []}
        saved = []
        api.posts.side_effect = lambda: deepcopy(saved)
        def create(body):
            post = deepcopy(body)
            post.update(id=str(len(saved)), status='scheduled')
            saved.append(post)
            return post
        api.create.side_effect = create
        for target, value in [('Buffer', api), ('Ledger', ledger)]:
            p = patch.object(batch.publish, target, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        p = patch.object(batch.publish, 'validate_state'); p.start(); self.addCleanup(p.stop)
        p = patch.object(batch, 'wait_for_media', return_value=True); p.start(); self.addCleanup(p.stop)
        p = patch.dict(batch.os.environ, PUBLISHING_ENABLED='true', GITHUB_REF='refs/heads/main')
        p.start(); self.addCleanup(p.stop)
        return items, ledger, api, saved, create

    def test_rejection_and_mix_failure_do_not_stop_remaining_channels(self):
        items, ledger, api, saved, create = self.live_fixture()
        attempts = []
        def rejecting(body):
            attempts.append(body)
            if len(attempts) == 1:
                raise RuntimeError('rejected')
            return create(body)
        api.create.side_effect = rejecting
        items[2]['music'] = {'track': 'fixture'}
        with patch.object(batch.batch_music, 'prepare', side_effect=RuntimeError('mix failed')):
            log = batch.live_publish(items)
        self.assertEqual(sum(line.startswith('FAILED') for line in log), 2)
        self.assertEqual(len(saved), 3)
        # The uncertain first mutation is retried after a fresh Buffer lookup next run.
        batch.live_publish(items[:1])
        self.assertEqual(len(saved), 4)

    def test_interrupted_create_is_adopted_and_orphan_pending_is_retried(self):
        items, ledger, api, saved, create = self.live_fixture()
        def interrupted(body):
            create(body)
            raise TimeoutError('response lost')
        api.create.side_effect = interrupted
        batch.live_publish(items[:1])
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'pending')
        api.create.side_effect = create
        log = batch.live_publish([])
        self.assertTrue(any(x.startswith('RECONCILED') for x in log))
        self.assertEqual(len(saved), 1)
        ledger.data['entries'][0]['channels']['facebook'] = {'status': 'pending', 'payload': items[0]['payload']}
        saved.clear()
        batch.live_publish([])
        self.assertEqual(len(saved), 1)

    def test_incomplete_buffer_read_never_retries_uncertain_write(self):
        items, ledger, api, saved, create = self.live_fixture()
        batch.live_publish(items[:1])
        record = ledger.data['entries'][0]['channels']['facebook']
        record['status'] = 'pending'
        api.posts.side_effect = [[], RuntimeError('pagination failed')]
        log = batch.live_publish(items[:1])
        self.assertTrue(log[0].startswith('FAILED'))
        self.assertEqual(api.create.call_count, 1)

    def test_ledger_write_failure_stops_mutations(self):
        items, ledger, api, saved, create = self.live_fixture()
        ledger.save.side_effect = RuntimeError('compare and swap failed')
        with self.assertRaises(batch.LedgerWriteError):
            batch.live_publish(items)
        api.create.assert_not_called()

    def test_watchdog_alerts_late_missing_placeholder_and_failed_rows(self):
        import batch_watchdog
        items, ledger, api, saved, create = self.live_fixture()
        batch.live_publish(items)
        now = datetime(2026, 12, 10, 7, 31, tzinfo=batch.TZ)
        report = batch_watchdog.check(saved, ledger.data, now)
        self.assertTrue(any('row 2' in x and 'over 30 minutes' in x for x in report['issues']))
        for post in saved:
            if post['text'].startswith('Caption'):
                post.update(status='sent', sentAt='2026-12-10T07:10:00-05:00')
        report = batch_watchdog.check(saved, ledger.data, now)
        self.assertFalse(any('row 2' in x for x in report['issues']))
        saved[0]['sentAt'] = '2026-12-10T07:31:00-05:00'
        report = batch_watchdog.check(saved, ledger.data, now)
        self.assertTrue(any('delivered over 30' in x for x in report['issues']))
        report = batch_watchdog.check(saved, ledger.data, now.replace(hour=14))
        self.assertTrue(any('missing file' in x for x in report['issues']))
        self.assertTrue(any('ADDED placeholder' in x for x in report['issues']))


    def test_sending_original_is_held_even_when_preview_uses_a_url(self):
        items, ledger, api, saved, create = self.live_fixture()
        item = items[0]
        body = dict(item['payload'], assets=[{'video': {'id': 'mixed'}}])
        ledger.data['entries'] = [dict(post_id=item['batch_id'], kind='batch', due={}, channels={
            'facebook': dict(id='original', status='scheduled', payload=body)})]
        saved.append(dict(body, id='original', status='sending', assets=[{'id': 'mixed'}]))
        log = batch.live_publish([item])
        api.create.assert_not_called()
        self.assertEqual(api.posts.call_count, 1)
        self.assertTrue(log[0].startswith('HELD'))
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['id'], 'original')
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'sending')

    def test_missing_known_buffer_id_is_held_without_recreating(self):
        items, ledger, api, saved, create = self.live_fixture()
        item = items[0]
        ledger.data['entries'] = [dict(post_id=item['batch_id'], kind='batch', due={}, channels={
            'facebook': dict(id='original', status='scheduled', payload=item['payload'])})]
        log = batch.live_publish([item])
        api.create.assert_not_called()
        self.assertTrue(log[0].startswith('HELD'))

    def test_new_intent_adopts_sending_post_instead_of_creating(self):
        items, ledger, api, saved, create = self.live_fixture()
        item = items[0]
        saved.append(dict(item['payload'], id='original', status='sending'))
        log = batch.live_publish([item])
        api.create.assert_not_called()
        self.assertTrue(log[0].startswith('HELD'))


    def run_main_with_items(self, items):
        import io
        from contextlib import redirect_stdout
        output = io.StringIO()
        with patch.object(batch.sys, 'argv', ['batch_publisher.py', '--date', self.day.isoformat(), '--live']), \
             patch.object(batch, 'preview', return_value=(items, [])), redirect_stdout(output):
            result = batch.main()
        return result, output.getvalue()

    def test_new_miss_fails_once_then_warns_without_rewriting_checkpoint(self):
        items, ledger, api, saved, create = self.live_fixture()
        self.clock.now.return_value = datetime(2026, 12, 10, 13, 0, tzinfo=batch.TZ)
        result, output = self.run_main_with_items(items[:1])
        self.assertEqual(result, 1)
        self.assertIn('MISSED ', output)
        self.assertEqual(ledger.data['entries'][0]['channels']['facebook']['status'], 'missed')
        ledger.save.reset_mock()
        result, output = self.run_main_with_items(items[:1])
        self.assertEqual(result, 0)
        self.assertIn('::warning::WARNING KNOWN_MISSED', output)
        ledger.save.assert_not_called()
        api.create.assert_not_called()

    def test_known_miss_does_not_hide_new_failure_or_stop_other_rows(self):
        items, ledger, api, saved, create = self.live_fixture()
        self.clock.now.return_value = datetime(2026, 12, 10, 13, 0, tzinfo=batch.TZ)
        self.run_main_with_items(items[:1])
        def failing(body):
            if body['channelId'] == items[2]['payload']['channelId']:
                raise RuntimeError('new publishing failure')
            return create(body)
        api.create.side_effect = failing
        result, output = self.run_main_with_items([items[0], items[2], items[3]])
        self.assertEqual(result, 1)
        self.assertIn('::warning::WARNING KNOWN_MISSED', output)
        self.assertIn('FAILED ', output)
        self.assertIn('SCHEDULED ', output)
        self.assertEqual(len(saved), 1)

    def test_known_rejection_warns_and_new_rejection_fails(self):
        items, ledger, api, saved, create = self.live_fixture()
        api.create.side_effect = batch.publish.BufferRejected('invalid payload')
        result, output = self.run_main_with_items(items[:1])
        self.assertEqual(result, 1)
        self.assertIn('FAILED ', output)
        api.create.reset_mock()
        result, output = self.run_main_with_items(items[:1])
        self.assertEqual(result, 0)
        self.assertIn('::warning::WARNING KNOWN_REJECTION', output)
        api.create.assert_not_called()

    def test_infrastructure_error_still_propagates_from_main(self):
        items, ledger, api, saved, create = self.live_fixture()
        api.posts.side_effect = RuntimeError('Buffer unavailable')
        with self.assertRaisesRegex(RuntimeError, 'Buffer unavailable'):
            self.run_main_with_items(items[:1])
        api.create.assert_not_called()


if __name__ == "__main__":
    unittest.main()


