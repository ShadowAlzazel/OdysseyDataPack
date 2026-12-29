# OdysseyDataPack Worldgen Tools

Static profiling, linting, and offline slice evaluation for MC 26.4 density
functions and noise settings (focused on The Edge). Pure Python stdlib — no
third-party packages required.

## Files

- `df_loader.py` — Loads MC 26.4 `noise_settings`, `density_function`, and
  `noise` JSONs from `OdysseyDataPack`, plus lightweight stand-ins for the
  vanilla `minecraft:*` references used by The Edge.
- `profile_df.py` — Static DAG profiler & linter: estimates per-chunk noise and
  octave calls (per-block vs upscaled), flags un-gated Y-band multipliers,
  uncached 2D noise, duplicate uncached refs, `float32` precision/underflow
  hazards, and unreferenced density functions.
- `render_slice.py` — Offline density-function evaluator (`float32` or
  `float64`) with runtime noise/cache counters and pure-stdlib PNG slice
  rendering (including 3-panel Before / After / Diff comparisons).

## Common Commands

```bash
# Profile The Edge's final_density and list hotspots + lint findings
python tools/worldgen/profile_df.py

# Save a baseline before optimizing, then diff against it after edits
python tools/worldgen/profile_df.py --save-baseline edge_before.json
python tools/worldgen/profile_df.py --compare edge_before.json

# Render a vertical (XY) cross-section of The Edge
python tools/worldgen/render_slice.py --plane xy --step 2 --out edge_xy.png

# Render a top-down (XZ) slice at Y=64
python tools/worldgen/render_slice.py --plane xz --y 64 --step 2 --out edge_xz.png

# Check MC 26.4 float32 vs float64 precision impact on a density function
python tools/worldgen/render_slice.py --df odyssey:edge/world/3d_grid --compare-precision --out grid_diff.png

# Compare two density functions or two datapack folders side-by-side
python tools/worldgen/render_slice.py --compare-pack path/to/before/OdysseyDataPack --out diff.png
```
