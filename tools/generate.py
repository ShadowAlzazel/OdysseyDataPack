#!/usr/bin/env python3
"""Unified OdysseyDataPack generator and parity checker.

Examples:
    python tools/generate.py --list
    python tools/generate.py --check
    python tools/generate.py --dry-run weapons items
    python tools/generate.py weapons
    python tools/generate.py --kotlin arcane_book bacon
    python tools/generate.py --scaffold-enchantment my_enchant melee
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from builders import TARGETS, build_enchantment_template
from catalog import BUCKLERS, ENCHANTMENT_CATEGORIES, FISH, HANDCRAFTED_ITEMS, ITEMS

REPO_ROOT = Path(__file__).resolve().parent.parent
PACK_ROOT = REPO_ROOT / "OdysseyDataPack"
ODYSSEY_DATA = PACK_ROOT / "data" / "odyssey"

FORBIDDEN_DATA_EXTS = {".py", ".pyc", ".pyo", ".bat", ".sh", ".ps1"}


def _dump_json(obj: object) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


def _collect(selected: list[str]) -> dict[str, dict]:
    combined: dict[str, dict] = {}
    for target in selected:
        built = TARGETS[target]()
        for rel, data in built.items():
            if rel in combined:
                raise RuntimeError(f"Duplicate output path across targets: {rel}")
            combined[rel] = data
    return combined


def cmd_list() -> int:
    total = 0
    for name, fn in TARGETS.items():
        count = len(fn())
        total += count
        print(f"  {name:12s} {count:4d} files")
    print(f"  {'TOTAL':12s} {total:4d} generated files")
    print(f"  {'handcrafted':12s} {len(HANDCRAFTED_ITEMS):4d} loot_table/item files (existence-checked)")
    return 0


def cmd_check(selected: list[str]) -> int:
    errors = 0

    # 1. Duplicate catalog checks
    for label, names in (
        ("ITEMS", [i.name for i in ITEMS]),
        ("BUCKLERS", [f"{b.material}_buckler" for b in BUCKLERS]),
        ("FISH", [f.slug for f in FISH]),
        ("HANDCRAFTED_ITEMS", list(HANDCRAFTED_ITEMS)),
    ):
        seen: set[str] = set()
        for n in names:
            if n in seen:
                print(f"[ERROR] Duplicate entry in {label}: {n}")
                errors += 1
            seen.add(n)

    # 2. Parity against live disk JSON
    expected = _collect(selected)
    missing: list[str] = []
    drifted: list[str] = []
    for rel, data in sorted(expected.items()):
        path = ODYSSEY_DATA / rel
        if not path.exists():
            missing.append(rel)
            continue
        try:
            disk = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"[ERROR] Invalid JSON on disk: {rel} ({exc})")
            errors += 1
            continue
        if disk != data:
            drifted.append(rel)

    if missing:
        print(f"[ERROR] {len(missing)} generated file(s) missing on disk:")
        for rel in missing[:20]:
            print(f"  - {rel}")
        errors += len(missing)
    if drifted:
        print(f"[ERROR] {len(drifted)} generated file(s) drifted from catalog:")
        for rel in drifted[:20]:
            print(f"  - {rel}")
        errors += len(drifted)

    # 3. Handcrafted item loot tables exist & no untracked item loot tables missed
    if set(selected) >= {"items", "armor", "bucklers", "fish"}:
        lroot = ODYSSEY_DATA / "loot_table" / "item"
        for name in HANDCRAFTED_ITEMS:
            if not (lroot / f"{name}.json").exists():
                print(f"[ERROR] Handcrafted item loot table missing: loot_table/item/{name}.json")
                errors += 1
        known_items = (
            {i.name for i in ITEMS}
            | {f"{b.material}_buckler" for b in BUCKLERS}
            | {f.slug for f in FISH}
            | {Path(rel).stem for rel in TARGETS["armor"]()}
            | set(HANDCRAFTED_ITEMS)
        )
        disk_items = {p.stem for p in lroot.glob("*.json")}
        uncataloged = sorted(disk_items - known_items)
        if uncataloged:
            print(f"[WARN] {len(uncataloged)} loot_table/item JSON(s) not in catalog.py:")
            for name in uncataloged:
                print(f"  - {name}.json")

    # 4. Enforce zero script pollution inside OdysseyDataPack/data/
    stray_scripts = sorted(
        p.relative_to(PACK_ROOT).as_posix()
        for p in (PACK_ROOT / "data").rglob("*")
        if p.is_file() and (p.suffix.lower() in FORBIDDEN_DATA_EXTS or "__pycache__" in p.parts)
    )
    if stray_scripts:
        print(f"[ERROR] Found {len(stray_scripts)} script/cache file(s) inside OdysseyDataPack/data/:")
        for rel in stray_scripts:
            print(f"  - {rel}")
        errors += len(stray_scripts)

    if errors == 0:
        print(
            f"OK: {len(expected)} generated JSONs verified (0 missing, 0 drifted), "
            f"{len(HANDCRAFTED_ITEMS)} handcrafted items present, 0 scripts in data/."
        )
        return 0
    return 1


def cmd_generate(selected: list[str], dry_run: bool) -> int:
    expected = _collect(selected)
    written = 0
    unchanged = 0
    for rel, data in sorted(expected.items()):
        path = ODYSSEY_DATA / rel
        new_text = _dump_json(data)
        if path.exists():
            try:
                if json.loads(path.read_text(encoding="utf-8")) == data:
                    unchanged += 1
                    continue
            except json.JSONDecodeError:
                pass
        if dry_run:
            action = "UPDATE" if path.exists() else "CREATE"
            print(f"  [{action}] {rel}")
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new_text, encoding="utf-8", newline="\n")
        written += 1

    verb = "Would write" if dry_run else "Wrote"
    print(f"{verb} {written} file(s) ({unchanged} already up to date).")
    return 0


def cmd_kotlin(names: list[str]) -> int:
    targets = names or [i.name for i in ITEMS]
    for name in targets:
        print(f'val {name.upper()} = DataItem("{name}")')
    return 0


def cmd_scaffold_enchantment(name: str, category: str, dry_run: bool) -> int:
    if category not in ENCHANTMENT_CATEGORIES:
        print(f"Unknown category '{category}'. Choose from: {', '.join(ENCHANTMENT_CATEGORIES)}")
        return 1
    supported, slots = ENCHANTMENT_CATEGORIES[category]
    out_path = ODYSSEY_DATA / "enchantment" / f"{name}.json"
    if out_path.exists():
        print(f"[ERROR] Enchantment already exists (refusing to overwrite): {out_path}")
        return 1
    content = _dump_json(build_enchantment_template(name, supported, slots))
    if dry_run:
        print(f"[DRY-RUN] Would create {out_path.relative_to(REPO_ROOT)}:")
        print(content)
    else:
        out_path.write_text(content, encoding="utf-8", newline="\n")
        print(f"Created {out_path.relative_to(REPO_ROOT)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OdysseyDataPack unified generator & checker")
    parser.add_argument("targets", nargs="*", choices=[*TARGETS.keys(), []], metavar="TARGET",
                        help=f"Targets to run ({', '.join(TARGETS)}). Omit for all.")
    parser.add_argument("--list", action="store_true", help="List generator targets and counts")
    parser.add_argument("--check", action="store_true", help="Verify parity, handcrafted items, and zero scripts in data/")
    parser.add_argument("--dry-run", action="store_true", help="Show changes without writing files")
    parser.add_argument("--kotlin", nargs="*", metavar="ITEM", help="Print Kotlin DataItem declarations to stdout")
    parser.add_argument("--scaffold-enchantment", nargs=2, metavar=("NAME", "CATEGORY"),
                        help=f"Create a new enchantment JSON ({', '.join(ENCHANTMENT_CATEGORIES)})")
    args = parser.parse_args(argv)

    if args.list:
        return cmd_list()
    if args.kotlin is not None:
        return cmd_kotlin(args.kotlin)
    if args.scaffold_enchantment is not None:
        name, category = args.scaffold_enchantment
        return cmd_scaffold_enchantment(name, category, args.dry_run)

    selected = args.targets if args.targets else list(TARGETS.keys())
    if args.check:
        return cmd_check(selected)
    return cmd_generate(selected, args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
