"""Pure 26.4 JSON builders for OdysseyDataPack.

Each target function returns a dict mapping relative paths (under
`OdysseyDataPack/data/odyssey/`) to JSON-serializable dicts.
"""

from __future__ import annotations

from typing import Any

from catalog import (
    ARMOR_EQUIP_SOUNDS,
    ARMOR_EXTRA_COMPONENTS,
    ARMOR_MATERIALS,
    ARMOR_PIECES,
    ARMOR_VALUES,
    BASE_ARMOR_DURABILITY,
    BASE_ATTACK_RANGE,
    BODY_SLOT_MAP,
    BUCKLERS,
    CUSTOM_MINING_SPEEDS,
    DURABILITY_MULTIPLIERS,
    FISH,
    HIGH_TIER_WEAPON_MATERIALS,
    ITEMS,
    MATERIAL_SPEED_MULTIPLIERS,
    MINEABLE_TAGS,
    NAMESPACE,
    ODYSSEY_ALL_MELEE_WEAPONS,
    ODYSSEY_AXE_WEAPONS,
    ODYSSEY_SPEAR_WEAPONS,
    ODYSSEY_SWORD_WEAPONS,
    PARRY_REDUCTION,
    PIECE_INDEX,
    RANDOM_WEAPON_MODIFIER_MATERIALS,
    TOOL_MATERIALS,
    TOOL_TYPES,
    TOUGHNESS_VALUES,
    WEAPON_LOOT_TABLE_MATERIALS,
    WEAPON_PART_SETS,
    AttributeMod,
    BucklerSpec,
    FishSpec,
    ItemSpec,
    ToolMaterial,
    ToolType,
)


def _title_from_slug(slug: str) -> str:
    return slug.replace("_", " ").title()


def _item_loot_table(base_item: str, modifiers: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "chest",
        "pools": [
            {
                "bonus_rolls": 0.0,
                "entries": [
                    {
                        "type": "minecraft:item",
                        "name": f"minecraft:{base_item}",
                        "modifier": modifiers,
                        "weight": 1,
                    }
                ],
                "rolls": 1,
            }
        ],
    }


def _set_name_mod(display_name: str) -> dict[str, Any]:
    return {
        "type": "minecraft:set_name",
        "entity": "this",
        "name": {
            "text": display_name,
            "bold": False,
            "italic": False,
        },
    }


def _attr_mod_dict(mod: AttributeMod) -> dict[str, Any]:
    return {
        "attribute": f"minecraft:{mod.attribute}",
        "operation": mod.operation,
        "amount": mod.amount,
        "id": f"{NAMESPACE}:{mod.key_id}",
        "slot": mod.slot,
    }


def _round_stat(value: float) -> float:
    return round(value, 4)


# ---------------------------------------------------------------------------
# 1. Weapon item-modifier builders (26.4 format, synced with plugin ToolMaker.kt)
# ---------------------------------------------------------------------------

