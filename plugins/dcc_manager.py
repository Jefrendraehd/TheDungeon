import asyncio
import socket
import struct
import time
import urllib.request
from core.base_plugin import BasePlugin
from core.ansi import format_text

class PlayerSession:
    """Unified private session supporting both DCC CHAT sockets and IRC Private Messages."""
    def __init__(self, bot, nick: str, mode: str = "dcc", reader=None, writer=None):
        self.bot = bot
        self.nick = nick
        self.mode = mode
        self.reader = reader
        self.writer = writer
        self.player = None
        self.state = "AUTH"
        self.temp_data = {}
        self.last_active = time.time()
        self.color_mode = "ansi" if mode == "dcc" else "irc"

    async def send(self, text: str):
        formatted = format_text(text, self.color_mode)
        if self.mode == "dcc":
            if not self.writer or self.writer.is_closing():
                return
            self.writer.write((formatted + "\r\n").encode("utf-8"))
            await self.writer.drain()
        else:
            for line in formatted.splitlines():
                if line.strip():
                    await self.bot.privmsg(self.nick, line)

    async def close(self):
        if self.player and "d20_engine" in self.bot.plugins:
            self.bot.plugins["d20_engine"].save_player(self.player)
        if self.mode == "dcc" and self.writer and not self.writer.is_closing():
            self.writer.close()
            await self.writer.wait_closed()
        self.bot.sessions.pop(self.nick, None)

