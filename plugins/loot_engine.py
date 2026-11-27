import random
import uuid
from core.base_plugin import BasePlugin

PREFIXES = [
    {"name": "Keen", "atk": 1, "dmg": 0, "ac": 0, "tier": 1},
    {"name": "Sturdy", "atk": 0, "dmg": 0, "ac": 1, "tier": 1},
    {"name": "Flaming", "atk": 1, "dmg": 2, "ac": 0, "tier": 2},
    {"name": "Frostbound", "atk": 1, "dmg": 2, "ac": 1, "tier": 2},
    {"name": "Vampiric", "atk": 2, "dmg": 2, "ac": 0, "tier": 3},
    {"name": "Runed", "atk": 2, "dmg": 1, "ac": 2, "tier": 3},
    {"name": "Abyssal", "atk": 3, "dmg": 4, "ac": 1, "tier": 5},
    {"name": "Celestial", "atk": 3, "dmg": 3, "ac": 3, "tier": 5},
]

SUFFIXES = [
    {"name": "of Might", "atk": 1, "dmg": 1, "ac": 0, "tier": 1},
    {"name": "of Warding", "atk": 0, "dmg": 0, "ac": 1, "tier": 1},
    {"name": "of Precision", "atk": 2, "dmg": 0, "ac": 0, "tier": 2},
    {"name": "of Slaying", "atk": 1, "dmg": 3, "ac": 0, "tier": 3},
    {"name": "of the Titan", "atk": 2, "dmg": 3, "ac": 2, "tier": 4},
    {"name": "of the Void", "atk": 4, "dmg": 4, "ac": 2, "tier": 6},
]

BASE_GEAR = [
    {"base": "Longsword", "type": "weapon", "dmg": "1d8", "value": 40},
    {"base": "Greataxe", "type": "weapon", "dmg": "1d12", "value": 55},
    {"base": "Dagger", "type": "weapon", "dmg": "1d6", "value": 30},
    {"base": "Arcane Staff", "type": "weapon", "dmg": "1d8", "value": 45},
    {"base": "Chainmail", "type": "armor", "ac_bonus": 3, "value": 50},
    {"base": "Plate Armor", "type": "armor", "ac_bonus": 5, "value": 85},
    {"base": "Shadow Leather", "type": "armor", "ac_bonus": 2, "value": 35},
]

ELEMENTAL_GEMS = {
    "ruby_gem": {
        "key": "ruby_gem", "name": "Flawless Ruby", "type": "gem", "element": "Fire", "value": 120,
        "weapon_desc": "+1d4 Fire damage", "armor_desc": "-1 incoming damage",
        "w_dice": "1d4", "w_atk": 0, "a_ac": 0, "a_dr": 1, "a_hp": 0, "a_mp": 0, "lifesteal": 0.0
    },
    "sapphire_gem": {
        "key": "sapphire_gem", "name": "Star Sapphire", "type": "gem", "element": "Frost", "value": 120,
        "weapon_desc": "+2 Attack accuracy", "armor_desc": "+4 Max MP",
        "w_dice": None, "w_atk": 2, "a_ac": 0, "a_dr": 0, "a_hp": 0, "a_mp": 4, "lifesteal": 0.0
    },
    "emerald_gem": {
        "key": "emerald_gem", "name": "Venom Emerald", "type": "gem", "element": "Poison", "value": 135,
        "weapon_desc": "+1d4 Poison damage", "armor_desc": "+6 Max HP",
        "w_dice": "1d4", "w_atk": 0, "a_ac": 0, "a_dr": 0, "a_hp": 6, "a_mp": 0, "lifesteal": 0.0
    },
    "amethyst_gem": {
        "key": "amethyst_gem", "name": "Blood Amethyst", "type": "gem", "element": "Shadow", "value": 160,
        "weapon_desc": "25% Lifesteal on hit", "armor_desc": "+1 Armor Class (AC)",
        "w_dice": None, "w_atk": 0, "a_ac": 1, "a_dr": 0, "a_hp": 0, "a_mp": 0, "lifesteal": 0.25
    },
    "onyx_gem": {
        "key": "onyx_gem", "name": "Abyssal Onyx", "type": "gem", "element": "Void", "value": 250,
        "weapon_desc": "+2d4 Void dmg & +1 Atk", "armor_desc": "+2 AC & -1 incoming dmg",
        "w_dice": "2d4", "w_atk": 1, "a_ac": 2, "a_dr": 1, "a_hp": 0, "a_mp": 0, "lifesteal": 0.0
    }
}