def build_weapon_modifier(mat: ToolMaterial, tool: ToolType) -> dict[str, Any]:
    item_name = f"{mat.name}_{tool.name}"
    display_name = f"{mat.display_name} {tool.display_name}"
    final_damage = _round_stat(mat.attack_damage + tool.base_damage)
    speed_mult = MATERIAL_SPEED_MULTIPLIERS.get(mat.name, 1.0)
    final_speed = _round_stat(tool.base_speed * speed_mult)

    components: dict[str, Any] = {
        "minecraft:item_model": f"{NAMESPACE}:{item_name}",
        "minecraft:item_name": item_name,
    }

    # Shurikens are crafted in stacks and cannot be both stackable and damageable.
    if mat.max_durability is not None and tool.name != "shuriken":
        components["minecraft:max_damage"] = mat.max_durability

    # Mining tool component for Odyssey materials on real mining tools
    mineable_tag = MINEABLE_TAGS.get(tool.name)
    if mineable_tag is not None:
        mining_speed = CUSTOM_MINING_SPEEDS.get(mat.name)
        if mining_speed is not None:
            components["minecraft:tool"] = {
                "damage_per_block": 1,
                "rules": [
                    {
                        "blocks": mineable_tag,
                        "speed": mining_speed,
                        "correct_for_drops": True,
                    }
                ],
            }

    # Weapon component (shield disable & 1-damage melee durability)
    if tool.shield_disable_ticks is not None:
        components["minecraft:weapon"] = {
            "item_damage_per_attack": 1,
            "disable_blocking_for_seconds": _round_stat(tool.shield_disable_ticks / 20.0),
        }
    elif mineable_tag is None and tool.item_override_name == "spear":
        components["minecraft:weapon"] = {
            "item_damage_per_attack": 1,
        }

    # Damage type & piercing weapon component
    if tool.damage_class == "piercing":
        components["minecraft:damage_type"] = "minecraft:spear"
        components["minecraft:piercing_weapon"] = {"deals_knockback": True}
    elif tool.damage_class == "blunt":
        components["minecraft:damage_type"] = "minecraft:mace_smash"
    else:
        components["minecraft:damage_type"] = "minecraft:player_attack"

    # Swing animations (26.3+)
    if tool.animation is not None:
        anim_type, anim_duration = tool.animation
        anim_obj = {"type": anim_type, "duration": anim_duration}
        components["minecraft:attack_animation"] = anim_obj
        components["minecraft:interact_animation"] = dict(anim_obj)

    # Custom attack range & hitbox assist
    if tool.bonus_range is not None:
        components["minecraft:attack_range"] = {
            "hitbox_margin": tool.hitbox_assist,
            "min_reach": 0.0,
            "max_reach": _round_stat(BASE_ATTACK_RANGE + tool.bonus_range),
            "mob_factor": 0.85,
        }

    # Kinetic weapon (spear-base removal on halberd, charge on pike, rev on battlesaw)
    if tool.name == "battlesaw":
        components["minecraft:kinetic_weapon"] = {
            "delay_ticks": 16,
            "damage_conditions": {
                "max_duration_ticks": 200,
                "min_speed": 0.0,
                "min_relative_speed": 0.0,
            },
            "knockback_conditions": {
                "max_duration_ticks": 60,
                "min_speed": 0.0,
                "min_relative_speed": 0.0,
            },
        }
        components["minecraft:use_effects"] = {
            "can_sprint": True,
            "speed_multiplier": 0.6,
        }
    elif tool.can_charge:
        kinetic: dict[str, Any] = {
            "delay_ticks": 10,
            "damage_conditions": {
                "max_duration_ticks": 100,
                "min_speed": 0.0,
                "min_relative_speed": 0.0,
            },
            "knockback_conditions": {
                "max_duration_ticks": 60,
                "min_speed": 0.0,
                "min_relative_speed": 0.0,
            },
        }
        if tool.charge_multiplier is not None:
            kinetic["damage_multiplier"] = tool.charge_multiplier
        components["minecraft:kinetic_weapon"] = kinetic
    elif tool.item_override_name == "spear" and tool.name != "spear":
        components["!minecraft:kinetic_weapon"] = {}

    # Parry via blocks_attacks
    if tool.can_parry:
        components["minecraft:blocks_attacks"] = {
            "disable_cooldown_scale": 1.0,
            "damage_reductions": [
                {
                    "type": f"#{NAMESPACE}:can_be_parried",
                    "base": 0.0,
                    "factor": PARRY_REDUCTION,
                }
            ],
            "block_sound": "minecraft:block.anvil.place",
        }

    # Minimum attack charge
    if tool.minimum_charge is not None:
        components["minecraft:minimum_attack_charge"] = tool.minimum_charge

    # Attributes
    attr_mods: list[dict[str, Any]] = [
        {
            "id": f"{NAMESPACE}:item.base_attack_damage",
            "attribute": "minecraft:attack_damage",
            "amount": final_damage,
            "slot": "mainhand",
            "operation": "add_value",
        },
        {
            "id": f"{NAMESPACE}:item.reset_attack_speed",
            "attribute": "minecraft:attack_speed",
            "amount": -4.0,
            "slot": "mainhand",
            "operation": "add_value",
        },
        {
            "id": f"{NAMESPACE}:item.base_attack_speed",
            "attribute": "minecraft:attack_speed",
            "amount": final_speed,
            "slot": "mainhand",
            "operation": "add_value",
        },
    ]
    if tool.bonus_range is not None:
        attr_mods.append(
            {
                "id": f"{NAMESPACE}:item.base_entity_range",
                "attribute": "minecraft:entity_interaction_range",
                "amount": tool.bonus_range,
                "slot": "mainhand",
                "operation": "add_value",
            }
        )

    return {
        "type": "minecraft:sequence",
        "functions": [
            {
                "type": "minecraft:set_components",
                "components": components,
            },
            {
                "type": "minecraft:set_custom_data",
                "tag": {
                    "PublicBukkitValues": {
                        f"{NAMESPACE}:item": item_name,
                        f"{NAMESPACE}:odyssey.weapon_type": tool.name,
                        f"{NAMESPACE}:odyssey.material_type": mat.name,
                    }
                },
            },
            _set_name_mod(display_name),
            {
                "type": "minecraft:set_attributes",
                "modifiers": attr_mods,
                "replace": True,
            },
        ],
    }


