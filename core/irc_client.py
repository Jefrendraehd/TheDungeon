import asyncio
import base64
import random
import ssl
import time
import sys
import importlib.util
from pathlib import Path

import traceback

class TokenBucket:
    """Prevents IRC Excess Flood disconnects by pacing outbound lines."""

    def __init__(self, rate: float = 1.5, capacity: float = 5.0):
        self.rate = rate
        self.capacity = capacity
        self.tokens = capacity
        self.updated_at = time.monotonic()
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: float = 1.0):
        while True:
            async with self._lock:
                now = time.monotonic()
                elapsed = now - self.updated_at
                self.tokens = min(self.capacity, self.tokens + elapsed * self.rate)
                self.updated_at = now

                if self.tokens >= tokens:
                    self.tokens -= tokens
                    return
                wait_time = (tokens - self.tokens) / self.rate
            await asyncio.sleep(wait_time)


class IRCBot:
    def __init__(
        self,
        host: str,
        port: int,
        nick: str,
        channel: str,
        use_tls: bool = False,
        sasl_user: str = "",
        sasl_pass: str = "",
        nickserv_pass: str = "",
        owner_nicks: list = ["Jefren"],
        db=None,
    ):
        self.host = host
        self.port = port
        self.base_nick = nick
        self.nick = nick
        self.channel = channel
        self.use_tls = use_tls
        self.sasl_user = sasl_user or nick
        self.sasl_pass = sasl_pass
        self.nickserv_pass = nickserv_pass or sasl_pass
        self.db = db

        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.plugins = {}
        self.sessions = {}
        self.logs = []
        self.log_level = 0
        
        self._running = False
        self._connected = False
        self._sasl_authenticated = False
        self._nick_attempts = 0
        self._last_rx = time.monotonic()
        self._ping_sent = False
        self._reclaim_cooldown = 0.0
        self.limiter = TokenBucket(rate=1.5, capacity=5.0)
        self.owner_nicks = {n.lower() for n in (owner_nicks or ["Jefren"])}

    def log(self, msg: str):
        ts = time.strftime("%H:%M:%S")
        print(f"[{ts}] {msg}", flush=True)

    async def send_raw(self, line: str, bypass_limiter: bool = False):
        if not self.writer or self.writer.is_closing():
            return
        if not bypass_limiter:
            await self.limiter.acquire(1.0)
        clean = line.replace("\r", "").replace("\n", "")
        self.writer.write(f"{clean}\r\n".encode("utf-8", errors="ignore"))
        await self.writer.drain()

    async def privmsg(self, target: str, text: str):
        for chunk in self._split_irc_text(text, 400):
            await self.send_raw(f"PRIVMSG {target} :{chunk}")

    async def notice(self, target: str, text: str):
        for chunk in self._split_irc_text(text, 400):
            await self.send_raw(f"NOTICE {target} :{chunk}")

    @staticmethod
    def _split_irc_text(text: str, max_len: int = 400) -> list[str]:
        lines = []
        for raw_line in text.splitlines():
            while len(raw_line) > max_len:
                lines.append(raw_line[:max_len])
                raw_line = raw_line[max_len:]
            if raw_line:
                lines.append(raw_line)
        return lines

    async def connect_once(self):
        self._connected = False
        self._sasl_authenticated = False
        self._nick_attempts = 0
        self.nick = self.base_nick

        ssl_ctx = ssl.create_default_context() if self.use_tls else None
        self.log(f"[IRC] Connecting to {self.host}:{self.port} (TLS={self.use_tls})...")
        self.reader, self.writer = await asyncio.wait_for(
            asyncio.open_connection(self.host, self.port, ssl=ssl_ctx),
            timeout=20.0,
        )
        self._last_rx = time.monotonic()
        self._ping_sent = False

        # Begin IRCv3 CAP negotiation for SASL PLAIN
        if self.sasl_pass:
            await self.send_raw("CAP LS 302", bypass_limiter=True)

        await self.send_raw(f"NICK {self.nick}", bypass_limiter=True)
        await self.send_raw(f"USER {self.base_nick} 0 * :Py-IRC Endless D20 Dungeon", bypass_limiter=True)

    async def _send_sasl_plain(self):
        payload = f"{self.sasl_user}\x00{self.sasl_user}\x00{self.sasl_pass}".encode("utf-8")
        b64 = base64.b64encode(payload).decode("ascii")
        # RFC-compliant 400-byte chunking
        for i in range(0, len(b64), 400):
            await self.send_raw(f"AUTHENTICATE {b64[i:i+400]}", bypass_limiter=True)
        if len(b64) % 400 == 0:
            await self.send_raw("AUTHENTICATE +", bypass_limiter=True)

    async def reclaim_base_nick(self):
        """Automates NickServ GHOST / REGAIN to recover self.base_nick."""
        if self.nick.lower() == self.base_nick.lower() or not self.nickserv_pass:
            return
        now = time.monotonic()
        if now - self._reclaim_cooldown < 30.0:
            return
        self._reclaim_cooldown = now

        self.log(f"[IRC] Attempting to reclaim primary nick '{self.base_nick}' via NickServ...")
        await self.privmsg("NickServ", f"GHOST {self.base_nick} {self.nickserv_pass}")
        await self.privmsg("NickServ", f"REGAIN {self.base_nick} {self.nickserv_pass}")
        await asyncio.sleep(1.5)
        await self.send_raw(f"NICK {self.base_nick}", bypass_limiter=True)

    async def listen_loop(self):
        """Reads lines from the socket with a built-in silent-drop PING watchdog."""
        while self._running and self.reader:
            try:
                raw = await asyncio.wait_for(self.reader.readline(), timeout=15.0)
                if not raw:
                    raise ConnectionError("Remote server closed connection (EOF).")

                try:
                    line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                    if line:
                        await self.handle_line(line)
                except asyncio.CancelledError:
                    raise  # Always let task cancellation propagate
                except Exception as exc:
                    self.log(f"[IRC] Handler error (staying connected): {exc}\n{traceback.format_exc()}")
                self._last_rx = time.monotonic()
                self._ping_sent = False
                if line:
                    await self.handle_line(line)

            except asyncio.TimeoutError:
                idle = time.monotonic() - self._last_rx
                if idle >= 150.0:
                    raise ConnectionError(f"Silent-drop PING watchdog timeout ({int(idle)}s idle).")
                if idle >= 90.0 and not self._ping_sent:
                    self._ping_sent = True
                    await self.send_raw(f"PING :watchdog_{int(time.time())}", bypass_limiter=True)

    async def load_plugin(self, plugin_name: str):
        filepath = Path("plugins") / f"{plugin_name}.py"
        if not filepath.exists():
            self.log(f"[ERR] Plugin not found: {plugin_name}")
            return False

        if plugin_name in self.plugins:
            await self.plugins[plugin_name].on_unload()

        mod_name = f"plugins.{plugin_name}"
        if mod_name in sys.modules:
            del sys.modules[mod_name]

        spec = importlib.util.spec_from_file_location(mod_name, filepath)
        module = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = module
        spec.loader.exec_module(module)

        instance = module.Plugin(self)
        self.plugins[plugin_name] = instance
        await instance.on_load()
        self.log(f"[SYS] Loaded plugin: {plugin_name}")
        return True

    async def load_all_plugins(self):
        for p in sorted(Path("plugins").glob("*.py")):
            if not p.name.startswith("_"):
                await self.load_plugin(p.stem)

    async def reload_all_plugins(self):
        for name in list(self.plugins.keys()):
            await self.load_plugin(name)

    async def handle_line(self, line: str):
        if line.startswith("PING "):
            token = line.split(" ", 1)[1]
            await self.send_raw(f"PONG {token}", bypass_limiter=True)
            return

        prefix = ""
        if line.startswith(":"):
            prefix, line = line[1:].split(" ", 1)

        parts = line.split(" :", 1)
        head = parts[0].split()
        trailing = parts[1] if len(parts) > 1 else ""
        if not head:
            return

        cmd = head[0].upper()
        params = head[1:]
        sender_nick = prefix.split("!", 1)[0] if "!" in prefix else prefix

        # --- IRCv3 CAP & SASL PLAIN HANDSHAKE ---
        if cmd == "CAP" and len(params) >= 2:
            subcmd = params[1].upper()
            if subcmd == "LS":
                if "sasl" in trailing.lower():
                    await self.send_raw("CAP REQ :sasl", bypass_limiter=True)
                else:
                    await self.send_raw("CAP END", bypass_limiter=True)
            elif subcmd == "ACK":
                if "sasl" in trailing.lower():
                    await self.send_raw("AUTHENTICATE PLAIN", bypass_limiter=True)
                else:
                    await self.send_raw("CAP END", bypass_limiter=True)
            elif subcmd == "NAK":
                await self.send_raw("CAP END", bypass_limiter=True)
            return

        if cmd == "AUTHENTICATE" and params and params[0] == "+":
            await self._send_sasl_plain()
            return

        if cmd in ("900", "903"):  # RPL_LOGGEDIN / RPL_SASLSUCCESS
            self._sasl_authenticated = True
            self.log("[IRC] SASL PLAIN authentication succeeded.")
            await self.send_raw("CAP END", bypass_limiter=True)
            return

        if cmd in ("904", "905", "906", "907"):  # SASL failure -> fallback to NickServ
            self.log(f"[IRC] SASL authentication failed ({cmd}); ending CAP and falling back to NickServ.")
            await self.send_raw("CAP END", bypass_limiter=True)
            return

        # --- NUMERIC 433: NICKNAME IN USE FALLBACK ---
        if cmd == "433":
            self._nick_attempts += 1
            if self._nick_attempts <= 2:
                self.nick = f"{self.base_nick}{'_' * self._nick_attempts}"
            else:
                self.nick = f"{self.base_nick}{random.randint(10, 99)}"
            self.log(f"[IRC] Numeric 433: Nick in use. Falling back to '{self.nick}'...")
            await self.send_raw(f"NICK {self.nick}", bypass_limiter=True)
            return

        # --- NUMERIC 001: WELCOME & POST-CONNECT AUTOMATION ---
        if cmd == "001":
            self._connected = True
            self.nick = params[0] if params else self.nick
            self.log(f"[IRC] Connected as {self.nick}.")

            # Fallback NickServ IDENTIFY if SASL was not used
            if self.nickserv_pass and not self._sasl_authenticated:
                await self.privmsg("NickServ", f"IDENTIFY {self.sasl_user} {self.nickserv_pass}")

            # Reclaim primary nick if we landed on a 433 fallback
            if self.nick.lower() != self.base_nick.lower():
                asyncio.create_task(self.reclaim_base_nick())

            self.log(f"[IRC] Joining  {self.channel}.")
            await self.send_raw(f"JOIN {self.channel}")
            return

        if cmd == "JOIN":
            prefix, chan = line.split(" ", 2)
            joiner = prefix[1:].split("!")
            chan = chan.lstrip(":")
            if joiner[0] == self.nick:
                self.log(f"{self.nick} has joined {self.channel}.")
            return

        # Track successful nick change back to self.base_nick
        if cmd == "NICK" and sender_nick.lower() == self.nick.lower():
            new_nick = trailing or (params[0] if params else self.nick)
            self.nick = new_nick
            self.log(f"[IRC] Active nickname is now '{self.nick}'.")
            return

        # --- PRIVMSG ROUTING (Channel vs Private Message) ---
        if cmd == "PRIVMSG" and params:
            target = params[0]
            if target.startswith("#"):
                for plugin in list(self.plugins.values()):
                    if hasattr(plugin, "on_channel_message"):
                        if await plugin.on_channel_message(sender_nick, target, trailing):
                            break
            else:
                # Handle CTCP DCC CHAT or private dungeon commands
                for plugin in list(self.plugins.values()):
                    if hasattr(plugin, "on_private_message"):
                        if await plugin.on_private_message(sender_nick, trailing):
                            break

    async def tick_loop(self):
        tick_count = 0
        while self._running:
            await asyncio.sleep(1.0)
            tick_count += 1
            # Periodically retry NickServ reclaim if stuck on fallback nick
            if self._connected and tick_count % 45 == 0 and self.nick.lower() != self.base_nick.lower():
                await self.reclaim_base_nick()
            for plugin in list(self.plugins.values()):
                if hasattr(plugin, "on_tick"):
                    try:
                        await plugin.on_tick(tick_count)
                    except Exception as exc:
                        self.log(f"[PLUGIN ERROR] {plugin.name}.on_tick: {exc}")

    async def run_forever(self):
        """Main supervisor loop with exponential backoff auto-reconnect."""
        self._running = True
        backoff = 10.0
        tick_task = asyncio.create_task(self.tick_loop())
    
        try:
            while self._running:
                conn_start = 0.0
                try:
                    await self.connect_once()
                    conn_start = time.monotonic()
                    await self.listen_loop()
                    # If listen_loop returns cleanly (EOF), treat as a disconnect
                    raise ConnectionError("Connection closed by remote host (EOF)")
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    self._connected = False
                    if not self._running:
                        break
                    # Only reset backoff if we stayed connected for at least 30s
                    if conn_start and (time.monotonic() - conn_start) >= 30.0:
                        backoff = 5.0
                    self.log(f"[IRC] Traceback:\n{traceback.format_exc()}")
                    jitter = random.uniform(0.5, 2.5)
                    wait_sec = min(120.0, backoff) + jitter
                    self.log(f"[IRC] Disconnected ({exc}). Reconnecting in {wait_sec:.1f}s...")
                    await self._close_socket()
                    await asyncio.sleep(wait_sec)
                    backoff = min(120.0, backoff * 2)
        finally:
            self._running = False
            tick_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tick_task
            await self.shutdown()

    async def _close_socket(self):
        if self.writer:
            try:
                self.writer.close()
                await self.writer.wait_closed()
            except Exception:
                pass
            self.writer = None
            self.reader = None

    async def shutdown(self, reason: str = "Server shutting down"):
        """Graceful QUIT shutdown: saves all plugins/players and closes IRC cleanly."""
        if not self._running and not self.writer:
            return
        self._running = False
        self.log(f"[IRC] Initiating graceful shutdown ({reason})...")
        for name, plugin in list(self.plugins.items()):
            if hasattr(plugin, "on_unload"):
                try:
                    await plugin.on_unload()
                except Exception as exc:
                    self.log(f"[UNLOAD ERROR] {name}: {exc}")
        if self.writer and not self.writer.is_closing():
            try:
                await self.send_raw(f"QUIT :{reason}", bypass_limiter=True)
                await asyncio.sleep(0.3)
            except Exception:
                pass
        await self._close_socket()
        self.log("[IRC] Shutdown complete.")

    def is_owner(self, nick: str) -> bool:
        return nick.lower() in self.owner_nicks

    async def reload_plugin(self, plugin_name: str) -> tuple[bool, str]:
        """Hot-reloads a single plugin (or 'all' plugins) from plugins/ without restarting."""
        plugins_dir = Path(__file__).resolve().parent.parent / "plugins"

        if plugin_name.lower() == "all":
            targets = sorted(p.stem for p in plugins_dir.glob("*.py") if not p.name.startswith("_"))
            reloaded, failed = [], []
            for name in targets:
                ok, msg = await self.reload_plugin(name)
                if ok:
                    reloaded.append(name)
                else:
                    failed.append(f"{name} ({msg})")
            summary = f"Reloaded {len(reloaded)} plugins: {', '.join(reloaded)}."
            if failed:
                summary += f" Failed: {', '.join(failed)}"
            return len(failed) == 0, summary

        file_path = plugins_dir / f"{plugin_name}.py"
        if not file_path.exists():
            return False, f"Plugin file 'plugins/{plugin_name}.py' not found."

        # 1. Gracefully unload existing instance if loaded
        old_plugin = self.plugins.get(plugin_name)
        if old_plugin and hasattr(old_plugin, "on_unload"):
            try:
                await old_plugin.on_unload()
            except Exception as exc:
                self.log(f"[RELOAD WARN] Error unloading {plugin_name}: {exc}")

        # 2. Load fresh module spec from disk
        mod_name = f"plugins.{plugin_name}"
        try:
            spec = importlib.util.spec_from_file_location(mod_name, file_path)
            if not spec or not spec.loader:
                return False, f"Could not create module spec for {plugin_name}."
            module = importlib.util.module_from_spec(spec)
            sys.modules[mod_name] = module
            spec.loader.exec_module(module)

            if not hasattr(module, "Plugin"):
                return False, f"plugins/{plugin_name}.py does not define a 'Plugin' class."

            instance = module.Plugin(self)
            self.plugins[plugin_name] = instance
            if hasattr(instance, "on_load"):
                await instance.on_load()

            self.log(f"[PLUGIN] Hot-reloaded '{plugin_name}' successfully.")
            return True, f"Plugin '{plugin_name}' reloaded successfully."
        except Exception as exc:
            self.log(f"[RELOAD ERROR] Failed to reload {plugin_name}: {exc}")
            return False, f"Error reloading '{plugin_name}': {exc}"







"""
        if cmd == "JOIN":
            prefix, _, chan = line.split(" ", 2)
            joiner = prefix[1:].split("!")
            chan = chan.lstrip(":")
            if joiner[0] == self.nick:
                self.log(f"{self.nick} has joined {self.channel}.")
"""
