#!/usr/bin/env python3
"""Put the Odyssey biomes into another datapack's overworld.json, following overrides.json.

    1. Drop that pack's zip, or its overworld.json, into this folder.
    2. python generate.py
    3. Copy output/overworld.json into the pack, at data/minecraft/dimension/overworld.json.

The input is only read. The output contains the other pack's biome list: don't publish it.

overrides.json: the first rule that fits a spot wins.

  from   biome ids to replace. Ids the input doesn't use are skipped, so old and new names can sit together.
  to     the new biome.
  off    true keeps the rule without applying it.
  where  climate limits, any of: temperature, humidity (V on F3), continentalness, erosion, weirdness (W on F3).
         [low, high], a list of those, or a name from "bands". A missing axis means anywhere.
         Use a list of climates to cover several areas with one rule.

    python generate.py path/to/pack.zip            read from somewhere else
    python generate.py --exact odyssey_biomes.json  use the exact spots from extract.py instead of the rules
"""
import argparse, json, sys, zipfile
from collections import Counter
from itertools import product
from pathlib import Path

HERE = Path(__file__).parent
DIMENSION = 'data/minecraft/dimension/overworld.json'
AXES = ['temperature', 'humidity', 'continentalness', 'erosion', 'weirdness']
SNAP = 0.001


# ---- reading ----

def read_dimension(source):
    path = Path(source)
    if path.is_dir():
        text = (path / DIMENSION).read_text('utf-8')
    elif zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            text = z.read(DIMENSION)
    else:
        text = path.read_text('utf-8-sig')
    dimension = json.loads(text)
    biomes = dimension.get('generator', {}).get('biome_source', {}).get('biomes')
    if not isinstance(biomes, list):
        sys.exit(f'{source}: no multi_noise biome list')
    return dimension, biomes


def read_exact(path):
    """Extracted entries as rules that replace whatever holds their spot."""
    entries = json.loads(Path(path).read_text('utf-8-sig'))
    return [(n, {'from': None, 'to': e['biome'], 'surface': is_surface(e)}, [box(e)]) for n, e in enumerate(entries, 1)]


def odyssey_biomes(pack):
    root = Path(pack) / 'data/odyssey/worldgen/biome'
    return {'odyssey:' + p.relative_to(root).with_suffix('').as_posix() for p in root.rglob('*.json')}


def climates(rule):
    where = rule.get('where', {})
    return where if isinstance(where, list) else [where]


def regions(where, bands):
    choices = []
    for axis in AXES:
        value = where.get(axis, [-9, 9])
        if isinstance(value, str):
            value = bands[axis][value]
        choices.append(value if isinstance(value[0], list) else [value])
    return [tuple(map(tuple, r)) for r in product(*choices)]


def load_rules(path, pack):
    config = json.loads(Path(path).read_text('utf-8'))
    known, problems = odyssey_biomes(pack), []
    for n, rule in enumerate(config['rules'], 1):
        target = rule['to']
        for where in climates(rule):
            problems += [f'rule {n}: unknown axis "{a}"' for a in where if a not in AXES]
            problems += [f'rule {n}: no {a} band called "{v}"' for a, v in where.items()
                         if isinstance(v, str) and v not in config['bands'].get(a, {})]
        if target.startswith('odyssey:') and target not in known:
            problems.append(f'rule {n}: {target} is not in the Odyssey datapack')
    if problems:
        sys.exit('\n'.join(problems))
    return [(n, rule, [r for where in climates(rule) for r in regions(where, config['bands'])])
            for n, rule in enumerate(config['rules'], 1)]


# ---- climate boxes ----

def span(value):
    return (value, value) if isinstance(value, (int, float)) else tuple(value)


def box(entry):
    return tuple(span(entry['parameters'][a]) for a in AXES)


def is_surface(entry):
    low, high = span(entry['parameters']['depth'])
    return low <= 0 <= high


def with_box(entry, biome, b):
    return {**entry, 'biome': biome, 'parameters': {**entry['parameters'], **{a: list(r) for a, r in zip(AXES, b)}}}


def cut(target, region):
    """Split target into the part inside region (or None) and the pieces outside it."""
    inner, outside = list(target), []
    for i, (low, high) in enumerate(region):
        a, b = target[i]
        low, high = max(low, a), min(high, b)
        if low > high or low == high and a < b:
            return None, [target]
        inner[i] = (low, high)
        if a < low:
            outside.append(tuple(inner[:i] + [(a, low)] + list(target[i + 1:])))
        if high < b:
            outside.append(tuple(inner[:i] + [(high, b)] + list(target[i + 1:])))
    return tuple(inner), outside


