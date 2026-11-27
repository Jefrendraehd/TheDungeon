import random
from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    name = "npc_ai"

    async def on_tick(self, tick_count: int):
        # Every 12 seconds, roaming monsters move autonomously across rooms
        if tick_count % 12 != 0:
            return

        world = self.bot.plugins.get("world_engine")
        if not world:
            return

        for npc in list(world.npcs.values()):
            # Bosses stay in final rooms
            if npc["proto"] == "abyssal_knight":
                continue
            if random.random() > 0.40:
                continue

            room = world.get_room(npc["floor"], npc["coord"])
            if not room or not room["exits"]:
                continue

            direction, dest_coord = random.choice(list(room["exits"].items()))
            if dest_coord == "0,0":
                continue  # Don't wander into safe sanctuary

            old_coord = npc["coord"]
            npc["coord"] = dest_coord

            # Notify any connected players in the departure or arrival rooms
            for session in self.bot.sessions.values():
                p = session.player
                if not p or p["floor"] != npc["floor"]:
                    continue
                if p["coord"] == old_coord:
                    await session.send(f"{{gray}}{npc['name']} wanders {direction}.")
                elif p["coord"] == dest_coord:
                    await session.send(f"{{yellow}}{npc['name']} enters the room!")