def build_weapons() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for mat_key, mat in TOOL_MATERIALS.items():
        for tool_key, tool in TOOL_TYPES.items():
            rel = f"item_modifier/builder/weapons/{tool_key}/{mat_key}_{tool_key}.json"
            out[rel] = build_weapon_modifier(mat, tool)
    return out


# ---------------------------------------------------------------------------
# 2. Weapon part & random-weapon item modifiers (exact 1/k reservoir sampling)
# ---------------------------------------------------------------------------

def _uniform_part_sequence(slot_name: str, offset: int) -> dict[str, Any]:
    """Build an exact uniform 1/N selection via reservoir sampling (p_k = 1/k)."""
    functions: list[dict[str, Any]] = []
    for k, pattern in enumerate(WEAPON_PART_SETS, start=1):
        entry: dict[str, Any] = {
            "type": "minecraft:set_custom_model_data",
            "strings": {
                "values": [f"{pattern}_{slot_name}"],
                "mode": "replace_section",
                "offset": offset,
                "size": 1,
            },
        }
        if k > 1:
            entry["condition"] = {
                "type": "minecraft:random_chance",
                "chance": round(1.0 / k, 10),
            }
        functions.append(entry)
    return {
        "type": "minecraft:sequence",
        "functions": functions,
    }


def _uniform_modifier_sequence(modifier_ids: list[str]) -> dict[str, Any]:
    """Pick uniformly among modifier_ids with 0% miss rate via p_k = 1/k."""
    functions: list[Any] = []
    for k, mod_id in enumerate(modifier_ids, start=1):
        if k == 1:
            functions.append(mod_id)
        else:
            functions.append(
                {
                    "type": "minecraft:sequence",
                    "functions": [mod_id],
                    "condition": {
                        "type": "minecraft:random_chance",
                        "chance": round(1.0 / k, 10),
                    },
                }
            )
    return {
        "type": "minecraft:sequence",
        "functions": functions,
    }


