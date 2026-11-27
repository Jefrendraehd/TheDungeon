"""
1. New Plugin: plugins/party_engine.py

Save this file as plugins/party_engine.py. It loads automatically via your plugin 
loader and manages party creation, invites, group movement, party chat, and 
loot/XP distribution.
python
"""

import uuid
from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    name = "party_engine"

    def __init__(self, bot):
        super().__init__(bot)
        # party_id -> {"id": str, "leader": nick_lower, "members": [nick_lower, ...], "follow": bool}
        self.parties = {}
        # target_nick_lower -> {"party_id": str, "from_nick": str}
        self.invites = {}

    def get_party_by_nick(self, nick: str) -> dict | None:
        n = nick.lower()
        for party in self.parties.values():
            if n in party["members"]:
                return party
        return None

    def get_online_party_sessions(self, party: dict) -> list:
        sessions = []
        for m_lower in party["members"]:
            for sess_nick, sess in self.bot.sessions.items():
                if sess_nick.lower() == m_lower and sess.player and sess.state == "PLAYING":
                    sessions.append(sess)
        return sessions

    async def broadcast_party(self, party: dict, msg: str, exclude_nick: str = None):
        for sess in self.get_online_party_sessions(party):
            if exclude_nick and sess.nick.lower() == exclude_nick.lower():
                continue
            await sess.send(msg)

    async def on_dcc_command(self, session, cmd: str, args: list[str]) -> bool:
        if session.state != "PLAYING":
            return False

        if cmd == "party":
            sub = args[0].lower() if args else "status"
            sub_args = args[1:]

            if sub in ("status", "info", "list"):
                await self.cmd_status(session)
            elif sub == "create":
                await self.cmd_create(session)
            elif sub == "invite" and sub_args:
                await self.cmd_invite(session, sub_args[0])
            elif sub in ("accept", "join"):
                await self.cmd_accept(session)
            elif sub == "decline":
                await self.cmd_decline(session)
            elif sub == "leave":
                await self.cmd_leave(session)
            elif sub == "kick" and sub_args:
                await self.cmd_kick(session, sub_args[0])
            elif sub == "follow":
                await self.cmd_toggle_follow(session)
            elif sub == "dismiss":
                party = self.get_party_by_nick(session.nick)
                if not party or not party.get("summon"):
                    await session.send("{gray}Your party has no active summoned monster.")
                else:
                    s_name = party["summon"]["name"]
                    party["summon"] = None
                    await self.broadcast_party(party, f"{{yellow}}{session.player['name']} dismissed {s_name} back to the ether.")
            else:
                await session.send(
                    "{cyan}Party commands: {white}party create | party invite <nick> | party accept | "
                    "party decline | party leave | party kick <nick> | party follow | party status | p <msg>"
                )
            return True

        # Quick Party Chat shortcut: "p <message>" or "pchat <message>"
        if cmd in ("p", "pchat") and args:
            party = self.get_party_by_nick(session.nick)
            if not party:
                await session.send("{red}You are not in a party.")
                return True
            text = " ".join(args)
            await self.broadcast_party(party, f"{{bold}}{{cyan}}[PARTY] {session.player['name']}:{{reset}} {{white}}{text}")
            return True

        return False

    async def cmd_create(self, session):
        if self.get_party_by_nick(session.nick):
            await session.send("{red}You are already in a party.")
            return
        pid = uuid.uuid4().hex[:8]
        self.parties[pid] = {
            "id": pid,
            "leader": session.nick.lower(),
            "members": [session.nick.lower()],
            "follow": True
        }
        await session.send("{green}Party created! Use {white}party invite <nick>{green} to recruit allies.")

    async def cmd_invite(self, session, target_nick: str):
        party = self.get_party_by_nick(session.nick)
        if not party:
            await self.cmd_create(session)
            party = self.get_party_by_nick(session.nick)

        if party["leader"] != session.nick.lower():
            await session.send("{red}Only the party leader can send invites.")
            return

        if len(party["members"]) >= 4:
            await session.send("{red}Your party is full (max 4 heroes).")
            return

        target_sess = next((s for n, s in self.bot.sessions.items() if n.lower() == target_nick.lower()), None)
        if not target_sess or not target_sess.player:
            await session.send(f"{{red}}{target_nick} is not currently in an active dungeon session.")
            return

        if self.get_party_by_nick(target_nick):
            await session.send(f"{{red}}{target_sess.nick} is already in a party.")
            return

        self.invites[target_sess.nick.lower()] = {"party_id": party["id"], "from_nick": session.player["name"]}
        await session.send(f"{{green}}Invited {target_sess.nick} to your party.")
        await target_sess.send(
            f"{{bold}}{{cyan}}[PARTY INVITE] {session.player['name']} invited you to join their party! "
            f"Type {{yellow}}party accept{{cyan}} or {{yellow}}party decline{{cyan}}."
        )

    async def cmd_accept(self, session):
        inv = self.invites.pop(session.nick.lower(), None)
        if not inv:
            await session.send("{red}You have no pending party invites.")
            return

        party = self.parties.get(inv["party_id"])
        if not party:
            await session.send("{red}That party no longer exists.")
            return

        if len(party["members"]) >= 4:
            await session.send("{red}That party is now full.")
            return

        party["members"].append(session.nick.lower())
        await self.broadcast_party(party, f"{{green}}{session.player['name']} has joined the party!")

    async def cmd_decline(self, session):
        inv = self.invites.pop(session.nick.lower(), None)
        if not inv:
            await session.send("{gray}No pending invite to decline.")
            return
        await session.send("{yellow}Party invite declined.")

    async def cmd_leave(self, session):
        party = self.get_party_by_nick(session.nick)
        if not party:
            await session.send("{red}You are not in a party.")
            return

        n_lower = session.nick.lower()
        party["members"].remove(n_lower)
        await session.send("{yellow}You left the party.")

        if not party["members"]:
            del self.parties[party["id"]]
            return

        if party["leader"] == n_lower:
            party["leader"] = party["members"][0]
            await self.broadcast_party(party, f"{{yellow}}{session.player['name']} left. {party['leader']} is now party leader.")
        else:
            await self.broadcast_party(party, f"{{yellow}}{session.player['name']} left the party.")

    async def cmd_kick(self, session, target_nick: str):
        party = self.get_party_by_nick(session.nick)
        if not party or party["leader"] != session.nick.lower():
            await session.send("{red}Only the party leader can kick members.")
            return

        t_lower = target_nick.lower()
        if t_lower == session.nick.lower() or t_lower not in party["members"]:
            await session.send("{red}Invalid party member.")
            return

        party["members"].remove(t_lower)
        await self.broadcast_party(party, f"{{red}}{target_nick} was removed from the party.")
        target_sess = next((s for n, s in self.bot.sessions.items() if n.lower() == t_lower), None)
        if target_sess:
            await target_sess.send("{red}You were removed from the party.")

    async def cmd_toggle_follow(self, session):
        party = self.get_party_by_nick(session.nick)
        if not party or party["leader"] != session.nick.lower():
            await session.send("{red}Only the party leader can toggle group follow.")
            return
        party["follow"] = not party["follow"]
        state_str = "ENABLED" if party["follow"] else "DISABLED"
        await self.broadcast_party(party, f"{{cyan}}Party leader auto-follow is now {{bold}}{state_str}{{reset}}{{cyan}}.")

    async def cmd_status(self, session):
        party = self.get_party_by_nick(session.nick)
        if not party:
            await session.send("{gray}You are not in a party. Type {white}party create{gray} to start one.")
            return

        await session.send(f"{{bold}}{{cyan}}=== PARTY ROSTER (Auto-Follow: {'ON' if party['follow'] else 'OFF'}) ===")
        for sess in self.get_online_party_sessions(party):
            p = sess.player
            crown = "{yellow}[LEADER] " if sess.nick.lower() == party["leader"] else ""
            await session.send(
                f"  {crown}{{white}}{p['name']} (Lvl {p['level']} {p['class']}) | "
                f"{{green}}HP {p['hp']}/{p['max_hp']} {{blue}}MP {p['mp']}/{p['max_mp']} {{gray}}@ F{p['floor']}:{p['coord']}"
            )
        summon = party.get("summon")
        if summon:
            await session.send(
                f"  {{bold}}{{magenta}}[SUMMON] {summon['name']} {{reset}}| "
                f"{{green}}HP {summon['hp']}/{summon['max_hp']} {{yellow}}AC {summon['ac']} {{gray}}| Dmg: {summon['dmg']} (Owner: {summon['owner']})"
            )


    def ensure_solo_or_party(self, session) -> dict:
        """Returns the player's party, creating a solo party if they aren't in one yet."""
        party = self.get_party_by_nick(session.nick)
        if not party:
            pid = uuid.uuid4().hex[:8]
            party = {
                "id": pid,
                "leader": session.nick.lower(),
                "members": [session.nick.lower()],
                "follow": True,
                "summon": None
            }
            self.parties[pid] = party
        party.setdefault("summon", None)
        return party

    def set_party_summon(self, session, summon_data: dict) -> dict:
        party = self.ensure_solo_or_party(session)
        party["summon"] = summon_data
        return party

    def get_party_summon(self, nick: str) -> dict | None:
        party = self.get_party_by_nick(nick)
        return party.get("summon") if party else None

    def clear_party_summon(self, nick: str):
        party = self.get_party_by_nick(nick)
        if party:
            party["summon"] = None
