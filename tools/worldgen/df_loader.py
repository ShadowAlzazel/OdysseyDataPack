"""Loader for OdysseyDataPack worldgen JSONs (noise_settings, density_function, noise).

Pure Python stdlib. Handles MC 26.4 density function and noise formats, plus
metadata for the handful of vanilla `minecraft:*` references used by The Edge.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_PACK_ROOT = REPO_ROOT / "OdysseyDataPack"

# Approximate octave counts & parameters for vanilla noises referenced by The Edge
# (used for static cost estimation and offline evaluation).
VANILLA_NOISES: dict[str, dict[str, Any]] = {
    "minecraft:badlands_surface": {"base_octave": -6, "octave_count": 3, "base_amplitude": 1.0},
    "minecraft:continentalness": {"base_octave": -9, "octave_count": 9, "base_amplitude": 1.0},
    "minecraft:erosion": {"base_octave": -9, "octave_count": 5, "base_amplitude": 1.0},
    "minecraft:jagged": {"base_octave": -16, "octave_count": 16, "base_amplitude": 1.0},
    "minecraft:pillar_rareness": {"base_octave": -8, "octave_count": 1, "base_amplitude": 1.0},
    "minecraft:pillar_thickness": {"base_octave": -8, "octave_count": 1, "base_amplitude": 1.0},
    "minecraft:ridge": {"base_octave": -7, "octave_count": 6, "base_amplitude": 1.0},
    "minecraft:spaghetti_roughness": {"base_octave": -5, "octave_count": 1, "base_amplitude": 1.0},
    "minecraft:spaghetti_roughness_modulator": {"base_octave": -8, "octave_count": 1, "base_amplitude": 1.0},
    "minecraft:temperature": {"base_octave": -10, "octave_count": 4, "base_amplitude": 1.0},
    "minecraft:vegetation": {"base_octave": -8, "octave_count": 4, "base_amplitude": 1.0},
}

# Lightweight synthetic approximations of vanilla density_function references so
# offline slicing can evaluate The Edge end-to-end without a Minecraft JAR.
VANILLA_DFS: dict[str, Any] = {
    "minecraft:end/base_3d_noise": {
        "type": "minecraft:old_blended_noise",
        "xz_scale": 0.25,
        "y_scale": 0.25,
        "xz_factor": 80.0,
        "y_factor": 160.0,
        "smear_scale_multiplier": 8.0,
    },
    "minecraft:overworld/continents": {
        "type": "minecraft:cache",
        "input": {
            "type": "minecraft:noise",
            "noise": "minecraft:continentalness",
            "xz_scale": 0.25,
            "y_scale": 0.0,
        },
    },
    "minecraft:overworld/erosion": {
        "type": "minecraft:cache",
        "input": {
            "type": "minecraft:noise",
            "noise": "minecraft:erosion",
            "xz_scale": 0.25,
            "y_scale": 0.0,
        },
    },
    "minecraft:overworld/ridges": {
        "type": "minecraft:cache",
        "input": {
            "type": "minecraft:noise",
            "noise": "minecraft:ridge",
            "xz_scale": 0.25,
            "y_scale": 0.0,
        },
    },
    "minecraft:overworld/temperature": {
        "type": "minecraft:cache",
        "input": {
            "type": "minecraft:noise",
            "noise": "minecraft:temperature",
            "xz_scale": 0.25,
            "y_scale": 0.0,
        },
    },
    "minecraft:overworld/vegetation": {
        "type": "minecraft:cache",
        "input": {
            "type": "minecraft:noise",
            "noise": "minecraft:vegetation",
            "xz_scale": 0.25,
            "y_scale": 0.0,
        },
    },
    "minecraft:overworld/depth": {
        "type": "minecraft:gradient",
        "axis": "y",
        "from_coordinate": -64,
        "to_coordinate": 320,
        "from_value": 1.5,
        "to_value": -1.5,
    },
    "minecraft:overworld/factor": 1.0,
    "minecraft:overworld/caves/pillars": {
        "type": "minecraft:cache",
        "input": {
            "type": "minecraft:noise",
            "noise": "minecraft:pillar_rareness",
            "xz_scale": 1.0,
            "y_scale": 0.0,
        },
    },
}


@dataclass(frozen=True)
class NoiseSpec:
    id: str
    base_octave: int
    octave_count: int
    base_amplitude: float
    amplitude_modifiers: tuple[float, ...]
    is_vanilla: bool = False

    @property
    def active_octaves(self) -> int:
        if not self.amplitude_modifiers:
            return max(1, self.octave_count)
        return sum(1 for a in self.amplitude_modifiers if a != 0.0)


class WorldgenPack:
    """Loads density functions, noises, and noise settings from a datapack root."""

    def __init__(self, pack_root: Path = DEFAULT_PACK_ROOT) -> None:
        self.pack_root = Path(pack_root)
        self.data_root = self.pack_root / "data"
        self.density_functions: dict[str, Any] = {}
        self.noises: dict[str, NoiseSpec] = {}
        self.noise_settings: dict[str, dict[str, Any]] = {}
        self._load_all()

    def _load_all(self) -> None:
        for ns_dir in sorted(self.data_root.iterdir()):
            if not ns_dir.is_dir():
                continue
            ns = ns_dir.name
            wg = ns_dir / "worldgen"
            if not wg.is_dir():
                continue

            df_dir = wg / "density_function"
            if df_dir.is_dir():
                for p in sorted(df_dir.rglob("*.json")):
                    rel = p.relative_to(df_dir).with_suffix("").as_posix()
                    self.density_functions[f"{ns}:{rel}"] = json.loads(p.read_text(encoding="utf-8"))

            noise_dir = wg / "noise"
            if noise_dir.is_dir():
                for p in sorted(noise_dir.rglob("*.json")):
                    rel = p.relative_to(noise_dir).with_suffix("").as_posix()
                    raw = json.loads(p.read_text(encoding="utf-8"))
                    self.noises[f"{ns}:{rel}"] = self._parse_noise(f"{ns}:{rel}", raw, is_vanilla=False)

            ns_settings_dir = wg / "noise_settings"
            if ns_settings_dir.is_dir():
                for p in sorted(ns_settings_dir.rglob("*.json")):
                    rel = p.relative_to(ns_settings_dir).with_suffix("").as_posix()
                    self.noise_settings[f"{ns}:{rel}"] = json.loads(p.read_text(encoding="utf-8"))

    @staticmethod
    def _parse_noise(noise_id: str, raw: dict[str, Any], is_vanilla: bool) -> NoiseSpec:
        # Supports both MC 26.4 (base_octave/octave_count/base_amplitude/amplitude_modifiers)
        # and legacy (firstOctave/amplitudes).
        if "base_octave" in raw:
            base_octave = int(raw["base_octave"])
            mods = tuple(float(x) for x in raw.get("amplitude_modifiers", ()))
            octave_count = int(raw.get("octave_count", len(mods) if mods else 1))
            if not mods:
                mods = (1.0,) * octave_count
            base_amp = float(raw.get("base_amplitude", 1.0))
        else:
            base_octave = int(raw.get("firstOctave", 0))
            mods = tuple(float(x) for x in raw.get("amplitudes", (1.0,)))
            octave_count = len(mods)
            base_amp = 1.0
        return NoiseSpec(
            id=noise_id,
            base_octave=base_octave,
            octave_count=octave_count,
            base_amplitude=base_amp,
            amplitude_modifiers=mods,
            is_vanilla=is_vanilla,
        )

    def get_df(self, ref: str) -> Any:
        if ref in self.density_functions:
            return self.density_functions[ref]
        if ref in VANILLA_DFS:
            return VANILLA_DFS[ref]
        raise KeyError(f"Unknown density function: {ref}")

    def has_df(self, ref: str) -> bool:
        return ref in self.density_functions or ref in VANILLA_DFS

    def get_noise(self, ref: str) -> NoiseSpec:
        if ref in self.noises:
            return self.noises[ref]
        if ref in VANILLA_NOISES:
            return self._parse_noise(ref, VANILLA_NOISES[ref], is_vanilla=True)
        return NoiseSpec(id=ref, base_octave=0, octave_count=1, base_amplitude=1.0, amplitude_modifiers=(1.0,), is_vanilla=True)


def normalize_type(raw_type: str) -> str:
    return raw_type.split(":", 1)[1] if ":" in raw_type else raw_type
