"""To manage both monster templates (data/blueprints.json -> "monsters") and live/spawned 
dungeon NPCs (data/world/npcs.json), here is a standalone Linux curses NPC Creator & 
Editor (tools/npc_editor.py).
It includes a two-tab workspace (Tab to switch):
1. Monster Blueprints (blueprints.json): Create, edit, clone, or delete monster 
archetypes (name, hp, ac, atk_bonus, dmg, xp, gold range, and drops list) used by 
procedural floor generators and cast summon.
2. Active World NPCs (data/world/npcs.json): Inspect, edit, relocate (floor, coord), 
heal/buff, delete, or spawn custom boss/roaming NPCs directly onto any floor and room 
coordinate—saving atomically so your running bot picks up changes cleanly.

tools/npc_editor.py

Save this file as tools/npc_editor.py and run it from your project root (python3 tools/npc_editor.py):
python"""
import curses
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.database import JSONDatabase


def prompt_input(stdscr, prompt_text: str, default: str = "") -> str:
    h, w = stdscr.getmaxyx()
    curses.echo()
    curses.curs_set(1)
    stdscr.addstr(h - 2, 2, " " * (w - 4))
    stdscr.addstr(h - 2, 2, f"{prompt_text} [{default}]: ", curses.A_BOLD)
    stdscr.refresh()
    raw = stdscr.getstr(h - 2, len(prompt_text) + len(default) + 6, 48).decode("utf-8", errors="ignore").strip()
    curses.noecho()
    curses.curs_set(0)
    return raw if raw else default