def build_part_modifiers() -> dict[str, dict[str, Any]]:
    # Index layout matches SmithingMaps.MODEL_DATA_MAP & OdysseyResourcePack:
    # 0=tool_type, 1=blade, 2=handle, 3=hilt, 4=pommel, 5=trim_pattern
    out: dict[str, dict[str, Any]] = {
        "item_modifier/builder/parts/set_default_parts.json": {
            "type": "minecraft:set_custom_model_data",
            "strings": {
                "values": ["type", "blade", "handle", "hilt", "pommel", "no_trim"],
                "mode": "replace_all",
            },
        },
        "item_modifier/builder/parts/random_blade_part.json": _uniform_part_sequence("blade", 1),
        "item_modifier/builder/parts/random_hilt_part.json": _uniform_part_sequence("hilt", 3),
        "item_modifier/builder/parts/random_pommel_part.json": _uniform_part_sequence("pommel", 4),
        "item_modifier/builder/random_parts.json": {
            "type": "minecraft:sequence",
            "functions": [
                f"{NAMESPACE}:builder/parts/set_default_parts",
                {
                    "type": "minecraft:sequence",
                    "functions": [f"{NAMESPACE}:builder/parts/random_blade_part"],
                    "condition": {"type": "minecraft:random_chance", "chance": 0.55},
                },
                {
                    "type": "minecraft:sequence",
                    "functions": [f"{NAMESPACE}:builder/parts/random_hilt_part"],
                    "condition": {"type": "minecraft:random_chance", "chance": 0.55},
                },
                {
                    "type": "minecraft:sequence",
                    "functions": [f"{NAMESPACE}:builder/parts/random_pommel_part"],
                    "condition": {"type": "minecraft:random_chance", "chance": 0.55},
                },
            ],
        },
        "item_modifier/builder/full_random_parts.json": {
            "type": "minecraft:sequence",
            "functions": [
                f"{NAMESPACE}:builder/parts/set_default_parts",
                f"{NAMESPACE}:builder/parts/random_blade_part",
                f"{NAMESPACE}:builder/parts/random_hilt_part",
                f"{NAMESPACE}:builder/parts/random_pommel_part",
            ],
        },
        "item_modifier/loot/set_new_custom_parts.json": {
            "type": "minecraft:sequence",
            "functions": [f"{NAMESPACE}:builder/random_parts"],
        },
        "item_modifier/loot/set_full_custom_parts.json": {
            "type": "minecraft:sequence",
            "functions": [f"{NAMESPACE}:builder/full_random_parts"],
        },
    }
    return out


def build_weapon_pools() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    categories: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("sword", ODYSSEY_SWORD_WEAPONS),
        ("axe", ODYSSEY_AXE_WEAPONS),
        ("spear", ODYSSEY_SPEAR_WEAPONS),
    )
    for mat in RANDOM_WEAPON_MODIFIER_MATERIALS:
        for base_cat, weapons in categories:
            mod_ids = [f"{NAMESPACE}:builder/weapons/{w}/{mat}_{w}" for w in weapons]
            out[f"item_modifier/builder/weapons/random_{mat}_{base_cat}.json"] = (
                _uniform_modifier_sequence(mod_ids)
            )
            out[f"item_modifier/loot/custom_{mat}_{base_cat}.json"] = {
                "type": "minecraft:filtered",
                "item_filter": {
                    "items": f"minecraft:{mat}_{base_cat}",
                },
                "on_pass": [f"{NAMESPACE}:builder/weapons/random_{mat}_{base_cat}"],
            }
    return out


def build_gear_loot() -> dict[str, dict[str, Any]]:
    """Generate reusable loot_table/loot/<mat>_weapon.json across all melee weapon classes."""
    out: dict[str, dict[str, Any]] = {}
    for mat_key in WEAPON_LOOT_TABLE_MATERIALS:
        mat = TOOL_MATERIALS[mat_key]
        parts_mod = (
            f"{NAMESPACE}:loot/set_full_custom_parts"
            if mat_key in HIGH_TIER_WEAPON_MATERIALS
            else f"{NAMESPACE}:loot/set_new_custom_parts"
        )
        entries: list[dict[str, Any]] = []
        for weapon_key in ODYSSEY_ALL_MELEE_WEAPONS:
            tool = TOOL_TYPES[weapon_key]
            base_item = f"minecraft:{mat.item_override_pre}_{tool.item_override_name}"
            entries.append(
                {
                    "type": "minecraft:item",
                    "name": base_item,
                    "modifier": [
                        f"{NAMESPACE}:builder/weapons/{weapon_key}/{mat_key}_{weapon_key}",
                        parts_mod,
                    ],
                    "weight": 1,
                }
            )
        out[f"loot_table/loot/{mat_key}_weapon.json"] = {
            "type": "minecraft:chest",
            "random_sequence": f"{NAMESPACE}:loot/{mat_key}_weapon",
            "pools": [
                {
                    "bonus_rolls": 0.0,
                    "rolls": 1,
                    "entries": entries,
                }
            ],
        }
    return out


