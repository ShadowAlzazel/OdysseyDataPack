"""Single source of truth for generated OdysseyDataPack JSON definitions.

Synced with MinecraftOdyssey plugin `dev` (Combat Rework / ToolType / ToolMaterial /
WeaponStats / ToolMaker) and OdysseyResourcePack `tools/catalog.py`.

Covers:
  - Weapon item-modifier builders (item_modifier/builder/weapons/<tool>/<mat>_<tool>.json)
  - Weapon part & random-weapon item modifiers (item_modifier/builder/parts/*, random_*, loot/custom_*)
  - Material weapon pool loot tables (loot_table/loot/<mat>_weapon.json)
  - Standard item loot tables (loot_table/item/)
  - Armor loot tables (loot_table/item/)
  - Buckler loot tables (loot_table/item/)
  - Fish loot tables (loot_table/item/)
  - Handcrafted / exotic item loot tables (existence-checked only)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

NAMESPACE = "odyssey"

# Matches CombatStats.BASE_ATTACK_RANGE & CombatStats.PARRY_REDUCTION in plugin
BASE_ATTACK_RANGE = 3.0
PARRY_REDUCTION = 0.5
DEFAULT_HITBOX_ASSIST = 0.3

# Matches ToolComponentHelper.newToolComponent in plugin
CUSTOM_MINING_SPEEDS: dict[str, float] = {
    "iridium": 8.0,
    "titanium": 9.0,
    "anodized_titanium": 9.0,
    "silver": 10.0,
    "mithril": 13.0,
    "crystal_alloy": 13.0,
}

# Matches ToolComponentHelper.getMiningTags in plugin
MINEABLE_TAGS: dict[str, str] = {
    "pickaxe": "#minecraft:mineable/pickaxe",
    "warhammer": "#minecraft:mineable/pickaxe",
    "axe": "#minecraft:mineable/axe",
    "longaxe": "#minecraft:mineable/axe",
    "shovel": "#minecraft:mineable/shovel",
    "hoe": "#minecraft:mineable/hoe",
    "scythe": "#minecraft:mineable/hoe",
}

# Matches ToolMaker.createToolStack speed multipliers in plugin
MATERIAL_SPEED_MULTIPLIERS: dict[str, float] = {
    "iridium": 0.9,
    "titanium": 1.1,
    "anodized_titanium": 1.1,
}

# Matches SmithingMaps.PATTERN_FROM_ITEM & OdysseyResourcePack WEAPON_PART_SETS
WEAPON_PART_SETS: tuple[str, ...] = (
    "crusader",
    "danger",
    "fancy",
    "humble",
    "imperial",
    "marauder",
    "seraph",
    "vandal",
    "voyager",
)


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ToolMaterial:
    name: str
    display_name: str
    attack_damage: float
    item_override_pre: str
    max_durability: Optional[int] = None


@dataclass(frozen=True)
class ToolType:
    name: str
    display_name: str
    base_damage: float
    base_speed: float
    item_override_name: str
    bonus_range: Optional[float] = None
    animation: Optional[tuple[str, int]] = None  # (type, duration) for 26.3+
    damage_class: Optional[str] = None           # "piercing" | "slashing" | "blunt"
    can_parry: bool = False
    can_charge: bool = False
    charge_multiplier: Optional[float] = None
    minimum_charge: Optional[float] = None
    shield_disable_ticks: Optional[int] = None
    hitbox_assist: float = DEFAULT_HITBOX_ASSIST


@dataclass(frozen=True)
class FoodSpec:
    saturation: float
    nutrition: int
    consume_seconds: Optional[float] = None
    can_always_eat: bool = False


@dataclass(frozen=True)
class AttributeMod:
    attribute: str
    amount: float
    slot: str
    key_id: str
    operation: str = "add_value"


@dataclass(frozen=True)
class ItemSpec:
    name: str
    base_item: str
    display_name: Optional[str] = None
    food: Optional[FoodSpec] = None
    attributes: tuple[AttributeMod, ...] = ()
    trim_material: Optional[str] = None
    rarity: Optional[str] = None
    extra_components: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class BucklerSpec:
    material: str
    durability: int
    armor: Optional[float] = None
    toughness: Optional[float] = None
    knockback_resistance: Optional[float] = None
    speed_multiplier: float = 0.5


@dataclass(frozen=True)
class FishSpec:
    slug: str
    base_item: str  # cod | salmon | pufferfish | chicken_spawn_egg
    rarity: str     # common | uncommon | rare | epic
    extra_components: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Weapons / Tools (item_modifier/builder/weapons/<tool>/<mat>_<tool>.json)
# Synced with plugin ToolMaterial.kt, ToolType.kt, WeaponStats.kt, ToolMaker.kt
# ---------------------------------------------------------------------------

TOOL_MATERIALS: dict[str, ToolMaterial] = {
    # Vanilla
    "wooden": ToolMaterial("wooden", "Wooden", 1.0, "wooden"),
    "golden": ToolMaterial("golden", "Golden", 1.5, "golden"),
    "copper": ToolMaterial("copper", "Copper", 2.5, "copper"),
    "stone": ToolMaterial("stone", "Stone", 2.0, "stone"),
    "iron": ToolMaterial("iron", "Iron", 3.0, "iron"),
    "diamond": ToolMaterial("diamond", "Diamond", 4.0, "diamond"),
    "netherite": ToolMaterial("netherite", "Netherite", 5.0, "netherite"),
    # Odyssey
    "silver": ToolMaterial("silver", "Silver", 3.0, "iron", 337),
    "soul_steel": ToolMaterial("soul_steel", "Soul Steel", 4.0, "iron", 666),
    "titanium": ToolMaterial("titanium", "Titanium", 4.0, "iron", 1002),
    "anodized_titanium": ToolMaterial("anodized_titanium", "Anodized Titanium", 4.0, "iron", 1002),
    "iridium": ToolMaterial("iridium", "Iridium", 5.0, "diamond", 3108),
    "mithril": ToolMaterial("mithril", "Mithril", 6.0, "diamond", 1789),
    "crystal_alloy": ToolMaterial("crystal_alloy", "Crystal Alloy", 4.0, "iron", 1123),
}

TOOL_TYPES: dict[str, ToolType] = {
    # Vanilla tools
    "sword": ToolType("sword", "Sword", 3.0, 1.6, "sword"),
    "pickaxe": ToolType("pickaxe", "Pickaxe", 1.0, 1.2, "pickaxe"),
    "axe": ToolType("axe", "Axe", 5.0, 1.0, "axe"),
    "shovel": ToolType("shovel", "Shovel", 1.5, 1.0, "shovel"),
    "hoe": ToolType("hoe", "Hoe", 0.0, 1.6, "hoe"),
    "spear": ToolType(
        "spear", "Spear", 0.0, 1.0, "spear",
        animation=("stab", 12), damage_class="piercing",
    ),
    # Sword-type weapons
    "cutlass": ToolType(
        "cutlass", "Cutlass", 2.5, 2.1, "sword",
        animation=("whack", 10), damage_class="slashing",
    ),
    "katana": ToolType(
        "katana", "Katana", 3.0, 1.7, "sword",
        bonus_range=0.2, animation=("whack", 11), damage_class="slashing",
        can_parry=True, hitbox_assist=0.35,
    ),
    "longsword": ToolType(
        "longsword", "Longsword", 4.0, 1.5, "sword",
        bonus_range=0.3, animation=("whack", 13), damage_class="slashing",
        can_parry=True, hitbox_assist=0.35,
    ),
    "rapier": ToolType(
        "rapier", "Rapier", 1.5, 3.5, "sword",
        animation=("stab", 8), damage_class="piercing", can_parry=True,
    ),
    "saber": ToolType(
        "saber", "Saber", 3.0, 1.8, "sword",
        animation=("whack", 10), damage_class="slashing", can_parry=True,
    ),
    # Small sword weapons
    "chakram": ToolType(
        "chakram", "Chakram", 1.5, 2.5, "sword",
        bonus_range=-0.3, animation=("whack", 8), damage_class="slashing",
    ),
    "dagger": ToolType(
        "dagger", "Dagger", 1.0, 3.0, "sword",
        bonus_range=-0.3, animation=("stab", 8), damage_class="piercing",
        can_parry=True,
    ),
    "kunai": ToolType(
        "kunai", "Kunai", 1.0, 2.5, "sword",
        animation=("stab", 8), damage_class="piercing",
    ),
    "sickle": ToolType(
        "sickle", "Sickle", 1.5, 2.7, "sword",
        bonus_range=-0.2, animation=("whack", 8), damage_class="slashing",
        can_parry=True, shield_disable_ticks=40, hitbox_assist=0.45,
    ),
    # Heavy sword weapons
    "claymore": ToolType(
        "claymore", "Claymore", 6.5, 1.1, "sword",
        bonus_range=0.5, animation=("stab", 16), damage_class="slashing",
        can_parry=True, minimum_charge=0.3, hitbox_assist=0.4,
    ),
    "kriegsmesser": ToolType(
        "kriegsmesser", "Kriegsmesser", 6.0, 1.3, "sword",
        bonus_range=0.5, animation=("whack", 14), damage_class="slashing",
        can_parry=True, minimum_charge=0.3, hitbox_assist=0.4,
    ),
    "zweihander": ToolType(
        "zweihander", "Zweihander", 7.0, 0.8, "sword",
        bonus_range=1.0, animation=("whack", 16), damage_class="slashing",
        can_parry=True, minimum_charge=0.3, hitbox_assist=0.45,
    ),
    # Polearm weapons
    "halberd": ToolType(
        "halberd", "Halberd", 4.0, 0.8, "spear",
        bonus_range=2.0, animation=("stab", 18), damage_class="piercing",
        minimum_charge=0.5, shield_disable_ticks=60,
    ),
    "pike": ToolType(
        "pike", "Pike", 6.0, 0.6, "spear",
        bonus_range=3.0, animation=("stab", 18), damage_class="piercing",
        can_charge=True, charge_multiplier=1.5, minimum_charge=0.5,
        hitbox_assist=0.35,
    ),
    "poleaxe": ToolType(
        "poleaxe", "Poleaxe", 4.0, 1.1, "axe",
        bonus_range=1.0, animation=("stab", 14), damage_class="piercing",
        can_parry=True, shield_disable_ticks=80,
    ),
    "glaive": ToolType(
        "glaive", "Glaive", 4.0, 1.2, "axe",
        bonus_range=1.0, animation=("whack", 12), damage_class="slashing",
        shield_disable_ticks=80,
    ),
    # Axe-type weapons
    "double_axe": ToolType(
        "double_axe", "Double Axe", 5.0, 1.0, "axe",
        bonus_range=0.0, damage_class="slashing",
        shield_disable_ticks=100, hitbox_assist=0.35,
    ),
    "longaxe": ToolType(
        "longaxe", "Longaxe", 6.0, 0.9, "axe",
        bonus_range=0.5, animation=("whack", 14), damage_class="slashing",
        minimum_charge=0.5, shield_disable_ticks=100,
    ),
    # Blunt weapons
    "warhammer": ToolType(
        "warhammer", "Warhammer", 4.0, 1.4, "pickaxe",
        damage_class="blunt", shield_disable_ticks=60,
    ),
    # Misc weapons
    "scythe": ToolType(
        "scythe", "Scythe", 3.0, 1.1, "hoe",
        bonus_range=1.0, damage_class="slashing", hitbox_assist=0.7,
    ),
    "battlesaw": ToolType(
        "battlesaw", "Battlesaw", 4.0, 1.0, "axe",
        bonus_range=1.0, damage_class="slashing", hitbox_assist=0.45,
    ),
    # Others
    "shuriken": ToolType(
        "shuriken", "Shuriken", 0.5, 1.0, "iron_nugget",
        damage_class="slashing",
    ),
}

# Odyssey melee weapon groups for random item_modifier pools & loot_table/loot/<mat>_weapon.json
ODYSSEY_SWORD_WEAPONS: tuple[str, ...] = (
    "katana",
    "claymore",
    "dagger",
    "rapier",
    "cutlass",
    "saber",
    "sickle",
    "chakram",
    "kunai",
    "longsword",
    "zweihander",
    "kriegsmesser",
)

ODYSSEY_AXE_WEAPONS: tuple[str, ...] = (
    "longaxe",
    "poleaxe",
    "glaive",
    "double_axe",
    "battlesaw",
)

ODYSSEY_SPEAR_WEAPONS: tuple[str, ...] = (
    "halberd",
    "pike",
)

ODYSSEY_ALL_MELEE_WEAPONS: tuple[str, ...] = (
    *ODYSSEY_SWORD_WEAPONS,
    *ODYSSEY_AXE_WEAPONS,
    *ODYSSEY_SPEAR_WEAPONS,
    "warhammer",
    "scythe",
)

# Materials that get item_modifier/loot/custom_<mat>_{sword,axe,spear}.json
RANDOM_WEAPON_MODIFIER_MATERIALS: tuple[str, ...] = (
    "copper",
    "golden",
    "iron",
    "diamond",
)

# Materials that get reusable loot_table/loot/<mat>_weapon.json
WEAPON_LOOT_TABLE_MATERIALS: tuple[str, ...] = (
    "copper",
    "iron",
    "silver",
    "diamond",
    "titanium",
    "soul_steel",
    "crystal_alloy",
    "iridium",
    "mithril",
)

HIGH_TIER_WEAPON_MATERIALS: frozenset[str] = frozenset({
    "mithril",
    "iridium",
    "crystal_alloy",
})


# ---------------------------------------------------------------------------
# Armor (loot_table/item/<mat>_<piece>.json)
# ---------------------------------------------------------------------------

ARMOR_PIECES: tuple[str, ...] = ("helmet", "chestplate", "leggings", "boots")
ARMOR_MATERIALS: tuple[str, ...] = (
    "silver",
    "soul_steel",
    "titanium",
    "anodized_titanium",
    "iridium",
    "mithril",
    "crystal_alloy",
    "spectreglass",
)

BODY_SLOT_MAP: dict[str, str] = {
    "helmet": "head",
    "chestplate": "chest",
    "leggings": "legs",
    "boots": "feet",
}
PIECE_INDEX: dict[str, int] = {
    "helmet": 0,
    "chestplate": 1,
    "leggings": 2,
    "boots": 3,
}
BASE_ARMOR_DURABILITY: tuple[int, ...] = (165, 240, 225, 195)

ARMOR_VALUES: dict[str, tuple[int, int, int, int]] = {
    "silver": (3, 5, 3, 2),
    "soul_steel": (3, 7, 6, 3),
    "crystal_alloy": (3, 7, 6, 3),
    "titanium": (3, 7, 6, 3),
    "anodized_titanium": (3, 7, 6, 3),
    "iridium": (4, 9, 7, 4),
    "mithril": (3, 8, 6, 3),
    "spectreglass": (1, 4, 3, 1),
}
TOUGHNESS_VALUES: dict[str, tuple[int, int, int, int]] = {
    "silver": (1, 1, 1, 1),
    "soul_steel": (2, 2, 2, 2),
    "crystal_alloy": (1, 2, 2, 1),
    "titanium": (1, 2, 2, 1),
    "anodized_titanium": (1, 2, 2, 1),
    "iridium": (3, 3, 3, 3),
    "mithril": (4, 4, 4, 4),
    "spectreglass": (0, 0, 0, 0),
}
DURABILITY_MULTIPLIERS: dict[str, float] = {
    "copper": 0.7,
    "silver": 0.9,
    "soul_steel": 1.6,
    "crystal_alloy": 1.8,
    "titanium": 1.9,
    "anodized_titanium": 1.9,
    "diamond": 2.2,
    "netherite": 2.47,
    "iridium": 3.7,
    "mithril": 2.3,
    "spectreglass": 0.5,
}
ARMOR_EQUIP_SOUNDS: dict[str, str] = {
    "spectreglass": "block.glass.place",
}
# Components on every piece of a set. mob_visibility multiplies per worn piece: 0.5623^4 = 10% for a full set, and the game never goes below 2 blocks.
ARMOR_EXTRA_COMPONENTS: dict[str, dict[str, Any]] = {
    "spectreglass": {
        "minecraft:mob_visibility": {
            "targeting_entity_types": f"#{NAMESPACE}:fooled_by_spectreglass",
            "visibility": 0.5623,
        },
    },
}


# ---------------------------------------------------------------------------
# Bucklers (loot_table/item/<mat>_buckler.json)
# ---------------------------------------------------------------------------

BUCKLERS: tuple[BucklerSpec, ...] = (
    BucklerSpec("wooden", 94),
    BucklerSpec("golden", 113, armor=1.0),
    BucklerSpec("copper", 168, armor=1.0),
    BucklerSpec("silver", 216, armor=1.0),
    BucklerSpec("iron", 240, armor=1.0),
    BucklerSpec("soul_steel", 384, armor=1.0),
    BucklerSpec("crystal_alloy", 432, armor=1.0),
    BucklerSpec("titanium", 456, armor=1.0, speed_multiplier=0.75),
    BucklerSpec("anodized_titanium", 456, armor=1.0, speed_multiplier=0.75),
    BucklerSpec("diamond", 528, armor=1.0, toughness=1.0),
    BucklerSpec("mithril", 552, armor=1.0, toughness=2.0),
    BucklerSpec("netherite", 593, armor=1.0, toughness=1.0, knockback_resistance=0.1),
    BucklerSpec("iridium", 888, armor=2.0, toughness=1.0),
)


# ---------------------------------------------------------------------------
# Standard Items (loot_table/item/<item>.json)
# ---------------------------------------------------------------------------

ITEMS: tuple[ItemSpec, ...] = (
    # Ingredients & Materials
    ItemSpec("arcane_book", "book"),
    ItemSpec("arcane_pen", "bundle"),
    ItemSpec("arcane_stylus", "bundle"),
    ItemSpec("anodized_titanium_ingot", "iron_ingot", trim_material="anodized_titanium"),
    ItemSpec("coagulated_blood", "rotten_flesh"),
    ItemSpec("ectoplasm", "rotten_flesh"),
    ItemSpec("soul_quartz", "quartz", trim_material="soul_quartz"),
    ItemSpec("heated_titanium_ingot", "iron_ingot"),
    ItemSpec("iridium_ingot", "iron_ingot", trim_material="iridium"),
    ItemSpec("iridium_nugget", "iron_nugget"),
    ItemSpec("blank_tome", "book"),
    ItemSpec("alexandrite", "emerald", trim_material="alexandrite"),
    ItemSpec("jade", "emerald", trim_material="jade"),
    ItemSpec("jovianite", "emerald", trim_material="jovianite"),
    ItemSpec("kunzite", "emerald", trim_material="kunzite"),
    ItemSpec("mithril_ingot", "iron_ingot", trim_material="mithril"),
    ItemSpec("neptunian", "emerald", trim_material="neptunian"),
    ItemSpec("ruby", "emerald", trim_material="ruby"),
    ItemSpec("silver_ingot", "iron_ingot", trim_material="silver"),
    ItemSpec("silver_nugget", "iron_nugget"),
    ItemSpec("soul_steel_ingot", "iron_ingot", trim_material="soul_steel"),
    ItemSpec("titanium_ingot", "iron_ingot", trim_material="titanium"),
    ItemSpec("shadow_trial_key", "trial_key"),
    ItemSpec("crystal_alloy_ingot", "iron_ingot", trim_material="crystal_alloy"),
    ItemSpec("spectreglass", "iron_ingot"),
    ItemSpec("cinnabar_shard", "gunpowder"),
    ItemSpec("crystalline_compost", "sugar"),
    ItemSpec("sulfur_powder", "paper"),
    ItemSpec("warden_entrails", "rotten_flesh"),
    ItemSpec("fish_bones", "bone"),
    ItemSpec("ominous_eye", "paper"),
    ItemSpec("prismatic_name_tag", "name_tag"),
    # Smithing Templates
    ItemSpec("imperial_armor_trim_smithing_template", "paper"),
    ItemSpec("voyager_armor_trim_smithing_template", "paper"),
    ItemSpec("leaf_armor_trim_smithing_template", "paper"),
    ItemSpec("danger_armor_trim_smithing_template", "paper"),
    ItemSpec("ring_armor_trim_smithing_template", "paper"),
    ItemSpec("cross_weapon_trim_smithing_template", "paper"),
    ItemSpec("spine_weapon_trim_smithing_template", "paper"),
    ItemSpec("wings_weapon_trim_smithing_template", "paper"),
    ItemSpec("trace_weapon_trim_smithing_template", "paper"),
    ItemSpec("jewel_weapon_trim_smithing_template", "paper"),
    ItemSpec("mithril_upgrade_template", "paper"),
    ItemSpec("soul_steel_upgrade_template", "paper"),
    ItemSpec("titanium_upgrade_template", "paper"),
    ItemSpec("iridium_upgrade_template", "paper"),
    ItemSpec("crystal_alloy_upgrade_template", "paper"),
    # Enchanting Tomes
    ItemSpec("tome_of_discharge", "enchanted_book"),
    ItemSpec("tome_of_expenditure", "enchanted_book"),
    ItemSpec("tome_of_extraction", "enchanted_book"),
    ItemSpec("tome_of_imitation", "enchanted_book"),
    ItemSpec("tome_of_promotion", "enchanted_book"),
    ItemSpec("tome_of_avarice", "enchanted_book"),
    ItemSpec("tome_of_harmony", "enchanted_book"),
    ItemSpec("tome_of_replication", "enchanted_book"),
    # Tool Parts & Patterns
    ItemSpec("blade_part_upgrade_template", "gold_ingot"),
    ItemSpec("handle_part_upgrade_template", "gold_ingot"),
    ItemSpec("pommel_part_upgrade_template", "gold_ingot"),
    ItemSpec("hilt_part_upgrade_template", "gold_ingot"),
    ItemSpec("empty_part_upgrade_template", "gold_ingot"),
    ItemSpec("voyager_part_pattern", "paper"),
    ItemSpec("danger_part_pattern", "paper"),
    ItemSpec("seraph_part_pattern", "paper"),
    ItemSpec("marauder_part_pattern", "paper"),
    ItemSpec("crusader_part_pattern", "paper"),
    ItemSpec("vandal_part_pattern", "paper"),
    ItemSpec("imperial_part_pattern", "paper"),
    ItemSpec("fancy_part_pattern", "paper"),
    ItemSpec("humble_part_pattern", "paper"),
    ItemSpec("empty_part_pattern", "paper"),
    ItemSpec("mastercrafted_tool_template", "paper"),
    # Glyphic
    ItemSpec("glazed_orb", "brick"),
    ItemSpec("glazed_rods", "brick"),
    ItemSpec("glazed_key", "brick"),
    ItemSpec("glazed_skull", "brick"),
    ItemSpec("glazed_dowel", "brick"),
    ItemSpec("glazed_totem", "brick"),
    ItemSpec("clay_orb", "clay_ball"),
    ItemSpec("clay_rods", "clay_ball"),
    ItemSpec("clay_key", "clay_ball"),
    ItemSpec("clay_skull", "clay_ball"),
    ItemSpec("clay_dowel", "clay_ball"),
    ItemSpec("clay_totem", "clay_ball"),
    # Glyphsherds
    ItemSpec("assault_glyphsherd", "brick", attributes=(AttributeMod("attack_damage", 1, "mainhand", "glyph.slot"),)),
    ItemSpec("guard_glyphsherd", "brick", attributes=(AttributeMod("armor", 1, "armor", "glyph.slot"),)),
    ItemSpec("finesse_glyphsherd", "brick", attributes=(AttributeMod("attack_speed", 0.2, "armor", "glyph.slot"),)),
    ItemSpec("swift_glyphsherd", "brick", attributes=(AttributeMod("movement_speed", 0.02, "armor", "glyph.slot"),)),
    ItemSpec("vitality_glyphsherd", "brick", attributes=(AttributeMod("max_health", 2.0, "armor", "glyph.slot"),)),
    ItemSpec("steadfast_glyphsherd", "brick", attributes=(AttributeMod("knockback_resistance", 0.2, "armor", "glyph.slot"),)),
    ItemSpec("force_glyphsherd", "brick", attributes=(AttributeMod("attack_knockback", 0.5, "mainhand", "glyph.slot"),)),
    ItemSpec("break_glyphsherd", "brick", attributes=(AttributeMod("block_break_speed", 0.5, "mainhand", "glyph.slot"),)),
    ItemSpec("grasp_glyphsherd", "brick", attributes=(AttributeMod("block_interaction_range", 1.0, "mainhand", "glyph.slot"),)),
    ItemSpec("jump_glyphsherd", "brick", attributes=(AttributeMod("jump_strength", 0.3, "armor", "glyph.slot"),)),
    ItemSpec("gravity_glyphsherd", "brick", attributes=(AttributeMod("gravity", -0.01, "armor", "glyph.slot"),)),
    ItemSpec("range_glyphsherd", "brick", attributes=(AttributeMod("entity_interaction_range", 0.5, "mainhand", "glyph.slot"),)),
    ItemSpec("size_glyphsherd", "brick", attributes=(AttributeMod("scale", 0.25, "armor", "glyph.slot"),)),
    # Food
    ItemSpec("bacon", "cooked_porkchop", food=FoodSpec(8.0, 3, 1.2)),
    ItemSpec("berry_tart", "cookie", food=FoodSpec(5.5, 3, 1.6)),
    ItemSpec("green_apple", "apple", food=FoodSpec(5.5, 3, 1.6)),
    ItemSpec("coffee", "cookie", food=FoodSpec(4.0, 2, 0.8)),
    ItemSpec("crystal_candy", "cookie", food=FoodSpec(5.0, 2, 0.8)),
    ItemSpec("fruit_bowl", "apple", food=FoodSpec(12.0, 9, 2.0)),
    ItemSpec("chocolate_mochi", "cookie", food=FoodSpec(5.5, 3, 0.8)),
    ItemSpec("fish_n_chips", "cooked_cod", food=FoodSpec(13.0, 8, 1.6)),
    ItemSpec("french_toast", "apple", food=FoodSpec(7.0, 6, 1.2)),
    ItemSpec("earl_lily_boba_tea", "cookie", food=FoodSpec(5.0, 2, 0.8)),
    ItemSpec("spider_eye_boba", "spider_eye", food=FoodSpec(3.0, 1, 0.8)),
    ItemSpec("salmon_roll", "cooked_salmon", food=FoodSpec(6.0, 4, 1.2)),
    ItemSpec("salmon_nigiri", "salmon", food=FoodSpec(6.0, 4, 1.2)),
    ItemSpec("brisket", "beef", food=FoodSpec(2.0, 1, 0.8)),
    ItemSpec("cooked_brisket", "cooked_beef", food=FoodSpec(5.0, 3, 0.8)),
    ItemSpec("shoyu_ramen", "cooked_chicken", food=FoodSpec(12.0, 9, 2.0)),
    ItemSpec("tonkotsu_ramen", "cooked_porkchop", food=FoodSpec(14.0, 10, 2.0)),
    ItemSpec("tonkatsu", "cooked_porkchop", food=FoodSpec(12.0, 10, 2.0)),
    ItemSpec("steak_and_eggs", "cooked_beef", display_name="Steak and Eggs", food=FoodSpec(14.0, 14, 2.0)),
    ItemSpec("thai_tulip_boba_tea", "cookie", food=FoodSpec(5.0, 2, 0.8)),
    ItemSpec("matcha_melon_boba_tea", "cookie", food=FoodSpec(5.0, 2, 0.8)),
    ItemSpec("oolong_orchid_boba_tea", "cookie", food=FoodSpec(5.0, 2, 0.8)),
    ItemSpec("allium_jade_boba_tea", "cookie", food=FoodSpec(5.0, 2, 0.8)),
    ItemSpec("cornflower_ceylon_boba_tea", "cookie", food=FoodSpec(5.0, 2, 0.8)),
    ItemSpec("irradiated_fruit", "apple", food=FoodSpec(4.0, 4, 2.0, can_always_eat=True), rarity="uncommon"),
    # Misc
    ItemSpec("explosive_arrow", "arrow"),
    ItemSpec("totem_of_vexing", "arrow"),
    ItemSpec("sculk_heart", "rotten_flesh"),
    ItemSpec("sculk_pointer", "arrow"),
    ItemSpec("soul_spice", "arrow"),
    ItemSpec("soul_omamori", "arrow"),
)


# ---------------------------------------------------------------------------
# Fish (loot_table/item/<slug>.json)
# ---------------------------------------------------------------------------

FISH: tuple[FishSpec, ...] = (
    FishSpec("alaska_blackfish", "cod", "common"),
    FishSpec("anchovy", "cod", "common"),
    FishSpec("arapaima", "salmon", "epic"),
    FishSpec("armoured_catfish", "salmon", "rare"),
    FishSpec("axolotl", "chicken_spawn_egg", "common", {"minecraft:entity_data": {"id": "minecraft:axolotl"}}),
    FishSpec("bass", "salmon", "epic"),
    FishSpec("black_seabass", "salmon", "uncommon"),
    FishSpec("blind_cave_fish", "cod", "common"),
    FishSpec("blind_minnow", "cod", "common"),
    FishSpec("bluegill", "cod", "common"),
    FishSpec("bujurqui", "cod", "common"),
    FishSpec("carp", "salmon", "uncommon"),
    FishSpec("catfish", "salmon", "rare"),
    FishSpec("crappie", "cod", "common"),
    FishSpec("echo_fish", "cod", "uncommon"),
    FishSpec("european_eel", "salmon", "epic"),
    FishSpec("flounder", "salmon", "rare"),
    FishSpec("flying_fish", "cod", "uncommon"),
    FishSpec("freshwater_pufferfish", "pufferfish", "common"),
    FishSpec("gar", "salmon", "rare"),
    FishSpec("guppy", "cod", "common"),
    FishSpec("gurnard", "cod", "uncommon"),
    FishSpec("herring", "cod", "uncommon"),
    FishSpec("humpback_whitefish", "cod", "common"),
    FishSpec("lamprey", "cod", "uncommon"),
    FishSpec("mahi_mahi", "salmon", "uncommon"),
    FishSpec("mediterranean_killifish", "cod", "common"),
    FishSpec("monkfish", "salmon", "rare"),
    FishSpec("muskellunge", "salmon", "epic"),
    FishSpec("northern_pike", "salmon", "rare"),
    FishSpec("oarfish", "salmon", "epic"),
    FishSpec("opah", "salmon", "epic"),
    FishSpec("painted_moray", "salmon", "rare"),
    FishSpec("pale_fish", "cod", "uncommon"),
    FishSpec("piranha", "cod", "uncommon"),
    FishSpec("rainbow_wrasse", "cod", "common"),
    FishSpec("shad", "cod", "common"),
    FishSpec("siberian_sturgeon", "salmon", "epic"),
    FishSpec("skate", "salmon", "epic"),
    FishSpec("spoonhead_sculpin", "cod", "uncommon"),
    FishSpec("striped_perch", "cod", "common"),
    FishSpec("sturgeon", "salmon", "rare"),
    FishSpec("swordfish", "salmon", "epic"),
    FishSpec("tunisian_barb", "salmon", "rare"),
    FishSpec("walleye", "salmon", "uncommon"),
    FishSpec("wolffish", "salmon", "rare"),
)


# ---------------------------------------------------------------------------
# Handcrafted / Exotic item loot tables (existence-checked, never overwritten)
# ---------------------------------------------------------------------------

HANDCRAFTED_ITEMS: tuple[str, ...] = (
    # Exotics
    "abzu_blade",
    "blade_broken_by_storms",
    "elucidator",
    "excalibur",
    "firewood_staff",
    "flaming_wolf_spear",
    "frost_fang",
    "knight_breaker",
    "laplace_spear",
    "shogun_lightning",
    "shogun_pulse",
    # Pet food (custom lore)
    "dog_milk_bone",
    "dog_sizzle_crisp",
    "dog_spinach",
    # Guides with shared item models
    "cauldron_codex",
    # Custom equipment & tools
    "spectreglass_chisel",
    "alchemical_bolter",
    "alchemical_diffuser",
    "alchemical_driver",
    "arcane_blade",
    "arcane_pointy_hat",
    "arcane_scepter",
    "arcane_wand",
    "arcane_witch_hat",
    "auto_crossbow",
    "builders_gauntlet",
    "chain_hook",
    "compact_crossbow",
    "crystal_alloy_trimmers",
    "scroll",
    "spell_scroll",
    "tinkered_bow",
    "tinkered_musket",
    "void_linked_kunai",
    "warping_wand",
)


# ---------------------------------------------------------------------------
# Enchantment scaffold categories (for tools/generate.py --scaffold-enchantment)
# ---------------------------------------------------------------------------

ENCHANTMENT_CATEGORIES: dict[str, tuple[str, list[str]]] = {
    "melee": ("#odyssey:enchantable/melee", ["mainhand"]),
    "armor": ("#minecraft:enchantable/armor", ["armor"]),
    "ranged": ("#odyssey:enchantable/ranged", ["mainhand"]),
    "other": ("#minecraft:enchantable/durability", ["mainhand"]),
    "misc": ("#minecraft:enchantable/durability", ["any"]),
}
