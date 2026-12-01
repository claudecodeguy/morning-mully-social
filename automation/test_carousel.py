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

    def test_image_readback_preserves_asset_order(self):
        urls = [f"https://example.com/slide{i}.png" for i in range(1, 7)]
        post = {"assets": [{"source": url} for url in urls]}
        self.assertEqual(carousel.image_sources(post), urls)


if __name__ == "__main__":
    unittest.main()
