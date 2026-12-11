#!/usr/bin/env python3
"""Fail if two multi_noise biome entries overlap in every noise parameter (rejected since 26.4).

Usage: check_biome_overlap.py <json files...>
"""
import json,sys,itertools
from pathlib import Path
P=['temperature','humidity','continentalness','erosion','depth','weirdness']
def rng(v): return (v,v) if isinstance(v,(int,float)) else (v[0],v[1])
def find(o):
    if isinstance(o,dict):
        if o.get('type')=='minecraft:multi_noise' and isinstance(o.get('biomes'),list): yield o['biomes']
        for v in o.values(): yield from find(v)
    elif isinstance(o,list):
        for v in o: yield from find(v)
bad=0
for f in sys.argv[1:]:
    for biomes in find(json.load(open(f))):
        for (i,a),(j,b) in itertools.combinations(enumerate(biomes),2):
            ov=[]
            for p in P:
                (a0,a1),(b0,b1)=rng(a['parameters'][p]),rng(b['parameters'][p])
                lo,hi=max(a0,b0),min(a1,b1)
                ov.append((lo<hi) or (lo==hi and (a0==a1 or b0==b1)))
            if all(ov):
                bad+=1; print(f"{f}: entries {i} ({a['biome']}) and {j} ({b['biome']}) overlap")
print(bad,'overlapping pairs'); sys.exit(1 if bad else 0)
