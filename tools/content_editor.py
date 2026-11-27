tools/content_editor.py (External Curses Spell & Magic Item Editor)
python

import curses
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core.database import JSONDatabase

def main(stdscr):
    db = JSONDatabase()
    bp = db.load_json(db.blueprints_file)
    mode = "items"  # "items" or "spells"
    idx = 0

    while True:
        stdscr.clear()
        collection = bp[mode]
        keys = list(collection.keys())
        stdscr.addstr(0, 0, f"=== EXTERNAL CURSES {mode.upper()} BLUEPRINT EDITOR ===", curses.A_BOLD)
        stdscr.addstr(1, 0, "[TAB] Switch Items/Spells [N] Add New [D] Delete [Q] Save & Quit")
        for i, k in enumerate(keys):
            entry = collection[k]
            prefix = "-> " if i == idx else " "
            stdscr.addstr(3 + i, 2, f"{prefix}{k}: {entry}")
        stdscr.refresh()
        ch = stdscr.getch()
        if ch in (ord('q'), ord('Q')):
            db.atomic_save(db.blueprints_file, bp)
            break
        elif ch == 9: # TAB
            mode = "spells" if mode == "items" else "items"
            idx = 0
        elif ch == curses.KEY_DOWN and keys:
            idx = (idx + 1) % len(keys)
        elif ch == curses.KEY_UP and keys:
            idx = (idx - 1) % len(keys)
        elif ch in (ord('d'), ord('D')) and keys:
            del collection[keys[idx]]
            idx = max(0, idx - 1)
        elif ch in (ord('n'), ord('N')):
            curses.echo()
            stdscr.addstr(18, 2, "Key ID (e.g. storm_staff / lightning): ")
            key_id = stdscr.getstr().decode("utf-8").strip().lower()
            stdscr.addstr(19, 2, "Display Name: ")
            disp = stdscr.getstr().decode("utf-8").strip()
            stdscr.addstr(20, 2, "Dice (e.g. 2d8): ")
            dice = stdscr.getstr().decode("utf-8").strip() or "1d8"
            curses.noecho()
            if key_id and disp:
                if mode == "items":
                    collection[key_id] = {"name": disp, "type": "weapon", 
                    "dice": dice, "bonus": 2, "value": 200, 
                    "desc": "Custom forged item."}
                else:
                    collection[key_id] = {"name": disp, "mp": 10, 
                    "dice": dice, "stat": "INT", "type": "damage", 
                    "desc": "Custom arcane spell."}
                    
                    
                    
if __name__ == "__main__":
curses.wrapper(main)
