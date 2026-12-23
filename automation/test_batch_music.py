import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import batch_music as music


class MusicTests(unittest.TestCase):
    def test_manifest_validation_and_unchanged_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / 'clip.mp4'
            manifest = video.parent / 'music.json'
            for track, start in [('../secret.mp3', 2), ('song.mp3', -1), ('song.mp3', float('nan'))]:
                manifest.write_text(json.dumps({video.name: dict(track=track, start=start, mixed_in=False)}))
                with self.assertRaises(ValueError):
                    music.music_entry(video)
            entry = dict(track='song.mp3', start=41.3, mixed_in=False)
            manifest.write_text(json.dumps({video.name: entry}))
            before = manifest.read_bytes()
            self.assertEqual(music.music_entry(video), entry)
            self.assertEqual(manifest.read_bytes(), before)
            entry['mixed_in'] = True
            manifest.write_text(json.dumps({video.name: entry}))
            self.assertIsNone(music.music_entry(video))

    def test_missing_music_blocks_upload(self):
        with patch.dict(music.os.environ, {}, clear=True), patch.object(music, 'upload') as upload:
            with self.assertRaisesRegex(RuntimeError, 'private music access'):
                music.prepare(Path('clip.mp4'), {'track': 'song.mp3', 'start': 1}, 'token', 'org')
            upload.assert_not_called()

    @unittest.skipUnless(shutil.which('ffmpeg'), 'ffmpeg required')
    def test_real_mix_keeps_source_and_duration_and_handles_silent_video(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            track = tmp / 'music.wav'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'sine=frequency=440:duration=4', str(track)], check=True)
            for audio in (True, False):
                video, output = tmp / f'{audio}.mp4', tmp / f'{audio}-mixed.mp4'
                command = ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'color=s=32x48:d=2']
                if audio:
                    command += ['-f', 'lavfi', '-i', 'sine=frequency=1000:duration=2']
                subprocess.run(command + ['-c:v', 'libx264', '-t', '2', str(video)], check=True)
                before = video.read_bytes()
                music.mix(video, track, 1, output)
                self.assertEqual(video.read_bytes(), before)
                info = music.probe(output)
                self.assertAlmostEqual(float(info['format']['duration']), 2, delta=0.1)
                self.assertTrue(any(s['codec_type'] == 'audio' for s in info['streams']))
                with self.assertRaisesRegex(ValueError, 'too short'):
                    music.mix(video, track, 3.5, output)
