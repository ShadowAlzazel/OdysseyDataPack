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
    BODY_SLOT_MAP,
    BUCKLERS,
    DURABILITY_MULTIPLIERS,
    FISH,
    ITEMS,
    NAMESPACE,
    PIECE_INDEX,
    TOOL_MATERIALS,
    TOOL_TYPES,
    TOUGHNESS_VALUES,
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


# ---------------------------------------------------------------------------
# 1. Weapon item-modifier builders (26.3+ minecraft:sequence format)
# ---------------------------------------------------------------------------

def build_weapon_modifier(mat: ToolMaterial, tool: ToolType) -> dict[str, Any]:
    item_name = f"{mat.name}_{tool.name}"
    display_name = f"{mat.display_name} {tool.display_name}"
    final_damage = mat.attack_damage + tool.base_damage
    entity_range = tool.bonus_range if tool.bonus_range is not None else 0.0

    components: dict[str, Any] = {
        "minecraft:item_model": f"{NAMESPACE}:{item_name}",
        "minecraft:item_name": item_name,
    }
    if tool.animation is not None:
        anim_type, anim_duration = tool.animation
        components["minecraft:attack_animation"] = {
            "type": anim_type,
            "duration": anim_duration,
        }
        components["minecraft:interact_animation"] = {
            "type": anim_type,
            "duration": anim_duration,
        }
    if mat.max_durability is not None:
        components["minecraft:max_damage"] = mat.max_durability

    return {
        "type": "minecraft:sequence",
        "functions": [
            {
                "type": "minecraft:set_components",
                "components": components,
            },
            _set_name_mod(display_name),
            {
                "type": "minecraft:set_attributes",
                "modifiers": [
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
                        "amount": tool.base_speed,
                        "slot": "mainhand",
                        "operation": "add_value",
                    },
                    {
                        "id": f"{NAMESPACE}:item.base_entity_range",
                        "attribute": "minecraft:entity_interaction_range",
                        "amount": entity_range,
                        "slot": "mainhand",
                        "operation": "add_value",
                    },
                ],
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
# 2. Standard items (loot_table/item/<item>.json)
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
# 3. Armor (loot_table/item/<mat>_<piece>.json)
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
# 4. Bucklers (loot_table/item/<mat>_buckler.json)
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
# 5. Fish (loot_table/item/<slug>.json)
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
# 6. Scaffolds (on-demand helpers)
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
    "items": build_items,
    "armor": build_armor,
    "bucklers": build_bucklers,
    "fish": build_fish,
}
