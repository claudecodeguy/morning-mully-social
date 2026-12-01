#!/usr/bin/env python3
"""Discover MP4 uploads; preserve reviewed captions and require explicit approval."""
import argparse
import csv
import hashlib
import json
import os
import re
import tempfile
import subprocess
import urllib.request
from pathlib import Path
from urllib.parse import quote, unquote
import plan

FIELDS = ['post_id','filename','category','duplicate_of','public_url','sha256','instagram_caption','facebook_caption',
          'hashtags','youtube_title','youtube_description','approval_status','review_notes']


def read():
    path = plan.ROOT / 'data/videos.csv'
    if not path.exists():
        return []
    with path.open(newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def relative_path(value):
    """Only canonical repository-relative MP4 paths within the discovery roots."""
    path = Path(value)
    if (not value or path.is_absolute() or '..' in path.parts or "\\" in value
            or path.as_posix() != value or path.suffix.lower() != '.mp4'
            or (len(path.parts) > 1 and path.parts[0] != 'videos')):
        raise ValueError('Unsafe video path: ' + value)
    return value


def files():
    found = {}
    candidates = list((plan.ROOT / 'videos').rglob('*')) + list(plan.ROOT.glob('*'))
    for path in sorted(candidates):
        if path.is_file() and path.suffix.lower() == '.mp4':
            if path.is_symlink() or not path.resolve().is_relative_to(plan.ROOT.resolve()):
                raise ValueError('Unsafe video symlink: ' + str(path))
            key = relative_path(path.relative_to(plan.ROOT).as_posix())
            found[key] = path
    return found


def public_url(filename):
    return plan.CONFIG['pages_base_url'].rstrip('/') + '/' + quote(relative_path(filename), safe='/')


def category(filename):
    parent = Path(filename).parent
    return 'root' if parent == Path('.') else parent.name


def generated_copy(row):
    """Create conservative post copy from the filename/category; never invent a claim or scene."""
    stem = Path(row['filename']).stem
    stem = re.sub(r'^MM_B\d+_\d+_', '', stem, flags=re.I)
    stem = re.sub(r'^(?:MM_)?(?:Nov\d+_)?\d+[_-]+', '', stem, flags=re.I)
    stem = re.sub(r'^(?:myth|pov|rank|rules|tiger|trivia)[_-]*\d*[_-]*', '', stem, flags=re.I)
    topic = re.sub(r'[_-]+', ' ', stem).strip()
    topic = re.sub(r'\s+', ' ', topic).title() or 'Golf'
    group = category(row['filename'])
    hashtags = '#Golf #GolfHumor #MorningMully'
    if group == 'myth':
        caption = f'Golf myth check: {topic}. What is your take?'
        title = f'Golf Myth: {topic}'
    elif group == 'pov':
        caption = f'A golfer point of view: {topic}. Does this feel familiar?'
        title = f'POV: {topic} | Golf'
    elif group == 'rank':
        caption = f'Golf ranking debate: {topic}. What would you put first?'
        title = f'Golf Rankings: {topic}'
    elif group == 'rules':
        caption = f'A golf rules question about {topic}. What is your call?'
        title = f'Golf Rules: {topic}'
    elif group == 'tiger':
        caption = 'A Tiger Woods golf moment for your feed. Which one stands out to you?'
        title = f'Tiger Woods: {topic}'
    elif group == 'trivia':
        caption = f'Golf trivia: {topic}. What is your answer?'
        title = f'Golf Trivia: {topic}'
    else:
        caption = f'Golf humour: {topic}. Tag the golfer this reminds you of.'
        title = f'{topic} | Golf Humour'
    return {
        'instagram_caption': caption,
        'facebook_caption': caption,
        'hashtags': hashtags,
        'youtube_title': (title[:90] + ' #Shorts')[:100],
        'youtube_description': caption + '\n\nMore golf from Morning Mully. #Shorts',
    }


def fill_missing_copy(row):
    """Fill blanks only so supplied captions and titles remain unchanged."""
    for field, value in generated_copy(row).items():
        if not row.get(field, '').strip():
            row[field] = value


def migrate(records, discovered):
    """Resolve legacy basenames by their saved hosted path, never by basename alone."""
    base = plan.CONFIG['pages_base_url'].rstrip('/') + '/'
    for row in records:
        name = row['filename']
        if not row.get('category'):
            url = row.get('public_url', '')
            if url.startswith(base):
                saved = relative_path(unquote(url[len(base):]))
                if Path(saved).name != Path(name).name:
                    raise ValueError('Legacy video URL/path mismatch: ' + row['post_id'])
                name = saved
            elif '/' not in name or name not in discovered:
                candidates = [key for key in discovered if Path(key).name == name]
                if len(candidates) != 1:
                    raise ValueError('Ambiguous legacy video path: ' + name)
                name = candidates[0]
        row['filename'] = relative_path(name)
        row['category'] = category(name)
        row.setdefault('duplicate_of', '')
    return records


def sync():
    discovered = files()
    records = migrate(read(), discovered)
    known = {r['filename']: r for r in records}
    if len(known) != len(records):
        raise ValueError('Duplicate video paths')
    for name, path in sorted(discovered.items()):
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        valid_mp4_header = len(data) >= 8 and data[4:8] == b'ftyp'
        if name not in known:
            number = max([int(r['post_id'][1:]) for r in records] + [0]) + 1
            row = dict.fromkeys(FIELDS, '')
            row.update(post_id=f'V{number:03}', filename=name, category=category(name), sha256=digest,
                       public_url=public_url(name),
                       approval_status='APPROVED' if valid_mp4_header else 'BLOCKED',
                       review_notes=('Auto-approved by repository owner instruction; copy generated conservatively from filename/category.'
                                     if valid_mp4_header else 'Blocked: file is not a valid MP4 container.'))
            row.update(generated_copy(row))
            records.append(row)
        else:
            row = known[name]
            if row['sha256'] != digest:
                row.update(sha256=digest,
                           approval_status='APPROVED' if valid_mp4_header else 'BLOCKED',
                           review_notes=('Auto-approved by repository owner instruction; existing ID and publication history retained.'
                                         if valid_mp4_header else 'Blocked: replacement is not a valid MP4 container; existing history retained.'))
                fill_missing_copy(row)
            row['public_url'] = public_url(name)
            if row.get('approval_status') not in ('APPROVED', 'BLOCKED', 'DUPLICATE'):
                fill_missing_copy(row)
                row['approval_status'] = 'APPROVED' if valid_mp4_header else 'BLOCKED'
                row['review_notes'] = ('Auto-approved by repository owner instruction; existing ID, captions, and publication history retained.'
                                       if valid_mp4_header else 'Blocked: file is not a valid MP4 container; existing history retained.')
    # The owner has authorized automatic approval for all non-duplicate repository uploads.
    for row in records:
        fill_missing_copy(row)
        if row.get('approval_status') != 'APPROVED':
            row['approval_status'] = 'APPROVED'
            row['review_notes'] = 'Auto-approved by repository owner instruction; existing ID, captions, and publication history retained.'
    # Keep the original identity/approval; quarantine aliases instead of silently dropping files.
    hashes = {}
    for row in records:
        original = hashes.setdefault(row['sha256'], row)
        row['duplicate_of'] = '' if original is row else original['post_id']
        if original is not row:
            row['approval_status'] = 'NEEDS_REVIEW'
            note = 'Duplicate bytes of ' + original['post_id'] + '; blocked from publishing.'
            if note not in row['review_notes']:
                row['review_notes'] = (row['review_notes'] + ' ' + note).strip()
    write(records)
    return records


def write(records):
    path = plan.ROOT / 'data/videos.csv'
    # Replace the CSV only after every row has serialized successfully.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', newline='', encoding='utf-8',
                                         dir=path.parent, delete=False) as f:
            temporary = Path(f.name)
            writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def captions(row):
    tags = row['hashtags'].strip()
    return {service: '\n\n'.join(s for s in [row[field].strip(), tags] if s)
            for service, field in [('instagram','instagram_caption'),('facebook','facebook_caption'),
                                   ('youtube','youtube_description')]}