class Plugin(BasePlugin):
    name = "loot_engine"

    def __init__(self, bot):
        super().__init__(bot)
        self.registry_file = self.bot.db.data_dir / "items_registry.json"
        self.custom_items = {}

    async def on_load(self):
        self.custom_items = self.bot.db.load_json(self.registry_file, {})

    def save_registry(self):
        self.bot.db.atomic_save(self.registry_file, self.custom_items)

    def generate_procedural_item(self, floor_num: int) -> str:
        """Generates a floor-scaled prefix/suffix magic item and returns its unique key."""
        base = random.choice(BASE_GEAR)
        plus_lvl = max(1, (floor_num + 1) // 2)

        valid_prefixes = [p for p in PREFIXES if p["tier"] <= floor_num] or [PREFIXES[0]]
        valid_suffixes = [s for s in SUFFIXES if s["tier"] <= floor_num] or [SUFFIXES[0]]

        prefix = random.choice(valid_prefixes) if random.random() < 0.85 else None
        suffix = random.choice(valid_suffixes) if (floor_num >= 2 and random.random() < 0.70) else None

        name_parts = [f"+{plus_lvl}"]
        if prefix:
            name_parts.append(prefix["name"])
        name_parts.append(base["base"])
        if suffix:
            name_parts.append(suffix["name"])

        full_name = " ".join(name_parts)
        slug = f"{base['base'].lower().replace(' ', '_')}_{uuid.uuid4().hex[:5]}"

        atk_bonus = plus_lvl + (prefix["atk"] if prefix else 0) + (suffix["atk"] if suffix else 0)
        dmg_bonus = plus_lvl + (prefix["dmg"] if prefix else 0) + (suffix["dmg"] if suffix else 0)
        ac_bonus = base.get("ac_bonus", 0) + (plus_lvl if base["type"] == "armor" else 0)
        ac_bonus += (prefix["ac"] if prefix else 0) + (suffix["ac"] if suffix else 0)

        item_data = {
            "key": slug,
            "name": full_name,
            "type": base["type"],
            "tier": floor_num,
            "atk_bonus": atk_bonus,
            "dmg_bonus": dmg_bonus,
            "ac_bonus": ac_bonus,
            "value": (base["value"] * floor_num) + (atk_bonus * 25) + (ac_bonus * 25),
        }
        if base["type"] == "weapon":
            item_data["dmg"] = f"{base['dmg']}+{dmg_bonus}"


        max_sockets = min(3, 1 + (floor_num // 3))
        sockets = random.randint(1, max_sockets) if random.random() < 0.75 else 0
        # Add to item_data dict:
        item_data["sockets"] = sockets
        item_data["socketed_gems"] = []

        self.custom_items[slug] = item_data
        self.save_registry()
        return slug

    async def on_dcc_command(self, session, cmd: str, args: list[str]) -> bool:
        if session.state != "PLAYING":
            return False
        
        if cmd in ("anvil", "forge", "upgrade"):
            p = session.player
            room = self.bot.plugins["world_engine"].get_room(p["floor"], p["coord"])
            if not room.get("shop"):
                await session.send("{red}There is no Blacksmith Anvil here. Visit a Quartermaster rest stop (Floor 1 or every 5th floor at 0,0).")
                return True

            # List upgradeable gear & costs if no item argument is provided
            if not args:
                await session.send(f"{{bold}}{{yellow}}=== BLACKSMITH ANVIL (Your Gold: {p['gold']}g) ===")
                gear = [k for k in p["inventory"] if (self.get_item(k) or {}).get("type") in ("weapon", "armor")]
                if not gear:
                    await session.send("{gray}You have no weapons or armor to upgrade.")
                    return True
                for k in gear:
                    it = self.get_item(k)
                    cur_p = it.get("plus_lvl", it.get("atk_bonus", it.get("ac_bonus", 0)))
                    cost = self.get_upgrade_cost(it)
                    eq_tag = " {cyan}[EQUIPPED]" if k in p["equipped"].values() else ""
                    await session.send(f"  {{white}}{k:<20} {{gray}}| {{yellow}}{it['name']}{eq_tag} {{gray}}-> +1 Tier Cost: {{green}}{cost}g")
                await session.send("{cyan}Type {white}upgrade <item_key>{cyan} (or {white}forge <item_key>{cyan}) to temper an item.")
                return True

            query = args.lower()
            match = next((k for k in p["inventory"] if query in k.lower()), query)
            ok, msg = self.upgrade_item(p, match)
            color = "{green}" if ok else "{red}"
            await session.send(f"{color}{msg}")
            return True
            
        if cmd == "socket":
            p = session.player
            room = self.bot.plugins["world_engine"].get_room(p["floor"], p["coord"])
            if not room.get("shop"):
                await session.send("{red}You must be at a Blacksmith Anvil (rest-stop room) to socket gems.")
                return True
            if len(args) < 2:
                await session.send("{cyan}Usage: {white}socket <gem_key> <item_key> {gray}(e.g., socket ruby_gem longsword_a1b2c)")
                for gk, gd in ELEMENTAL_GEMS.items():
                    await session.send(f"  {{yellow}}{gk:<14} {{gray}}| Weapon: {{green}}{gd['weapon_desc']:<22} {{gray}}| Armor: {{cyan}}{gd['armor_desc']}")
                return True

            gem_q, item_q = args.lower(), args.lower()
            gem_match = next((k for k in p["inventory"] if gem_q in k.lower() and k in ELEMENTAL_GEMS), gem_q)
            item_match = next((k for k in p["inventory"] if item_q in k.lower() and k not in ELEMENTAL_GEMS), item_q)
            ok, msg = self.socket_gem_into_item(p, gem_match, item_match)
            await session.send(f"{{green if ok else red}}{msg}")
            return True


        if cmd in ("inspect", "examine", "id") and args:
            query = args[0].lower()
            p = session.player
            candidates = list(p["inventory"]) + [v for v in p["equipped"].values() if v]
            match = next((k for k in candidates if query in k.lower()), query)
            item = self.get_item(match)
            if not item:
                await session.send(f"{{red}}Item '{query}' not found.")
                return True

            await session.send(f"{{bold}}{{magenta}}=== ITEM DETAILS: {item['name']} ({match}) ===")
            await session.send(f"{{cyan}}Type : {{white}}{item['type'].capitalize()} | Value: {{yellow}}{item.get('value', 10)}g")
            if item["type"] == "weapon":
                await session.send(f"{{green}}Stats: Damage {item.get('dmg', '1d4')} | Attack Bonus +{item.get('atk_bonus', 0)}")
            elif item["type"] == "armor":
                await session.send(f"{{green}}Stats: Armor Class Bonus +{item.get('ac_bonus', 0)} AC")
            elif item["type"] == "potion":
                await session.send(f"{{green}}Effect: Heal {item.get('heal', '0')} / Mana {item.get('mana', '0')}")
            sockets = item.get("sockets", 0)
            if sockets > 0:
                socketed_ids = item.get("socketed_gems", [])
                slotted = [ELEMENTAL_GEMS[g]["name"] if g in ELEMENTAL_GEMS else g for g in socketed_ids]
                gem_display = ", ".join(slotted) if slotted else "Empty"
                socket_info = f"Sockets: {len(slotted)}/{sockets} ({gem_display})"
                sockets = item.get("sockets", 0)
                if sockets > 0:
                    slotted = [
                        ELEMENTAL_GEMS.get(g, {}).get("name", g) 
                        for g in item.get("socketed_gems", [])
                    ]
                    gem_list = ", ".join(slotted) if slotted else "Empty"
                    socket_line = f"Sockets: {len(slotted)}/{sockets} ({gem_list})."
                return True
            return False
        
    def get_upgrade_cost(self, item: dict) -> int:
        current_plus = item.get("plus_lvl", item.get("atk_bonus", item.get("ac_bonus", 0)))
        return 75 * ((current_plus + 1) ** 2)

    def upgrade_item(self, player: dict, item_key: str) -> tuple[bool, str]:
        """Upgrades a weapon or armor piece in inventory/equipped by +1 tier."""
        item = self.get_item(item_key)
        if not item or item.get("type") not in ("weapon", "armor"):
            return False, "Only weapons and armor can be forged at the anvil."

        current_plus = item.get("plus_lvl", item.get("atk_bonus", item.get("ac_bonus", 0)))
        if current_plus >= 15:
            return False, f"{item['name']} has reached the maximum +15 mythic temper!"

        cost = self.get_upgrade_cost(item)
        if player.get("gold", 0) < cost:
            return False, f"Upgrading {item['name']} to +{current_plus + 1} costs {cost}g (you have {player.get('gold', 0)}g)."

        player["gold"] -= cost
        new_plus = current_plus + 1

        # Clone into custom_items if it's still a static blueprint item
        if item_key in self.custom_items:
            target_key = item_key
            upgraded = dict(self.custom_items[item_key])
        else:
            target_key = f"{item_key}_{uuid.uuid4().hex[:5]}"
            upgraded = dict(item)
            upgraded["key"] = target_key
            # Replace key in player's inventory and equipped slot
            if item_key in player["inventory"]:
                idx = player["inventory"].index(item_key)
                player["inventory"][idx] = target_key
            for slot, eq_key in player["equipped"].items():
                if eq_key == item_key:
                    player["equipped"][slot] = target_key

        # Strip old +N prefix if present and apply new +N tier
        clean_name = upgraded["name"]
        if clean_name.startswith("+") and " " in clean_name:
            clean_name = clean_name.split(" ", 1)
        upgraded["name"] = f"+{new_plus} {clean_name}"
        upgraded["plus_lvl"] = new_plus
        upgraded["value"] = upgraded.get("value", 30) + (cost // 2)

        if upgraded["type"] == "weapon":
            upgraded["atk_bonus"] = upgraded.get("atk_bonus", 0) + 1
            upgraded["dmg_bonus"] = upgraded.get("dmg_bonus", 0) + 1
            base_dice = upgraded.get("dmg", "1d6").split("+")
            upgraded["dmg"] = f"{base_dice}+{upgraded['dmg_bonus']}"
        elif upgraded["type"] == "armor":
            upgraded["ac_bonus"] = upgraded.get("ac_bonus", 0) + 1

        self.custom_items[target_key] = upgraded
        self.save_registry()

        # Recalculate player's total AC if armor was upgraded while equipped
        if upgraded["type"] == "armor" and player["equipped"].get("armor") == target_key:
            bp = self.bot.db.load_json(self.bot.db.blueprints_file)
            c_base = bp["classes"][player["class"]]["ac_base"]
            dex_mod = self.bot.plugins["d20_engine"].stat_mod(player["stats"]["DEX"])
            player["ac"] = c_base + dex_mod + upgraded["ac_bonus"]

        self.bot.plugins["d20_engine"].save_player(player)
        return True, f"CLANG! The Blacksmith tempers your gear into {{bold}}{{yellow}}{upgraded['name']}{{reset}}{{green}} (-{cost}g)!"

    def get_item(self, item_key: str) -> dict | None:
        if item_key in self.custom_items:
            return self.custom_items[item_key]
        if item_key in ELEMENTAL_GEMS:
            return ELEMENTAL_GEMS[item_key]
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        return bp["items"].get(item_key)
        
        
        
    def socket_gem_into_item(self, player: dict, gem_key: str, item_key: str) -> tuple[bool, str]:
        if gem_key not in ELEMENTAL_GEMS or gem_key not in player["inventory"]:
            return False, "You don't have that elemental gem in your inventory."

        item = self.get_item(item_key)
        if not item or item.get("type") not in ("weapon", "armor"):
            return False, "You can only socket gems into weapons or armor."

        # Auto-convert static blueprint items so they gain 1 socket slot
        if item_key not in self.custom_items:
            new_key = f"{item_key}_{uuid.uuid4().hex[:5]}"
            cloned = dict(item)
            cloned["key"] = new_key
            cloned["sockets"] = 1
            cloned["socketed_gems"] = []
            if item_key in player["inventory"]:
                player["inventory"][player["inventory"].index(item_key)] = new_key
            for slot, eq in player["equipped"].items():
                if eq == item_key:
                    player["equipped"][slot] = new_key
            self.custom_items[new_key] = cloned
            item_key = new_key
            item = cloned

        total_sockets = item.get("sockets", 0)
        slotted = item.setdefault("socketed_gems", [])
        if len(slotted) >= total_sockets:
            return False, f"{item['name']} has no empty sockets ({len(slotted)}/{total_sockets} full)."

        player["inventory"].remove(gem_key)
        slotted.append(gem_key)
        gem = ELEMENTAL_GEMS[gem_key]
        item["value"] = item.get("value", 30) + gem["value"]
        self.save_registry()

        # Recalculate player AC / Max HP / Max MP bonuses
        self.recalculate_gear_bonuses(player)
        self.bot.plugins["d20_engine"].save_player(player)

        effect = gem["weapon_desc"] if item["type"] == "weapon" else gem["armor_desc"]
        return True, f"Socketed {{bold}}{{cyan}}{gem['name']}{{reset}}{{green}} into {{yellow}}{item['name']}{{green}} ({effect}) [{len(slotted)}/{total_sockets} sockets]!"

    def recalculate_gear_bonuses(self, player: dict):
        """Syncs AC, Max HP, and Max MP from equipped armor and socketed gems."""
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        d20 = self.bot.plugins["d20_engine"]
        c_info = bp["classes"][player["class"]]

        # Base stats from level & CON/INT
        lvl_ups = player["level"] - 1
        base_hp = max(6, c_info["hd"] + d20.stat_mod(player["stats"]["CON"])) + (lvl_ups * max(2, (c_info["hd"] // 2) + 1 + d20.stat_mod(player["stats"]["CON"])))
        base_mp = c_info["mp_base"] + max(0, d20.stat_mod(player["stats"]["INT"])) + (lvl_ups * (3 if player["class"] == "Mage" else 1))
        base_ac = c_info["ac_base"] + d20.stat_mod(player["stats"]["DEX"])

        bonus_ac, bonus_hp, bonus_mp = 0, 0, 0
        arm_key = player["equipped"].get("armor")
        if arm_key:
            arm = self.get_item(arm_key)
            if arm:
                bonus_ac += arm.get("ac_bonus", 0)
                for gk in arm.get("socketed_gems", []):
                    g = ELEMENTAL_GEMS.get(gk, {})
                    bonus_ac += g.get("a_ac", 0)
                    bonus_hp += g.get("a_hp", 0)
                    bonus_mp += g.get("a_mp", 0)

        player["ac"] = base_ac + bonus_ac
        player["max_hp"] = base_hp + bonus_hp
        player["max_mp"] = base_mp + bonus_mp
        player["hp"] = min(player["hp"], player["max_hp"])
        player["mp"] = min(player["mp"], player["max_mp"])
        
        
