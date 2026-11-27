import random
from core.base_plugin import BasePlugin

class Plugin(BasePlugin):
    name = "combat_engine"

    async def on_dcc_command(self, session, cmd: str, args: list[str]) -> bool:
        if session.state != "PLAYING":
            return False

        if cmd in ("attack", "kill", "hit"):
            target_name = args[0].lower() if args else ""
            await self.resolve_combat_round(session, target_name, spell_key=None)
            return True
        elif cmd == "cast" and args:
            spell_key = args[0].lower()
            target_name = args[1].lower() if len(args) > 1 else ""
            await self.resolve_combat_round(session, target_name, spell_key=spell_key)
            return True
        return False

    async def resolve_combat_round(self, session, target_name: str, spell_key: str = None):
        p = session.player
        d20 = self.bot.plugins["d20_engine"]
        world = self.bot.plugins["world_engine"]
        bp = self.bot.db.load_json(self.bot.db.blueprints_file)
        from plugins.loot_engine import ELEMENTAL_GEMS
        loot_plugin = self.bot.plugins.get("loot_engine")

        npcs = world.npcs_in_room(p["floor"], p["coord"])
        if not npcs and not (spell_key and bp["spells"].get(spell_key, {}).get("type") == "heal"):
            await session.send("{gray}There are no enemies here to fight.")
            return

        target = None
        if npcs:
            target = next((n for n in npcs if target_name in n["name"].lower() or target_name in n["proto"]), npcs[0])

        # 1. Player Action Phase
        if spell_key:
            spell = bp["spells"].get(spell_key)
            if not spell or spell_key not in p["spells"]:
                await session.send("{red}You don't know that spell.")
                return
            if p["mp"] < spell["mp"]:
                await session.send("{red}Not enough MP!")
                return
            p["mp"] -= spell["mp"]
            stat_bonus = max(0, d20.stat_mod(p["stats"][spell["stat"]]))
            if spell["type"] == "summon":
                party_plugin = self.bot.plugins.get("party_engine")
                if not party_plugin:
                    await session.send("{red}Party engine is not loaded.")
                    return
                # Check if player is attempting to tame/bind a weakened hostile monster in the room (< 50% HP)
                bound_monster = None
                if target_name and npcs:
                    cand = next((n for n in npcs if target_name in n["name"].lower()), None)
                    if cand and cand["proto"] != "abyssal_knight" and cand["hp"] <= (cand["max_hp"] // 2):
                        bound_monster = cand
                        del world.npcs[cand["id"]]
                        world.save_npcs()

                if bound_monster:
                    summon_ally = {
                        "name": f"Bound {bound_monster['name']}",
                        "owner": p["name"],
                        "hp": bound_monster["max_hp"],
                        "max_hp": bound_monster["max_hp"],
                        "ac": bound_monster["ac"],
                        "atk_bonus": bound_monster["atk_bonus"] + stat_bonus,
                        "dmg": bound_monster["dmg"],
                    }
                else:
                    # Conjure a scaled elemental/undead guardian based on caster level & floor
                    tier = max(1, (p["level"] + p["floor"]) // 2)
                    summon_types = [
                        ("Shadow Wolf", "1d6"),
                        ("Flame Elemental", "1d8"),
                        ("Skeletal Guardian", "1d10"),
                        ("Abyssal Fiend", "2d6"),
                    ]
                    s_title, s_dice = summon_types[min(len(summon_types) - 1, (tier - 1) // 2)]
                    max_s_hp = 14 + (tier * 8) + (stat_bonus * 3)
                    summon_ally = {
                        "name": f"{s_title} (Tier {tier})",
                        "owner": p["name"],
                        "hp": max_s_hp,
                        "max_hp": max_s_hp,
                        "ac": 11 + (tier // 2) + max(0, stat_bonus),
                        "atk_bonus": 2 + tier + stat_bonus,
                        "dmg": f"{s_dice}+{max(1, tier)}",
                    }
                party = party_plugin.set_party_summon(session, summon_ally)
                await party_plugin.broadcast_party(
                    party,
                    f"{{bold}}{{magenta}}[SUMMON] {p['name']} conjured {{yellow}}{summon_ally['name']}{{magenta}} "
                    f"(HP {summon_ally['hp']} | AC {summon_ally['ac']} | Dmg {summon_ally['dmg']}) to fight for the party!"
                )
            if spell["type"] == "heal":
                healed = d20.roll_dice(spell["dice"]) + stat_bonus
                heal_target_sess = session
                # Check if player specified an ally in the room (e.g., "cast heal Alice")
                if target_name and party_plugin:
                    party = party_plugin.get_party_by_nick(session.nick)
                    if party:
                        for ally_sess in party_plugin.get_online_party_sessions(party):
                            if (ally_sess.player["floor"] == p["floor"] and ally_sess.player["coord"] == p["coord"]
                                    and target_name in ally_sess.player["name"].lower()):
                                heal_target_sess = ally_sess
                                break
                tp = heal_target_sess.player
                tp["hp"] = min(tp["max_hp"], tp["hp"] + healed)
                d20.save_player(tp)
                await session.send(f"{{cyan}}You cast {{bold}}{spell['name']}{{reset}}{{cyan}} on {tp['name']}, healing {healed} HP!")
                if heal_target_sess is not session:
                    await heal_target_sess.send(f"{{cyan}}{p['name']} casts {spell['name']} on you, restoring {healed} HP!")
            elif target:
                dmg = d20.roll_dice(spell["dice"]) + stat_bonus
                target["hp"] -= dmg
                await session.send(f"{{magenta}}Your {{bold}}{spell['name']}{{reset}}{{magenta}} blasts {target['name']} for {dmg} damage!")
        else:
            # Melee / Weapon D20 Attack Roll
            w_key = p["equipped"].get("weapon")
            weapon = bp["items"].get(w_key, {"name": "Fists", "dice": "1d4", "bonus": 0})
            atk_stat = "DEX" if p["class"] == "Rogue" else "STR"
            atk_mod = d20.stat_mod(p["stats"][atk_stat]) + weapon.get("bonus", 0)

            d20_roll = random.randint(1, 20)
            total_atk = d20_roll + atk_mod
            if d20_roll == 20 or (d20_roll > 1 and total_atk >= target["ac"]):
                
                gem_atk, gem_dmg, lifesteal_pct = 0, 0, 0.0
                if loot_plugin and w_key:
                    w_item = loot_plugin.get_item(w_key) or {}
                    for gk in w_item.get("socketed_gems", []):
                        g = ELEMENTAL_GEMS.get(gk, {})
                        gem_atk += g.get("w_atk", 0)
                        lifesteal_pct += g.get("lifesteal", 0.0)
                        if g.get("w_dice"):
                            gem_dmg += d20.roll_dice(g["w_dice"])
        
                # Add gem_atk to attack roll and gem_dmg to total damage dealt:
                # total_dmg = max(1, d20.roll_dice(dmg_dice) + atk_mod + gem_dmg)
                if lifesteal_pct > 0 and total_dmg > 0:
                    drained = max(1, int(total_dmg * lifesteal_pct))
                    p["hp"] = min(p["max_hp"], p["hp"] + drained)
                    await session.send(f"{{magenta}}Your Blood Amethyst drains {drained} HP from {target['name']}!")
        
                # 2. Armor Gem Damage Reduction when monster hits player
                armor_dr = 0
                arm_key = p["equipped"].get("armor")
                if loot_plugin and arm_key:
                    arm_item = loot_plugin.get_item(arm_key) or {}
                    for gk in arm_item.get("socketed_gems", []):
                        armor_dr += ELEMENTAL_GEMS.get(gk, {}).get("a_dr", 0)
                
                
                dmg = max(1, d20.roll_dice(weapon["dice"]) + atk_mod)
                if d20_roll == 20:
                    dmg *= 2
                    await session.send(f"{{yellow}}CRITICAL HIT! (Roll: 20)")
                target["hp"] -= dmg
                await session.send(f"{{green}}You strike {target['name']} with {weapon['name']} (Roll {d20_roll}+{atk_mod}={total_atk} vs AC {target['ac']}) for {dmg} dmg!")
            else:
                await session.send(f"{{gray}}You swing at {target['name']} (Roll {d20_roll}+{atk_mod}={total_atk} vs AC {target['ac']}) and miss!")





        # 2. Check Enemy Defeat & Loot Drops
        if target and target["hp"] <= 0:
            party_plugin = self.bot.plugins.get("party_engine")
            party = party_plugin.get_party_by_nick(session.nick) if party_plugin else None

            # Find all party members present in the same room
            room_allies = [session]
            if party:
                room_allies = [
                    s for s in party_plugin.get_online_party_sessions(party)
                    if s.player["floor"] == p["floor"] and s.player["coord"] == p["coord"]
                ] or [session]

            # Split gold evenly; grant 100% XP + 10% co-op bonus per extra party member
            coop_mult = 1.0 + (0.10 * (len(room_allies) - 1))
            shared_xp = int((target["xp"] * coop_mult) / len(room_allies))
            shared_gold = max(1, target["gold"] // len(room_allies))

            loot_plugin = self.bot.plugins.get("loot_engine")
            if loot_plugin and (target["proto"] == "abyssal_knight" or random.random() < 0.35):
                magic_key = loot_plugin.generate_procedural_item(p["floor"])
                room = world.get_room(p["floor"], p["coord"])
                room["items"].append(magic_key)
                
                if random.random() < 0.50:
                    room["items"].append(random.choice(["ruby_gem", "sapphire_gem", "emerald_gem", "amethyst_gem", "onyx_gem"]))
                world.save_floor(p["floor"])
                magic_name = loot_plugin.get_item(magic_key)["name"]
                for ally_sess in room_allies:
                    await ally_sess.send(f"{{bold}}{{magenta}}[MAGIC DROP] {target['name']} dropped {{yellow}}{magic_name}{{magenta}} ({magic_key})!")
            
            for ally_sess in room_allies:
                ap = ally_sess.player
                ap["kills"] = ap.get("kills", 0) + 1
                ap["xp"] += shared_xp
                ap["gold"] += shared_gold
                await ally_sess.send(
                    f"{{bold}}{{yellow}}*** {p['name']} slew {target['name']}! ***\n"
                    f"{{green}}Party Reward: +{shared_xp} XP and +{shared_gold}g!"
                )
                self._check_level_up(ally_sess)
                d20.save_player(ap)

            if target["drops"] and random.random() < 0.65:
                drop = random.choice(target["drops"])
                room = world.get_room(p["floor"], p["coord"])
                room["items"].append(drop)
                world.save_floor(p["floor"])
                for ally_sess in room_allies:
                    await ally_sess.send(f"{{cyan}}{target['name']} dropped: {{bold}}{drop}{{reset}}{{cyan}}!")

            del world.npcs[target["id"]]
            world.save_npcs()
            return
        # 3. Enemy Counter-Attack Phase
        
        # --- PARTY SUMMON COMBAT TURN ---
        party_plugin = self.bot.plugins.get("party_engine")
        summon = party_plugin.get_party_summon(session.nick) if party_plugin else None
    
        if summon and target and target["hp"] > 0:
            s_roll = random.randint(1, 20)
            if s_roll + summon["atk_bonus"] >= target["ac"] or s_roll == 20:
                s_dmg = max(1, d20.roll_dice(summon["dmg"]))
                target["hp"] -= s_dmg
                await session.send(
                    f"{{magenta}}[SUMMON] {summon['name']} strikes {target['name']} for {{bold}}{s_dmg}{{reset}}{{magenta}} damage! "
                    f"(Enemy HP: {max(0, target['hp'])}/{target['max_hp']})"
                )
            else:
                await session.send(f"{{gray}}[SUMMON] {summon['name']} lunges at {target['name']} but misses.")
    
        # --- ENEMY COUNTERATTACK (40% chance to target the active Summon instead of the player) ---
        if target and target["hp"] > 0:
            if summon and random.random() < 0.40:
                m_roll = random.randint(1, 20)
                if m_roll + target["atk_bonus"] >= summon["ac"] or m_roll == 20:
                    m_dmg = max(1, d20.roll_dice(target["dmg"]))
                    summon["hp"] -= m_dmg
                    await session.send(f"{{yellow}}{target['name']} mauls your {summon['name']} for {m_dmg} damage! ({max(0, summon['hp'])}/{summon['max_hp']} HP)")
                    if summon["hp"] <= 0:
                        await session.send(f"{{bold}}{{red}}Your {summon['name']} was destroyed!")
                        party_plugin.clear_party_summon(session.nick)
                else:
                    await session.send(f"{{gray}}{target['name']} swings at {summon['name']} and misses.")
            else:
                # Standard monster attack against the player
                await self.enemy_attack(session, target)
        d20.save_player(p)

    async def enemy_attack(self, session, npc: dict):
        p = session.player
        d20 = self.bot.plugins["d20_engine"]
        roll = random.randint(1, 20)
        total = roll + npc["atk_bonus"]
        if roll == 20 or (roll > 1 and total >= p["ac"]):
            dmg = max(1, d20.roll_dice(npc["dmg"]))
            p["hp"] -= dmg
            await session.send(f"{{red}}{npc['name']} hits you (Roll {roll}+{npc['atk_bonus']}={total} vs AC {p['ac']}) for {dmg} damage! (HP: {p['hp']}/{p['max_hp']})")
            if p["hp"] <= 0:
                p["hp"] = p["max_hp"]
                p["floor"] = 1
                p["coord"] = "0,0"
                p["gold"] = max(0, p["gold"] // 2)
                await session.send("{bold}{red}YOU HAVE FALLEN! You awaken at the Floor 1 Sanctuary with half your gold.")
        else:
            await session.send(f"{{gray}}{npc['name']} attacks (Roll {roll}+{npc['atk_bonus']}={total}) and misses you.")

    def _check_level_up(self, session):
        p = session.player
        req = p["level"] * 100
        if p["xp"] >= req:
            p["level"] += 1
            p["max_hp"] += 6
            p["hp"] = p["max_hp"]
            p["max_mp"] += 4
            p["mp"] = p["max_mp"]
            session.bot.loop.create_task(session.send(f"{{bold}}{{yellow}}LEVEL UP! You are now Level {p['level']}!"))

