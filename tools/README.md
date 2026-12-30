# OdysseyDataPack Tools

All Python builders, validators, and packaging helpers live here so
`OdysseyDataPack/data/` stays pure datapack content (no `.py` scripts or
`__pycache__` artifacts inside `data/`).

## Files

- `catalog.py` — Single source of truth for weapons/tools, armor, bucklers,
  standard items, fish, and handcrafted item registry.
- `builders.py` — Pure MC 26.4 JSON builders for every generated family.
- `generate.py` — CLI to verify parity, regenerate targets, emit Kotlin
  `DataItem` snippets, or scaffold a new enchantment JSON.
- `fish_tools.py` — Utilities to convert Matcha-style fishing loot tables to
  26.4 format and generate fishing stub tables from `catalog.py`.
- `check_biome_overlap.py` — Rejects overlapping `multi_noise` biome boxes
  (enforced by CI for MC 26.4).
- `check_recipe_refs.py` — Rejects advancement references to recipes absent
  from the datapack (enforced by CI for MC 26.4).
- `overworld/` — Local Terralith biome override generator (see `DEVOPS.md`;
  never commit `overworld/output/` or third-party zips).
- `worldgen/` — Density-function profiler, linter, and offline slice renderer
  for diagnosing and testing worldgen performance (see `worldgen/README.md`).
- `zip.bat` — Windows one-click packager producing `OdysseyDataPack.zip`.

## Common Commands

```bash
# List generator targets and counts
python tools/generate.py --list

# Check parity across all generated JSONs and enforce zero scripts in data/
python tools/generate.py --check

# Preview or regenerate specific families (weapons, part_modifiers, weapon_pools, gear_loot, items, armor, bucklers, fish)
python tools/generate.py --dry-run weapons part_modifiers weapon_pools gear_loot
python tools/generate.py weapons

# Print Kotlin DataItem declarations for specific items
python tools/generate.py --kotlin arcane_book bacon

# Scaffold a new enchantment JSON (melee | armor | ranged | other | misc)
python tools/generate.py --scaffold-enchantment my_enchant melee

# Convert Matcha fishing loot tables or generate fishing stubs
python tools/fish_tools.py convert <src_dir> <out_dir>
python tools/fish_tools.py stubs <out_dir>
```
