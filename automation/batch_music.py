"""Mix private music in temporary storage and upload finished videos to Buffer."""
import base64
import json
import math
import os
import subprocess
import tempfile
import urllib.request
from pathlib import Path


def music_entry(video):
    manifest = video.parent / 'music.json'
    if not manifest.is_file():
        return None
    entries = json.loads(manifest.read_text())
    entry = entries.get(video.name)
    if entry is None:
        return None
    if not isinstance(entry, dict) or type(entry.get('mixed_in')) is not bool:
        raise ValueError('Invalid music.json entry for ' + video.name)
    if entry['mixed_in']:
        return None
    track, start = entry.get('track'), entry.get('start')
    if (not isinstance(track, str) or not track or Path(track).name != track
            or track in {'.', '..'} or not isinstance(start, (int, float))
            or isinstance(start, bool) or not math.isfinite(start) or start < 0):
        raise ValueError('Invalid music track/start for ' + video.name)
    return entry


def probe(path):
    return json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)]))


def mix(video, track, start, output):
    info = probe(video)
    duration = float(info['format']['duration'])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError('Invalid video duration')
    if float(probe(track)['format']['duration']) - start < duration:
        raise ValueError('Music track is too short at the requested start')
    # Normalize the music bed, then lower it beneath the existing sound effects.
    bed = (f'[1:a]atrim=duration={duration},asetpts=PTS-STARTPTS,'
           f'loudnorm=I=-16:TP=-2:LRA=11,volume=0.7,'
           f'afade=t=in:d=0.05,afade=t=out:st={max(0, duration - 0.8)}:d=0.8[music]')
    has_audio = any(s['codec_type'] == 'audio' for s in info['streams'])
    graph = bed + (';[0:a][music]amix=inputs=2:duration=first:normalize=0[out]' if has_audio
                   else ';[music]anull[out]')
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(video),
                    '-ss', str(start), '-i', str(track), '-filter_complex', graph,
                    '-map', '0:v:0', '-map', '[out]', '-c:v', 'copy', '-c:a', 'aac',
                    '-ar', '48000', '-t', str(duration), '-movflags', '+faststart', str(output)],
                   check=True)


def upload(video, token, organization):
    size = video.stat().st_size
    if size > 100 * 1024 * 1024:
        raise ValueError('Mixed video exceeds the 100 MiB single-request upload limit')
    metadata = ','.join(k + ' ' + base64.b64encode(v.encode()).decode()
                        for k, v in {'filename': video.name, 'organizationId': organization}.items())
    request = urllib.request.Request('https://uploads.buffer.com/uploads', data=video.read_bytes(),
        headers={'Authorization': 'Bearer ' + token, 'Tus-Resumable': '1.0.0',
                 'Content-Type': 'application/offset+octet-stream',
                 'Upload-Length': str(size), 'Upload-Metadata': metadata}, method='POST')
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            asset = json.load(response)
    except Exception:
        raise RuntimeError('Buffer video upload failed; check BUFFER_API_KEY assets:write scope') from None
    if asset.get('status') != 'ready' or asset.get('type') != 'video' or not asset.get('id'):
        raise RuntimeError('Buffer did not return a ready video asset')
    return asset['id']


def prepare(video, entry, token, organization):
    music_dir = os.environ.get('MM_MUSIC_DIR')
    if not music_dir:
        raise RuntimeError('MM_MUSIC_DIR is missing; private music access is required')
    directory = Path(music_dir).resolve()
    track = (directory / entry['track']).resolve()
    if not track.is_relative_to(directory) or not track.is_file():
        raise RuntimeError('Required private music track is missing: ' + entry['track'])
    with tempfile.TemporaryDirectory(prefix='morning-mully-mix-') as tmp:
        output = Path(tmp) / video.name
        mix(video, track, entry['start'], output)
        return upload(output, token, organization)
