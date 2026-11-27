from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    name = "commands"

    async def on_dcc_command(self, session, cmd: str, args: list[str]) -> bool:
        if session.state != "PLAYING":
            return False

        dirs = {"n": "north", "s": "south", "e": "east", "w": "west",
                "north": "north", "south": "south", "east": "east", "west": "west"}

        if cmd in dirs:
            await self.cmd_move(session, dirs[cmd])
            return True
        elif cmd == "move" and args and args[0].lower() in dirs:
            await self.cmd_move(session, dirs[args[0].lower()])
            return True
        elif cmd in ("look", "l"):
            await self.cmd_look(session)
            return True
        elif cmd in ("inv", "inventory", "i"):
            await self.cmd_inv(session)
            return True
        elif cmd in ("get", "take", "pickup") and args:
            await self.cmd_get(session, args[0].lower())
            return True
        elif cmd == "drop" and args:
            await self.cmd_drop(session, args[0].lower())
            return True
        elif cmd in ("open", "chest"):
            await self.cmd_open_chest(session)
            return True
        elif cmd == "stairs":
            await self.cmd_stairs(session)
            return True
        elif cmd == "shop":
            await self.cmd_shop(session)
            return True
        elif cmd == "buy" and args:
            await self.cmd_buy(session, args[0].lower())
            return True
        elif cmd == "sell" and args:
            await self.cmd_sell(session, args[0].lower())
            return True
        elif cmd in ("respawn", "timer"):
            secs = self.bot.plugins["world_engine"].time_until_respawn(session.player["floor"])
            mins, rem = divmod(secs, 60)
            await session.send(f"{{cyan}}Floor {session.player['floor']} respawns in {{bold}}{mins}m {rem}s{{reset}}{{cyan}}.")
            return True
        elif cmd in ("top", "ranks", "leaderboard"):
            category = args[0].lower() if args else "floor"
            await self.cmd_leaderboard(session, category)
            return True
            
        elif cmd in ("map", "minimap", "m"):
            await self.cmd_map(session)
        #elif cmd == "help":
            #await session.send("{cyan}Commands: {white}n/s/e/w, look, open (chest), stairs, get <item>, drop <item>, inv, equip <item>, use <potion>, attack, cast <spell>, stats, shop, buy <item>, sell <item>, respawn, top, quit")
            #return True
        return False

    async def cmd_look(self, session):
        p = session.player
        world = self.bot.plugins["world_engine"]
        room = world.get_room(p["floor"], p["coord"])
        npcs = world.npcs_in_room(p["floor"], p["coord"])

        explored = p.setdefault("explored", {})
        floor_seen = set(explored.get(str(p["floor"]), []))
        floor_seen.add(p["coord"])
        explored[str(p["floor"])] = list(floor_seen)

        party_plugin = self.bot.plugins.get("party_engine")
        if party_plugin:
            summon = party_plugin.get_party_summon(session.nick)
        else:
            summon = None

        await session.send(f"\n{{bold}}{{yellow}}{room['title']} {{gray}}({p['coord']})")
        await session.send(f"{{white}}{room['desc']}")
        await session.send(f"{{cyan}}Exits: {', '.join(room['exits'].keys())}")

        # Show other active players in the same room
        allies = [
            s.player["name"] for s in self.bot.sessions.values()
            if s is not session and s.player and s.player["floor"] == p["floor"] and s.player["coord"] == p["coord"]
        ]
        if allies:
            await session.send(f"{{bold}}{{cyan}}[HEROES] {', '.join(allies)} are here with you.")
            if summon:
                await session.send(f"{{magenta}}[ALLY] {summon['name']} (HP: {summon['hp']}/{summon['max_hp']}) guards your side.")   
        if room["shop"]:
            await session.send("{green}[REST STOP] A Quartermaster merchant ('shop') and Blacksmith Anvil ('anvil') are here.")
        if room["stairs_down"]:
            lock_txt = "{red}(LOCKED - Needs floor_key)" if room["stairs_locked"] else "{green}(UNLOCKED)"
            await session.send(f"{{magenta}}[STAIRS] A spiral staircase descends deeper {lock_txt}")
        if room["stairs_up"]:
            await session.send("{magenta}[STAIRS] Stone steps ascend to the previous floor. Type 'stairs'.")
        if room["chest"]:
            status = "opened" if room["chest"]["opened"] else "closed"
            await session.send(f"{{yellow}}[CHEST] A heavy ironbound treasure chest ({status}) sits here.")
        if room["items"]:
            await session.send(f"{{green}}Items on ground: {', '.join(room['items'])}")
        for n in npcs:
            await session.send(f"{{red}}[HOSTILE] {n['name']} (HP: {n['hp']}/{n['max_hp']}) is lurking here!")

    async def cmd_move(self, session, direction: str):
        p = session.player
        world = self.bot.plugins["world_engine"]
        old_floor, old_coord = p["floor"], p["coord"]
        room = world.get_room(old_floor, old_coord)

        if direction not in room["exits"]:
            await session.send("{red}You cannot go that way.")
            return

        new_coord = room["exits"][direction]
        p["coord"] = new_coord
        self.bot.plugins["d20_engine"].save_player(p)
        await self.cmd_look(session)

        # Party Auto-Follow: bring party members who were in the same room with the leader
        party_plugin = self.bot.plugins.get("party_engine")
        if party_plugin:
            party = party_plugin.get_party_by_nick(session.nick)
            if party and party["leader"] == session.nick.lower() and party["follow"]:
                for ally_sess in party_plugin.get_online_party_sessions(party):
                    if ally_sess is session:
                        continue
                    ap = ally_sess.player
                    if ap["floor"] == old_floor and ap["coord"] == old_coord:
                        ap["coord"] = new_coord
                        self.bot.plugins["d20_engine"].save_player(ap)
                        await ally_sess.send(f"{{cyan}}You follow party leader {p['name']} {direction}.")
                        await self.cmd_look(ally_sess)

    async def cmd_map(self, session):
        p = session.player
        floor = p["floor"]
        cur_coord = p["coord"]
        world = self.bot.plugins["world_engine"]
        floor_rooms = world.floors.get(floor, {}).get("rooms", {})
        seen = set(p.get("explored", {}).get(str(floor), [cur_coord]))

        # Include party members' positions on the same floor
        party_coords = set()
        party_plugin = self.bot.plugins.get("party_engine")
        if party_plugin:
            party = party_plugin.get_party_by_nick(session.nick)
            if party:
                for ally in party_plugin.get_online_party_sessions(party):
                    if ally is not session and ally.player["floor"] == floor:
                        party_coords.add(ally.player["coord"])

        await session.send(f"\n{{bold}}{{cyan}}=== DUNGEON FLOOR {floor} MINIMAP (5x5) ===")
        await session.send("{gray}   0     1     2     3     4")

        for y in range(5):
            row_cells = []
            vert_links = []
            for x in range(5):
                c = f"{x},{y}"
                room = floor_rooms.get(c, {})
                exits = room.get("exits", {})

                if c == cur_coord:
                    glyph = "{bold}{yellow}[ @ ]{reset}"
                elif c in party_coords:
                    glyph = "{bold}{cyan}[ P ]{reset}"
                elif c not in seen:
                    glyph = "{gray}[ ? ]{reset}"
                else:
                    npcs = world.npcs_in_room(floor, c)
                    if npcs:
                        glyph = "{red}[ ! ]{reset}"
                    elif room.get("stairs_down"):
                        glyph = "{bold}{magenta}[ > ]{reset}"
                    elif room.get("stairs_up"):
                        glyph = "{magenta}[ < ]{reset}"
                    elif room.get("shop"):
                        glyph = "{green}[ $ ]{reset}"
                    elif room.get("chest") and not room["chest"]["opened"]:
                        glyph = "{yellow}[ C ]{reset}"
                    else:
                        glyph = "{white}[ . ]{reset}"

                east_conn = "{gray}-" if ("east" in exits and (c in seen or f"{x+1},{y}" in seen)) else " "
                row_cells.append(f"{glyph}{east_conn}")

                south_conn = "{gray}  |   " if ("south" in exits and (c in seen or f"{x},{y+1}" in seen)) else "      "
                vert_links.append(south_conn)

            await session.send(f"{{gray}}{y} " + "".join(row_cells))
            if y < 4:
                await session.send("  " + "".join(vert_links))

        await session.send(
            "{gray}Legend: {yellow}@=You {cyan}P=Party {red}!=Foe {magenta}>=Down <=Up {green}$=Shop {yellow}C=Chest {white}.=Clear {gray}?=Unexplored"
        )

    async def cmd_leaderboard(self, session, category: str = "floor"):
        d20 = self.bot.plugins["d20_engine"]
        db = d20.get_players_db()
        if not db:
            await session.send("{gray}No heroes have entered the dungeon yet.")
            return

        categories = {
            "floor": ("DEEPEST FLOOR", lambda p: (p.get("max_floor", p.get("floor", 1)), p.get("level", 1), p.get("xp", 0))),
            "kills": ("MONSTER SLAYERS", lambda p: (p.get("kills", 0), p.get("xp", 0), p.get("max_floor", 1))),
            "xp": ("HIGHEST EXPERIENCE", lambda p: (p.get("xp", 0), p.get("level", 1), p.get("kills", 0))),
            "gold": ("RICHEST DELVERS", lambda p: (p.get("gold", 0), p.get("max_floor", 1), p.get("xp", 0))),
        }

        if category not in categories:
            await session.send("{red}Invalid category. Use: {white}top floor{red}, {white}top kills{red}, {white}top xp{red}, or {white}top gold{red}.")
            return

        title, sort_key = categories[category]
        ranked = sorted(db.values(), key=sort_key, reverse=True)[:10]

        await session.send(f"{{bold}}{{yellow}}=== ENDLESS DUNGEON LEADERBOARD: {title} ===")
        for idx, p in enumerate(ranked, start=1):
            deepest = p.get("max_floor", p.get("floor", 1))
            kills = p.get("kills", 0)
            xp = p.get("xp", 0)
            gold = p.get("gold", 0)
            online = "{green}[ON]" if p["nick"] in self.bot.sessions else "{gray}[OFF]"
            medal = "{yellow}" if idx == 1 else ("{white}" if idx in (2, 3) else "{cyan}")

            await session.send(
                f"  {medal}#{idx:<2} {p['name']:<13} | {{bold}}F{deepest:<2}{{reset}}{medal} | "
                f"Kills: {kills:<4} | XP: {xp:<6} | Gold: {gold:<6}g | Lvl {p['level']} {p['class']:<7} {online}"
            )
        await session.send("{gray}View other boards: top floor | top kills | top xp | top gold")

    async def cmd_open_chest(self, session):
        p = session.player
        world = self.bot.plugins["world_engine"]
        room = world.get_room(p["floor"], p["coord"])
        chest = room.get("chest")
        if not chest:
            await session.send("{gray}There is no chest here.")
            return
        if chest["opened"]:
            await session.send("{gray}The chest has already been looted.")
            return

        chest["opened"] = True
        p["gold"] += chest["gold"]
        p["inventory"].extend(chest["items"])
        world.save_floor(p["floor"])
        self.bot.plugins["d20_engine"].save_player(p)
        self.bot.log(chest["items"])
        chest_items = ', '.join(chest['items'])
        await session.send(f"{{bold}}{{yellow}}You pry open the chest and find {chest['gold']} gold.")
        await session.send(f"{{bold}}{{yellow}}{chest_items}")

    async def cmd_stairs(self, session):
        p = session.player
        world = self.bot.plugins["world_engine"]
        room = world.get_room(p["floor"], p["coord"])

        if room["stairs_down"]:
            if room["stairs_locked"]:
                if "floor_key" in p["inventory"]:
                    p["inventory"].remove("floor_key")
                    room["stairs_locked"] = False
                    world.save_floor(p["floor"])
                    await session.send("{green}You turn the Runed Stairwell Key in the lock. The gate grinds open!")
                else:
                    await session.send("{red}The stairwell gate is sealed! Find the 'floor_key' on this level.")
                    return
            next_floor = p["floor"] + 1
            world.ensure_floor(next_floor)        
            d20 = self.bot.plugins["d20_engine"]
            all_players = d20.get_players_db().values()
            server_record = max((pl.get("max_floor", 1) for pl in all_players), default=1)
            p["floor"] = next_floor
            p["coord"] = "0,0"
            is_new_personal = next_floor > p.get("max_floor", 1)
            d20.save_player(p)
            await session.send(f"{{bold}}{{magenta}}You descend to Dungeon Floor {p['floor']}...")
            if next_floor > server_record:
                await session.send(f"{{bold}}{{yellow}}*** NEW SERVER RECORD! You are the first hero to reach Floor {next_floor}! ***")
            elif is_new_personal:
                await session.send(f"{{cyan}}New personal record: Deepest Floor F{next_floor}!")
            await self.cmd_look(session)                    

        elif room["stairs_up"]:
            p["floor"] -= 1
            p["coord"] = "4,4"
            self.bot.plugins["d20_engine"].save_player(p)
            await session.send(f"{{bold}}{{magenta}}You ascend to Dungeon Floor {p['floor']}...")
            await self.cmd_look(session)
        else:
            await session.send("{gray}There are no stairs here.")
            
        party_plugin = self.bot.plugins.get("party_engine")
        if party_plugin:
            party = party_plugin.get_party_by_nick(session.nick)
            if party and party["leader"] == session.nick.lower() and party["follow"]:
                for ally_sess in party_plugin.get_online_party_sessions(party):
                    if ally_sess is session:
                        continue
                    ap = ally_sess.player
                    if ap["floor"] == old_floor and ap["coord"] == old_coord:
                        ap["coord"] = new_coord
                        self.bot.plugins["d20_engine"].save_player(ap)
                        await ally_sess.send(f"{{cyan}}You follow party leader {p['name']} {direction}.")
                        await self.cmd_look(ally_sess)


    async def cmd_inv(self, session):
        p = session.player
        await session.send(f"{{cyan}}Gold: {p['gold']}g")
        self.bot.log(p["inventory"])
        await session.send(f"Inventory: {', '.join(p['inventory']) or 'Empty'}")

    async def cmd_get(self, session, item_key: str):
        p = session.player
        world = self.bot.plugins["world_engine"]
        room = world.get_room(p["floor"], p["coord"])
        if item_key not in room["items"]:
            await session.send("{red}That item isn't here.")
            return
        room["items"].remove(item_key)
        p["inventory"].append(item_key)
        world.save_floor(p["floor"])
        self.bot.plugins["d20_engine"].save_player(p)
        await session.send(f"{{green}}Picked up {item_key}.")

    async def cmd_drop(self, session, item_key: str):
        p = session.player
        if item_key not in p["inventory"]:
            await session.send("{red}You don't have that item.")
            return
        world = self.bot.plugins["world_engine"]
        room = world.get_room(p["floor"], p["coord"])
        p["inventory"].remove(item_key)
        room["items"].append(item_key)
        world.save_floor(p["floor"])
        self.bot.plugins["d20_engine"].save_player(p)
        await session.send(f"{{gray}}Dropped {item_key}.")

    async def cmd_shop(self, session):
        p = session.player
        room = self.bot.plugins["world_engine"].get_room(p["floor"], p["coord"])
        if not room["shop"]:
            await session.send("{red}There is no merchant here.")
            return
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        await session.send("{yellow}=== Quartermaster's Wares ===")
        for k, v in bp["items"].items():
            if v["value"] > 0:
                await session.send(f"  {{cyan}}{k:<15} {{white}}{v['name']:<24} {{green}}{v['value']}g")

    async def cmd_buy(self, session, item_key: str):
        p = session.player
        room = self.bot.plugins["world_engine"].get_room(p["floor"], p["coord"])
        if not room["shop"]:
            await session.send("{red}No shop here.")
            return
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        item = bp["items"].get(item_key)
        if not item or item["value"] <= 0:
            await session.send("{red}Item not sold here.")
            return
        if p["gold"] < item["value"]:
            await session.send("{red}Not enough gold.")
            return
        p["gold"] -= item["value"]
        p["inventory"].append(item_key)
        self.bot.plugins["d20_engine"].save_player(p)
        await session.send(f"{{green}}Bought {item['name']} for {item['value']}g.")

    async def cmd_sell(self, session, item_key: str):
        p = session.player
        room = self.bot.plugins["world_engine"].get_room(p["floor"], p["coord"])
        if not room["shop"] or item_key not in p["inventory"]:
            await session.send("{red}Cannot sell that here.")
            return
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        item = bp["items"].get(item_key, {"value": 2})
        price = max(1, item["value"] // 2)
        p["inventory"].remove(item_key)
        p["gold"] += price
        self.bot.plugins["d20_engine"].save_player(p)
        await session.send(f"{{green}}Sold {item_key} for {price}g.")
