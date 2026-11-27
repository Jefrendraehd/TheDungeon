from core.base_plugin import BasePlugin

HELP_CATEGORIES = {
    "move": {
        "title": "EXPLORATION & DUNGEON NAVIGATION",
        "desc": "How to navigate the endless 5x5 procedural dungeon floors and interact with objects.",
        "commands": {
            "look": ("look (or l)", "Inspect your current room, exits, allies, chests, items, and hostiles."),
            "north": ("north / south / east / west (n/s/e/w)", "Move one room in that direction. Party members follow if leader follow is ON."),
            "open": ("open", "Open a treasure chest in the current room. Locked chests require a lockpick or key."),
            "stairs": ("stairs (or climb)", "Descend to the next endless floor at (4,4) or ascend at (0,0). Requires 'floor_key' to unlock descending gates."),
            "respawn": ("respawn (or timer)", "Check the exact countdown timer until your current floor resets its chests and monsters."),
        }
    },
    "combat": {
        "title": "D20 TURN-BASED COMBAT & MAGIC",
        "desc": "Engage floor monsters and bosses using D20 attack rolls, Armor Class (AC), and class spells.",
        "commands": {
            "attack": ("attack [target] (or kill / k)", "Roll 1d20 + STR/DEX mod + weapon bonus against enemy AC. Enemies counterattack each round."),  
            "cast": ("cast <spell> [target]", "Cast a spell (e.g., 'cast fireball', 'cast heal Alice', 'cast summon', or 'cast summon goblin' to bind a weakened foe)."),
            "flee": ("flee (or run)", "Attempt a DEX check to escape combat into a random adjacent room."),
            "inspect": ("inspect <item> (or examine)", "Inspect stats, bonuses, and gold value of procedural magic gear."),
            "map": ("map (or m)", "Display a 5x5 ASCII minimap of explored rooms, chests, stairs, and party members."),
        }
    },
    "items": {
        "title": "INVENTORY, EQUIPMENT & SHOPS",
        "desc": "Manage looted gear, drink potions, and trade with Quartermaster merchants.",
        "commands": {
            "inv": ("inv (or inventory / i)", "List all carried items, potions, keys, and currently equipped weapon/armor."),
            "get": ("get <item> (or take)", "Pick up an item lying on the room floor (e.g., 'get floor_key')."),
            "drop": ("drop <item>", "Drop an item from your inventory onto the current room floor."),
            "equip": ("equip <item>", "Equip a weapon or armor piece to boost damage or Armor Class (AC)."),
            "use": ("use <potion> (or drink / quaff)", "Consume a healing or mana potion to restore HP or MP."),
            "shop": ("shop", "View items for sale and sell values when standing in a Quartermaster room (Floor 1 & every 5th floor)."),
            "buy": ("buy <item>", "Purchase an item from the Quartermaster using your gold."),
            "sell": ("sell <item>", "Sell an unequipped item from your inventory for gold."),
            "upgrade": ("upgrade [item] (or forge / anvil)", "View upgrade costs or spend gold at a Blacksmith Anvil (rest-stop rooms) to temper weapons/armor up to +15."),
            "socket": ("socket <gem> <item>", "Slot an elemental gem into a weapon or armor socket at any Blacksmith Anvil."),
        }
    },
    "party": {
        "title": "CO-OP PARTIES & GROUP PLAY",
        "desc": "Team up with up to 4 heroes in private sessions for shared XP, gold, healing, and group movement.",
        "commands": {
            "party": ("party <create|invite|accept|summon|decline|leave|kick|follow|status>", "Manage your co-op party. Example: 'party invite Bob' or 'party status'."),
            "p": ("p <message> (or pchat)", "Send a private message to all online members of your party across any floor."),
        }
    },
    "character": {
        "title": "CHARACTER SHEET, SAVES & LEADERBOARDS",
        "desc": "Track your D20 attributes, secure your character with a PIN, and view server-wide rankings.",
        "commands": {
            "stats": ("stats (or sheet / score)", "View your Level, Class, HP/MP, AC, D20 stats, equipped gear, spells, and deepest floor."),
            "top": ("top [floor|kills|xp|gold] (or ranks / leaderboard)", "View the top 10 heroes ranked by Deepest Floor, Monster Kills, XP, or Gold."),
            "save": ("save", "Force an immediate save of your character and world state (auto-saves after every command)."),
            "setpin": ("setpin <code_word>", "Protect your character with a secret PIN required whenever you reconnect."),
        }
    },
    "session": {
        "title": "PRIVATE CONNECTION & SESSION COMMANDS",
        "desc": "All gameplay is strictly private (no leading '!').",
        "commands": {
            "dcc": ("/dcc chat <bot>  OR  /msg <bot> dcc", "Start a full ANSI-colored private DCC CHAT session."),
            "play": ("/msg <bot> play  OR  continue", "Play or resume your character directly via standard IRC Private Messages."),
            "quit": ("quit (or exit)", "Save all progress and cleanly close your private dungeon session."),
        }
    }
}


