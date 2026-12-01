#!/usr/bin/env python3
"""Normalize new, unscheduled video uploads for reliable Buffer/Instagram ingestion.

Never overwrite a video already registered in data/videos.csv: its public URL may
already be scheduled, and the publication ledger relies on its SHA256 identity.
New uploads are normalized before video_library.sync assigns an ID/checksum.
"""
import argparse
import json
import os
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import plan
import video_library

MAX_MP4_BYTES = 100 * 1024 * 1024


def faststart(path):
    """Check top-level MP4 atoms without downloading/reading the media into RAM."""
    size = path.stat().st_size
    positions = {}
    with path.open('rb') as handle:
        offset = 0
        while offset + 8 <= size:
            handle.seek(offset)
            head = handle.read(8)
            length = int.from_bytes(head[:4], 'big')
            tag = head[4:]
            header = 8
            if length == 1:
                length = int.from_bytes(handle.read(8), 'big')
                header = 16
            elif length == 0:
                length = size - offset
            if length < header or offset + length > size:
                return False
            if tag in (b'moov', b'mdat'):
                positions[tag] = offset
            offset += length
    return b'moov' in positions and b'mdat' in positions and positions[b'moov'] < positions[b'mdat']


def probe(path):
    result = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)],
        check=True, capture_output=True, text=True, timeout=30
    )
    return json.loads(result.stdout)


def issues(info, is_faststart):
    """Conservative H.264/AAC 8-bit 4:2:0 profile suitable for all three channels."""
    problems = []
    streams = info.get('streams', [])
    video = next((s for s in streams if s.get('codec_type') == 'video'), None)
    audio = next((s for s in streams if s.get('codec_type') == 'audio'), None)
    if not video:
        return ['missing video stream']
    try:
        duration = float(info.get('format', {}).get('duration', 0))
    except (TypeError, ValueError):
        duration = 0
    if not 3 <= duration <= 60:
        problems.append('duration outside the existing 3–60 second scheduler range')
    width, height = int(video.get('width') or 0), int(video.get('height') or 0)
    if width < 2 or height < 2 or width >= height:
        problems.append('not a portrait video')
    if width > 1080 or height > 1920 or width % 2 or height % 2:
        problems.append('resolution exceeds 1080x1920 or dimensions are odd')
    if video.get('codec_name') != 'h264':
        problems.append('video codec is not H.264')
    if video.get('pix_fmt') != 'yuv420p':
        problems.append('video pixel format is not 8-bit yuv420p')
    if video.get('field_order') not in (None, 'progressive', 'unknown'):
        problems.append('video is interlaced')
    try:
        fps = float(Fraction(video.get('avg_frame_rate') or video.get('r_frame_rate') or '0/1'))
    except (ValueError, ZeroDivisionError):
        fps = 0
    if not 1 <= fps <= 60:
        problems.append('video frame rate outside 1–60 fps')
    if not audio:
        problems.append('missing AAC audio track, including silent track')
    else:
        if audio.get('codec_name') != 'aac':
            problems.append('audio codec is not AAC')
        if int(audio.get('sample_rate') or 0) > 48000 or int(audio.get('channels') or 0) not in (1, 2):
            problems.append('audio is not mono/stereo at 48 kHz or less')
    try:
        bitrate = int(info.get('format', {}).get('bit_rate') or 0)
    except (ValueError, TypeError):
        bitrate = 0
    if bitrate > 15_000_000:
        problems.append('container bitrate exceeds Buffer 15 Mbps recommendation')
    if not is_faststart:
        problems.append('MP4 moov atom is after mdat or missing (not faststart)')
    return problems


def normalize(path, info):
    """Produce a temporary, atomically installed MP4. Original is retained on error."""
    audio = any(s.get('codec_type') == 'audio' for s in info.get('streams', []))
    fd, temp_name = tempfile.mkstemp(prefix='.mm-video-', suffix='.mp4', dir=path.parent)
    os.close(fd)
    tmp = Path(temp_name)
    try:
        command = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-y',
                   '-i', str(path)]
        if not audio:
            command += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo']
        command += ['-map', '0:v:0', '-map', '0:a:0' if audio else '1:a:0',
                    '-vf', 'scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1,fps=30',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
                    '-preset', 'medium', '-crf', '22', '-maxrate', '8M', '-bufsize', '16M',
                    '-c:a', 'aac', '-ar', '48000', '-ac', '2', '-b:a', '128k',
                    '-movflags', '+faststart']
        if not audio:
            command.append('-shortest')
        command.append(str(tmp))
        subprocess.run(command, check=True, capture_output=True, text=True, timeout=180)
        if not tmp.stat().st_size or tmp.stat().st_size >= MAX_MP4_BYTES:
            raise ValueError('normalized MP4 is empty or exceeds GitHub 100 MiB file limit')
        remaining = issues(probe(tmp), faststart(tmp))
        if remaining:
            raise ValueError('normalized MP4 still fails checks: ' + '; '.join(remaining))
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def run(mode):
    known = {row['filename'] for row in video_library.read()}
    # Older rows can still use basenames; protect their URL targets too.
    for row in video_library.read():
        url = row.get('public_url', '')
        base = plan.CONFIG['pages_base_url'].rstrip('/') + '/'
        if url.startswith(base):
            from urllib.parse import unquote
            known.add(unquote(url[len(base):]))
    count = 0
    failures = []
    for relative, path in sorted(video_library.files().items()):
        if relative in known:
            continue
        count += 1
        try:
            info = probe(path)
            found = issues(info, faststart(path))
            if not found:
                print('READY', relative)
                continue
            if not 3 <= float(info.get('format', {}).get('duration', 0)) <= 60:
                print('SKIP', relative, 'unsupported length; video library will quarantine')
                continue
            stream = next((s for s in info.get('streams', []) if s.get('codec_type') == 'video'), None)
            if not stream or int(stream.get('width') or 0) >= int(stream.get('height') or 0):
                print('SKIP', relative, 'not portrait; video library will quarantine')
                continue
            if mode == 'normalize-new':
                normalize(path, info)
                print('NORMALIZED', relative, '; '.join(found))
            else:
                print('WOULD NORMALIZE', relative, '; '.join(found))
        except (OSError, ValueError, KeyError, subprocess.CalledProcessError,
                subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            print('ERROR', relative, 'media preflight failed:', type(exc).__name__)
            failures.append(relative)
    print('Checked', count, 'new, unregistered videos; all registered media left untouched.')
    if failures:
        raise RuntimeError('Media normalization failed; intake stopped before approving: ' + ', '.join(failures))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['check-new', 'normalize-new'])
    run(parser.parse_args().mode)
