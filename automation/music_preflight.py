"""Verify private music and Buffer uploads without creating posts."""
import os
import subprocess
import tempfile
from pathlib import Path
import batch_music
import publish


def main():
    with tempfile.TemporaryDirectory(prefix='mm-music-check-') as tmp:
        video = Path(tmp) / 'music-check.mp4'
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=c=black:s=32x48:d=2', '-f', 'lavfi', '-i',
                        'sine=frequency=1000:duration=2', '-c:v', 'libx264',
                        '-c:a', 'aac', '-t', '2', str(video)], check=True)
        asset = batch_music.prepare(video, dict(track='mm_lite_rock.mp3', start=41.3,
                                               mixed_in=False),
                                    os.environ['BUFFER_API_KEY'], publish.ORG)
        print('Private music mixed and uploaded successfully. Buffer asset: ' + asset)
        print('Zero posts created; unattached test asset expires in seven days.')


if __name__ == '__main__':
    main()
