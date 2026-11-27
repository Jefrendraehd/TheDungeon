import random
import time
from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    name = "world_engine"

    def __init__(self, bot):
        super().__init__(bot)
        self.floors = {}
        self.npcs = {}
        self.npcs_file = self.bot.db.world_dir / "npcs.json"
        self.respawn_interval = 1800  # 30 minutes per floor

    async def on_load(self):
        self.load_existing_world()

    async def on_unload(self):
        self.save_all_state()

    async def on_tick(self, tick_count: int):
        if tick_count % 10 == 0:
            await self.check_floor_respawns()
        if tick_count % 60 == 0:
            self.save_all_state()

    def save_all_state(self):
        for f_num in self.floors:
            self.save_floor(f_num)
        self.bot.db.atomic_save(self.npcs_file, self.npcs)

    def load_existing_world(self):
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        now = int(time.time())

        # Load any previously generated floor_X.json files from disk
        existing_files = sorted(self.bot.db.world_dir.glob("floor_*.json"))
        for fpath in existing_files:
            try:
                f_num = int(fpath.stem.split("_")[1])
                data = self.bot.db.load_json(fpath)
                data.setdefault("last_respawn", now)
                self.floors[f_num] = data
            except (ValueError, IndexError):
                continue

        # Always ensure Floor 1 exists
        if 1 not in self.floors:
            self.ensure_floor(1, bp)

        if self.npcs_file.exists():
            self.npcs = self.bot.db.load_json(self.npcs_file, {})
        else:
            self.npcs.clear()
            for f_num in self.floors:
                self._spawn_floor_npcs(f_num, bp)
            self.save_npcs()

    def ensure_floor(self, floor_num: int, bp: dict = None) -> dict:
        """Loads or procedurally generates any floor depth on demand."""
        if floor_num in self.floors:
            return self.floors[floor_num]

        if bp is None:
            bp = self.bot.db.load_json(self.bot.db.blueprints_file)

        fpath = self.bot.db.world_dir / f"floor_{floor_num}.json"
        if fpath.exists():
            data = self.bot.db.load_json(fpath)
            data.setdefault("last_respawn", int(time.time()))
            self.floors[floor_num] = data
        else:
            self.floors[floor_num] = self._generate_floor(floor_num, bp)
            self.save_floor(floor_num)
            self._spawn_floor_npcs(floor_num, bp)
            self.save_npcs()
            self.bot.log(f"[WORLD] Procedurally generated Floor {floor_num}.")

        return self.floors[floor_num]

    async def check_floor_respawns(self):
        now = int(time.time())
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)

        for f_num, f_data in list(self.floors.items()):
            last = f_data.get("last_respawn", now)
            if (now - last) >= self.respawn_interval:
                await self.respawn_floor(f_num, bp)

    async def respawn_floor(self, floor_num: int, bp: dict = None):
        if bp is None:
            bp = self.bot.db.load_json(self.bot.db.blueprints_file)

        self.floors[floor_num] = self._generate_floor(floor_num, bp)
        self.save_floor(floor_num)

        for npc_id in [k for k, v in self.npcs.items() if v["floor"] == floor_num]:
            del self.npcs[npc_id]
        self._spawn_floor_npcs(floor_num, bp)
        self.save_npcs()

        self.bot.log(f"[WORLD] Floor {floor_num} automatically respawned.")

        for session in list(self.bot.sessions.values()):
            p = session.player
            if p and p.get("floor") == floor_num:
                p["coord"] = "0,0"
                if "d20_engine" in self.bot.plugins:
                    self.bot.plugins["d20_engine"].save_player(p)
                await session.send(
                    f"\n{{bold}}{{magenta}}[DUNGEON SHIFT] Ancient magic reshapes Floor {floor_num}! "
                    f"Chests and monsters have respawned. You are pulled safely to the entrance (0,0)."
                )
                if "commands" in self.bot.plugins:
                    await self.bot.plugins["commands"].cmd_look(session)

    def _generate_floor(self, floor_num: int, bp: dict) -> dict:
        width, height = 5, 5
        rooms = {}
        templates = bp["room_templates"]
        item_keys = [k for k in bp["items"].keys() if k != "floor_key"]

        for x in range(width):
            for y in range(height):
                coord = f"{x},{y}"
                tpl = random.choice(templates)
                exits = {}
                if y > 0: exits["north"] = f"{x},{y-1}"
                if y < height - 1: exits["south"] = f"{x},{y+1}"
                if x < width - 1: exits["east"] = f"{x+1},{y}"
                if x > 0: exits["west"] = f"{x-1},{y}"

                chest = None
                if random.random() < 0.30 and coord != "0,0":
                    loot_plugin = self.bot.plugins.get("loot_engine")
                    
                    
                    chest_items = [random.choice(item_keys)]
                    #self.bot.log(chest_items)
                    if loot_plugin and random.random() < 0.55:
                        chest_items.append(loot_plugin.generate_procedural_item(floor_num))
                    #self.bot.log(chest_items)
                    chest_items.append(random.choice(["ruby_gem", "sapphire_gem", "emerald_gem", "amethyst_gem", "onyx_gem"]))
                    #self.bot.log(chest_items)
                    chest = {
                        "opened": False,
                        "locked": random.random() < 0.25,
                        "gold": random.randint(15 * floor_num, 45 * floor_num),
                        "items": chest_items
                    }

                # Endless stairs down at (4,4) on EVERY floor; Quartermaster shop every 5th floor + Floor 1
                is_exit = (coord == "4,4")
                is_entry = (coord == "0,0")
                has_shop = is_entry and (floor_num == 1 or floor_num % 5 == 0)

                rooms[coord] = {
                    "coord": coord,
                    "title": f"[F{floor_num}] {tpl['title']}",
                    "desc": tpl["desc"],
                    "exits": exits,
                    "items": [],
                    "chest": chest,
                    "shop": has_shop,
                    "stairs_down": is_exit,
                    "stairs_up": (is_entry and floor_num > 1),
                    "stairs_locked": is_exit
                }

        key_room = random.choice([c for c in rooms if c not in ("0,0", "4,4")])
        rooms[key_room]["items"].append("floor_key")
        return {
            "floor": floor_num,
            "last_respawn": int(time.time()),
            "rooms": rooms
        }

    def _spawn_floor_npcs(self, floor_num: int, bp: dict):
        monster_keys = [k for k in bp["monsters"].keys() if k != "abyssal_knight"]
        f_data = self.floors[floor_num]

        for coord in f_data["rooms"]:
            if coord == "0,0":
                continue

            # Floor guardian boss spawns at (4,4) on every floor; deeper floors scale exponentially
            is_boss = (coord == "4,4")
            if is_boss or random.random() < 0.35:
                m_key = "abyssal_knight" if is_boss else random.choice(monster_keys)
                proto = bp["monsters"][m_key]
                scale = floor_num - 1
                uid = f"npc_{floor_num}_{coord}_{random.randint(1000, 9999)}"

                gold_cfg = proto.get("gold", 0)
                gold_drop = random.randint(*gold_cfg) if isinstance(gold_cfg, (list, tuple)) else gold_cfg

                self.npcs[uid] = {
                    "id": uid,
                    "proto": m_key,
                    "name": f"{proto['name']} (Tier {floor_num})" if floor_num > 1 else proto["name"],
                    "floor": floor_num,
                    "coord": coord,
                    "hp": proto["hp"] + (scale * 10),
                    "max_hp": proto["hp"] + (scale * 10),
                    "ac": proto["ac"] + (scale // 2),
                    "atk_bonus": proto["atk_bonus"] + scale,
                    "dmg": proto["dmg"],
                    "xp": int(proto["xp"] * (1 + scale * 0.5)),
                    "gold": gold_drop * floor_num,
                    "drops": list(proto.get("drops", [])),
}
                """ self.npcs[uid] = {
                    "id": uid,
                    "proto": m_key,
                    "name": f"{proto['name']} (Tier {floor_num})" if floor_num > 1 else proto["name"],
                    "floor": floor_num,
                    "coord": coord,
                    "hp": proto["hp"] + (scale * 10),
                    "max_hp": proto["hp"] + (scale * 10),
                    "ac": proto["ac"] + (scale // 2),
                    "atk_bonus": proto["atk_bonus"] + scale,
                    "dmg": proto["dmg"],
                    "xp": int(proto["xp"] * (1 + scale * 0.5)),
                    "gold": random.randint(*proto["gold"]) * floor_num,
                    "drops": proto["drops"]
                }"""

    def time_until_respawn(self, floor_num: int) -> int:
        f_data = self.floors.get(floor_num, {})
        elapsed = int(time.time()) - f_data.get("last_respawn", int(time.time()))
        return max(0, self.respawn_interval - elapsed)

    def get_room(self, floor: int, coord: str) -> dict:
        self.ensure_floor(floor)
        return self.floors.get(floor, {}).get("rooms", {}).get(coord)

    def save_floor(self, floor: int):
        if floor in self.floors:
            self.bot.db.atomic_save(self.bot.db.world_dir / f"floor_{floor}.json", self.floors[floor])

    def save_npcs(self):
        self.bot.db.atomic_save(self.npcs_file, self.npcs)

    def npcs_in_room(self, floor: int, coord: str) -> list[dict]:
        return [n for n in self.npcs.values() if n["floor"] == floor and n["coord"] == coord]









