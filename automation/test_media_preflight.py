"""Regression tests: new-upload normalization must preserve published media identities."""
import copy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import media_preflight as preflight
import video_library


def info(*, video='h264', pixels='yuv420p', audio='aac', width=1080, height=1920,
         fps='30/1', duration='8.25', bitrate='4000000'):
    streams = [
        {'codec_type': 'video', 'codec_name': video, 'pix_fmt': pixels, 'width': width,
         'height': height, 'avg_frame_rate': fps, 'field_order': 'progressive'},
    ]
    if audio:
        streams.append({'codec_type': 'audio', 'codec_name': audio,
                        'sample_rate': '48000', 'channels': 2})
    return {'format': {'duration': duration, 'bit_rate': bitrate}, 'streams': streams}


def atom(tag, contents=b'abcd'):
    return (len(contents) + 8).to_bytes(4, 'big') + tag + contents


class MediaPreflightTests(unittest.TestCase):
    def test_faststart_detects_correct_atom_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'sample.mp4'
            path.write_bytes(atom(b'ftyp') + atom(b'moov') + atom(b'mdat'))
            self.assertTrue(preflight.faststart(path))
            path.write_bytes(atom(b'ftyp') + atom(b'mdat') + atom(b'moov'))
            self.assertFalse(preflight.faststart(path))
            path.write_bytes(atom(b'ftyp') + atom(b'mdat'))
            self.assertFalse(preflight.faststart(path))

    def test_fully_compatible_media_needs_no_change(self):
        self.assertEqual(preflight.issues(info(), True), [])

    def test_rejects_unsupported_pixel_audio_frame_rate_and_download_layout(self):
        data = info(pixels='yuv420p10le', audio='mp3', fps='120/1', bitrate='18000000')
        reasons = ' '.join(preflight.issues(data, False))
        for phrase in ('pixel format', 'AAC', 'frame rate', 'bitrate', 'faststart'):
            self.assertIn(phrase, reasons)

    def test_silent_clip_gets_silent_aac_and_bad_aspect_not_auto_fixed(self):
        self.assertIn('missing AAC audio', ' '.join(preflight.issues(info(audio=None), True)))
        self.assertIn('not a portrait', ' '.join(preflight.issues(info(width=1920, height=1080), True)))

    def test_registered_video_is_not_normalized_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'video.mp4'
            original = atom(b'ftyp') + atom(b'mdat') + atom(b'moov')
            path.write_bytes(original)
            with (patch.object(video_library, 'read', return_value=[
                    {'filename': 'videos/video.mp4', 'public_url': 'https://example.test/video.mp4'}]),
                  patch.object(video_library, 'files', return_value={'videos/video.mp4': path}),
                  patch.object(preflight, 'probe', side_effect=AssertionError('must not probe')),
                  patch.object(preflight, 'normalize', side_effect=AssertionError('must not replace'))):
                preflight.run('normalize-new')
            self.assertEqual(path.read_bytes(), original)

    def test_new_video_is_normalized_and_not_originally_overwritten_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new.mp4'
            original = atom(b'ftyp') + atom(b'mdat') + atom(b'moov')
            path.write_bytes(original)
            with patch.object(preflight, 'probe', return_value=info(pixels='yuv420p10le')), \
                 patch.object(preflight, 'faststart', return_value=False), \
                 patch('subprocess.run', side_effect=subprocess.CalledProcessError(1, 'ffmpeg')):
                with self.assertRaises(subprocess.CalledProcessError):
                    preflight.normalize(path, info())
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ['new.mp4'])

    def test_new_video_normalization_is_atomic_and_preserves_original_on_success(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new.mp4'
            path.write_bytes(atom(b'ftyp') + atom(b'mdat') + atom(b'moov'))
            transformed = atom(b'ftyp') + atom(b'moov') + atom(b'mdat')
            def fake_ffmpeg(argv, **kwargs):
                Path(argv[-1]).write_bytes(transformed)
            with patch.object(preflight, 'probe', return_value=info()), \
                 patch('subprocess.run', side_effect=fake_ffmpeg):
                preflight.normalize(path, info())
            self.assertEqual(path.read_bytes(), transformed)
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ['new.mp4'])


if __name__ == '__main__':
    unittest.main()
