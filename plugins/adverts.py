from core.base_plugin import BasePlugin
from core.ansi import format_text



class Plugin(BasePlugin):
    name = "adverts"

    def __init__(self, bot):
        super().__init__(bot)
        self.advert_cycle = 0
        self.advert_period = 900

    async def on_tick(self, tick_count: int):
        if tick_count > 0 and tick_count % self.advert_period == 0:
            active_players = len(self.bot.sessions)
            d20 = self.bot.plugins.get("d20_engine")
            leader_txt = ""

            if d20:
                db = d20.get_players_db()
                if db:
                    players = list(db.values())
                    mode = self.advert_cycle % 4
                    self.advert_cycle += 1

                    if mode == 0:
                        top_p = max(players, key=lambda p: (p.get("max_floor", 1), p.get("xp", 0)))
                        leader_txt = f" | Deepest Delver: {{yellow}}{top_p['name']} (Floor {top_p.get('max_floor', 1)}){{reset}}"
                    elif mode == 1:
                        top_p = max(players, key=lambda p: (p.get("kills", 0), p.get("xp", 0)))
                        leader_txt = f" | Top Slayer: {{yellow}}{top_p['name']} ({top_p.get('kills', 0)} kills){{reset}}"
                    elif mode == 2:
                        top_p = max(players, key=lambda p: (p.get("xp", 0), p.get("level", 1)))
                        leader_txt = f" | Top XP: {{yellow}}{top_p['name']} ({top_p.get('xp', 0)} XP){{reset}}"
                    else:
                        top_p = max(players, key=lambda p: (p.get("gold", 0), p.get("max_floor", 1)))
                        leader_txt = f" | Richest Hero: {{yellow}}{top_p['name']} ({top_p.get('gold', 0)}g){{reset}}"

            """ msg = format_text(
                f"{{bold}}{{cyan}}[THEDUNGEON]{{reset}} Welcome. Will you ever find the bottom?\n"
                f"Active Players: {{green}}{active_players}{{reset}}{leader_txt}. "
                f"Play privately via {{yellow}}/dcc chat {self.bot.nick}{{reset}} or "
                f"{{yellow}}/msg {self.bot.nick} play{{reset}}. "
                f"Type {{yellow}}!start{{reset}} here (or {{yellow}}!start dcc{{reset}} for ANSI colors) to play privately! ",
                "irc")"""

            ADVERT_PERIOD = 900
            ADVERT_TEXT = [f"{{bold}}{{cyan}}[THEDUNGEON]{{reset}} Welcome to TheDungeon 2.0!! Will you ever find the bottom?",
               f"",
               f"Type {{yellow}}!start{{reset}} here (or {{yellow}}!start dcc{{reset}} for ANSI colors) to play privately! "]
            ACTIVITY    = f"Active Players: {{green}}{active_players}{{reset}}{leader_txt}."

            if active_players:
                ADVERT_TEXT[1] = ACTIVITY
            for entry in ADVERT_TEXT:
                if entry:
                    msg = format_text(entry, "irc")
                    await self.bot.privmsg(self.bot.channel, msg)
            #await self.bot.privmsg(self.bot.channel, msg)
            self.bot.log("Channel advertisment sent.")



