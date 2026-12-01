"""Path migration, recursive inventory and duplicate quarantine regressions."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import plan
import video_library as library


class VideoPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'data').mkdir()
        self.patch = patch.object(plan, 'ROOT', self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def upload(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'0000ftyp' + content)
        return path

    def test_recursive_paths_same_basename_encoding_and_idempotence(self):
        for name in ['videos/myth/deep/a #?é.MP4', 'videos/rules/a #?é.MP4', 'a #?é.MP4']:
            self.upload(name, name.encode())
        self.upload('assets/ignored.mp4', b'ignored')
        rows = library.sync()
        self.assertEqual(len(rows), 3)
        self.assertEqual(set(library.files()), {r['filename'] for r in rows})
        nested = next(r for r in rows if r['category'] == 'deep')
        self.assertTrue(nested['public_url'].endswith('/videos/myth/deep/a%20%23%3F%C3%A9.MP4'))
        self.assertEqual({r['category'] for r in rows}, {'root', 'rules', 'deep'})
        self.assertTrue(all(r['approval_status'] == 'NEEDS_REVIEW' and not r['instagram_caption'] for r in rows))
        self.assertEqual(library.sync(), rows)
        library.validate()

    def test_legacy_migration_preserves_review_and_ledger_with_name_collision(self):
        self.upload('videos/a.mp4', b'old')
        rows = library.sync()
        row = rows[0]
        row.update(filename='a.mp4', approval_status='APPROVED', review_notes='Owner reviewed')
        for field in ['instagram_caption', 'facebook_caption', 'youtube_title', 'youtube_description', 'hashtags']:
            row[field] = 'Existing copy'
        legacy = {k: v for k, v in row.items() if k not in ('category', 'duplicate_of')}
        with (self.root / 'data/videos.csv').open('w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=list(legacy))
            writer.writeheader(); writer.writerow(legacy)
        ledger = self.root / 'data/publication-ledger.json'
        ledger.write_bytes(b'{"entries":[{"post_id":"V001","kind":"video","sha256":"retained"}]}')
        before = ledger.read_bytes()
        self.upload('a.mp4', b'root collision')
        self.upload('videos/myth/a.mp4', b'nested collision')
        migrated = library.sync()
        for key, value in legacy.items():
            if key != 'filename':
                self.assertEqual(migrated[0][key], value)
        self.assertEqual(migrated[0]['filename'], 'videos/a.mp4')
        self.assertEqual(migrated[0]['category'], 'videos')
        self.assertEqual(ledger.read_bytes(), before)
        self.assertEqual(len(migrated), 3)
        library.validate()

    def test_duplicate_bytes_quarantined_and_cannot_approve_alias(self):
        self.upload('videos/original.mp4', b'same')
        rows = library.sync()
        rows[0]['approval_status'] = 'APPROVED'
        for field in ['instagram_caption', 'facebook_caption', 'youtube_title', 'youtube_description']:
            rows[0][field] = 'Reviewed'
        library.write(rows)
        self.upload('videos/myth/copy.mp4', b'same')
        rows = library.sync()
        self.assertEqual(rows[0]['approval_status'], 'APPROVED')
        self.assertEqual(rows[1]['duplicate_of'], 'V001')
        self.assertEqual(rows[1]['approval_status'], 'NEEDS_REVIEW')
        self.assertIn('Duplicate bytes', rows[1]['review_notes'])
        library.validate()
        self.assertEqual(library.sync(), rows)
        rows[1]['approval_status'] = 'APPROVED'; library.write(rows)
        with self.assertRaisesRegex(ValueError, 'Duplicate video bytes'):
            library.validate()

    def test_ambiguous_legacy_path_fails_without_rewriting_csv(self):
        self.upload('videos/myth/a.mp4', b'one')
        self.upload('videos/rules/a.mp4', b'two')
        self.upload('a.mp4', b'root')
        row = dict.fromkeys(library.FIELDS, '')
        row.update(post_id='V001', filename='a.mp4')
        library.write([row])
        path = self.root / 'data/videos.csv'; before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, 'Ambiguous legacy'):
            library.sync()
        self.assertEqual(path.read_bytes(), before)

    def test_unsafe_paths_rejected(self):
        for name in ['../a.mp4', '/a.mp4', 'videos/../a.mp4', 'assets/a.mp4', 'videos//a.mp4', 'videos/a.txt', 'videos\\a.mp4']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                library.public_url(name)

    def test_symlink_escape_rejected(self):
        (self.root / 'videos').mkdir()
        (self.root / 'videos/escape.mp4').symlink_to('/etc/hosts')
        with self.assertRaisesRegex(ValueError, 'symlink'):
            library.files()