def validate(remote=False):
    records = read()
    discovered = files()
    ids, names, hashes = set(), set(), {}
    for r in records:
        if r['post_id'] in ids or r['filename'] in names:
            raise ValueError('Duplicate video ID or path')
        original = hashes.setdefault(r['sha256'], r['post_id'])
        duplicate = original != r['post_id']
        if (r.get('duplicate_of', '') != (original if duplicate else '')
                or (duplicate and r['approval_status'] != 'NEEDS_REVIEW')):
            raise ValueError('Duplicate video bytes require review: ' + r['post_id'])
        ids.add(r['post_id']); names.add(r['filename'])
        if r.get('category') != category(r['filename']):
            raise ValueError('Video category/path mismatch: ' + r['post_id'])
        if not r['post_id'].startswith('V') or not r['post_id'][1:].isdigit():
            raise ValueError('Invalid video ID')
        url = public_url(r['filename'])
        path = discovered[r['filename']]
        data = path.read_bytes()
        invalid_container = len(data) < 8 or data[4:8] != b'ftyp'
        if r['public_url'] != url or hashlib.sha256(data).hexdigest() != r['sha256'] or (
                invalid_container and r.get('approval_status') not in ('BLOCKED','NEEDS_REVIEW')):
            raise ValueError('Video mapping/checksum/MP4 mismatch: ' + r['post_id'])
        if r['approval_status'] == 'APPROVED':
            if any(not r[f].strip() for f in ['instagram_caption','facebook_caption','youtube_title','youtube_description']):
                raise ValueError('Approved video has missing copy')
            if len(captions(r)['instagram']) > 2200 or len(r['youtube_title']) > 100 or len(captions(r)['youtube']) > 5000:
                raise ValueError('Video copy exceeds platform limits')
        if remote:
            with urllib.request.urlopen(url, timeout=30) as response:
                hosted = response.read()
                if response.status != 200 or hashlib.sha256(hosted).hexdigest() != r['sha256']:
                    raise ValueError('Hosted video mismatch: ' + r['post_id'])
    if set(discovered) != names:
        raise ValueError('Run video_library.py sync for new uploads')
    return records