def snap_to_edges(rules, biomes):
    """Move rounded limits like 0.2667 onto the exact numbers the input uses."""
    boxes = [box(e) for e in biomes]
    edges = [sorted({v for b in boxes for v in b[i]}) for i in range(len(AXES))]

    def snap(value, axis):
        nearest = min(edges[axis], key=lambda e: abs(e - value))
        return nearest if abs(nearest - value) < SNAP else value
    return [(n, rule, [tuple((snap(a, i), snap(b, i)) for i, (a, b) in enumerate(area)) for area in areas])
            for n, rule, areas in rules]


def overlaps(biomes):
    """Pairs of different biomes that share a spot. Minecraft 26.4 and later refuse to load those."""
    spots = [(e['biome'], e['parameters'].get('offset', 0), (*box(e), span(e['parameters']['depth']))) for e in biomes]

    def share(p, q):
        low, high = max(p[0], q[0]), min(p[1], q[1])
        return low < high or low == high and (p[0] == p[1] or q[0] == q[1])
    return {tuple(sorted((a, b))) for i, (a, off_a, x) in enumerate(spots) for b, off_b, y in spots[:i]
            if a != b and off_a == off_b and all(map(share, x, y))}


def volume(b):
    size = 1
    for low, high in b:
        size *= max(high - low, 0)
    return size


# ---- applying ----

def fits(entry, rule):
    named = rule['from'] is None or entry['biome'] in rule['from']
    return not rule.get('off') and named and is_surface(entry) == rule.get('surface', True)


def apply_rules(biomes, rules):
    result, taken = [], {n: Counter() for n, _, _ in rules}
    for entry in biomes:
        pieces = [box(entry)]
        for n, rule, areas in rules:
            if not fits(entry, rule):
                continue
            for area in areas:
                rest = []
                for piece in pieces:
                    inner, outside = cut(piece, area)
                    rest += outside
                    if inner:
                        result.append(with_box(entry, rule['to'], inner))
                        taken[n][entry['biome']] += 1
                pieces = rest
        if pieces == [box(entry)]:
            result.append(entry)
        else:
            result += [with_box(entry, entry['biome'], p) for p in pieces]
    return result, taken


def occupants(biomes, areas):
    """Which biomes hold the climate of a rule, biggest first."""
    held = Counter()
    for entry in filter(is_surface, biomes):
        for area in areas:
            inner, _ = cut(box(entry), area)
            if inner:
                held[entry['biome']] += volume(inner)
    total = sum(held.values())
    return ', '.join(f'{b} {v / total:.0%}' for b, v in held.most_common(5)) if total else 'nothing'


def report(biomes, rules, taken):
    unused = 0
    for n, rule, areas in rules:
        name = f'{n:3} {rule["to"]}'
        if rule.get('off'):
            print(f'{name}: off')
        elif taken[n]:
            print(f'{name}: ' + ', '.join(f'{b} ({c})' for b, c in taken[n].most_common()))
        else:
            unused += 1
            print(f'{name}: NO MATCH for {", ".join(rule["from"] or ["its spot"])}')
            if rule.get('where'):
                print(f'      that climate holds: {occupants(biomes, areas)}')
    return unused


def dropped_input():
    dropped = [p for p in [HERE / 'overworld.json', *sorted(HERE.glob('*.zip'))] if p.exists()]
    if len(dropped) != 1:
        found = ', '.join(p.name for p in dropped) or 'nothing'
        sys.exit(f'Drop one overworld.json or datapack zip into {HERE} (found {found}), or pass its path')
    return dropped[0]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', nargs='?', help='datapack zip, folder or overworld.json to read')
    parser.add_argument('-o', '--out', type=Path, default=HERE / 'output' / 'overworld.json')
    parser.add_argument('--exact', help='extracted entries to use instead of the rules')
    parser.add_argument('--rules', default=HERE / 'overrides.json')
    parser.add_argument('--pack', default=HERE.parent.parent / 'OdysseyDataPack', help='Odyssey datapack folder')
    args = parser.parse_args()

    source = args.source or dropped_input()
    dimension, biomes = read_dimension(source)
    if any(e['biome'].startswith('odyssey:') for e in biomes):
        print('NOTE: this file already has odyssey biomes in it, start from the original pack for a clean result')
    rules = read_exact(args.exact) if args.exact else load_rules(args.rules, args.pack)
    rules = snap_to_edges(rules, biomes)
    result, taken = apply_rules(biomes, rules)
    unused = report(biomes, rules, taken)
    added = overlaps(result) - overlaps(biomes)
    if any(b.startswith('odyssey:') for pair in added for b in pair):
        sys.exit(f'Nothing written, these biomes would overlap: {sorted(added)}')
    dimension['generator']['biome_source']['biomes'] = result
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(dimension, indent=1), 'utf-8')
    print(f'{len(biomes)} entries read from {source}, {len(result)} written to {args.out}'
          + (f', {unused} rules had no match' if unused else ''))
