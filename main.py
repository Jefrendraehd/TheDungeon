import asyncio
import signal
from core.database import JSONDatabase
from core.irc_client import IRCBot

async def main():
    db = JSONDatabase()
    bot = IRCBot(
        host="irc.dejatoons.net",
        port=6667,
        nick="TheDungeon",
        channel="#rpg-books",
        use_tls=False,
        sasl_user="",
        sasl_pass="",
        nickserv_pass="",
        owner_nicks=["jefren", "jefren_"],
        db=db
    )

    # Load plugins here...
    await bot.load_all_plugins()
    #bot.log("Plugins loaded.")
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    
    def _signal_handler(sig_name: str):
        bot.log(f"[SYS] Received {sig_name}; triggering graceful QUIT...")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler, sig.name)
        except NotImplementedError:
            pass  # Fallback for non-POSIX environments

    bot_task = asyncio.create_task(bot.run_forever())
    await stop_event.wait()
    await bot.shutdown("Shutting down cleanly")
    bot_task.cancel()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