class Plugin(BasePlugin):
    name = "dcc_manager"

    def __init__(self, bot):
        super().__init__(bot)
        self.public_ip = self._detect_ip()

    def _detect_ip(self) -> int:
        try:
            ip_str = urllib.request.urlopen("https://api.ipify.org", timeout=2).read().decode().strip()
        except Exception:
            # Fallback to local outbound interface IP instead of a hardcoded external IP
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.connect(("8.8.8.8", 80))
                    ip_str = s.getsockname()[0]
            except Exception:
                ip_str = "127.0.0.1"
        return struct.unpack("!I", socket.inet_aton(ip_str))[0]

    async def on_tick(self, tick_count: int):
        # Clean up idle PM sessions after 15 minutes of inactivity (progress is already saved)
        if tick_count % 60 == 0:
            now = time.time()
            for nick, sess in list(self.bot.sessions.items()):
                if sess.mode == "pm" and (now - sess.last_active) > 900:
                    await sess.send("{yellow}Session timed out due to inactivity. Progress saved—message 'play' anytime to continue.")
                    await sess.close()

    async def on_private_message(self, nick: str, msg: str) -> bool:
        #msg = text.strip()
        #self.bot.log("Message:")
        #self.bot.log(msg)

        if not msg:
            return False

        parts = msg.split()
        low_cmd = parts[0].lower()

        #self.bot.log(low_cmd)

        # --- ADMIN HOT-RELOAD & PLUGIN LIST (Owner Nicks Only) ---
        if low_cmd in ("reload", "plugins") and hasattr(self.bot, "is_owner") and self.bot.is_owner(nick):
            if low_cmd == "plugins":
                loaded = ", ".join(sorted(self.bot.plugins.keys())) or "None"
                await self.bot.privmsg(nick, f"[ADMIN] Loaded plugins ({len(self.bot.plugins)}): {loaded}")
                return True

            if len(parts) < 2:
                await self.bot.privmsg(nick, "[ADMIN] Usage: reload <plugin_name|all> (e.g., reload loot_engine)")
                return True

            target = parts[1].strip()
            if target == "all":
                ok, status_msg = await self.bot.reload_all_plugins()
            else:
                if target.endswith(".py"):
                    target = target[:-3]
                    ok, status_msg = await self.bot.reload_plugin(target)
                    
            prefix = "[ADMIN OK]" if ok else "[ADMIN ERR]"
            await self.bot.privmsg(nick, f"{prefix} {status_msg}")
            return True

        # 1. Handle incoming CTCP DCC CHAT request from a player 
        #(\x01DCC CHAT chat <ip> <port>\x01)
        
        if msg.startswith("\x01DCC CHAT"):
            parts = msg.strip("\x01").split()
            if len(parts) >= 5:
                try:
                    ip_int = int(parts)
                    port = int(parts)
                    ip_str = socket.inet_ntoa(struct.pack("!I", ip_int))
                    asyncio.create_task(self._connect_incoming_dcc(nick, ip_str, port))
                except Exception as exc:
                    await self.bot.notice(nick, f"Failed to parse DCC CHAT offer: {exc}")
            return True

        #self.bot.log("passed DCC check")

        # 2. Check if the user already has an active private session
        session = next((s for n, s in self.bot.sessions.items() if n.lower() == nick.lower()), None)

        #self.bot.log("passed session check")

        # 3. Allow "dcc" or "play" to spin up a new session if none exists
        if not session:
            if low_cmd == "dcc":
                await self.initiate_dcc_offer(nick)
                return True
            if low_cmd in ("play", "start", "continue"):
                session = self.get_or_create_pm_session(nick)
                await self.welcome_session(session)
                return True
            return False

        # 4. Route private line into the active session (onboarding, PIN check, or game command)
        #self.bot.log("dispatch session")
        await self.dispatch_session_input(session, msg)
        return True

    async def dispatch_session_input(self, session: PlayerSession, msg: str):
        parts = msg.strip().split()
        if not parts:
            return

        cmd = parts[0].lower()
        if len(parts) > 1:
            args = parts[1:]
        else:
            args = []

        # Clean session exit
        if cmd in ("quit", "exit"):
            if session.player and "d20_engine" in self.bot.plugins:
                self.bot.plugins["d20_engine"].save_player(session.player)
            await session.send("{yellow}Progress saved. Farewell, adventurer!")
            await session.close()
            return

        # Dispatch to all plugins implementing on_dcc_command (d20_engine, commands, combat_engine, party_engine, loot_engine, help_system)
        for plugin in list(self.bot.plugins.values()):
            if hasattr(plugin, "on_dcc_command"):
                handled = await plugin.on_dcc_command(session, cmd, args)
                if handled:
                    return

        if session.state == "PLAYING":
            await session.send(f"{{red}}Unknown command '{{white}}{cmd}{{red}}'. Type {{white}}help{{red}} for available commands.")

    async def on_irc_message(self, prefix: str, command: str, params: list[str]):
        if command == "QUIT":
            nick = prefix.split("!")
            if nick in self.bot.sessions:
                await self.bot.sessions[nick].close()
            return

        if command != "PRIVMSG":
            return
        nick = prefix.split("!")
        target, msg = params, params

        if target != self.nick:
            return

        if msg.startswith("\x01DCC CHAT chat ") and msg.endswith("\x01"):
            parts = msg.strip("\x01").split()
            ip_int = int(parts)
            port = int(parts)
            token = parts if len(parts) > 5 else None

            if port == 0 and token:
                await self._host_dcc(nick, passive_token=token)
            else:
                ip_str = socket.inet_ntoa(struct.pack("!I", ip_int))
                asyncio.create_task(self._connect_outbound(nick, ip_str, port))
            return

        clean = msg.strip()
        if not clean or clean.startswith("!"):
            return

        lower_cmd = clean.lower()

        if lower_cmd == "dcc":
            await self.bot.privmsg(nick, "Initiating private DCC CHAT session... Accept the prompt in your client.")
            await self._host_dcc(nick)
            return

        session = self.bot.sessions.get(nick)
        if not session:
            if lower_cmd in ("play", "continue", "resume", "enter", "start"):
                session = PlayerSession(self.bot, nick, mode="pm")
                self.bot.sessions[nick] = session
                await self._welcome_session(session)
            else:
                await self.bot.privmsg(nick, "Send 'dcc' for full ANSI DCC CHAT, or 'play' / 'continue' to resume via Private Message.")
            return

        if session.mode == "pm":
            session.last_active = time.time()
            await self._dispatch_command(session, clean)

    def get_or_create_pm_session(self, nick: str):
        """Returns an existing session for nick or spins up a new IRC Private Message session."""
        existing = next((s for n, s in self.bot.sessions.items() if n.lower() == nick.lower()), None)
        if existing:
            return existing

        # Uses your existing PlayerSession / DCCSession class in dcc_manager.py
        session = PlayerSession(bot=self.bot, nick=nick, mode="pm")
        self.bot.sessions[nick] = session
        return session

    async def welcome_session(self, session):
        """Sends the initial character creation or PIN resume greeting to a new session."""
        d20 = self.bot.plugins.get("d20_engine")
        db = d20.get_players_db() if d20 else {}
        existing_char = db.get(session.nick.lower())

        await session.send("{bold}{cyan}====================================================")
        await session.send("{bold}{yellow}     WELCOME THEDUNGEON! AN ENDLESS D20 DUNGEON")
        await session.send("{bold}{cyan}====================================================")
        await session.send("{gray}Type {white}help{gray} anytime for the interactive command manual.")

        if existing_char:
            session.state = "AUTH_PIN" if existing_char.get("pin") else "PLAYING"
            if session.state == "AUTH_PIN":
                await session.send(f"{{yellow}}Saved hero found: {{bold}}{existing_char['name']}{{reset}}{{yellow}}. Enter your PIN to resume:")
            else:
                session.player = existing_char
                await session.send(f"{{green}}Resuming adventure as {{bold}}{existing_char['name']}{{reset}}{{green}}!")
                if "commands" in self.bot.plugins:
                    await self.bot.plugins["commands"].cmd_look(session)
        else:
            session.state = "CHAR_CREATE_CLASS"   #       "CHAR_CREATE"
            await session.send("{cyan}Create your hero! Choose a class: {bold}{yellow}Fighter{reset}{cyan}, {bold}{yellow}Rogue{reset}{cyan}, or {bold}{yellow}Mage{reset}{cyan}.")

    async def initiate_dcc_offer(self, nick: str):
        """Sends a standard CTCP DCC CHAT handshake offer to the target nick."""
        # Replace with your dcc_manager's listener IP/port logic if already defined
        if hasattr(self, "start_dcc_listener"):
            await self.start_dcc_listener(nick)
        else:
            await self.bot.privmsg(nick, "\x01DCC CHAT chat 2130706433 0\x01")


    async def _host_dcc(self, nick: str, passive_token: str = None):
        async def client_connected(reader, writer):
            server.close()
            await self._start_dcc_session(nick, reader, writer)

        server = await asyncio.start_server(client_connected, "0.0.0.0", 0)
        port = server.sockets.getsockname()

        ctcp = (
            f"\x01DCC CHAT chat {self.public_ip} {port} {passive_token}\x01"
            if passive_token
            else f"\x01DCC CHAT chat {self.public_ip} {port}\x01"
        )
        await self.bot.privmsg(nick, ctcp)
        self.bot.log(f"[DCC] Listening on port {port} for {nick}")

    async def _connect_outbound(self, nick: str, ip: str, port: int):
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=10)
            await self._start_dcc_session(nick, reader, writer)
        except Exception as e:
            await self.bot.privmsg(nick, f"Failed to connect to your DCC socket ({ip}:{port}): {e}")

    async def _welcome_session(self, session: PlayerSession):
    
        await session.send("{bold}{cyan}====================================================")
        await session.send("{bold}{yellow}     WELCOME TO THEDUNGEON! AN ENDLESS D20 DUNGEON")
        await session.send("{bold}{cyan}====================================================")
        await session.send("{gray}Type {white}help{gray} anytime for the interactive command manual.")

        for plugin in self.bot.plugins.values():
            await plugin.on_dcc_connect(session)

    async def _start_dcc_session(self, nick: str, reader, writer):
        if nick in self.bot.sessions:
            await self.bot.sessions[nick].close()

        session = PlayerSession(self.bot, nick, mode="dcc", reader=reader, writer=writer)
        self.bot.sessions[nick] = session
        self.bot.log(f"[DCC] {nick} connected.")
        await self._welcome_session(session)

        try:
            while not reader.at_eof():
                raw = await reader.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="ignore").strip()
                if not line:
                    continue
                session.last_active = time.time()
                if not await self._dispatch_command(session, line):
                    break
        finally:
            await session.close()
            self.bot.log(f"[DCC] {nick} disconnected & saved.")

    async def _dispatch_command(self, session: PlayerSession, line: str) -> bool:
        if line.startswith("!"):
            await session.send("{red}Do not use a leading '!'. Type commands directly (e.g., look, north, attack).")
            return True

        if line.lower() in ("quit", "exit"):
            await session.send("{yellow}Progress saved. Exiting dungeon.")
            await session.close()
            return False

        parts = line.split()
        cmd = parts.lower()
        args = parts[1:]

        for plugin in self.bot.plugins.values():
            if await plugin.on_dcc_command(session, cmd, args):
                # Auto-save character after every valid command
                if session.player and "d20_engine" in self.bot.plugins:
                    self.bot.plugins["d20_engine"].save_player(session.player)
                return True

        await session.send("{red}Unknown command. Type {white}help{red} for available commands.")
        return True

    async def _connect_incoming_dcc(self, nick: str, ip: str, port: int):
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout=15.0)
            session = PlayerSession(bot=self.bot, nick=nick, mode="dcc", reader=reader, writer=writer)
            self.bot.sessions[nick] = session
            await self.welcome_session(session)
            asyncio.create_task(self._dcc_read_loop(session))
        except Exception as exc:
            await self.bot.notice(nick, f"Could not connect to your DCC port ({exc}). Try '/msg {self.bot.nick} play' instead.")

    async def _dcc_read_loop(self, session: PlayerSession):
        try:
            while session.reader and not session.reader.at_eof():
                raw = await session.reader.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="ignore").strip()
                if line:
                    await self.dispatch_session_input(session, line)
        finally:
            await session.close()

    def _detect_public_ip_int(self) -> int:
        try:
            ip_str = urllib.request.urlopen("https://api.ipify.org", timeout=2).read().decode().strip()
        except Exception:
            ip_str = "127.0.0.1"
        return struct.unpack("!I", socket.inet_aton(ip_str))

    async def initiate_dcc_offer(self, nick: str):
        """Starts an ephemeral TCP listener and sends a CTCP DCC CHAT offer to the user."""
        ip_int = self._detect_public_ip_int()

        async def _on_client(reader, writer):
            server.close()
            session = PlayerSession(bot=self.bot, nick=nick, mode="dcc", reader=reader, writer=writer)
            self.bot.sessions[nick] = session
            await self.welcome_session(session)
            await self._dcc_read_loop(session)

        server = await asyncio.start_server(_on_client, "0.0.0.0", 0)
        port = server.sockets[0].getsockname()[1]

        await self.bot.privmsg(nick, f"\x01DCC CHAT chat {ip_int} {port}\x01")



