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

    def test_image_readback_preserves_asset_order(self):
        urls = [f"https://example.com/slide{i}.png" for i in range(1, 7)]
        post = {"assets": [{"source": url} for url in urls]}
        self.assertEqual(carousel.image_sources(post), urls)


if __name__ == "__main__":
    unittest.main()
