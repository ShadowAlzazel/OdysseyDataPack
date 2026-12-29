#!/usr/bin/env python3
"""Static density-function profiler and linter for OdysseyDataPack (MC 26.4).

Walks a `noise_settings` entry (default: `odyssey:edge_settings`) or a specific
`density_function`, estimates chunk-generation evaluation cost, and flags:
  - Noise samplers running per-block (outside `minecraft:upscale`)
  - Uncached 2D (`y_scale == 0`) noises evaluated at every Y level
  - Un-gated Y-band multipliers (`gradient(y)` zeroing heavy branches across most of the chunk)
  - Duplicate uncached density function references & duplicate identical noise calls
  - Float32 precision / underflow hazards (MC 26.3+ runs density functions in float32)
  - Unreferenced / unused density functions in the same namespace

Examples:
    python tools/worldgen/profile_df.py
    python tools/worldgen/profile_df.py --df odyssey:edge/noise_router/edge_final_density
    python tools/worldgen/profile_df.py --save-baseline edge_before.json
    python tools/worldgen/profile_df.py --compare edge_before.json
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from df_loader import DEFAULT_PACK_ROOT, WorldgenPack, normalize_type

# Float32 precision bounds (MC 26.3+ density functions run in single-precision float)
FLOAT32_MIN_NORMAL = 1.17549435e-38
FLOAT32_EPS = 1.1920929e-7


@dataclass
class NoiseSite:
    owner_df: str
    node_type: str
    noise_id: str
    octaves: int
    xz_scale: float
    y_scale: float
    in_upscale: bool
    cell_x: int
    cell_y: int
    cell_z: int
    in_cache: bool
    sliced_axes: frozenset[str]
    y_band: tuple[int, int]  # active Y interval [min_y, max_y]

    @property
    def evals_per_chunk(self) -> int:
        # Chunk is 16 x (y_max - y_min) x 16
        height = max(1, self.y_band[1] - self.y_band[0])
        if self.in_upscale:
            nx = 1 if "x" in self.sliced_axes else max(1, 16 // self.cell_x) + 1
            nz = 1 if "z" in self.sliced_axes else max(1, 16 // self.cell_z) + 1
            ny = 1 if "y" in self.sliced_axes else max(1, height // self.cell_y) + 1
            return nx * ny * nz
        nx = 1 if "x" in self.sliced_axes else 16
        nz = 1 if "z" in self.sliced_axes else 16
        ny = 1 if "y" in self.sliced_axes else height
        return nx * ny * nz

    @property
    def octave_evals_per_chunk(self) -> int:
        return self.evals_per_chunk * self.octaves


@dataclass
class LintFinding:
    severity: str  # HIGH | MED | INFO
    category: str
    location: str
    message: str


@dataclass
class ProfileReport:
    target: str
    min_y: int
    height: int
    expanded_nodes: int = 0
    noise_sites: list[NoiseSite] = field(default_factory=list)
    ref_counts: Counter = field(default_factory=Counter)
    ref_upscale_state: dict[str, set[bool]] = field(default_factory=dict)
    ref_cached_state: dict[str, set[bool]] = field(default_factory=dict)
    reachable_dfs: set[str] = field(default_factory=set)
    findings: list[LintFinding] = field(default_factory=list)

    @property
    def per_block_sites(self) -> list[NoiseSite]:
        return [s for s in self.noise_sites if not s.in_upscale]

    @property
    def upscaled_sites(self) -> list[NoiseSite]:
        return [s for s in self.noise_sites if s.in_upscale]

    @property
    def total_evals_per_chunk(self) -> int:
        return sum(s.evals_per_chunk for s in self.noise_sites)

    @property
    def total_octave_evals_per_chunk(self) -> int:
        return sum(s.octave_evals_per_chunk for s in self.noise_sites)

    @property
    def per_block_evals_per_chunk(self) -> int:
        return sum(s.evals_per_chunk for s in self.per_block_sites)

    @property
    def per_block_octave_evals_per_chunk(self) -> int:
        return sum(s.octave_evals_per_chunk for s in self.per_block_sites)

    def to_summary_dict(self) -> dict[str, Any]:
        by_owner: Counter = Counter()
        for s in self.noise_sites:
            by_owner[s.owner_df] += s.octave_evals_per_chunk
        return {
            "target": self.target,
            "min_y": self.min_y,
            "height": self.height,
            "expanded_nodes": self.expanded_nodes,
            "total_noise_sites": len(self.noise_sites),
            "per_block_noise_sites": len(self.per_block_sites),
            "uncached_per_block_sites": sum(1 for s in self.per_block_sites if not s.in_cache),
            "upscaled_noise_sites": len(self.upscaled_sites),
            "total_evals_per_chunk": self.total_evals_per_chunk,
            "total_octave_evals_per_chunk": self.total_octave_evals_per_chunk,
            "per_block_evals_per_chunk": self.per_block_evals_per_chunk,
            "per_block_octave_evals_per_chunk": self.per_block_octave_evals_per_chunk,
            "high_findings": sum(1 for f in self.findings if f.severity == "HIGH"),
            "med_findings": sum(1 for f in self.findings if f.severity == "MED"),
            "top_owners_octave_evals": dict(by_owner.most_common(12)),
        }


def _gradient_zero_band(node: dict[str, Any], min_y: int, max_y: int) -> tuple[int, int] | None:
    """If node is a Y gradient that is identically 0 outside a sub-band, return that active Y band."""
    if normalize_type(node.get("type", "")) != "gradient":
        return None
    if node.get("axis", "y") != "y":
        return None
    fc = int(node["from_coordinate"])
    tc = int(node["to_coordinate"])
    fv = float(node["from_value"])
    tv = float(node["to_value"])
    lo_c, hi_c = (fc, tc) if fc <= tc else (tc, fc)
    val_at_lo = fv if fc <= tc else tv
    val_at_hi = tv if fc <= tc else fv

    active_lo = lo_c if val_at_lo == 0.0 else min_y
    active_hi = hi_c if val_at_hi == 0.0 else max_y
    active_lo = max(min_y, active_lo)
    active_hi = min(max_y, active_hi)
    if active_lo > min_y or active_hi < max_y:
        return (active_lo, active_hi)
    return None


def _collect_mul_factors(node: Any) -> list[Any]:
    if isinstance(node, dict) and normalize_type(node.get("type", "")) == "mul":
        return _collect_mul_factors(node.get("left")) + _collect_mul_factors(node.get("right"))
    return [node]


def _subtree_has_noise(pack: WorldgenPack, node: Any, seen: set[str] | None = None) -> bool:
    if seen is None:
        seen = set()
    if isinstance(node, str):
        if node in seen or not pack.has_df(node):
            return False
        seen.add(node)
        return _subtree_has_noise(pack, pack.get_df(node), seen)
    if isinstance(node, dict):
        t = normalize_type(node.get("type", ""))
        if t in ("noise", "shifted_noise", "old_blended_noise", "weird_scaled_sampler"):
            return True
        for k, v in node.items():
            if k == "type":
                continue
            if _subtree_has_noise(pack, v, seen):
                return True
    elif isinstance(node, list):
        return any(_subtree_has_noise(pack, item, seen) for item in node)
    return False


def profile_target(
    pack: WorldgenPack,
    root_node: Any,
    target_label: str,
    min_y: int = -64,
    height: int = 288,
) -> ProfileReport:
    max_y = min_y + height
    report = ProfileReport(target=target_label, min_y=min_y, height=height)
    seen_precision: set[tuple[str, str]] = set()
    seen_yband: set[tuple[str, tuple[int, int]]] = set()
    seen_2d: set[tuple[str, str]] = set()
    seen_spline: set[str] = set()
    seen_dup_noise: dict[tuple[str, str, float, float], int] = Counter()

    def add_finding(sev: str, cat: str, loc: str, msg: str) -> None:
        report.findings.append(LintFinding(sev, cat, loc, msg))

    def check_float32_hazard(owner: str, label: str, val: float) -> None:
        if val == 0.0:
            return
        aval = abs(val)
        key = (owner, label)
        if key in seen_precision:
            return
        if aval < FLOAT32_MIN_NORMAL:
            seen_precision.add(key)
            add_finding(
                "HIGH",
                "float32-underflow",
                owner,
                f"{label}={val:.3e} underflows to 0.0f in MC 26.4 float32 (min normal {FLOAT32_MIN_NORMAL:.2e}).",
            )
        elif aval < FLOAT32_EPS and ("scale" in label or "shift" in label):
            seen_precision.add(key)
            add_finding(
                "MED",
                "float32-precision",
                owner,
                f"{label}={val:.3e} is below float32 epsilon ({FLOAT32_EPS:.2e}); coordinate math may lose precision in 26.4.",
            )

    def walk(
        node: Any,
        owner: str,
        in_upscale: bool,
        cell: tuple[int, int, int],
        in_cache: bool,
        sliced_axes: frozenset[str],
        y_band: tuple[int, int],
        mul_checked: bool = False,
    ) -> None:
        if isinstance(node, (int, float)):
            report.expanded_nodes += 1
            return

        if isinstance(node, str):
            report.expanded_nodes += 1
            report.ref_counts[node] += 1
            report.ref_upscale_state.setdefault(node, set()).add(in_upscale)
            report.ref_cached_state.setdefault(node, set()).add(in_cache)
            if node.startswith("odyssey:"):
                report.reachable_dfs.add(node)
            if pack.has_df(node):
                walk(pack.get_df(node), node, in_upscale, cell, in_cache, sliced_axes, y_band)
            return

        if not isinstance(node, dict):
            return

        report.expanded_nodes += 1
        t = normalize_type(node.get("type", ""))

        # Check float32 hazards on range_choice bounds
        if t == "range_choice":
            for bound_k in ("min_inclusive", "max_exclusive"):
                if bound_k in node and isinstance(node[bound_k], (int, float)):
                    check_float32_hazard(owner, bound_k, float(node[bound_k]))
            # Detect range_choice gating Y via gradient(axis=y)
            inp = node.get("input")
            when_in_band = y_band
            if (
                isinstance(inp, dict)
                and normalize_type(inp.get("type", "")) == "gradient"
                and inp.get("axis", "y") == "y"
            ):
                fc, tc = float(inp["from_coordinate"]), float(inp["to_coordinate"])
                fv, tv = float(inp["from_value"]), float(inp["to_value"])
                # Linear identity Y coordinate gradient (from_val == from_coord)
                if math.isclose(fv, fc) and math.isclose(tv, tc):
                    lo = max(y_band[0], int(math.floor(float(node["min_inclusive"]))))
                    hi = min(y_band[1], int(math.ceil(float(node["max_exclusive"]))))
                    if lo < hi:
                        when_in_band = (lo, hi)

            # Check duplicate ref: input == when_in_range without cache
            if isinstance(inp, str) and inp == node.get("when_in_range") and not in_cache:
                inner = pack.get_df(inp) if pack.has_df(inp) else None
                inner_cached = isinstance(inner, dict) and normalize_type(inner.get("type", "")) == "cache"
                if not inner_cached:
                    add_finding(
                        "HIGH",
                        "double-eval",
                        owner,
                        f"range_choice uses '{inp}' as both input and when_in_range without minecraft:cache (evaluates twice when in range).",
                    )

            walk(node.get("input"), owner, in_upscale, cell, in_cache, sliced_axes, y_band)
            walk(node.get("when_in_range"), owner, in_upscale, cell, in_cache, sliced_axes, when_in_band)
            walk(node.get("when_out_of_range"), owner, in_upscale, cell, in_cache, sliced_axes, y_band)
            return

        # Check un-gated Y-band multiplier chains outside upscale
        if t == "mul" and not mul_checked and not in_upscale:
            factors = _collect_mul_factors(node)
            active_lo, active_hi = y_band
            has_y_zero_grad = False
            for f in factors:
                if isinstance(f, dict):
                    band = _gradient_zero_band(f, y_band[0], y_band[1])
                    if band is not None:
                        has_y_zero_grad = True
                        active_lo = max(active_lo, band[0])
                        active_hi = min(active_hi, band[1])
            if has_y_zero_grad and any(_subtree_has_noise(pack, f) for f in factors):
                total_h = max(1, y_band[1] - y_band[0])
                active_h = max(0, active_hi - active_lo)
                wasted_pct = 100.0 * (1.0 - active_h / total_h)
                key = (owner, (active_lo, active_hi))
                if wasted_pct >= 25.0 and key not in seen_yband:
                    seen_yband.add(key)
                    add_finding(
                        "HIGH",
                        "ungated-y-band",
                        owner,
                        f"Multiplies noise subtree by a Y-gradient that is 0 outside Y=[{active_lo}, {active_hi}] "
                        f"({wasted_pct:.1f}% of chunk height wasted!). Gate with range_choice on Y.",
                    )

        next_upscale = in_upscale
        next_cell = cell
        next_cache = in_cache
        next_sliced = sliced_axes

        if t == "upscale":
            next_upscale = True
            cx = int(node.get("x", {}).get("cell_size", 4))
            cy = int(node.get("y", {}).get("cell_size", 4))
            cz = int(node.get("z", {}).get("cell_size", 4))
            next_cell = (cx, cy, cz)
        elif t == "cache":
            next_cache = True
        elif t == "slice":
            next_sliced = sliced_axes | {str(node.get("axis", "y"))}

        if t in ("noise", "shifted_noise"):
            nref = str(node.get("noise", "unknown"))
            spec = pack.get_noise(nref)
            xz_s = float(node.get("xz_scale", 1.0))
            y_s = float(node.get("y_scale", 1.0))
            check_float32_hazard(owner, f"{nref}.xz_scale", xz_s)
            check_float32_hazard(owner, f"{nref}.y_scale", y_s)
            for sk in ("shift_x", "shift_y", "shift_z"):
                if sk in node and isinstance(node[sk], (int, float)):
                    check_float32_hazard(owner, f"{nref}.{sk}", float(node[sk]))

            report.noise_sites.append(
                NoiseSite(
                    owner_df=owner,
                    node_type=t,
                    noise_id=nref,
                    octaves=spec.active_octaves,
                    xz_scale=xz_s,
                    y_scale=y_s,
                    in_upscale=in_upscale,
                    cell_x=cell[0],
                    cell_y=cell[1],
                    cell_z=cell[2],
                    in_cache=in_cache,
                    sliced_axes=sliced_axes,
                    y_band=y_band,
                )
            )
            seen_dup_noise[(owner, nref, xz_s, y_s)] += 1

            if not in_upscale and y_s == 0.0 and "y" not in sliced_axes:
                k2d = (owner, nref)
                if k2d not in seen_2d:
                    seen_2d.add(k2d)
                    add_finding(
                        "HIGH",
                        "uncached-2d-noise",
                        owner,
                        f"2D noise '{nref}' (y_scale=0) runs per-block across all {y_band[1] - y_band[0]} Y levels without slice+cache.",
                    )

        elif t == "old_blended_noise":
            report.noise_sites.append(
                NoiseSite(
                    owner_df=owner,
                    node_type=t,
                    noise_id="minecraft:old_blended_noise",
                    octaves=16,
                    xz_scale=float(node.get("xz_scale", 1.0)),
                    y_scale=float(node.get("y_scale", 1.0)),
                    in_upscale=in_upscale,
                    cell_x=cell[0],
                    cell_y=cell[1],
                    cell_z=cell[2],
                    in_cache=in_cache,
                    sliced_axes=sliced_axes,
                    y_band=y_band,
                )
            )

        elif t == "spline":
            spline = node.get("spline", {})
            if isinstance(spline, dict):
                pts = spline.get("points", [])
                if not in_upscale and "y" not in sliced_axes and len(pts) >= 16 and owner not in seen_spline:
                    seen_spline.add(owner)
                    add_finding(
                        "MED",
                        "per-block-spline",
                        owner,
                        f"Large {len(pts)}-point spline evaluated outside upscale/slice.",
                    )
                walk(spline.get("coordinate"), owner, next_upscale, next_cell, next_cache, next_sliced, y_band)
                for pt in pts:
                    if isinstance(pt, dict):
                        walk(pt.get("value"), owner, next_upscale, next_cell, next_cache, next_sliced, y_band)
            return

        # Generic recursion for remaining children
        for k, v in node.items():
            if k in (
                "type", "noise", "xz_scale", "y_scale", "xz_factor", "y_factor",
                "smear_scale_multiplier", "axis", "coordinate", "from_coordinate", "to_coordinate",
                "from_value", "to_value", "min", "max", "x", "y", "z", "value",
            ):
                continue
            if isinstance(v, (dict, str)):
                walk(
                    v,
                    owner,
                    next_upscale,
                    next_cell,
                    next_cache,
                    next_sliced,
                    y_band,
                    mul_checked=(t == "mul"),
                )
            elif isinstance(v, list):
                for item in v:
                    if isinstance(item, (dict, str)):
                        walk(item, owner, next_upscale, next_cell, next_cache, next_sliced, y_band)

    walk(root_node, target_label, False, (1, 1, 1), False, frozenset(), (min_y, max_y))

    # Post-pass: duplicate identical noises inside the same density function
    for (owner, nref, xzs, ys), cnt in seen_dup_noise.items():
        if cnt > 1:
            add_finding(
                "MED",
                "duplicate-noise",
                owner,
                f"Noise '{nref}' (xz_scale={xzs}, y_scale={ys}) sampled {cnt}x inside '{owner}'. Consider caching once.",
            )

    # Post-pass: density functions referenced multiple times outside upscale without internal cache
    for ref, cnt in report.ref_counts.items():
        if cnt > 1 and False in report.ref_upscale_state.get(ref, set()):
            inner = pack.get_df(ref) if pack.has_df(ref) else None
            inner_cached = isinstance(inner, dict) and normalize_type(inner.get("type", "")) == "cache"
            if not inner_cached and ref.startswith("odyssey:"):
                add_finding(
                    "MED",
                    "repeated-uncached-ref",
                    ref,
                    f"Referenced {cnt}x (including outside upscale) without top-level minecraft:cache.",
                )

    return report


def print_report(report: ProfileReport, pack: WorldgenPack, show_unused: bool = True) -> None:
    print(f"=== Density Function Profile: {report.target} ===")
    print(f"Noise volume: Y=[{report.min_y}, {report.min_y + report.height}) ({report.height} blocks, {16 * 16 * report.height:,} blocks/chunk)")
    print(f"Expanded AST nodes:            {report.expanded_nodes:,}")
    print(f"Total noise samplers:          {len(report.noise_sites)} "
          f"(per-block: {len(report.per_block_sites)}, upscaled: {len(report.upscaled_sites)})")
    print(f"Est. noise evals / chunk:      {report.total_evals_per_chunk:,} "
          f"(per-block: {report.per_block_evals_per_chunk:,})")
    print(f"Est. octave evals / chunk:     {report.total_octave_evals_per_chunk:,} "
          f"(per-block: {report.per_block_octave_evals_per_chunk:,})")

    # Top hotspots by owner DF
    by_owner: Counter = Counter()
    by_owner_sites: Counter = Counter()
    for s in report.noise_sites:
        by_owner[s.owner_df] += s.octave_evals_per_chunk
        by_owner_sites[s.owner_df] += 1

    print("\n--- Top Hotspots (by est. octave evals / chunk) ---")
    for owner, cost in by_owner.most_common(12):
        pct = 100.0 * cost / max(1, report.total_octave_evals_per_chunk)
        print(f"  {pct:5.1f}%  {cost:11,d} oct/chunk  ({by_owner_sites[owner]:2d} samplers)  {owner}")

    # Lint findings grouped by severity
    sev_order = {"HIGH": 0, "MED": 1, "INFO": 2}
    sorted_findings = sorted(report.findings, key=lambda f: (sev_order.get(f.severity, 9), f.category, f.location))
    print(f"\n--- Lint Findings ({len(sorted_findings)} total) ---")
    for f in sorted_findings:
        print(f"  [{f.severity:4s}] ({f.category}) {f.location}: {f.message}")

    if show_unused:
        edge_dfs = {k for k in pack.density_functions if k.startswith("odyssey:edge/")}
        unused = sorted(edge_dfs - report.reachable_dfs)
        if unused:
            print(f"\n--- Unreferenced odyssey:edge/* Density Functions ({len(unused)}) ---")
            for u in unused:
                print(f"  - {u}")


def print_comparison(before: dict[str, Any], after: dict[str, Any]) -> None:
    print("\n=== Comparison vs Baseline ===")
    metrics = [
        ("Expanded AST nodes", "expanded_nodes"),
        ("Total noise samplers", "total_noise_sites"),
        ("Per-block noise samplers", "per_block_noise_sites"),
        ("Est. noise evals / chunk", "total_evals_per_chunk"),
        ("Est. octave evals / chunk", "total_octave_evals_per_chunk"),
        ("Per-block octave evals / chunk", "per_block_octave_evals_per_chunk"),
        ("HIGH lint findings", "high_findings"),
        ("MED lint findings", "med_findings"),
    ]
    for label, key in metrics:
        b = before[key]
        a = after[key]
        delta = a - b
        pct = (100.0 * delta / b) if b else 0.0
        sign = "+" if delta > 0 else ""
        print(f"  {label:32s} {b:12,d} -> {a:12,d}  ({sign}{delta:,d}, {sign}{pct:.1f}%)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Static density-function profiler and linter")
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK_ROOT, help="Path to OdysseyDataPack folder")
    parser.add_argument("--settings", default="odyssey:edge_settings", help="Noise settings id (default: odyssey:edge_settings)")
    parser.add_argument("--df", default=None, help="Profile a specific density_function id instead of settings.final_density")
    parser.add_argument("--min-y", type=int, default=None, help="Override min_y")
    parser.add_argument("--height", type=int, default=None, help="Override noise height")
    parser.add_argument("--save-baseline", type=Path, default=None, help="Save JSON summary baseline to file")
    parser.add_argument("--compare", type=Path, default=None, help="Compare current profile against a saved baseline JSON")
    parser.add_argument("--no-unused", action="store_true", help="Skip listing unreferenced density functions")
    args = parser.parse_args(argv)

    pack = WorldgenPack(args.pack)

    if args.df:
        target = args.df
        root = args.df
        min_y = args.min_y if args.min_y is not None else -64
        height = args.height if args.height is not None else 288
    else:
        settings = pack.noise_settings[args.settings]
        noise_cfg = settings.get("noise", {})
        min_y = args.min_y if args.min_y is not None else int(noise_cfg.get("min_y", -64))
        height = args.height if args.height is not None else int(noise_cfg.get("height", 288))
        root = settings["noise_router"]["final_density"]
        target = root if isinstance(root, str) else f"{args.settings}#final_density"

    report = profile_target(pack, root, target, min_y=min_y, height=height)
    # Mark density functions referenced by other noise_router slots (e.g. chunk_surface_level) as reachable
    if not args.df:
        for slot_name, slot_node in settings.get("noise_router", {}).items():
            if slot_name != "final_density":
                aux = profile_target(pack, slot_node, f"{args.settings}#{slot_name}", min_y=min_y, height=height)
                report.reachable_dfs.update(aux.reachable_dfs)
    print_report(report, pack, show_unused=(not args.no_unused))

    summary = report.to_summary_dict()
    if args.save_baseline:
        args.save_baseline.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved baseline to {args.save_baseline}")

    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))
        print_comparison(before, summary)

    return 0


if __name__ == "__main__":
    sys.exit(main())
