#!/usr/bin/env python3
"""Merge the Odyssey overworld biomes into any Terralith version, as a small add-on datapack.

    biome_weights.py worldgen/overworld.json Terralith.zip -o OdysseyOverworld.zip

Put OdysseyOverworld.zip in <world>/datapacks and load it after Terralith. Terralith's zip stays untouched.
The output contains Terralith's biome list: use it on your server, don't publish it.

The weights file holds only Odyssey entries: a full overworld.json, {"biomes": [...]} or a bare list.
Odyssey entries win over Terralith, and earlier entries win over later ones.
Terralith can be the zip, the unpacked folder, or an overworld.json (then write a .json output).
"""
import argparse, json, re, sys, zipfile
from collections import Counter
from pathlib import Path

DIMENSION = 'data/minecraft/dimension/overworld.json'
AXES = ['temperature', 'humidity', 'continentalness', 'erosion', 'depth', 'weirdness']
DEPTH = AXES.index('depth')


# ---- reading ----

def read(source, name):
    path = Path(source)
    if path.is_dir():
        file = path / name
        return json.loads(file.read_text('utf-8')) if file.exists() else None
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            return json.loads(z.read(name)) if name in z.namelist() else None
    return json.loads(path.read_text('utf-8')) if name == DIMENSION else None


def pack_biomes(source):
    path = Path(source)
    if path.is_dir():
        names = [p.relative_to(path).as_posix() for p in path.glob('data/*/worldgen/biome/**/*.json')]
    elif zipfile.is_zipfile(path):
        names = zipfile.ZipFile(path).namelist()
    else:
        return set()
    parts = [n.split('/', 4) for n in names if n.startswith('data/') and '/worldgen/biome/' in n and n.endswith('.json')]
    return {f'{p[1]}:{p[4][:-5]}' for p in parts if p[2:4] == ['worldgen', 'biome']}


def biome_list(dimension, source):
    found = dimension
    if isinstance(found, dict):
        found = found.get('generator', found)
        found = found.get('biome_source', found).get('biomes')
    if not isinstance(found, list):
        sys.exit(f'{source}: no multi_noise biome list')
    return found


def terralith(source):
    dimension = read(source, DIMENSION)
    if dimension is None:
        sys.exit(f'{source}: no {DIMENSION}')
    return dimension, biome_list(dimension, source)


def weights(source):
    text = Path(source).read_text('utf-8-sig').strip().rstrip(',')
    if text.startswith('{') and '"biomes"' not in text:
        text = f'[{text}]'
    return biome_list(json.loads(re.sub(r',(\s*[\]}])', r'\1', text)), source)


# ---- climate boxes ----

def box(entry):
    values = (entry['parameters'][a] for a in AXES)
    return tuple((float(v), float(v)) if isinstance(v, (int, float)) else (float(v[0]), float(v[1])) for v in values)


def offset(entry):
    return float(entry['parameters'].get('offset', 0))


def entry(biome, b, off):
    return {'biome': biome, 'parameters': {**{a: list(r) for a, r in zip(AXES, b)}, 'offset': off}}


def axis_overlap(p, q):
    lo, hi = max(p[0], q[0]), min(p[1], q[1])
    return lo < hi or (lo == hi and (p[0] == p[1] or q[0] == q[1]))


def overlap(a, b):
    return all(axis_overlap(p, q) for p, q in zip(a, b))


def carve(target, cutter):
    """Pieces of target left after removing cutter."""
    if not overlap(target, cutter):
        return [target]
    pieces, rest = [], list(target)
    for i, (lo, hi) in enumerate(cutter):
        a, b = rest[i]
        if lo == hi and a < lo < b:
            sys.exit(f'{AXES[i]} {lo} is a single value inside {AXES[i]} {[a, b]}; give it a range')
        if a < lo:
            pieces.append(tuple(rest[:i] + [(a, lo)] + rest[i + 1:]))
        if hi < b:
            pieces.append(tuple(rest[:i] + [(hi, b)] + rest[i + 1:]))
        rest[i] = (max(a, lo), min(b, hi))
    return pieces


# ---- fitting old numbers to a new Terralith ----

