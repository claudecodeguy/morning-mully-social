import unittest
from datetime import datetime, timezone

import carousel


class CarouselTest(unittest.TestCase):
    def test_schedules_for_1130_toronto(self):
        now = datetime(2026, 12, 2, 16, 15, tzinfo=timezone.utc)
        self.assertEqual(carousel.schedule_fields(now), {
            "mode": "customScheduled",
            "schedulingType": "automatic",
            "dueAt": "2026-12-02T16:30:00Z",
        })

    def test_shares_now_if_run_misses_1130(self):
        now = datetime(2026, 12, 2, 16, 31, tzinfo=timezone.utc)
        self.assertEqual(carousel.schedule_fields(now), {
            "mode": "shareNow", "schedulingType": "automatic",
        })

    def test_december_two_pinned_slides_are_grounded_in_delivered_issue(self):
        import json
        import tempfile
        from pathlib import Path
        import cloud_newsletter as cloud
        issue=cloud.email_issue_fallback(datetime.fromisoformat('2026-12-02T12:00:00-05:00'))
        pinned=carousel.ROOT/'data/newsletter-slides-2026-12-02.json'
        self.assertTrue(pinned.exists())
        data=json.loads(pinned.read_text(encoding='utf-8'))
        self.assertEqual(data['issue_day'],'Wednesday')
        with tempfile.TemporaryDirectory() as tmp:
            slides=Path(tmp)/'slides.json'
            text=Path(tmp)/'issue.txt'
            slides.write_text(json.dumps(data,ensure_ascii=False))
            text.write_text(issue['text'])
            code,problems=carousel.validate_copy(slides,text)
            self.assertEqual(code,0,problems)

    def test_platform_captions_have_correct_links_and_hashtags(self):
        import json
        from pathlib import Path
        data = json.loads((carousel.ROOT/'data/newsletter-slides-2026-12-02.json').read_text())
        fb = carousel.caption_payload(data, 'facebook')
        ig = carousel.caption_payload(data, 'instagram')
        self.assertIn(data['issue_url'], fb)
        self.assertIn('Read the full issue and subscribe:', fb)
        self.assertIn('#golf #tigerwoods', fb)
        self.assertNotIn(data['issue_url'], ig)
        self.assertIn('Link in bio', ig)
        self.assertEqual(ig.count('#'),5)

    def test_pinned_email_url_upgrades_to_verified_permalink(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        issue={'issue_date':'2026-12-02',
               'issue_url':'https://morningmully.beehiiv.com/p/verified-dec2',
               'title':"Tiger's back, and I'm taking him at 150-1",
               'text':'Recovered newsletter source for the same day.'}
        with tempfile.TemporaryDirectory() as tmp, \\
             patch.object(carousel, 'validate_copy', return_value=(0,'OK')), \\
             patch.object(carousel, 'render', return_value=(0,'')):
            data,files=carousel.build(issue,Path(tmp))
            self.assertEqual(data['issue_url'],issue['issue_url'])
            saved=json.loads((Path(tmp)/'slides.json').read_text())
            self.assertEqual(saved['issue_url'],issue['issue_url'])
            self.assertEqual(len(files),6)

    def test_image_readback_preserves_asset_order(self):
        urls = [f"https://example.com/slide{i}.png" for i in range(1, 7)]
        post = {"assets": [{"source": url} for url in urls]}
        self.assertEqual(carousel.image_sources(post), urls)


if __name__ == "__main__":
    unittest.main()