class Plugin(BasePlugin):
    name = "help_system"

    async def on_dcc_command(self, session, cmd: str, args: list[str]) -> bool:
        if cmd not in ("help", "?", "manual", "commands"):
            return False
        args = " ".join(args)
        topic = args.lower() if args else ""

        if not topic:
            await self.send_overview(session)
            return True

        # 1. Check if topic matches a category (or partial category prefix)
        for cat_key, cat_data in HELP_CATEGORIES.items():
            if topic == cat_key or cat_key.startswith(topic):
                await self.send_category(session, cat_key, cat_data)
                return True

        # 2. Check if topic matches a specific command across all categories
        for cat_key, cat_data in HELP_CATEGORIES.items():
            for cmd_key, (syntax, desc) in cat_data["commands"].items():
                if topic == cmd_key or topic in syntax.lower():
                    await session.send(f"{{bold}}{{yellow}}=== COMMAND HELP: {cmd_key.upper()} ===")
                    await session.send(f"{{cyan}}Category : {{white}}{cat_data['title']}")
                    await session.send(f"{{cyan}}Usage    : {{green}}{syntax}")
                    await session.send(f"{{cyan}}Details  : {{white}}{desc}")
                    return True

        await session.send(f"{{red}}No help entry found for '{{white}}{topic}{{red}}'. Type {{white}}help{{red}} to see all topics.")
        return True

    async def send_overview(self, session):
        await session.send("{bold}{cyan}====================================================")
        await session.send("{bold}{yellow}       PY-IRC ENDLESS D20 DUNGEON — HELP MANUAL")
        await session.send("{bold}{cyan}====================================================")
        await session.send("{white}All commands are {bold}private only{reset}{white} and use {bold}NO leading '!'{reset}{white}.")
        await session.send("")
        for cat_key, cat_data in HELP_CATEGORIES.items():
            cmd_list = ", ".join(cat_data["commands"].keys())
            await session.send(f"  {{bold}}{{yellow}}help {cat_key:<10}{{reset}} {{gray}}-> {{white}}{cmd_list}")
        await session.send("")
        await session.send("{cyan}Tip: Type {white}help <category>{cyan} (e.g., {white}help combat{cyan}) or {white}help <command>{cyan} (e.g., {white}help cast{cyan}).")

    async def send_category(self, session, cat_key: str, cat_data: dict):
        await session.send(f"\n{{bold}}{{yellow}}=== {cat_data['title']} ===")
        await session.send(f"{{gray}}{cat_data['desc']}\n")
        for cmd_key, (syntax, desc) in cat_data["commands"].items():
            await session.send(f"  {{bold}}{{green}}{syntax}{{reset}}")
            await session.send(f"    {{white}}{desc}")

