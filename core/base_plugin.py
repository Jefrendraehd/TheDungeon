from abc import ABC

class BasePlugin(ABC):
    name = "base"
    version = "1.0"

    def __init__(self, bot):
        self.bot = bot

    async def on_load(self):
        """Called when the plugin is loaded or reloaded."""
        pass

    async def on_unload(self):
        """Cleanup background tasks before reload/shutdown."""
        pass

    async def on_irc_message(self, prefix: str, command: str, params: list[str]):
        """Handle raw IRC protocol messages."""
        pass

    async def on_dcc_connect(self, session):
        """Triggered when a player establishes a DCC CHAT socket."""
        pass

    async def on_dcc_command(self, session, cmd: str, args: list[str]) -> bool:
        """Return True if the command was handled."""
        return False

    async def on_tick(self, tick_count: int):
        if self.bot.log_level > 0:
            self.bot.log(f"{"name"}: Entered on_tick event.")
            
        """Global asynchronous game loop pulse (1.0s interval)."""
        pass


