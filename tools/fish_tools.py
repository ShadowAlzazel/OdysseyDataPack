#!/usr/bin/env python3
"""Fish loot-table utilities for OdysseyDataPack (26.4 format).

Replaces the legacy scripts that previously lived inside
`data/odyssey/loot_table/item/_fish/` (`_convert_matcha_fish.py`,
`_add_rarity.py`, `_gen_fish_tables.py`).

Subcommands:
    convert <src_dir> <out_dir>
        Convert Matcha_Flavoured-style `minecraft:fishing` fish loot tables
        into 26.4 `chest` item loot tables (`modifier` + `type` + rarity
        mapped from star emojis in lore).

    stubs <out_dir> [--item-path item]
        Generate `minecraft:fishing` stub loot tables referencing
        `odyssey:<item_path>/<slug>` for every fish in `tools/catalog.py`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from builders import build_fishing_stub
from catalog import FISH, NAMESPACE

STAR_CHAR = "\u2b50"
STAR_TO_RARITY = {
    1: "common",
    2: "uncommon",
    3: "rare",
    4: "epic",
}
DEFAULT_RARITY = "common"


def _slug_from_entry(entry: dict) -> str:
    for key in ("modifier", "functions"):
        for func in entry.get(key, []):
            fn_type = func.get("type") or func.get("function")
            if fn_type != "minecraft:set_components":
                continue
            comps = func.get("components", {})
            model = comps.get("minecraft:item_model")
            if isinstance(model, str):
                return model.split(":")[-1]
            name = comps.get("minecraft:item_name")
            if isinstance(name, dict) and "translate" in name:
                return name["translate"].split(".")[-1]
            if isinstance(name, str):
                return name.split(":")[-1]
    return entry.get("name", "unknown_fish").split(":")[-1]


def _display_name(slug: str) -> str:
    return " ".join(w.capitalize() for w in re.split(r"[_\-]+", slug) if w)


def _count_stars(entry: dict) -> int:
    stars = 0
    for key in ("modifier", "functions"):
        for func in entry.get(key, []):
            fn_type = func.get("type") or func.get("function")
            if fn_type != "minecraft:set_components":
                continue
            for line in func.get("components", {}).get("minecraft:lore", []):
                text = line.get("text", "") if isinstance(line, dict) else str(line)
                stars += text.count(STAR_CHAR)
    return stars


def convert_matcha_table(data: dict) -> tuple[dict, str, str] | None:
    """Convert one `minecraft:fishing` fish loot table dict to 26.4 `chest` format."""
    if data.get("type") != "minecraft:fishing":
        return None

    last_slug = ""
    last_rarity = DEFAULT_RARITY
    new_pools = []
    for pool in data.get("pools", []):
        new_entries = []
        for entry in pool.get("entries", []):
            slug = _slug_from_entry(entry)
            stars = _count_stars(entry)
            rarity = STAR_TO_RARITY.get(stars, DEFAULT_RARITY)
            last_slug, last_rarity = slug, rarity

            old_comps: dict = {}
            for key in ("modifier", "functions"):
                for func in entry.get(key, []):
                    if (func.get("type") or func.get("function")) == "minecraft:set_components":
                        old_comps = dict(func.get("components", {}))
            old_comps.pop("minecraft:item_name", None)
            old_comps.pop("minecraft:item_model", None)
            old_comps.pop("minecraft:lore", None)

            new_comps = {
                "minecraft:item_name": slug,
                "minecraft:item_model": f"{NAMESPACE}:{slug}",
                **old_comps,
                "minecraft:rarity": rarity,
            }
            new_entries.append(
                {
                    "type": "minecraft:item",
                    "name": entry.get("name", "minecraft:cod"),
                    "modifier": [
                        {
                            "type": "minecraft:set_components",
                            "components": new_comps,
                        },
                        {
                            "type": "minecraft:set_name",
                            "entity": "this",
                            "name": {
                                "text": _display_name(slug),
                                "bold": False,
                                "italic": False,
                            },
                        },
                    ],
                    "weight": entry.get("weight", 1),
                }
            )
        new_pools.append(
            {
                "bonus_rolls": float(pool.get("bonus_rolls", 0)),
                "entries": new_entries,
                "rolls": int(pool.get("rolls", 1)),
            }
        )

    return {"type": "chest", "pools": new_pools}, last_slug, last_rarity


def cmd_convert(src_dir: Path, out_dir: Path, dry_run: bool) -> int:
    if not src_dir.is_dir():
        print(f"[ERROR] Source directory not found: {src_dir}")
        return 1
    out_dir.mkdir(parents=True, exist_ok=True)
    converted = 0
    for src in sorted(src_dir.glob("*.json")):
        data = json.loads(src.read_text(encoding="utf-8"))
        result = convert_matcha_table(data)
        if result is None:
            print(f"  - skipped {src.name} (type={data.get('type')!r})")
            continue
        new_data, slug, rarity = result
        dest = out_dir / f"{slug}.json"
        if dry_run:
            print(f"  [DRY-RUN] {src.name} -> {dest} (rarity={rarity})")
        else:
            dest.write_text(json.dumps(new_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
            print(f"  ok {src.name} -> {dest.name} (rarity={rarity})")
        converted += 1
    print(f"Done. Converted {converted} fish table(s).")
    return 0


def cmd_stubs(out_dir: Path, item_path: str, dry_run: bool) -> int:
    if not dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)
    for spec in FISH:
        dest = out_dir / f"{spec.slug}.json"
        if dry_run:
            print(f"  [DRY-RUN] {dest}")
        else:
            stub = build_fishing_stub(spec.slug, item_table_path=item_path)
            dest.write_text(json.dumps(stub, indent=4, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    verb = "Would generate" if dry_run else "Generated"
    print(f"{verb} {len(FISH)} fishing stub(s) in {out_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OdysseyDataPack fish loot-table utilities")
    sub = parser.add_subparsers(dest="command", required=True)

    p_conv = sub.add_parser("convert", help="Convert Matcha-style fishing JSONs into 26.4 item loot tables")
    p_conv.add_argument("src_dir", type=Path, help="Folder of source minecraft:fishing JSONs")
    p_conv.add_argument("out_dir", type=Path, help="Destination folder for converted chest JSONs")
    p_conv.add_argument("--dry-run", action="store_true")

    p_stubs = sub.add_parser("stubs", help="Generate minecraft:fishing loot-table stubs for all catalog fish")
    p_stubs.add_argument("out_dir", type=Path, help="Destination folder for stub JSONs")
    p_stubs.add_argument("--item-path", default="item", help="Loot table subpath (default: item)")
    p_stubs.add_argument("--dry-run", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "convert":
        return cmd_convert(args.src_dir, args.out_dir, args.dry_run)
    return cmd_stubs(args.out_dir, args.item_path, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