def depth_kind(r):
    if r[0] <= 0 <= r[1]:
        return 'surface'
    return 'floor' if r[0] >= 1 else 'cave'


def fitter(upstream):
    """Snap depth to the band Terralith uses for surface, cave and floor, and outer edges to its limits."""
    boxes = [box(e) for e in upstream]
    bands = {}
    for kind in ('surface', 'cave', 'floor'):
        used = Counter(b[DEPTH] for b in boxes if depth_kind(b[DEPTH]) == kind)
        if used:
            bands[kind] = used.most_common(1)[0][0]
    limits = [(min(b[i][0] for b in boxes), max(b[i][1] for b in boxes)) for i in range(len(AXES))]

    def fit(b):
        out = [tuple(min(max(v, lo), hi) for v in r) for r, (lo, hi) in zip(b, limits)]
        out[DEPTH] = bands.get(depth_kind(b[DEPTH]), b[DEPTH])
        return tuple(out)
    return fit


# ---- merging ----

def merge(args):
    dimension, upstream = terralith(args.terralith)
    fit = fitter(upstream)
    own = [(e['biome'], fit(box(e)), offset(e)) for e in weights(args.weights)]
    check_biomes({o[0] for o in own}, upstream, args)

    report, result = Counter(), []
    for i, (biome, b, off) in enumerate(own + [(e['biome'], box(e), offset(e)) for e in upstream]):
        pieces = [b]
        for other, cut, cut_off in own[:i]:
            if other == biome or cut_off != off:
                continue
            hit = any(overlap(p, cut) for p in pieces)
            pieces = [q for p in pieces for q in carve(p, cut)]
            if hit:
                report[other, biome] += 1
        if not pieces and i < len(own):
            print(f'WARNING: entry {i} ({biome}) is fully covered by earlier entries')
        result += [entry(biome, p, off) for p in pieces]

    clashes = [(a['biome'], b['biome']) for i, a in enumerate(result) for b in result[:i]
               if a['biome'] != b['biome'] and offset(a) == offset(b) and overlap(box(a), box(b))]
    if clashes:
        print(f'WARNING: Terralith overlaps itself in {len(clashes)} places. Fine before 26.4, refused since: {clashes[:3]}')

    print(f'{len(own)} own + {len(upstream)} upstream entries -> {len(result)}')
    for biome in dict.fromkeys(o[0] for o in own):
        taken = [f'{b} ({n})' for (o, b), n in report.most_common() if o == biome]
        print(f'  {biome} takes from: {", ".join(taken) or "nothing"}')
    dimension['generator']['biome_source']['biomes'] = result
    write_pack(args, dimension)


def check_biomes(used, upstream, args):
    shipped = pack_biomes(args.terralith)
    own_pack = pack_biomes(args.pack)
    listed = {e['biome'] for e in upstream}
    missing = []
    for biome in sorted(used - shipped - own_pack - listed):
        if biome.startswith('minecraft:'):
            print(f'note: {biome} is not in Terralith; make sure it exists in this Minecraft version')
        else:
            missing.append(biome)
    if missing:
        sys.exit('These biomes do not exist in Terralith or the Odyssey datapack:\n  ' + '\n  '.join(missing))


def write_pack(args, dimension):
    text = json.dumps(dimension, separators=(',', ':'))
    if not args.out.endswith('.zip'):
        Path(args.out).write_text(text, 'utf-8')
        return
    upstream_meta = (read(args.terralith, 'pack.mcmeta') or {}).get('pack', {})
    if 'min_format' not in upstream_meta:
        sys.exit('Writing a zip needs the whole Terralith pack, or use a .json output')
    meta = {'pack': {'description': 'Odyssey overworld biome weights. Load after Terralith.',
                     'min_format': upstream_meta['min_format'], 'max_format': upstream_meta['max_format']}}
    with zipfile.ZipFile(args.out, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('pack.mcmeta', json.dumps(meta, indent=2))
        z.writestr(DIMENSION, text)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('weights')
    parser.add_argument('terralith')
    parser.add_argument('-o', '--out', required=True)
    parser.add_argument('--pack', default=str(Path(__file__).parent.parent / 'OdysseyDataPack'),
                        help='Odyssey datapack folder, used to check biome ids')
    merge(parser.parse_args())