# ---------------------------------------------------------------------------
# 3. Standard items (loot_table/item/<item>.json)
# ---------------------------------------------------------------------------

def build_item_loot(spec: ItemSpec) -> dict[str, Any]:
    components: dict[str, Any] = {
        "minecraft:item_name": spec.name,
        "minecraft:item_model": f"{NAMESPACE}:{spec.name}",
    }
    if spec.trim_material is not None:
        components["minecraft:provides_trim_material"] = f"{NAMESPACE}:{spec.trim_material}"
    if spec.food is not None:
        if spec.food.consume_seconds is not None:
            components["minecraft:consumable"] = {
                "consume_seconds": float(spec.food.consume_seconds),
            }
        components["minecraft:food"] = {
            "nutrition": int(spec.food.nutrition),
            "saturation": float(spec.food.saturation),
            "can_always_eat": spec.food.can_always_eat,
        }
    if spec.rarity is not None:
        components["minecraft:rarity"] = spec.rarity
    components.update(spec.extra_components)

    display_name = spec.display_name or _title_from_slug(spec.name)
    modifiers: list[dict[str, Any]] = [
        {"type": "minecraft:set_components", "components": components},
        _set_name_mod(display_name),
    ]
    if spec.attributes:
        modifiers.append(
            {
                "type": "minecraft:set_attributes",
                "modifiers": [_attr_mod_dict(m) for m in spec.attributes],
            }
        )
    return _item_loot_table(spec.base_item, modifiers)


def build_items() -> dict[str, dict[str, Any]]:
    return {f"loot_table/item/{spec.name}.json": build_item_loot(spec) for spec in ITEMS}


# ---------------------------------------------------------------------------
# 4. Armor (loot_table/item/<mat>_<piece>.json)
# ---------------------------------------------------------------------------

def build_armor_piece(material: str, piece: str) -> dict[str, Any]:
    item_name = f"{material}_{piece}"
    slot = BODY_SLOT_MAP[piece]
    idx = PIECE_INDEX[piece]
    armor_val = ARMOR_VALUES[material][idx]
    toughness_val = TOUGHNESS_VALUES[material][idx]
    durability = int(BASE_ARMOR_DURABILITY[idx] * DURABILITY_MULTIPLIERS[material])
    key_id = f"item.{piece}"

    components = {
        "minecraft:item_name": item_name,
        "minecraft:item_model": f"{NAMESPACE}:{item_name}",
        "minecraft:equippable": {
            "asset_id": f"{NAMESPACE}:{material}",
            "slot": slot,
            "equip_sound": ARMOR_EQUIP_SOUNDS.get(material, "item.armor.equip_chain"),
        },
        "minecraft:max_damage": durability,
        **ARMOR_EXTRA_COMPONENTS.get(material, {}),
    }
    attributes = [AttributeMod("armor", armor_val, slot, f"{key_id}.armor")]
    if toughness_val:
        attributes.append(AttributeMod("armor_toughness", toughness_val, slot, f"{key_id}.armor_toughness"))
    modifiers = [
        {"type": "minecraft:set_components", "components": components},
        _set_name_mod(_title_from_slug(item_name)),
        {
            "type": "minecraft:set_attributes",
            "modifiers": [_attr_mod_dict(mod) for mod in attributes],
        },
    ]
    return _item_loot_table(f"iron_{piece}", modifiers)


def build_armor() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for mat in ARMOR_MATERIALS:
        for piece in ARMOR_PIECES:
            out[f"loot_table/item/{mat}_{piece}.json"] = build_armor_piece(mat, piece)
    return out


# ---------------------------------------------------------------------------
# 5. Bucklers (loot_table/item/<mat>_buckler.json)
# ---------------------------------------------------------------------------

