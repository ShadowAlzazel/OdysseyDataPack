#!/usr/bin/env python3
"""Get only the Odyssey entries out of a merged overworld.json. The result is safe to share.

    1. Drop the merged overworld.json into this folder.
    2. python extract.py
    3. The entries are in odyssey_biomes.json.

    python extract.py path/to/overworld.json    read from somewhere else
"""
import argparse, json
from collections import Counter
from pathlib import Path

from generate import dropped_input, read_dimension

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', nargs='?', help='merged overworld.json, datapack zip or folder')
    parser.add_argument('-o', '--out', type=Path, default=Path(__file__).parent / 'odyssey_biomes.json')
    args = parser.parse_args()

    _, biomes = read_dimension(args.source or dropped_input())
    own = [e for e in biomes if e['biome'].startswith('odyssey:')]
    args.out.write_text('[\n' + ',\n'.join(map(json.dumps, own)) + '\n]\n', 'utf-8')
    counts = Counter(e['biome'] for e in own)
    for biome, n in counts.most_common():
        print(f'{n:4} {biome}')
    print(f'{len(own)} entries, {len(counts)} biomes written to {args.out}')
