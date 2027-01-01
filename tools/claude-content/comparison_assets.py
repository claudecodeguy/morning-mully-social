"""Local comparison photography with explicit source and license records."""
import json
from pathlib import Path
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent / 'comparisons'


def registry():
    return json.loads((ROOT / 'photos.json').read_text())


def player_key(name):
    key = name.lower().replace(' ', '_')
    if key not in registry():
        raise ValueError('Add a credited player photo to comparisons/photos.json: ' + name)
    return key


def image(key, size):
    if key.startswith('scene:'):
        import mm_lib
        return ImageOps.fit(mm_lib.load(key[6:]), size, centering=(.5, .5))
    entry = registry()[key]
    path = (ROOT / entry['file']).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError('Missing comparison photo: ' + key)
    with Image.open(path) as original:
        photo = ImageOps.exif_transpose(original).convert('RGB')
    if entry.get('crop'):
        x0, y0, x1, y1 = entry['crop']
        photo = photo.crop((int(photo.width*x0), int(photo.height*y0),
                            int(photo.width*x1), int(photo.height*y1)))
    return ImageOps.fit(photo, size, method=Image.Resampling.LANCZOS,
                        centering=tuple(entry.get('focus', [.5, .35])))


def groups(template, args):
    if template == 'compare_h2h':
        return [[args[side].get('photo') or player_key(args[side]['name'])]
                for side in ('left', 'right')]
    supplied = args.get('option_images')
    if supplied:
        if len(supplied) != len(args['options']):
            raise ValueError('Each choice needs its own photo group')
        return [[key] if isinstance(key, str) else list(key) for key in supplied]
    # Existing specs remain renderable. New bank entries explicitly choose photos.
    aliases = {'Rory': 'rory_mcilroy', 'Tiger': 'tiger_woods',
               'Bryson': 'bryson_dechambeau', 'John Daly': 'john_daly'}
    result = []
    for option in args['options']:
        players = option.split(' vs ')
        result.append([aliases[p] for p in players] if len(players) == 2 and all(p in aliases for p in players)
                      else ['scene:' + args.get('bg', 'ai4_t_fairway.jpg')])
    return result


def credits(template, args):
    if template not in {'compare_h2h', 'pick_one'}:
        return ''
    records = registry()
    lines = []
    for key in dict.fromkeys(k for group in groups(template, args) for k in group):
        if key.startswith('scene:'):
            continue
        entry = records[key]
        lines.append(f"{key.replace('_', ' ').title()}: {entry['author']}; {entry['license']}. "
                     f"{entry['source_url']} License: {entry['license_url']}")
    return '\n\nPhotos (cropped for layout):\n' + '\n'.join(lines) if lines else ''
