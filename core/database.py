import json
import os
import tempfile
from pathlib import Path

class JSONDatabase:
    def __init__(self, data_dir="data"):
        self.data_dir = Path(data_dir)
        self.world_dir = self.data_dir / "world"
        self.data_dir.mkdir(exist_ok=True)
        self.world_dir.mkdir(exist_ok=True)

        self.blueprints_file = self.data_dir / "blueprints.json"
        self.players_file = self.data_dir / "players.json"
        self._init_default_blueprints()

    def atomic_save(self, filepath: Path, payload: dict):
        fd, tmp_path = tempfile.mkstemp(dir=filepath.parent, text=True)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            os.replace(tmp_path, filepath)
        except Exception:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise

    def load_json(self, filepath: Path, default=None):
        if not filepath.exists():
            return default if default is not None else {}
        with open(filepath, "r", encoding="utf-8") as f:
            return json.load(f)

    def _init_default_blueprints(self):
        if self.blueprints_file.exists():
            return
        default_bp = {
            "classes": {
                "Fighter": {"hd": 10, "ac_base": 14, "primary": "STR", "mp_base": 10},
                "Mage": {"hd": 6, "ac_base": 11, "primary": "INT", "mp_base": 30},
                "Rogue": {"hd": 8, "ac_base": 13, "primary": "DEX", "mp_base": 15}
            },
            "spells": {
                "fireball": {"name": "Fireball", "mp": 8, "dice": "3d6", "stat": "INT", "type": "damage", "desc": "Hurls an exploding sphere of flame."},
                "heal": {"name": "Minor Heal", "mp": 6, "dice": "2d8", "stat": "WIS", "type": "heal", "desc": "Mends wounds with radiant light."},
                "ice_lance": {"name": "Ice Lance", "mp": 5, "dice": "2d6", "stat": "INT", "type": "damage", "desc": "Pierces armor with frozen shards."}
            },
            "items": {
                "rusty_sword": {"name": "Rusty Sword", "type": "weapon", "dice": "1d6", "bonus": 0, "value": 10, "desc": "A pitted iron blade."},
                "flame_blade": {"name": "Flamebrand Longsword", "type": "weapon", "dice": "1d8", "bonus": 2, "value": 150, "effect": "+2 Fire DMG", "desc": "The steel hums with ember heat."},
                "chain_shirt": {"name": "Mithral Chain Shirt", "type": "armor", "ac_bonus": 3, "value": 120, "desc": "Light, silvery interlocking rings."},
                "health_potion": {"name": "Potion of Healing", "type": "potion", "heal": "2d4+2", "value": 25, "desc": "Swirling crimson liquid."},
                "mana_potion": {"name": "Elixir of Mana", "type": "potion", "mana": "2d6+4", "value": 30, "desc": "Glowing sapphire draught."},
                "floor_key": {"name": "Runed Stairwell Key", "type": "key", "value": 0, "desc": "Unlocks sealed stairs to deeper floors."}
            },
            "monsters": {
                "goblin": {"name": "Cave Goblin", "hp": 12, "ac": 12, "atk_bonus": 2, "dmg": "1d6", "xp": 25, "gold": 0, "drops": ["rusty_sword", "health_potion"]},
                "skeleton": {"name": "Crypt Skeleton", "hp": 18, "ac": 13, "atk_bonus": 3, "dmg": "1d8", "xp": 40, "gold": 0, "drops": ["health_potion", "mana_potion"]},
                "abyssal_knight": {"name": "Abyssal Dreadknight", "hp": 45, "ac": 16, "atk_bonus": 6, "dmg": "2d6+2", "xp": 150, "gold": 0, "drops": ["flame_blade", "chain_shirt"]}
            },
            "room_templates": [
                {"title": "Mossy Cavern", "desc": "Damp limestone walls glisten with bioluminescent fungi."},
                {"title": "Collapsed Armory", "desc": "Rusted weapon racks lie shattered beneath fallen stonework."},
                {"title": "Arcane Sanctum", "desc": "Faded chalk summoning circles cover the obsidian floor."},
                {"title": "Subterranean Forge", "desc": "Cold anvils sit beside a dark, ash-choked smelter."}
            ]
        }
        self.atomic_save(self.blueprints_file, default_bp)

