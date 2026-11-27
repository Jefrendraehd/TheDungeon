import hashlib
import random
import time
from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    name = "d20_engine"

    def roll_dice(self, expr: str) -> int:
        bonus = 0
        if "+" in expr:
            expr, b = expr.split("+")
            bonus = int(b)
        num, sides = map(int, expr.lower().split("d"))
        return sum(random.randint(1, sides) for _ in range(num)) + bonus

    def stat_mod(self, score: int) -> int:
        return (score - 10) // 2

    def _hash_pin(self, pin: str) -> str:
        return hashlib.sha256(pin.encode("utf-8")).hexdigest()

    def get_players_db(self) -> dict:
        return self.bot.db.load_json(self.bot.db.players_file, {})

    def save_player(self, player: dict):
        if not player:
            return
        player["max_floor"] = max(player.get("max_floor", 1), player.get("floor", 1))
        player.setdefault("kills", 0)
        player["last_seen"] = int(time.time())
        db = self.get_players_db()
        db[player["nick"].lower()] = player
        self.bot.db.atomic_save(self.bot.db.players_file, db)

    async def on_tick(self, tick_count: int):
        # Periodic autosave every 30 seconds for all active private sessions
        if tick_count % 30 == 0:
            for session in list(self.bot.sessions.values()):
                if session.player and session.state == "PLAYING":
                    self.save_player(session.player)

    async def on_dcc_connect(self, session):
        db = self.get_players_db()
        existing = db.get(session.nick.lower())

        if existing:
            # If the character has a PIN set, require verification before resuming
            if existing.get("pin_hash"):
                session.temp_data["pending_player"] = existing
                session.state = "VERIFY_PIN"
                await session.send(f"{{yellow}}Saved hero {{bold}}{existing['name']}{{reset}}{{yellow}} found (Lvl {existing['level']} {existing['class']}).")
                await session.send("Enter your PIN to continue (or type {white}new{yellow} to overwrite):")
                return

            await self._resume_character(session, existing)
        else:
            session.state = "CHAR_CREATE_CLASS"
            await session.send("{yellow}No saved character found. Create a new D20 hero!")
            await session.send("Choose your class ({cyan}Fighter{white}, {cyan}Mage{white}, or {cyan}Rogue{white}):")

    async def _resume_character(self, session, player: dict):
        # Validate floor/room still exists in case world was regenerated
        world = self.bot.plugins.get("world_engine")
        if world and not world.get_room(player.get("floor", 1), player.get("coord", "0,0")):
            player["floor"] = 1
            player["coord"] = "0,0"

        session.player = player
        session.state = "PLAYING"
        self.save_player(player)

        await session.send(
            f"{{green}}Resumed {{bold}}{player['name']}{{reset}}{{green}} "
            f"(Lvl {player['level']} {player['class']} | HP {player['hp']}/{player['max_hp']} | Floor {player['floor']} @ {player['coord']})."
        )
        await self.bot.plugins["commands"].cmd_look(session)

    async def on_dcc_command(self, session, cmd: str, args: list[str]) -> bool:
        # 1. PIN Verification State
        if session.state == "VERIFY_PIN":
            if cmd == "new":
                session.state = "CHAR_CREATE_CLASS"
                await session.send("Starting fresh! Choose class ({cyan}Fighter{white}, {cyan}Mage{white}, or {cyan}Rogue{white}):")
                return True
            pending = session.temp_data.get("pending_player", {})
            if self._hash_pin(cmd) == pending.get("pin_hash"):
                session.temp_data.pop("pending_player", None)
                await self._resume_character(session, pending)
            else:
                await session.send("{red}Incorrect PIN. Try again or type 'new':")
            return True

        # 2. Character Creation State
        if session.state == "CHAR_CREATE_CLASS":
            choice = cmd.capitalize()
            bp = self.bot.db.load_json(self.bot.db.blueprints_file)
            if choice not in bp["classes"]:
                await session.send("{red}Invalid class. Type Fighter, Mage, or Rogue:")
                return True

            c_info = bp["classes"][choice]
            stats = {s: sum(sorted([random.randint(1, 6) for _ in range(4)])[1:]) for s in ("STR", "DEX", "CON", "INT", "WIS", "CHA")}
            con_mod = self.stat_mod(stats["CON"])
            max_hp = max(6, c_info["hd"] + con_mod)
            max_mp = c_info["mp_base"] + max(0, self.stat_mod(stats["INT"]))

            player = {
                "nick": session.nick,
                "name": session.nick,
                "pin_hash": None,
                "class": choice,
                "level": 1,
                "xp": 0,
                "gold": 50,
                "stats": stats,
                "hp": max_hp,
                "max_hp": max_hp,
                "mp": max_mp,
                "max_mp": max_mp,
                "max_floor": 1,
                "ac": c_info["ac_base"] + self.stat_mod(stats["DEX"]),
                "floor": 1,
                "coord": "0,0",
                "inventory": ["health_potion", "rusty_sword"],
                "equipped": {"weapon": "rusty_sword", "armor": None},
                "spells": ["fireball", "ice_lance", "summon"] if choice == "Mage" else (["heal"] if choice == "Fighter" else ["summon"]),
            }
            session.player = player
            session.state = "PLAYING"
            self.save_player(player)

            await session.send(f"{{green}}Created & saved {{bold}}{player['name']}{{reset}}{{green}} the {choice}!")
            await session.send(f"{{cyan}}Stats: {stats}")
            await self.bot.plugins["commands"].cmd_look(session)
            return True

        if session.state != "PLAYING":
            return False

        # 3. In-Game Character & Persistence Commands
        if cmd in ("stats", "sheet", "score"):
            await self.show_sheet(session)
            return True
        elif cmd == "save":
            self.save_player(session.player)
            if "world_engine" in self.bot.plugins:
                self.bot.plugins["world_engine"].save_all_state()
            await session.send("{green}Character and world progress saved.")
            return True
        elif cmd == "setpin" and args:
            session.player["pin_hash"] = self._hash_pin(args)
            self.save_player(session.player)
            await session.send("{green}Security PIN set! Your character is protected on reconnect.")
            return True
        elif cmd in ("use", "drink", "quaff") and args:
            await self.use_item(session, args[0])
            return True
        elif cmd == "equip" and args:
            await self.equip_item(session, args[0])
            return True
        return False

    async def show_sheet(self, session):
        p = session.player
        s = p["stats"]
        pin_status = "Protected" if p.get("pin_hash") else "Unprotected (use 'setpin <code_word>')"
        await session.send(f"{{cyan}}=== {p['name']} | Level {p['level']} {p['class']} | Floor {p['floor']} (Deepest: F{p.get('max_floor', 1)}) ===")
        await session.send(f"{{green}}HP: {p['hp']}/{p['max_hp']}  {{blue}}MP: {p['mp']}/{p['max_mp']}  {{yellow}}AC: {p['ac']}  Gold: {p['gold']}g  XP: {p['xp']}")
        await session.send(f"{{white}}STR:{s['STR']} DEX:{s['DEX']} CON:{s['CON']} INT:{s['INT']} WIS:{s['WIS']} CHA:{s['CHA']}")
        await session.send(f"{{magenta}}Equipped: Weapon={p['equipped']['weapon']} | Armor={p['equipped']['armor']}")
        await session.send(f"{{cyan}}Known Spells: {', '.join(p['spells']) or 'None'} | Account: {pin_status}")

    async def equip_item(self, session, item_key: str):
        p = session.player
        if item_key not in p["inventory"]:
            await session.send("{red}You do not have that item in your inventory.")
            return
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        item = self.bot.plugins["loot_engine"].get_item(item_key) 
        
        if not item or item["type"] not in ("weapon", "armor"):
            await session.send("{red}That item cannot be equipped.")
            return
        p["equipped"][item["type"]] = item_key
        if item["type"] == "armor":
            self.bot.plugins["loot_engine"].recalculate_gear_bonuses(p)
            c_base = bp["classes"][p["class"]]["ac_base"]
            p["ac"] = c_base + self.stat_mod(p["stats"]["DEX"]) + item.get("ac_bonus", 0)
        self.save_player(p)
        await session.send(f"{{green}}You equipped {{bold}}{item['name']}{{reset}}{{green}}.")

    async def use_item(self, session, item_key: str):
        p = session.player
        if item_key not in p["inventory"]:
            await session.send("{red}You don't carry that item.")
            return
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        item = bp["items"].get(item_key)
        if not item or item["type"] != "potion":
            await session.send("{red}You can't drink or use that directly.")
            return

        p["inventory"].remove(item_key)
        if "heal" in item:
            amt = self.roll_dice(item["heal"])
            p["hp"] = min(p["max_hp"], p["hp"] + amt)
            await session.send(f"{{green}}You quaff {item['name']} and recover {amt} HP! ({p['hp']}/{p['max_hp']})")
        if "mana" in item:
            amt = self.roll_dice(item["mana"])
            p["mp"] = min(p["max_mp"], p["mp"] + amt)
            await session.send(f"{{blue}}You drink {item['name']} and restore {amt} MP! ({p['mp']}/{p['max_mp']})")
        self.save_player(p)







