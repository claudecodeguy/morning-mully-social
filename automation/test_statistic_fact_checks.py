"""Fact checks must describe the content actually considered for publication."""
import copy
import hashlib
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import plan


class StatisticFactChecks(unittest.TestCase):
    def setUp(self):
        self.row = next(r for r in plan.rows('statistics.csv') if r['post_id'] == 'S001')
        self.row.update(fact_check_status='VERIFIED', fact_check_date='2026-12-02',
                        fact_check_note='Exact graphic and captions compared with official record.')
        self.row['fact_check_content_sha256'] = plan.statistic_content_sha256(self.row)

    def test_copy_and_source_edits_invalidate_review(self):
        self.assertTrue(plan.statistic_is_source_checked(self.row))
        for field in ('title', 'instagram_caption', 'facebook_caption', 'alt_text',
                      'hashtags', 'source_name', 'source_url'):
            with self.subTest(field=field):
                changed = {**self.row, field: self.row[field] + ' changed'}
                self.assertFalse(plan.statistic_is_source_checked(changed))

    def test_replacing_graphic_invalidates_review(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / self.row['image_path']
            path.parent.mkdir(parents=True)
            path.write_bytes(b'original image')
            with patch.object(plan, 'ROOT', root):
                self.row['fact_check_content_sha256'] = plan.statistic_content_sha256(self.row)
                self.assertTrue(plan.statistic_is_source_checked(self.row))
                path.write_bytes(b'replacement image')
                self.assertFalse(plan.statistic_is_source_checked(self.row))
                path.unlink()
                self.assertFalse(plan.statistic_is_source_checked(self.row))

    def test_incomplete_or_negative_reviews_cannot_publish(self):
        for status in ('', 'FACT_CHECKED', 'FACT_CHECK_REQUIRED',
                       'UNVERIFIABLE', 'CORRECTION_REQUIRED'):
            self.assertFalse(plan.statistic_is_source_checked(
                {**self.row, 'fact_check_status': status}))
        for field in ('fact_check_date', 'fact_check_note', 'fact_check_content_sha256'):
            self.assertFalse(plan.statistic_is_source_checked({**self.row, field: ''}))
        for value in ('not-a-date', '2026-12-02garbage', (date.today() + timedelta(days=2)).isoformat()):
            self.assertFalse(plan.statistic_is_source_checked({**self.row, 'fact_check_date': value}))
        changed = {**self.row, 'source_url': 'https://pgatour.com.example.org/fake'}
        changed['fact_check_content_sha256'] = plan.statistic_content_sha256(changed)
        self.assertFalse(plan.statistic_is_source_checked(changed))

    def test_publication_history_does_not_change_content_review(self):
        changed = {**self.row, 'publish_status': 'PUBLISHED', 'buffer_ig_id': 'existing',
                   'published_at': '2026-12-02'}
        self.assertTrue(plan.statistic_is_source_checked(changed))
        self.assertFalse(plan.eligible(changed))

    def test_audit_covers_catalog_and_exact_images(self):
        audit = json.loads((plan.ROOT / 'data/statistics-fact-check.json').read_text())['entries']
        rows = plan.rows('statistics.csv')
        self.assertEqual(set(audit), {r['post_id'] for r in rows})
        for row in rows:
            with self.subTest(post_id=row['post_id']):
                record = audit[row['post_id']]
                self.assertEqual(record['status'], row['fact_check_status'])
                self.assertEqual(record['review_date'], row['fact_check_date'])
                self.assertTrue(record['sources'])
                self.assertTrue(record['image_claims'])
                self.assertEqual(record['image_path'], row['image_path'])
                self.assertEqual(record['image_sha256'], hashlib.sha256(
                    (plan.ROOT / row['image_path']).read_bytes()).hexdigest())
                self.assertEqual(record['content_sha256'], plan.statistic_content_sha256(row))
                self.assertEqual(plan.statistic_is_source_checked(row), record['status'] == 'VERIFIED')


if __name__ == '__main__':
    unittest.main()
