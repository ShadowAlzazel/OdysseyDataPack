#!/usr/bin/env python3
"""Fail if an advancement references a recipe id the datapack does not define.

Since 26.4 recipe ids are bound when the datapack loads, so recipes the plugin adds
at runtime (Bukkit.addRecipe) cannot be referenced from advancements.

Usage: check_recipe_refs.py <path to OdysseyDataPack/OdysseyDataPack>
"""
import json, sys
from pathlib import Path

root = Path(sys.argv[1]) / 'data'
defined = {f"{p.parts[len(root.parts)]}:{p.relative_to(root / p.parts[len(root.parts)] / 'recipe').with_suffix('').as_posix()}"
           for p in root.glob('*/recipe/**/*.json')}

def refs(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ('recipes', 'recipe'):
                for r in (v if isinstance(v, list) else [v]):
                    if isinstance(r, str) and not r.startswith('#'):
                        yield r if ':' in r else 'minecraft:' + r
            else:
                yield from refs(v)
    elif isinstance(o, list):
        for v in o:
            yield from refs(v)

bad = 0
for f in sorted(root.glob('*/advancement/**/*.json')):
    for r in refs(json.loads(f.read_text()).get('criteria', {})):
        if r.startswith('odyssey:') and r not in defined:
            bad += 1
            print(f"{f.relative_to(root)}: unknown recipe {r}")
print(bad, 'unbound recipe references')
sys.exit(1 if bad else 0)
