from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    name = "channel_triggers"

    async def on_channel_message(self, nick: str, channel: str, text: str) -> bool:
        parts = text.strip().split()
        if not parts:
            return False

        cmd = parts[0].lower()
        arg = parts[1].lower() if len(parts) > 1 else ""

        if cmd == "!start":
            dcc = getattr(self.bot, "dcc", None) or self.bot.plugins.get("dcc_manager")
            if not dcc:
                await self.bot.notice(nick, "Dungeon session manager is currently unavailable.")
                return True

            existing = next((s for n, s in self.bot.sessions.items() if n.lower() == nick.lower()), None)
            if existing:
                await existing.send("{cyan}You already have an active dungeon session! Type {white}look{cyan} or {white}help{cyan} here.")
                await self.bot.notice(nick, "Your dungeon session is already open in our private window.")
                return True

            if arg == "dcc":
                await dcc.initiate_dcc_offer(nick)
                await self.bot.notice(nick, "Sending DCC CHAT offer for full ANSI colors! Accept the request in your IRC client.")
                return True

            session = dcc.get_or_create_pm_session(nick)
            await self.bot.notice(nick, f"Starting your private dungeon session! Check your PM window from {self.bot.nick}.")
            await dcc.welcome_session(session)
            return True

        return False


#from core.ansi import format_text

