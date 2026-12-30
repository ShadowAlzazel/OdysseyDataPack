#!/usr/bin/env python3
"""Offline density-function evaluator, benchmarker, and PNG slice renderer (MC 26.4).

Pure Python stdlib (no Pillow/NumPy required). Evaluates any density function
across a 2D cross-section (`xy`) or top-down slice (`xz`), tracks actual runtime
noise/octave evaluation counts and cache hit rates, writes a crisp PNG, and
supports before/after parity & speedup comparisons.

Examples:
    # Vertical cross-section of The Edge (X in [-128, 128), Y in [-64, 224))
    python tools/worldgen/render_slice.py --plane xy --out edge_xy.png

    # Top-down slice at Y=64
    python tools/worldgen/render_slice.py --plane xz --y 64 --size 256 --step 2 --out edge_xz.png

    # Compare float32 (MC 26.4) vs float64 on 3d_grid or edge_final_density
    python tools/worldgen/render_slice.py --df odyssey:edge/world/3d_grid --compare-precision --out grid_f32_vs_f64.png

    # Compare two density functions or two datapack folders (outputs 3-panel Before | After | Diff PNG)
    python tools/worldgen/render_slice.py --df odyssey:edge/noise_router/edge_final_density \
        --compare-pack ../OdysseyDataPack_before --out diff.png
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import math
import struct
import sys
import time
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from df_loader import DEFAULT_PACK_ROOT, NoiseSpec, WorldgenPack, normalize_type


# ---------------------------------------------------------------------------
# Float32 rounding helper (MC 26.3+ density functions use single-precision)
# ---------------------------------------------------------------------------

def to_f32(v: float) -> float:
    try:
        return struct.unpack("<f", struct.pack("<f", v))[0]
    except OverflowError:
        return math.copysign(3.4028234663852886e38, v)


# ---------------------------------------------------------------------------
# Fast deterministic 3D Perlin noise (Minecraft-style octave sampler)
# ---------------------------------------------------------------------------

_GRAD3 = (
    (1, 1, 0), (-1, 1, 0), (1, -1, 0), (-1, -1, 0),
    (1, 0, 1), (-1, 0, 1), (1, 0, -1), (-1, 0, -1),
    (0, 1, 1), (0, -1, 1), (0, 1, -1), (0, -1, -1),
    (1, 1, 0), (0, -1, 1), (-1, 1, 0), (0, -1, -1),
)


class PerlinOctave:
    __slots__ = ("p", "xo", "yo", "zo")

    def __init__(self, seed_bytes: bytes) -> None:
        # Deterministic Fisher-Yates permutation table from SHA-256 stream
        perm = list(range(256))
        h = hashlib.sha256(seed_bytes).digest()
        stream = bytearray()
        counter = 0
        while len(stream) < 280:
            stream.extend(hashlib.sha256(h + counter.to_bytes(4, "little")).digest())
            counter += 1
        for i in range(255, 0, -1):
            j = stream[i] % (i + 1)
            perm[i], perm[j] = perm[j], perm[i]
        self.p = tuple(perm + perm)
        self.xo = float(stream[256]) + (stream[259] + 0.5) / 256.0
        self.yo = float(stream[257]) + (stream[260] + 0.5) / 256.0
        self.zo = float(stream[258]) + (stream[261] + 0.5) / 256.0

    def sample(self, x: float, y: float, z: float) -> float:
        p = self.p
        x += self.xo
        y += self.yo
        z += self.zo
        xi = math.floor(x)
        yi = math.floor(y)
        zi = math.floor(z)
        xf = x - xi
        yf = y - yi
        zf = z - zi
        X = xi & 255
        Y = yi & 255
        Z = zi & 255

        u = xf * xf * xf * (xf * (xf * 6.0 - 15.0) + 10.0)
        v = yf * yf * yf * (yf * (yf * 6.0 - 15.0) + 10.0)
        w = zf * zf * zf * (zf * (zf * 6.0 - 15.0) + 10.0)

        A = p[X] + Y
        AA = p[A] + Z
        AB = p[A + 1] + Z
        B = p[X + 1] + Y
        BA = p[B] + Z
        BB = p[B + 1] + Z

        def g(h: int, dx: float, dy: float, dz: float) -> float:
            gx, gy, gz = _GRAD3[h & 15]
            return gx * dx + gy * dy + gz * dz

        x1 = g(p[AA], xf, yf, zf)
        x2 = g(p[BA], xf - 1.0, yf, zf)
        y1 = x1 + u * (x2 - x1)

        x3 = g(p[AB], xf, yf - 1.0, zf)
        x4 = g(p[BB], xf - 1.0, yf - 1.0, zf)
        y2 = x3 + u * (x4 - x3)
        z1 = y1 + v * (y2 - y1)

        x5 = g(p[AA + 1], xf, yf, zf - 1.0)
        x6 = g(p[BA + 1], xf - 1.0, yf, zf - 1.0)
        y3 = x5 + u * (x6 - x5)

        x7 = g(p[AB + 1], xf, yf - 1.0, zf - 1.0)
        x8 = g(p[BB + 1], xf - 1.0, yf - 1.0, zf - 1.0)
        y4 = x7 + u * (x8 - x7)
        z2 = y3 + v * (y4 - y3)

        return z1 + w * (z2 - z1)


class MultiOctaveNoise:
    __slots__ = ("layers", "norm_scale", "active_octaves")

    def __init__(self, spec: NoiseSpec, seed: int) -> None:
        self.layers: list[tuple[float, float, PerlinOctave]] = []
        base_freq = 2.0 ** spec.base_octave
        # Standard Minecraft amplitude decay per octave: 2^-(i) * amplitude_modifier[i]
        total_weight = 0.0
        for idx, mod in enumerate(spec.amplitude_modifiers):
            if mod == 0.0:
                continue
            freq = base_freq * (2.0 ** idx)
            amp = (0.5 ** idx) * mod
            total_weight += abs(amp)
            oct_seed = f"{seed}:{spec.id}:{idx}".encode("utf-8")
            self.layers.append((freq, amp, PerlinOctave(oct_seed)))
        self.active_octaves = len(self.layers)
        self.norm_scale = (spec.base_amplitude / total_weight) if total_weight > 0.0 else 0.0

    def sample(self, x: float, y: float, z: float) -> float:
        acc = 0.0
        for freq, amp, octv in self.layers:
            acc += octv.sample(x * freq, y * freq, z * freq) * amp
        return acc * self.norm_scale


# ---------------------------------------------------------------------------
# Density function compiler & runtime evaluator with metrics
# ---------------------------------------------------------------------------

@dataclass
class EvalStats:
    samples: int = 0
    node_evals: int = 0
    noise_calls: int = 0
    octave_calls: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    upscale_corner_evals: int = 0
    wall_ms: float = 0.0


class DensityEvaluator:
    def __init__(self, pack: WorldgenPack, seed: int = 42, float32: bool = True) -> None:
        self.pack = pack
        self.seed = seed
        self.float32 = float32
        self.stats = EvalStats()
        self._noises: dict[str, MultiOctaveNoise] = {}
        self._compiled_refs: dict[str, Any] = {}
        self._caches: list[dict[tuple[int, int, int], float]] = []

    def _round(self, v: float) -> float:
        return to_f32(v) if self.float32 else v

    def _get_noise(self, noise_id: str) -> MultiOctaveNoise:
        n = self._noises.get(noise_id)
        if n is None:
            n = MultiOctaveNoise(self.pack.get_noise(noise_id), self.seed)
            self._noises[noise_id] = n
        return n

    def compile(self, node: Any):
        """Compile a JSON density function tree into fast Python callables."""
        f32 = self.float32
        stats = self.stats

        if isinstance(node, (int, float)):
            val = to_f32(float(node)) if f32 else float(node)
            def _const(x: int, y: int, z: int, _v: float = val) -> float:
                stats.node_evals += 1
                return _v
            return _const

        if isinstance(node, str):
            if node not in self._compiled_refs:
                self._compiled_refs[node] = self.compile(self.pack.get_df(node))
            return self._compiled_refs[node]

        if not isinstance(node, dict):
            return self.compile(0.0)

        t = normalize_type(node.get("type", ""))
        rnd = self._round

        if t == "constant":
            return self.compile(float(node.get("value", 0.0)))

        if t == "add":
            l_fn = self.compile(node["left"])
            r_fn = self.compile(node["right"])
            def _add(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                return rnd(l_fn(x, y, z) + r_fn(x, y, z))
            return _add

        if t == "mul":
            l_fn = self.compile(node["left"])
            r_fn = self.compile(node["right"])
            def _mul(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                return rnd(l_fn(x, y, z) * r_fn(x, y, z))
            return _mul

        if t == "min":
            l_fn = self.compile(node["left"])
            r_fn = self.compile(node["right"])
            def _min(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                a = l_fn(x, y, z)
                b = r_fn(x, y, z)
                return a if a < b else b
            return _min

        if t == "max":
            l_fn = self.compile(node["left"])
            r_fn = self.compile(node["right"])
            def _max(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                a = l_fn(x, y, z)
                b = r_fn(x, y, z)
                return a if a > b else b
            return _max

        if t == "abs":
            inp = self.compile(node["input"])
            def _abs(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                return abs(inp(x, y, z))
            return _abs

        if t == "square":
            inp = self.compile(node["input"])
            def _sq(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                v = inp(x, y, z)
                return rnd(v * v)
            return _sq

        if t == "cube":
            inp = self.compile(node["input"])
            def _cb(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                v = inp(x, y, z)
                return rnd(rnd(v * v) * v)
            return _cb

        if t == "half_negative":
            inp = self.compile(node["input"])
            def _hn(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                v = inp(x, y, z)
                return v if v > 0.0 else rnd(v * 0.5)
            return _hn

        if t == "quarter_negative":
            inp = self.compile(node["input"])
            def _qn(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                v = inp(x, y, z)
                return v if v > 0.0 else rnd(v * 0.25)
            return _qn

        if t == "squeeze":
            inp = self.compile(node["input"])
            def _sqz(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                c = inp(x, y, z)
                if c < -1.0:
                    c = -1.0
                elif c > 1.0:
                    c = 1.0
                return rnd(c * 0.5 - (c * c * c) / 24.0)
            return _sqz

        if t == "clamp":
            inp = self.compile(node["input"])
            lo = rnd(float(node["min"]))
            hi = rnd(float(node["max"]))
            def _clmp(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                v = inp(x, y, z)
                return lo if v < lo else (hi if v > hi else v)
            return _clmp

        if t == "reciprocal":
            inp = self.compile(node["input"])
            def _rec(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                v = inp(x, y, z)
                return rnd(1.0 / v) if v != 0.0 else 0.0
            return _rec

        if t == "gradient":
            axis = node.get("axis", "y")
            fc = float(node["from_coordinate"])
            tc = float(node["to_coordinate"])
            fv = rnd(float(node["from_value"]))
            tv = rnd(float(node["to_value"]))
            span = tc - fc
            def _grad(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                c = float(y if axis == "y" else (x if axis == "x" else z))
                if span == 0.0:
                    return fv
                u = (c - fc) / span
                if u <= 0.0:
                    return fv
                if u >= 1.0:
                    return tv
                return rnd(fv + u * (tv - fv))
            return _grad

        if t == "range_choice":
            inp = self.compile(node["input"])
            lo = rnd(float(node["min_inclusive"]))
            hi = rnd(float(node["max_exclusive"]))
            in_fn = self.compile(node["when_in_range"])
            out_fn = self.compile(node["when_out_of_range"])
            def _rc(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                v = inp(x, y, z)
                if lo <= v < hi:
                    return in_fn(x, y, z)
                return out_fn(x, y, z)
            return _rc

        if t in ("noise", "shifted_noise"):
            sampler = self._get_noise(str(node["noise"]))
            xz_s = rnd(float(node.get("xz_scale", 1.0)))
            y_s = rnd(float(node.get("y_scale", 1.0)))
            sx_raw = node.get("shift_x")
            sy_raw = node.get("shift_y")
            sz_raw = node.get("shift_z")
            sx_fn = self.compile(sx_raw) if sx_raw is not None else None
            sy_fn = self.compile(sy_raw) if sy_raw is not None else None
            sz_fn = self.compile(sz_raw) if sz_raw is not None else None
            octs = sampler.active_octaves

            def _noise(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                stats.noise_calls += 1
                stats.octave_calls += octs
                nx = rnd(x * xz_s + (sx_fn(x, y, z) if sx_fn else 0.0))
                ny = rnd(y * y_s + (sy_fn(x, y, z) if sy_fn else 0.0))
                nz = rnd(z * xz_s + (sz_fn(x, y, z) if sz_fn else 0.0))
                return rnd(sampler.sample(nx, ny, nz))
            return _noise

        if t == "old_blended_noise":
            sampler = self._get_noise("minecraft:end/base_3d_noise_proxy")
            xz_s = rnd(float(node.get("xz_scale", 0.25)) / float(node.get("xz_factor", 80.0)))
            y_s = rnd(float(node.get("y_scale", 0.25)) / float(node.get("y_factor", 160.0)))
            octs = 16
            def _obn(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                stats.noise_calls += 1
                stats.octave_calls += octs
                return rnd(sampler.sample(x * xz_s, y * y_s, z * xz_s))
            return _obn

        if t == "cache":
            inp = self.compile(node["input"])
            memo: dict[tuple[int, int, int], float] = {}
            self._caches.append(memo)
            def _cache(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                key = (x, y, z)
                hit = memo.get(key)
                if hit is not None:
                    stats.cache_hits += 1
                    return hit
                stats.cache_misses += 1
                val = inp(x, y, z)
                memo[key] = val
                return val
            return _cache

        if t == "slice":
            inp = self.compile(node["input"])
            axis = str(node.get("axis", "y"))
            coord = int(node.get("coordinate", node.get("y", 0)))
            if axis == "x":
                def _slice_x(x: int, y: int, z: int) -> float:
                    stats.node_evals += 1
                    return inp(coord, y, z)
                return _slice_x
            if axis == "z":
                def _slice_z(x: int, y: int, z: int) -> float:
                    stats.node_evals += 1
                    return inp(x, y, coord)
                return _slice_z
            def _slice_y(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                return inp(x, coord, z)
            return _slice_y

        if t == "domain_warp":
            inp = self.compile(node["input"])
            ox_fn = self.compile(node["offset_x"]) if "offset_x" in node else None
            oy_fn = self.compile(node["offset_y"]) if "offset_y" in node else None
            oz_fn = self.compile(node["offset_z"]) if "offset_z" in node else None

            def _warp(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                dx = int(ox_fn(x, y, z)) if ox_fn else 0
                dy = int(oy_fn(x, y, z)) if oy_fn else 0
                dz = int(oz_fn(x, y, z)) if oz_fn else 0
                return inp(x + dx, y + dy, z + dz)
            return _warp

        if t == "upscale":
            inp = self.compile(node["input"])
            cx = max(1, int(node.get("x", {}).get("cell_size", 4)))
            cy = max(1, int(node.get("y", {}).get("cell_size", 4)))
            cz = max(1, int(node.get("z", {}).get("cell_size", 4)))
            mx = node.get("x", {}).get("mode", "interpolate_linear")
            my = node.get("y", {}).get("mode", "interpolate_linear")
            mz = node.get("z", {}).get("mode", "interpolate_linear")
            corner_memo: dict[tuple[int, int, int], float] = {}
            self._caches.append(corner_memo)

            def _corner(gx: int, gy: int, gz: int) -> float:
                key = (gx, gy, gz)
                v = corner_memo.get(key)
                if v is None:
                    stats.upscale_corner_evals += 1
                    v = inp(gx, gy, gz)
                    corner_memo[key] = v
                return v

            def _interp1d(v0: float, v1: float, vm1: float, v2: float, u: float, mode: str) -> float:
                if mode == "nearest_neighbor":
                    return v0 if u < 0.5 else v1
                if mode == "interpolate_cosine":
                    w = 0.5 * (1.0 - math.cos(math.pi * u))
                    return v0 + w * (v1 - v0)
                if mode == "interpolate_cubic":
                    # Catmull-Rom cubic interpolation
                    u2 = u * u
                    u3 = u2 * u
                    return 0.5 * (
                        (2.0 * v0)
                        + (-vm1 + v1) * u
                        + (2.0 * vm1 - 5.0 * v0 + 4.0 * v1 - v2) * u2
                        + (-vm1 + 3.0 * v0 - 3.0 * v1 + v2) * u3
                    )
                if mode == "b_spline_cubic":
                    # Uniform cubic B-spline
                    u2 = u * u
                    u3 = u2 * u
                    return (
                        ((1.0 - u) ** 3) * vm1
                        + (3.0 * u3 - 6.0 * u2 + 4.0) * v0
                        + (-3.0 * u3 + 3.0 * u2 + 3.0 * u + 1.0) * v1
                        + u3 * v2
                    ) / 6.0
                return v0 + u * (v1 - v0)

            uses_cubic = any(m in ("interpolate_cubic", "b_spline_cubic") for m in (mx, my, mz))

            def _upscale(x: int, y: int, z: int) -> float:
                stats.node_evals += 1
                x0 = (x // cx) * cx
                y0 = (y // cy) * cy
                z0 = (z // cz) * cz
                ux = (x - x0) / cx
                uy = (y - y0) / cy
                uz = (z - z0) / cz

                if not uses_cubic:
                    if mx == "nearest_neighbor" and my == "nearest_neighbor" and mz == "nearest_neighbor":
                        gx = x0 if ux < 0.5 else x0 + cx
                        gy = y0 if uy < 0.5 else y0 + cy
                        gz = z0 if uz < 0.5 else z0 + cz
                        return rnd(_corner(gx, gy, gz))
                    wx = 0.0 if (mx == "nearest_neighbor" and ux < 0.5) else (1.0 if mx == "nearest_neighbor" else (0.5 * (1.0 - math.cos(math.pi * ux)) if mx == "interpolate_cosine" else ux))
                    wy = 0.0 if (my == "nearest_neighbor" and uy < 0.5) else (1.0 if my == "nearest_neighbor" else (0.5 * (1.0 - math.cos(math.pi * uy)) if my == "interpolate_cosine" else uy))
                    wz = 0.0 if (mz == "nearest_neighbor" and uz < 0.5) else (1.0 if mz == "nearest_neighbor" else (0.5 * (1.0 - math.cos(math.pi * uz)) if mz == "interpolate_cosine" else uz))
                    x1, y1, z1 = x0 + cx, y0 + cy, z0 + cz
                    c000 = _corner(x0, y0, z0)
                    c100 = _corner(x1, y0, z0) if wx != 0.0 else c000
                    c010 = _corner(x0, y1, z0) if wy != 0.0 else c000
                    c110 = _corner(x1, y1, z0) if (wx != 0.0 and wy != 0.0) else (c100 if wy == 0.0 else c010)
                    v00 = c000 + wx * (c100 - c000)
                    v10 = c010 + wx * (c110 - c010)
                    vz0 = v00 + wy * (v10 - v00)
                    if wz == 0.0:
                        return rnd(vz0)
                    c001 = _corner(x0, y0, z1)
                    c101 = _corner(x1, y0, z1) if wx != 0.0 else c001
                    c011 = _corner(x0, y1, z1) if wy != 0.0 else c001
                    c111 = _corner(x1, y1, z1) if (wx != 0.0 and wy != 0.0) else (c101 if wy == 0.0 else c011)
                    v01 = c001 + wx * (c101 - c001)
                    v11 = c011 + wx * (c111 - c011)
                    vz1 = v01 + wy * (v11 - v01)
                    return rnd(vz0 + wz * (vz1 - vz0))

                # Separable 4-tap cubic path (X -> Z -> Y, matching MC 26.4 order)
                xs = (x0 - cx, x0, x0 + cx, x0 + 2 * cx)
                ys = (y0 - cy, y0, y0 + cy, y0 + 2 * cy)
                zs = (z0 - cz, z0, z0 + cz, z0 + 2 * cz)
                y_vals = []
                for gy in ys:
                    z_vals = []
                    for gz in zs:
                        x_vals = [_corner(gx, gy, gz) for gx in xs]
                        z_vals.append(_interp1d(x_vals[1], x_vals[2], x_vals[0], x_vals[3], ux, mx))
                    y_vals.append(_interp1d(z_vals[1], z_vals[2], z_vals[0], z_vals[3], uz, mz))
                return rnd(_interp1d(y_vals[1], y_vals[2], y_vals[0], y_vals[3], uy, my))

            return _upscale

        if t == "spline":
            def _compile_spline_val(sp: Any):
                if isinstance(sp, (int, float)):
                    return self.compile(float(sp))
                if isinstance(sp, str):
                    return self.compile(sp)
                if not isinstance(sp, dict) or "coordinate" not in sp:
                    return self.compile(sp)
                coord_fn = self.compile(sp["coordinate"])
                pts = sp.get("points", [])
                locs = [rnd(float(p["location"])) for p in pts]
                derivs = [rnd(float(p.get("derivative", 0.0))) for p in pts]
                val_fns = [_compile_spline_val(p["value"]) for p in pts]

                def _spline(x: int, y: int, z: int) -> float:
                    stats.node_evals += 1
                    c = coord_fn(x, y, z)
                    if not locs:
                        return 0.0
                    if c <= locs[0]:
                        return rnd(val_fns[0](x, y, z) + derivs[0] * (c - locs[0]))
                    if c >= locs[-1]:
                        return rnd(val_fns[-1](x, y, z) + derivs[-1] * (c - locs[-1]))
                    i = bisect.bisect_right(locs, c) - 1
                    x0, x1 = locs[i], locs[i + 1]
                    dx = x1 - x0
                    if dx == 0.0:
                        return val_fns[i](x, y, z)
                    t_u = (c - x0) / dx
                    y0 = val_fns[i](x, y, z)
                    y1 = val_fns[i + 1](x, y, z)
                    d0 = derivs[i] * dx
                    d1 = derivs[i + 1] * dx
                    # Cubic Hermite spline (matches Minecraft Multipoint)
                    a = d0 - (y1 - y0)
                    b = -d1 + (y1 - y0)
                    val = (1.0 - t_u) * y0 + t_u * y1 + t_u * (1.0 - t_u) * (a * (1.0 - t_u) + b * t_u)
                    return rnd(val)
                return _spline

            return _compile_spline_val(node["spline"])

        if t == "blend_density":
            return self.compile(node["input"])

        if t == "blend_alpha":
            return self.compile(1.0)

        raise ValueError(f"Unsupported density function type: {t}")

    def evaluate_grid(
        self,
        root_node: Any,
        plane: str,
        x0: int,
        x1: int,
        y0: int,
        y1: int,
        z0: int,
        z1: int,
        step: int,
    ) -> tuple[list[list[float]], EvalStats]:
        fn = self.compile(root_node)
        t_start = time.perf_counter()
        grid: list[list[float]] = []

        if plane == "xy":
            # Rows top-to-bottom: Y descending from y1-1 down to y0
            ys = list(range(y1 - 1, y0 - 1, -step))
            xs = list(range(x0, x1, step))
            for y in ys:
                row = [fn(x, y, z0) for x in xs]
                grid.append(row)
            self.stats.samples = len(ys) * len(xs)
        else:
            # plane == "xz": rows Z ascending, cols X ascending
            zs = list(range(z0, z1, step))
            xs = list(range(x0, x1, step))
            for z in zs:
                row = [fn(x, y0, z) for x in xs]
                grid.append(row)
            self.stats.samples = len(zs) * len(xs)

        self.stats.wall_ms = (time.perf_counter() - t_start) * 1000.0
        return grid, self.stats


# ---------------------------------------------------------------------------
# Pure-stdlib PNG encoder & color mapping
# ---------------------------------------------------------------------------

def write_png_rgb(path: Path, pixels: list[list[tuple[int, int, int]]]) -> None:
    h = len(pixels)
    w = len(pixels[0])

    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for r, g, b in row:
            raw.extend((r, g, b))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)


def density_to_rgb(val: float) -> tuple[int, int, int]:
    """Map density value to an intuitive terrain heatmap (solid > 0, air <= 0)."""
    if val > 0.0:
        # Solid: deep teal near surface -> bright cyan/gold at high density
        t = min(1.0, math.tanh(val * 1.4))
        r = int(42 + 198 * (t ** 1.6))
        g = int(145 + 95 * t)
        b = int(165 + 45 * (1.0 - t))
        return (r, g, b)
    # Air: dark indigo fading lighter near zero contour
    t = min(1.0, math.tanh(-val * 1.4))
    r = int(34 - 22 * t)
    g = int(36 - 24 * t)
    b = int(68 - 36 * t)
    return (r, g, b)


def render_grid_rgb(
    grid: list[list[float]],
    plane: str,
    y0: int,
    y1: int,
    step: int,
) -> list[list[tuple[int, int, int]]]:
    h = len(grid)
    w = len(grid[0])
    img: list[list[tuple[int, int, int]]] = []
    for r in range(h):
        row_px: list[tuple[int, int, int]] = []
        y_coord = (y1 - 1 - r * step) if plane == "xy" else None
        is_ref_line = y_coord in (0, 64, 200)
        for c in range(w):
            v = grid[r][c]
            rgb = density_to_rgb(v)
            # Highlight surface contour (solid cell adjacent to air)
            if v > 0.0:
                near_air = (
                    (r > 0 and grid[r - 1][c] <= 0.0)
                    or (r + 1 < h and grid[r + 1][c] <= 0.0)
                    or (c > 0 and grid[r][c - 1] <= 0.0)
                    or (c + 1 < w and grid[r][c + 1] <= 0.0)
                )
                if near_air:
                    rgb = (242, 248, 255)
            if is_ref_line and (c % 4 == 0):
                rgb = (min(255, rgb[0] + 65), min(255, rgb[1] + 45), rgb[2])
            row_px.append(rgb)
        img.append(row_px)
    return img


def render_diff_rgb(
    grid_a: list[list[float]],
    grid_b: list[list[float]],
) -> list[list[tuple[int, int, int]]]:
    h = len(grid_a)
    w = len(grid_a[0])
    out: list[list[tuple[int, int, int]]] = []
    for r in range(h):
        row_px: list[tuple[int, int, int]] = []
        for c in range(w):
            a, b = grid_a[r][c], grid_b[r][c]
            solid_diff = (a > 0.0) != (b > 0.0)
            delta = abs(a - b)
            if solid_diff:
                row_px.append((255, 50, 190))  # bright magenta for solid/air mismatch
            elif delta > 1e-6:
                t = min(1.0, math.tanh(delta * 8.0))
                row_px.append((int(30 + 225 * t), int(25 + 160 * t), 24))
            else:
                row_px.append((18, 20, 28))
        out.append(row_px)
    return out


def hstack_images(panels: list[list[list[tuple[int, int, int]]]], sep_width: int = 2) -> list[list[tuple[int, int, int]]]:
    h = len(panels[0])
    sep = [(90, 95, 110)] * sep_width
    out: list[list[tuple[int, int, int]]] = []
    for r in range(h):
        row: list[tuple[int, int, int]] = []
        for idx, panel in enumerate(panels):
            if idx > 0:
                row.extend(sep)
            row.extend(panel[r])
        out.append(row)
    return out


def summarize_grid(label: str, grid: list[list[float]], stats: EvalStats) -> None:
    flat = [v for row in grid for v in row]
    solid = sum(1 for v in flat if v > 0.0)
    mn, mx = min(flat), max(flat)
    mean = sum(flat) / max(1, len(flat))
    hit_rate = (100.0 * stats.cache_hits / max(1, stats.cache_hits + stats.cache_misses))
    print(f"=== {label} ===")
    print(f"  Samples:        {stats.samples:,} ({len(grid[0])}x{len(grid)}) in {stats.wall_ms:.1f} ms")
    print(f"  Density range:  [{mn:.4f}, {mx:.4f}]  mean={mean:.4f}  solid={100.0 * solid / max(1, len(flat)):.2f}%")
    print(f"  Node evals:     {stats.node_evals:,}")
    print(f"  Noise calls:    {stats.noise_calls:,}  (octave calls: {stats.octave_calls:,})")
    print(f"  Cache hits:     {stats.cache_hits:,} / {stats.cache_hits + stats.cache_misses:,} ({hit_rate:.1f}%)")
    if stats.upscale_corner_evals:
        print(f"  Upscale corners:{stats.upscale_corner_evals:,}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline density-function evaluator & PNG slice renderer")
    parser.add_argument("--pack", type=Path, default=DEFAULT_PACK_ROOT, help="Path to OdysseyDataPack folder")
    parser.add_argument("--df", default="odyssey:edge/noise_router/edge_final_density", help="Density function id")
    parser.add_argument("--plane", choices=("xy", "xz"), default="xy", help="Slice orientation (default: xy)")
    parser.add_argument("--x-range", nargs=2, type=int, default=[-128, 128], metavar=("X0", "X1"))
    parser.add_argument("--y-range", nargs=2, type=int, default=[-64, 224], metavar=("Y0", "Y1"))
    parser.add_argument("--z-range", nargs=2, type=int, default=[-128, 128], metavar=("Z0", "Z1"))
    parser.add_argument("--y", type=int, default=64, help="Fixed Y for --plane xz (default: 64)")
    parser.add_argument("--z", type=int, default=0, help="Fixed Z for --plane xy (default: 0)")
    parser.add_argument("--step", type=int, default=2, help="Block stride per pixel (default: 2)")
    parser.add_argument("--seed", type=int, default=42, help="World seed for synthetic noise (default: 42)")
    parser.add_argument("--precision", choices=("float32", "float64"), default="float32")
    parser.add_argument("--compare-pack", type=Path, default=None, help="Compare against another OdysseyDataPack folder")
    parser.add_argument("--compare-df", default=None, help="Compare against another density function id")
    parser.add_argument("--compare-precision", action="store_true", help="Compare float32 (left) vs float64 (right)")
    parser.add_argument("--out", type=Path, default=None, help="Optional output PNG path")
    args = parser.parse_args(argv)

    pack_a = WorldgenPack(args.pack)
    x0, x1 = args.x_range
    y0, y1 = (args.y_range if args.plane == "xy" else (args.y, args.y + 1))
    z0, z1 = (args.z_range if args.plane == "xz" else (args.z, args.z + 1))

    ev_a = DensityEvaluator(pack_a, seed=args.seed, float32=(args.precision == "float32"))
    grid_a, stats_a = ev_a.evaluate_grid(args.df, args.plane, x0, x1, y0, y1, z0, z1, args.step)
    summarize_grid(f"A: {args.df} ({args.precision})", grid_a, stats_a)

    comparing = bool(args.compare_pack or args.compare_df or args.compare_precision)
    if comparing:
        pack_b = WorldgenPack(args.compare_pack) if args.compare_pack else pack_a
        df_b = args.compare_df or args.df
        f32_b = False if args.compare_precision else (args.precision == "float32")
        prec_b = "float32" if f32_b else "float64"
        ev_b = DensityEvaluator(pack_b, seed=args.seed, float32=f32_b)
        grid_b, stats_b = ev_b.evaluate_grid(df_b, args.plane, x0, x1, y0, y1, z0, z1, args.step)
        summarize_grid(f"B: {df_b} ({prec_b})", grid_b, stats_b)

        total = stats_a.samples
        max_diff = 0.0
        sum_diff = 0.0
        solid_same = 0
        for ra, rb in zip(grid_a, grid_b):
            for va, vb in zip(ra, rb):
                d = abs(va - vb)
                if d > max_diff:
                    max_diff = d
                sum_diff += d
                if (va > 0.0) == (vb > 0.0):
                    solid_same += 1

        noise_delta = 100.0 * (stats_b.noise_calls - stats_a.noise_calls) / max(1, stats_a.noise_calls)
        oct_delta = 100.0 * (stats_b.octave_calls - stats_a.octave_calls) / max(1, stats_a.octave_calls)
        speedup = stats_a.wall_ms / max(0.001, stats_b.wall_ms)
        print("=== Parity & Performance Diff (A -> B) ===")
        print(f"  Solid match:    {100.0 * solid_same / max(1, total):.4f}% ({solid_same:,}/{total:,})")
        print(f"  Max abs diff:   {max_diff:.6g}  (mean: {sum_diff / max(1, total):.6g})")
        print(f"  Noise calls:    {stats_a.noise_calls:,} -> {stats_b.noise_calls:,} ({noise_delta:+.1f}%)")
        print(f"  Octave calls:   {stats_a.octave_calls:,} -> {stats_b.octave_calls:,} ({oct_delta:+.1f}%)")
        print(f"  Eval time:      {stats_a.wall_ms:.1f} ms -> {stats_b.wall_ms:.1f} ms ({speedup:.2f}x)")

        if args.out:
            img_a = render_grid_rgb(grid_a, args.plane, y0, y1, args.step)
            img_b = render_grid_rgb(grid_b, args.plane, y0, y1, args.step)
            img_d = render_diff_rgb(grid_a, grid_b)
            write_png_rgb(args.out, hstack_images([img_a, img_b, img_d]))
            print(f"Wrote 3-panel comparison PNG to {args.out}")
    elif args.out:
        img_a = render_grid_rgb(grid_a, args.plane, y0, y1, args.step)
        write_png_rgb(args.out, img_a)
        print(f"Wrote slice PNG to {args.out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