def main(stdscr):
    curses.curs_set(0)
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_YELLOW, -1)
    curses.init_pair(3, curses.COLOR_GREEN, -1)
    curses.init_pair(4, curses.COLOR_RED, -1)
    curses.init_pair(5, curses.COLOR_MAGENTA, -1)

    db = JSONDatabase()
    npcs_file = db.world_dir / "npcs.json"

    bp = db.load_json(db.blueprints_file)
    bp.setdefault("monsters", {})
    live_npcs = db.load_json(npcs_file, {})

    mode = "blueprints"  # "blueprints" or "live"
    idx = 0
    status_msg = "Loaded NPC Creator & World Monster Editor."

    while True:
        stdscr.clear()
        h, w = stdscr.getmaxyx()

        # Header & Tab Bar
        tab_bp = "[1: MONSTER BLUEPRINTS]" if mode == "blueprints" else " 1: Monster Blueprints "
        tab_live = "[2: LIVE WORLD NPCs]" if mode == "live" else " 2: Live World NPCs "
        stdscr.addstr(1, 2, "PY-IRC D20 — EXTERNAL CURSES NPC CREATOR & EDITOR", curses.color_pair(1) | curses.A_BOLD)
        stdscr.addstr(2, 2, f"{tab_bp}   {tab_live}   (Press TAB to switch)", curses.color_pair(2) | curses.A_BOLD)

        if mode == "blueprints":
            keys = sorted(bp["monsters"].keys())
            if idx >= len(keys):
                idx = max(0, len(keys) - 1)

            # Left Pane: Blueprint List
            stdscr.addstr(4, 2, f"Templates ({len(keys)}):", curses.A_UNDERLINE)
            for i, k in enumerate(keys[: max(1, h - 10)]):
                m = bp["monsters"][k]
                attr = curses.A_REVERSE | curses.color_pair(2) if i == idx else curses.A_NORMAL
                stdscr.addstr(5 + i, 2, f" {k:<18} | {m['name'][:18]:<18} ", attr)

            # Right Pane: Selected Blueprint Details
            if keys:
                cur_key = keys[idx]
                m = bp["monsters"][cur_key]
                rx = 46
                stdscr.addstr(4, rx, f"BLUEPRINT KEY: {cur_key}", curses.color_pair(3) | curses.A_BOLD)
                stdscr.addstr(6, rx, f"[N] Name         : {m.get('name', cur_key)}")
                stdscr.addstr(7, rx, f"[H] Base HP      : {m.get('hp', 10)}")
                stdscr.addstr(8, rx, f"[A] Armor Class  : {m.get('ac', 10)}")
                stdscr.addstr(9, rx, f"[B] Attack Bonus : +{m.get('atk_bonus', 1)}")
                stdscr.addstr(10, rx, f"[D] Damage Dice  : {m.get('dmg', '1d6')}")
                stdscr.addstr(11, rx, f"[X] Base XP      : {m.get('xp', 25)}")
                stdscr.addstr(12, rx, f"[G] Gold Range   : {m.get('gold', [1, 10])}")
                stdscr.addstr(13, rx, f"[L] Loot Drops   : {', '.join(m.get('drops', [])) or 'None'}")
                stdscr.addstr(15, rx, "Press [P] to spawn an instance of this monster into the live world!", curses.color_pair(5))

            stdscr.addstr(
                h - 4, 2,
                "[Up/Dn] Select  [C] Create New  [N/H/A/B/D/X/G/L] Edit Field  [P] Spawn Live  [Del/K] Delete  [S] Save  [Q] Quit",
                curses.color_pair(1)
            )

        else:
            keys = sorted(live_npcs.keys(), key=lambda k: (live_npcs[k].get("floor", 1), live_npcs[k].get("coord", "0,0")))
            if idx >= len(keys):
                idx = max(0, len(keys) - 1)

            # Left Pane: Live Spawned NPCs
            stdscr.addstr(4, 2, f"Active World NPCs ({len(keys)}):", curses.A_UNDERLINE)
            for i, k in enumerate(keys[: max(1, h - 10)]):
                n = live_npcs[k]
                attr = curses.A_REVERSE | curses.color_pair(2) if i == idx else curses.A_NORMAL
                label = f" F{n.get('floor',1)}@{n.get('coord','0,0'):<3} | {n.get('name','NPC')[:22]:<22} "
                stdscr.addstr(5 + i, 2, label, attr)

            # Right Pane: Selected Live NPC Details
            if keys:
                cur_key = keys[idx]
                n = live_npcs[cur_key]
                rx = 46
                stdscr.addstr(4, rx, f"LIVE NPC ID: {cur_key}", curses.color_pair(5) | curses.A_BOLD)
                stdscr.addstr(6, rx, f"[N] Name         : {n.get('name', 'Unknown')}")
                stdscr.addstr(7, rx, f"[F] Floor        : {n.get('floor', 1)}")
                stdscr.addstr(8, rx, f"[R] Room Coord   : {n.get('coord', '0,0')}")
                stdscr.addstr(9, rx, f"[H] Current/MaxHP: {n.get('hp', 10)} / {n.get('max_hp', 10)}")
                stdscr.addstr(10, rx, f"[A] Armor Class  : {n.get('ac', 10)}")
                stdscr.addstr(11, rx, f"[B] Attack Bonus : +{n.get('atk_bonus', 1)}")
                stdscr.addstr(12, rx, f"[D] Damage Dice  : {n.get('dmg', '1d6')}")
                stdscr.addstr(13, rx, f"[X] XP / Gold    : {n.get('xp', 25)} XP | {n.get('gold', 10)}g")
                stdscr.addstr(14, rx, f"[L] Loot Drops   : {', '.join(n.get('drops', [])) or 'None'}")

            stdscr.addstr(
                h - 4, 2,
                "[Up/Dn] Select  [C] Spawn Custom  [N/F/R/H/A/B/D/X/L] Edit  [Del/K] Remove  [S] Save  [Q] Quit",
                curses.color_pair(1)
            )

        stdscr.addstr(h - 1, 2, f"Status: {status_msg}", curses.color_pair(3))
        stdscr.refresh()

        ch = stdscr.getch()

        if ch in (ord("q"), ord("Q")):
            break
        elif ch == 9:  # TAB switches between Blueprints and Live World NPCs
            mode = "live" if mode == "blueprints" else "blueprints"
            idx = 0
            status_msg = f"Switched to {mode.upper()} mode."
        elif ch == curses.KEY_UP and keys:
            idx = (idx - 1) % len(keys)
        elif ch == curses.KEY_DOWN and keys:
            idx = (idx + 1) % len(keys)
        elif ch in (ord("s"), ord("S")):
            db.atomic_save(db.blueprints_file, bp)
            db.atomic_save(npcs_file, live_npcs)
            status_msg = "Saved blueprints.json and world/npcs.json atomically!"

        # --- BLUEPRINT MODE ACTIONS ---
        elif mode == "blueprints":
            if ch in (ord("c"), ord("C")):
                new_key = prompt_input(stdscr, "New Monster Key (snake_case)", "shadow_stalker").lower().replace(" ", "_")
                if new_key:
                    bp["monsters"][new_key] = {
                        "name": new_key.replace("_", " ").title(),
                        "hp": 18,
                        "ac": 12,
                        "atk_bonus": 3,
                        "dmg": "1d8+1",
                        "xp": 45,
                        "gold":,
                        "drops": ["health_potion"]
                    }
                    keys = sorted(bp["monsters"].keys())
                    idx = keys.index(new_key)
                    status_msg = f"Created blueprint '{new_key}'."

            elif keys:
                cur_key = keys[idx]
                m = bp["monsters"][cur_key]

                if ch in (ord("n"), ord("N")):
                    m["name"] = prompt_input(stdscr, "Monster Display Name", m["name"])
                elif ch in (ord("h"), ord("H")):
                    val = prompt_input(stdscr, "Base HP", str(m["hp"]))
                    if val.isdigit(): m["hp"] = int(val)
                elif ch in (ord("a"), ord("A")):
                    val = prompt_input(stdscr, "Armor Class (AC)", str(m["ac"]))
                    if val.isdigit(): m["ac"] = int(val)
                elif ch in (ord("b"), ord("B")):
                    val = prompt_input(stdscr, "Attack Bonus", str(m["atk_bonus"]))
                    if val.lstrip("-").isdigit(): m["atk_bonus"] = int(val)
                elif ch in (ord("d"), ord("D")):
                    m["dmg"] = prompt_input(stdscr, "Damage Dice (e.g. 1d8+2)", m["dmg"])
                elif ch in (ord("x"), ord("X")):
                    val = prompt_input(stdscr, "Base XP Reward", str(m["xp"]))
                    if val.isdigit(): m["xp"] = int(val)
                elif ch in (ord("g"), ord("G")):
                    raw_g = prompt_input(stdscr, "Gold Min,Max (e.g. 10,30)", f"{m['gold']},{m['gold']}")
                    parts = [p.strip() for p in raw_g.split(",")]
                    if len(parts) == 2 and parts.isdigit() and parts.isdigit():
                        m["gold"] = [int(parts), int(parts)]
                elif ch in (ord("l"), ord("L")):
                    raw_d = prompt_input(stdscr, "Drop Item Keys (comma-separated)", ",".join(m.get("drops", [])))
                    m["drops"] = [d.strip() for d in raw_d.split(",") if d.strip()]
                elif ch in (ord("p"), ord("P")):
                    flr = prompt_input(stdscr, "Spawn on Floor #", "1")
                    crd = prompt_input(stdscr, "Spawn at Coord (0,0 to 4,4)", "2,2")
                    f_num = int(flr) if flr.isdigit() else 1
                    uid = f"npc_{f_num}_{crd}_{random.randint(1000, 9999)}"
                    live_npcs[uid] = {
                        "id": uid,
                        "proto": cur_key,
                        "name": m["name"],
                        "floor": f_num,
                        "coord": crd,
                        "hp": m["hp"],
                        "max_hp": m["hp"],
                        "ac": m["ac"],
                        "atk_bonus": m["atk_bonus"],
                        "dmg": m["dmg"],
                        "xp": m["xp"],
                        "gold": random.randint(*m["gold"]),
                        "drops": list(m.get("drops", []))}
                    status_msg = f"Spawned {m['name']} on Floor {f_num} @ {crd} (Press S to save)."
                elif ch in (curses.KEY_DC, ord("k"), ord("K")):
                    del bp["monsters"][cur_key]
                    status_msg = f"Deleted blueprint '{cur_key}'."
    # --- LIVE WORLD NPC MODE ACTIONS ---
        elif mode == "live":
            if ch in (ord("c"), ord("C")):
                name = prompt_input(stdscr, "Custom Live NPC Name", "Ancient Wyrm")
                flr = prompt_input(stdscr, "Floor #", "1")
                crd = prompt_input(stdscr, "Room Coord (x,y)", "4,4")
                f_num = int(flr) if flr.isdigit() else 1
                uid = f"npc_custom_{random.randint(10000, 99999)}"
                live_npcs[uid] = {
                "id": uid,
                "proto": "custom",
                "name": name,
                "floor": f_num,
                "coord": crd,
                "hp": 60,
                "max_hp": 60,
                "ac": 15,
                "atk_bonus": 6,
                "dmg": "2d8+3",
                "xp": 250,
                "gold": 120,
                "drops": ["onyx_gem"]
                }
                status_msg = f"Spawned custom NPC '{name}' on Floor {f_num} @ {crd}."
            elif keys:
                cur_key = keys[idx]
                n = live_npcs[cur_key]
                if ch in (ord("n"), ord("N")):
                    n["name"] = prompt_input(stdscr, "NPC Name", n["name"])
                elif ch in (ord("f"), ord("F")):
                    val = prompt_input(stdscr, "Floor Number", str(n["floor"]))
                    if val.isdigit(): n["floor"] = int(val)
                elif ch in (ord("r"), ord("R")):
                    n["coord"] = prompt_input(stdscr, "Room Coord (0,0 - 4,4)", n["coord"])
                elif ch in (ord("h"), ord("H")):
                    val = prompt_input(stdscr, "Max HP (also restores HP)", str(n["max_hp"]))
                    if val.isdigit():
                        n["max_hp"] = int(val)
                        n["hp"] = int(val)
                elif ch in (ord("a"), ord("A")):
                    val = prompt_input(stdscr, "Armor Class (AC)", str(n["ac"]))
                    if val.isdigit(): n["ac"] = int(val)
                elif ch in (ord("b"), ord("B")):
                    val = prompt_input(stdscr, "Attack Bonus", str(n["atk_bonus"]))
                    if val.lstrip("-").isdigit(): n["atk_bonus"] = int(val)
                elif ch in (ord("d"), ord("D")):
                    n["dmg"] = prompt_input(stdscr, "Damage Dice", n["dmg"])
                elif ch in (ord("x"), ord("X")):
                    xp_v = prompt_input(stdscr, "XP Reward", str(n["xp"]))
                    gp_v = prompt_input(stdscr, "Gold Drop", str(n["gold"]))
                    if xp_v.isdigit(): n["xp"] = int(xp_v)
                    if gp_v.isdigit(): n["gold"] = int(gp_v)
                elif ch in (ord("l"), ord("L")):
                    raw_d = prompt_input(stdscr, "Loot Drops (comma-separated)", ",".join(n.get("drops", [])))
                    n["drops"] = [d.strip() for d in raw_d.split(",") if d.strip()]
                elif ch in (curses.KEY_DC, ord("k"), ord("K")):
                    del live_npcs[cur_key]
                    status_msg = f"Removed live NPC '{cur_key}'."

if __name__ == "__main__":
curses.wrapper(main)



"""
---

### How to Apply Edits to a Running Bot

1. Run `python3 tools/npc_editor.py` in your terminal.
2. Create or edit monster archetypes under **Tab 1 (`Monster Blueprints`)**, or 
spawn/relocate custom bosses under **Tab 2 (`Live World NPCs`)**, then press **`S`** 
to save atomically.
3. If the bot is currently running, send `/msg SudDungeonBot reload world_engine` 
via Private Message (no `!`) so `world_engine` immediately loads your updated 
`data/world/npcs.json` without restarting the bot.
"""