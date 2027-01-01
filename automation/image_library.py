#!/usr/bin/env python3
"""Automatically register safe image uploads; hold new statistical claims until sourced."""
import argparse
import csv
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from PIL import Image, UnidentifiedImageError
import plan

SUPPORTED = {'.jpg', '.jpeg', '.png'}


def atomic_csv(path, fields, rows):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', newline='', encoding='utf-8-sig',
                                         dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
            writer.writeheader()
            writer.writerows(rows)
        os.replace(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def ocr(path):
    try:
        result = subprocess.run(['tesseract', str(path), 'stdout'], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ''
    return re.sub(r'\s+', ' ', result.stdout).strip()[:600] if result.returncode == 0 else ''


def title_for(path, visible_text):
    if visible_text:
        return re.sub(r'\s+', ' ', visible_text).strip()[:120]
    title = re.sub(r'[_-]+', ' ', path.stem)
    title = re.sub(r'^(?:M|S)?\d{3,}\s*', '', title, flags=re.I)
    return re.sub(r'\s+', ' ', title).strip().title() or 'Golf'


def captions(kind, title, visible_text):
    tags = '#Golf #MorningMully #GolfHumor'
    if kind == 'stat':
        caption = f'Golf statistic: {title}. Source verification is required before publication.'
        return caption, caption, tags, 'Graphic containing an unverified golf statistic: ' + title[:100]
    caption = (visible_text + '\n\nWhich golfer in your group does this remind you of?'
               if visible_text else f'Golf humour: {title}. Tag the golfer this reminds you of.')
    return caption[:1800], caption[:1800], tags, ('Golf meme with visible text: ' + visible_text[:100]
                                                   if visible_text else 'Golf meme: ' + title[:100])


def quarantine(path, reason):
    root = plan.ROOT / 'assets' / 'quarantine' / 'images'
    relative = path.relative_to(plan.ROOT / 'images')
    destination = root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        destination = destination.with_name(destination.stem + '-' +
            hashlib.sha256(path.read_bytes()).hexdigest()[:10] + destination.suffix)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(path), str(destination))
    print(f'BLOCKED {relative}: {reason}; kept at {destination.relative_to(plan.ROOT)}')


def sync():
    meme_path = plan.ROOT / 'data/memes.csv'
    stat_path = plan.ROOT / 'data/statistics.csv'
    audit_path = plan.ROOT / 'data/asset_audit.csv'
    memes = plan.rows('memes.csv')
    stats = plan.rows('statistics.csv')
    audit = plan.rows('asset_audit.csv')
    if not memes or not stats or not audit:
        raise RuntimeError('Existing content catalog is incomplete')
    records = {'meme': memes, 'stat': stats}
    headers = {}
    for kind, path in [('meme', meme_path), ('stat', stat_path)]:
        with path.open(encoding='utf-8-sig', newline='') as stream:
            headers[kind] = next(csv.reader(stream))
    with audit_path.open(encoding='utf-8-sig', newline='') as stream:
        audit_fields = next(csv.reader(stream))
    # A supplied source link/date is not evidence that a claim was independently checked.
    # Add explicit audit fields and hold every unverified, unpublished statistic.
    headers['stat'] = list(dict.fromkeys(headers['stat'] +
        ['fact_check_status', 'fact_check_date', 'fact_check_note', 'fact_check_content_sha256']))
    for row in stats:
        row.setdefault('fact_check_status', '')
        row.setdefault('fact_check_date', '')
        row.setdefault('fact_check_note', '')
        row.setdefault('fact_check_content_sha256', '')
    # Backfill owner approval for valid pre-existing catalog rows without changing identity,
    # copy, or publication history.
    audit_by_id = {row['post_id']: row for row in audit}
    ordered_existing = sorted((row for group in records.values() for row in group),
                              key=lambda row: row['post_id'])
    first_by_hash = {}
    updated_existing = False
    for row in stats:
        source_checked = plan.statistic_is_source_checked(row)
        if not source_checked and row.get('fact_check_status') == 'VERIFIED':
            row['fact_check_status'] = 'STALE_REVIEW'
            note = 'Previous fact-check no longer matches the content or verification requirements.'
            if note not in row.get('notes', ''):
                row['notes'] = (row.get('notes', '') + ' ' + note).strip()
            updated_existing = True
        if not source_checked and row.get('publish_status') == 'UNPUBLISHED':
            # Preserve the review trail, including corrections and unresolved claims.
            # The publishing gate independently rejects stale content fingerprints.
            row['publish_status'] = 'FACT_CHECK_REQUIRED'
            note = 'Claim not independently fact-checked; held from publishing.'
            if note not in row.get('notes', ''):
                row['notes'] = (row.get('notes', '') + ' ' + note).strip()
            updated_existing = True
    for row in ordered_existing:
        digest = audit_by_id[row['post_id']]['sha256']
        canonical = first_by_hash.setdefault(digest, row['post_id'])
        if row.get('approval_status') in ('', 'NEEDS_REVIEW', 'PENDING_APPROVAL'):
            path = plan.ROOT / row['image_path']
            try:
                with Image.open(path) as image:
                    width, height, fmt = image.width, image.height, image.format
                    frames = getattr(image, 'n_frames', 1)
                    image.verify()
                if (fmt not in ('JPEG', 'PNG') or frames != 1
                        or not 0.8 <= width / height <= 1.91
                        or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
                    raise ValueError('format, dimensions, or checksum mismatch')
                if canonical != row['post_id']:
                    raise ValueError('duplicate image bytes of ' + canonical)
            except (UnidentifiedImageError, OSError, ValueError) as exc:
                row['approval_status'] = 'BLOCKED'
                row['publish_status'] = 'FACT_CHECK_REQUIRED' if row.get('content_type') == 'stat' else 'BLOCKED'
                note = 'Blocked: ' + (str(exc) or 'invalid image')
                row['notes'] = (row.get('notes', '') + ' ' + note).strip()
                audit_by_id[row['post_id']]['approval_status'] = 'BLOCKED'
                updated_existing = True
                continue
            visible = ocr(path)
            title = row.get('title') or title_for(path, visible)
            ig, fb, tags, alt = captions(row['content_type'], title, visible)
            for field, value in [('title', title), ('instagram_caption', ig),
                                 ('facebook_caption', fb), ('hashtags', tags), ('alt_text', alt)]:
                if not row.get(field, '').strip():
                    row[field] = value
            row['approval_status'] = 'APPROVED'
            audit_by_id[row['post_id']]['approval_status'] = 'APPROVED'
            updated_existing = True
            if row.get('content_type') == 'stat':
                if not plan.statistic_is_source_checked(row):
                    row['publish_status'] = 'FACT_CHECK_REQUIRED'
                    note = 'Approved for intake; publishing held until its statistic is source-verified.'
                    row['notes'] = (row.get('notes', '') + ' ' + note).strip()
                elif row.get('publish_status') in ('', 'NEEDS_REVIEW', 'PENDING_APPROVAL', 'FACT_CHECK_REQUIRED'):
                    row['publish_status'] = 'UNPUBLISHED'
            elif row.get('publish_status') in ('', 'NEEDS_REVIEW', 'PENDING_APPROVAL'):
                row['publish_status'] = 'UNPUBLISHED'

    known_paths = {row['image_path'] for group in records.values() for row in group}
    known_hashes = {row['sha256'] for row in audit}
    next_id = {kind: max([int(row['post_id'][1:]) for row in group] + [0]) + 1
               for kind, group in records.items()}
    added = {'meme': [], 'stat': []}
    added_audit = []
    blocked = []
    root = plan.ROOT / 'images'
    managed_roots = [root / 'memes', root / 'statistics']
    candidates = sorted(path for folder in managed_roots if folder.exists()
                        for path in folder.rglob('*'))
    for path in candidates:
        if not path.is_file() or path.name == '.DS_Store':
            continue
        relative = path.relative_to(plan.ROOT).as_posix()
        if relative in known_paths:
            continue
        parts = path.relative_to(root).parts
        kind = 'meme' if parts and parts[0] == 'memes' else 'stat'
        if path.is_symlink() or path.suffix.lower() not in SUPPORTED:
            quarantine(path, 'unsupported or unsafe image type')
            blocked.append(relative)
            continue
        try:
            with Image.open(path) as image:
                width, height = image.size
                fmt = image.format
                frames = getattr(image, 'n_frames', 1)
                image.verify()
            if fmt not in ('JPEG', 'PNG') or frames != 1:
                raise ValueError('unsupported/animated image')
            if not 0.8 <= width / height <= 1.91:
                raise ValueError('aspect ratio outside feed range')
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            quarantine(path, str(exc) or 'corrupt image')
            blocked.append(relative)
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in known_hashes:
            quarantine(path, 'duplicate image bytes')
            blocked.append(relative)
            continue
        visible = ocr(path)
        title = title_for(path, visible)
        ig, fb, tags, alt = captions(kind, title, visible)
        prefix = 'M' if kind == 'meme' else 'S'
        pid = f'{prefix}{next_id[kind]:03}'
        next_id[kind] += 1
        row = dict.fromkeys(headers[kind], '')
        row.update(post_id=pid, content_type=kind, image_path=relative,
                   source_image_filename=path.name, original_zip_filename=path.name,
                   title=title, instagram_caption=ig, facebook_caption=fb,
                   hashtags=tags, alt_text=alt, source_name='Automatic image intake',
                   approval_status='APPROVED',
                   publish_status='UNPUBLISHED' if kind == 'meme' else 'FACT_CHECK_REQUIRED',
                   notes='Auto-approved. ' + ('Statistic held until an authoritative source verifies the claim.'
                                              if kind == 'stat' else 'Caption uses visible image text or filename only.'))
        added[kind].append(row)
        audit_row = dict.fromkeys(audit_fields, '')
        audit_row.update(post_id=pid, type=kind, source_filename=path.name,
            actual_zip_filename=path.name, image_path=relative, width=width, height=height,
            aspect=round(width/height,4), file_kb=round(path.stat().st_size/1024,1),
            sha256=digest, approval_status='APPROVED')
        added_audit.append(audit_row)
        known_paths.add(relative); known_hashes.add(digest)
        print(f'APPROVED {pid} {relative}' +
              ('; FACT_CHECK_REQUIRED' if kind == 'stat' else ''))
    # Commit the catalog transaction only after every discovered asset has been validated.
    backups = {path: path.read_bytes() for path in (meme_path, stat_path, audit_path)}
    try:
        for kind, path in [('meme', meme_path), ('stat', stat_path)]:
            if not added[kind] and not updated_existing:
                continue
            fieldnames = headers[kind]
            existing = records[kind]
            atomic_csv(path, fieldnames, existing + added[kind])
        if added_audit or updated_existing:
            atomic_csv(audit_path, audit_fields, audit + added_audit)
        import publish
        publish.validate_library()
    except Exception:
        for path, content in backups.items():
            path.write_bytes(content)
        raise
    return {'memes':len(added['meme']), 'statistics':len(added['stat']),
            'blocked':len(blocked)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['sync'])
    args = parser.parse_args()
    result = sync()
    print(f"Registered {result['memes']} memes and {result['statistics']} statistics; "
          f"blocked {result['blocked']} unsupported, corrupt, or duplicate files.")


if __name__ == '__main__':
    main()