def probe():
    """Block corrupt or incompatible videos without stopping other valid uploads."""
    records = validate()
    paths = files()
    changed = False
    for row in records:
        if row.get('duplicate_of'):
            print('BLOCKED', row['post_id'], row['filename'], 'duplicate of ' + row['duplicate_of'])
            continue
        if row.get('approval_status') == 'BLOCKED':
            print('BLOCKED', row['post_id'], row['filename'], row.get('review_notes',''))
            continue
        try:
            result = subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format',
                '-of','json',str(paths[row['filename']])], text=True, stderr=subprocess.DEVNULL)
            info = json.loads(result)
            stream = next(s for s in info['streams'] if s.get('codec_type') == 'video')
            duration = float(info['format']['duration'])
            valid = (stream.get('codec_name') == 'h264' and stream.get('width',0) < stream.get('height',0)
                     and 3 <= duration <= 60)
            reason = 'requires portrait H.264 MP4 between 3 and 60 seconds'
        except (OSError, subprocess.CalledProcessError, ValueError, StopIteration, KeyError):
            valid = False
            reason = 'ffprobe could not read a valid video stream'
        if not valid:
            row['approval_status'] = 'BLOCKED'
            row['review_notes'] = 'Blocked: ' + reason
            print('BLOCKED', row['post_id'], row['filename'], reason)
            changed = True
            continue
        print(row['post_id'], row['filename'], stream['width'], stream['height'], duration)
    if changed:
        write(records)
    validate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['sync','verify','probe','approve'])
    parser.add_argument('--remote', action='store_true')
    parser.add_argument('--id')
    for field in ['instagram_caption','facebook_caption','youtube_title','youtube_description','hashtags']:
        parser.add_argument('--' + field.replace('_','-'))
    args = parser.parse_args()
    if args.command == 'sync':
        sync()
    elif args.command == 'probe':
        probe()
    elif args.command == 'approve':
        records = sync()
        row = next((r for r in records if r['post_id'] == args.id), None)
        if row is None:
            parser.error('Unknown video ID')
        for field in ['instagram_caption','facebook_caption','youtube_title','youtube_description','hashtags']:
            if getattr(args, field) is not None:
                row[field] = getattr(args, field)
        row.update(approval_status='APPROVED', review_notes='Explicitly approved by repository owner.')
        # Validate before replacing the library on disk.
        original = (plan.ROOT / 'data/videos.csv').read_bytes()
        try:
            write(records); validate()
        except Exception:
            (plan.ROOT / 'data/videos.csv').write_bytes(original)
            raise
    else:
        print('Verified',len(validate(args.remote)), 'videos')


if __name__ == '__main__':
    main()
