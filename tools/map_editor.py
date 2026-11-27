import curses
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.database import JSONDatabase

def main(stdscr):
    db = JSONDatabase()
    floor = 1
    cx, cy = 0, 0

    while True:
        fpath = db.world_dir / f"floor_{floor}.json"
        if not fpath.exists():
            floor = 1
            fpath = db.world_dir / "floor_1.json"
        world = db.load_json(fpath)
        rooms = world.get("rooms", {})

        stdscr.clear()
        stdscr.addstr(0, 0, f"=== MULTI-FLOOR DUNGEON MAP EDITOR (Floor {floor}) ===", curses.A_BOLD)
        stdscr.addstr(1, 0, "[Arrows] Move  [</>] Switch Floor  [C] Toggle Chest  [S] Toggle Shop  [T] Edit Title  [Q] Save & Quit")

        for y in range(5):
            for x in range(5):
                coord = f"{x},{y}"
                r = rooms.get(coord, {})
                glyph = "."
                if r.get("shop"): glyph = "$"
                elif r.get("stairs_down"): glyph = ">"
                elif r.get("stairs_up"): glyph = "<"
                elif r.get("chest"): glyph = "C"

                attr = curses.A_REVERSE if (x == cx and y == cy) else curses.A_NORMAL
                stdscr.addstr(4 + y, 4 + x * 4, f"[{glyph}]", attr)

        cur = rooms.get(f"{cx},{cy}", {})
        stdscr.addstr(11, 2, f"Coord: {cx},{cy} | Title: {cur.get('title')}")
        stdscr.addstr(12, 2, f"Desc:  {cur.get('desc')}")
        stdscr.addstr(13, 2, f"Items: {cur.get('items')} | Chest: {bool(cur.get('chest'))} | Shop: {cur.get('shop')}")

        ch = stdscr.getch()
        if ch in (ord('q'), ord('Q')):
            db.atomic_save(fpath, world)
            break
        elif ch == curses.KEY_RIGHT: cx = min(4, cx + 1)
        elif ch == curses.KEY_LEFT: cx = max(0, cx - 1)
        elif ch == curses.KEY_DOWN: cy = min(4, cy + 1)
        elif ch == curses.KEY_UP: cy = max(0, cy - 1)
        elif ch == ord('>'):
            db.atomic_save(fpath, world)
            if (db.world_dir / f"floor_{floor+1}.json").exists():
                floor += 1
        elif ch == ord('<') and floor > 1:
            db.atomic_save(fpath, world)
            floor -= 1
        elif ch in (ord('c'), ord('C')):
            cur["chest"] = None if cur.get("chest") else {"opened": False, "locked": False, "gold": 50, "items": ["mana_potion"]}
        elif ch in (ord('s'), ord('S')):
            cur["shop"] = not cur.get("shop", False)
        elif ch in (ord('t'), ord('T')):
            curses.echo()
            stdscr.addstr(15, 2, "New Room Title: ")
            new_t = stdscr.getstr().decode("utf-8").strip()
            curses.noecho()
            if new_t:
                cur["title"] = new_t

if __name__ == "__main__":
    curses.wrapper(main)

