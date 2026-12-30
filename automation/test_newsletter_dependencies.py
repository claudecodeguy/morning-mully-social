import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
import newsletter_dependencies as dependencies


class DependencyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/'data').mkdir()
        self.path = self.root/'data/newsletter-2026-12-30-publication.json'
        self.now = datetime(2026, 12, 31, 3, tzinfo=timezone.utc)  # Still Dec 30 in Toronto.
        self.history = {'issue_date': '2026-12-30', 'carousel': {
            'slides': {'caption': 'Prepared issue'},
            'image_urls': [f'https://example.com/{i}.png' for i in range(6)]}}
    def write(self):
        self.path.write_text(json.dumps(self.history))
    def test_prepared_issue_skips_rendering_tools_on_toronto_date(self):
        self.write()
        self.assertFalse(dependencies.needs_renderer(self.root, self.now))
    def test_missing_or_malformed_manifest_requires_tools(self):
        self.assertTrue(dependencies.needs_renderer(self.root, self.now))
        self.path.write_text('{broken')
        self.assertTrue(dependencies.needs_renderer(self.root, self.now))
    def test_partial_carousel_or_wrong_issue_date_requires_tools(self):
        self.history['carousel']['image_urls'].pop()
        self.write()
        self.assertTrue(dependencies.needs_renderer(self.root, self.now))
        self.history['issue_date'] = '2026-12-29'
        self.write()
        self.assertTrue(dependencies.needs_renderer(self.root, self.now))
    def test_unhosted_or_duplicate_urls_require_tools(self):
        urls = self.history['carousel']['image_urls']
        urls[1] = urls[0]
        self.write()
        self.assertTrue(dependencies.needs_renderer(self.root, self.now))
        urls[1] = 'local-slide.png'
        self.write()
        self.assertTrue(dependencies.needs_renderer(self.root, self.now))
