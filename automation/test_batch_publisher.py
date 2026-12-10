import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

import batch_publisher as batch


class BatchPublisherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.root_patch = patch.object(batch.plan, "ROOT", self.root)
        self.root_patch.start()
        self.day = date(2099, 12, 10)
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

    def write_ledger_for(self, planned):
        entries = {}
        for index, item in enumerate(planned, start=1):
            entry = entries.setdefault(item["batch_id"], {
                "post_id": item["batch_id"], "kind": "batch",
                "batch_date": item["batch_date"], "batch_row": item["batch_row"],
                "batch_file": item["file"], "due": {}, "channels": {},
            })
            service = item["channel"].lower()
            entry["due"][service] = item["payload"]["dueAt"]
            entry["channels"][service] = {
                "id": f"buffer-{index}", "status": "scheduled", "payload": item["payload"],
            }
        ledger_path = self.root / "data" / "publication-ledger.json"
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps({"version": 1, "entries": list(entries.values())}),
                               encoding="utf-8")

    def test_preview_maps_posts_and_preserves_caption_first_comment_and_et_time(self):
        planned, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(len(planned), 5)
        self.assertEqual([x["channel"] for x in planned[:2]], ["Facebook", "Instagram"])
        self.assertEqual(planned[0]["caption"], "Caption stays exactly as Claude wrote it.  ")
        self.assertEqual(planned[0]["first_comment"], "Read Morning Mully: https://example.com")
        self.assertEqual(planned[0]["payload"]["metadata"]["facebook"]["firstComment"], planned[0]["first_comment"])
        self.assertEqual(planned[1]["payload"]["metadata"]["instagram"]["firstComment"], planned[1]["first_comment"])
        self.assertEqual(planned[0]["payload"]["dueAt"], f"{self.day.isoformat()}T07:00:00-05:00")
        reels = planned[2:]
        self.assertEqual([x["channel"] for x in reels], ["Facebook", "Instagram", "YouTube"])
        self.assertEqual(reels[0]["payload"]["metadata"]["facebook"]["type"], "reel")
        self.assertEqual(reels[1]["payload"]["metadata"]["instagram"]["type"], "reel")
        self.assertEqual(reels[2]["payload"]["metadata"]["youtube"]["title"], reels[2]["caption"])
        self.assertEqual(reels[2]["youtube_title"], reels[2]["caption"])
        self.assertEqual(len(skipped), 2)
        self.assertIn("missing file", skipped[0])
        self.assertIn("ADDED placeholder", skipped[1])

    def test_replay_and_single_row_edit_do_not_plan_duplicate_posts(self):
        original, _ = batch.preview(self.day, self.batch_dir)
        self.write_ledger_for(original)

        replay, _ = batch.preview(self.day, self.batch_dir)
        self.assertEqual(replay, [])

        with (self.batch_dir / "schedule.csv").open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        rows[0]["caption"] = "Corrected copy for the same scheduled row."
        self.write_rows(rows)

        changed, skipped = batch.preview(self.day, self.batch_dir)
        self.assertEqual(changed, [])
        self.assertEqual(sum("already recorded" in item for item in skipped), 5)

    def test_duplicate_channel_in_row_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "same channel more than once"):
            batch.parse_platforms("Facebook, Facebook Reel")

    def test_first_comment_on_youtube_is_rejected(self):
        rows, _ = batch.batch_rows(self.batch_dir, self.day)
        row = next(x for x in rows if x["file"] == "rule.mp4")
        row["first_comment"] = "comment"
        with self.assertRaisesRegex(ValueError, "not YouTube Shorts"):
            batch.payload(row, "youtube", batch.publish.ALL_CHANNELS["youtube"])

    def test_explicit_youtube_title_overrides_caption(self):
        self.write_rows([{"time_et": "19:00", "platforms": "YouTube Short", "file": "rule.mp4",
                          "caption": "Caption copy", "first_comment": "", "youtube_title": "Short title"}])
        rows, _ = batch.batch_rows(self.batch_dir, self.day)
        body = batch.payload(rows[0], "youtube", batch.publish.ALL_CHANNELS["youtube"])
        self.assertEqual(body["metadata"]["youtube"]["title"], "Short title")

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


if __name__ == "__main__":
    unittest.main()
