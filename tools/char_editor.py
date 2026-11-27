
import curses
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.database import JSONDatabase

def main(stdscr):
    curses.curs_set(1)
    db = JSONDatabase()
    players = db.load_json(db.players_file, {})
    idx = 0

    while True:
        stdscr.clear()
        keys = list(players.keys())
        stdscr.addstr(0, 0, "=== EXTERNAL CURSES CHARACTER CREATOR & EDITOR ===", curses.A_BOLD)
        stdscr.addstr(1, 0, "[N] New Character  [Up/Down] Select  [L] +1 Level  [G] +100 Gold  [D] Delete  [Q] Save & Quit")

        for i, k in enumerate(keys):
            p = players[k]
            prefix = "-> " if i == idx else "   "
            stdscr.addstr(3 + i, 2, f"{prefix}{p['name']} | Lvl {p['level']} {p['class']} | HP:{p['hp']}/{p['max_hp']} | Gold:{p['gold']}g")

        stdscr.refresh()
        ch = stdscr.getch()

        if ch in (ord('q'), ord('Q')):
            db.atomic_save(db.players_file, players)
            break
        elif ch == curses.KEY_DOWN and keys:
            idx = (idx + 1) % len(keys)
        elif ch == curses.KEY_UP and keys:
            idx = (idx - 1) % len(keys)
        elif ch in (ord('l'), ord('L')) and keys:
            p = players[keys[idx]]
            p["level"] += 1
            p["max_hp"] += 8
            p["hp"] = p["max_hp"]
        elif ch in (ord('g'), ord('G')) and keys:
            players[keys[idx]]["gold"] += 100
        elif ch in (ord('d'), ord('D')) and keys:
            del players[keys[idx]]
            idx = max(0, idx - 1)
        elif ch in (ord('n'), ord('N')):
            curses.echo()
            stdscr.addstr(18, 2, "Enter Nick/Name: ")
            name = stdscr.getstr().decode("utf-8").strip()
            stdscr.addstr(19, 2, "Class (Fighter/Mage/Rogue): ")
            cls = stdscr.getstr().decode("utf-8").strip().capitalize() or "Fighter"
            curses.noecho()
            if name:
                players[name.lower()] = {
                    "nick": name, "name": name, "class": cls, "level": 1, "xp": 0, "gold": 100,
                    "stats": {"STR": 14, "DEX": 14, "CON": 14, "INT": 14, "WIS": 12, "CHA": 10},
                    "hp": 14, "max_hp": 14, "mp": 20, "max_mp": 20, "ac": 14,
                    "floor": 1, "coord": "0,0", "inventory": ["health_potion", "flame_blade"],
                    "equipped": {"weapon": "flame_blade", "armor": None}, "spells": ["fireball", "heal"]
                }

if __name__ == "__main__":
    curses.wrapper(main)