def build_buckler_item(spec: BucklerSpec) -> dict[str, Any]:
    item_name = f"{spec.material}_buckler"
    components = {
        "minecraft:item_name": item_name,
        "minecraft:item_model": f"{NAMESPACE}:{item_name}",
        "minecraft:max_damage": spec.durability,
        "minecraft:use_effects": {
            "can_sprint": True,
            "speed_multiplier": spec.speed_multiplier,
        },
        "minecraft:blocks_attacks": {
            "disable_cooldown_scale": 1,
            "damage_reductions": [
                {
                    "type": f"#{NAMESPACE}:can_be_buckler_blocked",
                    "base": 1.0,
                    "factor": 0.5,
                }
            ],
            "item_damage": {
                "base": 1.0,
                "factor": 0.5,
                "threshold": 1.0,
            },
            "block_sound": "minecraft:item.shield.block",
        },
    }
    modifiers: list[dict[str, Any]] = [
        {"type": "minecraft:set_components", "components": components},
        _set_name_mod(_title_from_slug(item_name)),
    ]
    attrs: list[AttributeMod] = []
    if spec.armor is not None:
        attrs.append(AttributeMod("armor", spec.armor, "hand", "item.buckler_armor"))
    if spec.toughness is not None:
        attrs.append(AttributeMod("armor_toughness", spec.toughness, "hand", "item.buckler_armor_toughness"))
    if spec.knockback_resistance is not None:
        attrs.append(
            AttributeMod(
                "knockback_resistance",
                spec.knockback_resistance,
                "hand",
                "item.buckler_knockback_resistance",
            )
        )
    if attrs:
        modifiers.append(
            {
                "type": "minecraft:set_attributes",
                "modifiers": [_attr_mod_dict(a) for a in attrs],
            }
        )
    return _item_loot_table("shield", modifiers)


def build_bucklers() -> dict[str, dict[str, Any]]:
    return {f"loot_table/item/{spec.material}_buckler.json": build_buckler_item(spec) for spec in BUCKLERS}


# ---------------------------------------------------------------------------
# 6. Fish (loot_table/item/<slug>.json)
# ---------------------------------------------------------------------------

def build_fish_item(spec: FishSpec) -> dict[str, Any]:
    components: dict[str, Any] = {
        "minecraft:item_name": spec.slug,
        "minecraft:item_model": f"{NAMESPACE}:{spec.slug}",
    }
    components.update(spec.extra_components)
    components["minecraft:rarity"] = spec.rarity

    modifiers = [
        {"type": "minecraft:set_components", "components": components},
        _set_name_mod(_title_from_slug(spec.slug)),
    ]
    return _item_loot_table(spec.base_item, modifiers)


def build_fish() -> dict[str, dict[str, Any]]:
    return {f"loot_table/item/{spec.slug}.json": build_fish_item(spec) for spec in FISH}


# ---------------------------------------------------------------------------
# 7. Scaffolds (on-demand helpers)
# ---------------------------------------------------------------------------

def build_fishing_stub(slug: str, item_table_path: str = "item") -> dict[str, Any]:
    return {
        "type": "minecraft:fishing",
        "pools": [
            {
                "rolls": 1,
                "bonus_rolls": 0,
                "entries": [
                    {
                        "type": "minecraft:loot_table",
                        "value": f"{NAMESPACE}:{item_table_path}/{slug}",
                    }
                ],
            }
        ],
        "random_sequence": "minecraft:gameplay/fishing",
    }


def build_enchantment_template(name: str, supported_items: str, slots: list[str]) -> dict[str, Any]:
    return {
        "anvil_cost": 6,
        "description": {
            "translate": f"enchantment.{NAMESPACE}.{name}",
        },
        "effects": {},
        "max_cost": {
            "base": 40,
            "per_level_above_first": 10,
        },
        "max_level": 3,
        "min_cost": {
            "base": 15,
            "per_level_above_first": 10,
        },
        "slots": slots,
        "supported_items": supported_items,
        "weight": 5,
    }


TARGETS = {
    "weapons": build_weapons,
    "part_modifiers": build_part_modifiers,
    "weapon_pools": build_weapon_pools,
    "gear_loot": build_gear_loot,
    "items": build_items,
    "armor": build_armor,
    "bucklers": build_bucklers,
    "fish": build_fish,
}
