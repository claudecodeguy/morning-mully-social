import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'reels'))
import mm_cards
import mm_compare as compare
import comparison_assets


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.previous = mm_cards.OUT2
        self.addCleanup(setattr, mm_cards, 'OUT2', self.previous)
        mm_cards.OUT2 = self.tmp.name + '/'
        self.bank = json.loads((HERE / 'comparisons/bank.json').read_text())

    def test_player_photos_exist_and_have_attribution(self):
        registry = comparison_assets.registry()
        for row in self.bank:
            if row['template'] == 'compare_h2h':
                for side in ('left', 'right'):
                    photo = row['args'][side]['photo']
                    self.assertIn(photo, registry)
                    self.assertTrue((comparison_assets.ROOT / registry[photo]['file']).is_file())
                    self.assertTrue(registry[photo]['source_url'].startswith('https://'))
                    self.assertTrue(registry[photo]['license_url'].startswith('https://'))
                    self.assertTrue(registry[photo]['author'])
            else:
                self.assertEqual(len(row['args']['option_images']), len(row['args']['options']))

    def test_templates_keep_critical_content_in_square_crop(self):
        from PIL import Image
        for row in self.bank:
            for cta in ('reactions', 'comment'):
                with self.subTest(row=row['id'], cta=cta):
                    args = dict(row['args'], bg='ai4_t_trophy.jpg', cta=cta)
                    getattr(compare, row['template'])(row['id'], **args)
                    with Image.open(Path(self.tmp.name) / (row['id']+'.png')) as image:
                        self.assertEqual(image.size, (1080, 1350))
                    self.assertTrue(compare.LAST_BOUNDS)
                    for _, (x0, y0, x1, y1) in compare.LAST_BOUNDS:
                        self.assertGreaterEqual(x0, 96)
                        self.assertLessEqual(x1, 984)
                        self.assertGreaterEqual(y0, 180)
                        self.assertLessEqual(y1, 1180)

    def test_video_frame_is_vertical_contained_and_clear_of_controls(self):
        import mm_video
        row = next(row for row in self.bank if row['id'] == 'h2h_norman_price')
        compare.compare_h2h('frame', **dict(row['args'], bg='ai4_t_trophy.jpg', cta='comment'))
        frame = mm_video.comparison_frame(Path(self.tmp.name) / 'frame.png')
        self.assertEqual(frame.size, (1080, 1920))
        for _, (x0, y0, x1, y1) in compare.LAST_BOUNDS:
            self.assertGreaterEqual(78 + .8*x0, 150)
            self.assertLessEqual(78 + .8*x1, 900)
            self.assertGreaterEqual(300 + .8*y0, 420)
            self.assertLessEqual(300 + .8*y1, 1248)

    def test_batch_uses_fixed_comparison_video_and_retains_music_contract(self):
        import build_batch
        api = Mock()
        api.music_available.return_value = False
        for template in ('compare_h2h', 'pick_one'):
            png = Path(self.tmp.name) / 'card.png'
            png.write_bytes(b'test card')
            row = dict(template=template, file='card.mp4', video=dict(dur=10, start=41.3))
            build_batch.make_video(api, [dict(file='mm_lite_rock.mp3', start=12, end=66)],
                                   0, row, self.tmp.name+'/', 'card', {})
            self.assertFalse(png.exists())
            self.assertEqual(build_batch.MUSIC_LOG['card.mp4'],
                             dict(track='mm_lite_rock.mp3', start=41.3, mixed_in=False))
        self.assertEqual(api.comparison_video.call_count, 2)
        api.card_video.assert_not_called()

    def test_photo_credits_fit_instagram_and_keep_youtube_title_separate(self):
        for row in self.bank:
            credit = comparison_assets.credits(row['template'], row['args'])
            self.assertLessEqual(len(row['caption_ig'] + credit), 2200)
            self.assertLessEqual(len(row['youtube_title']), 100)


if __name__ == '__main__':
    unittest.main()
