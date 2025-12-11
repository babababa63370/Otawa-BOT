import discord
from discord.ext import commands
import sqlite3
import os
import json
import random
import time

DB_FILE = "economy.db"


def is_eco_allowed():
    async def predicate(ctx):
        # Bot owner auto-allowed
        if await ctx.bot.is_owner(ctx.author):
            return True

        core = ctx.bot.get_cog("Core")
        if not core:
            await ctx.send("❌ **Erreur interne :** le module Core n’est pas chargé.")
            return False

        allowed = core.bot_data.get("eco_allowed_users", [])
        return ctx.author.id in allowed

    return commands.check(predicate)


class RobSystem(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Database
        self.db = sqlite3.connect(DB_FILE)
        self.cursor = self.db.cursor()
        self.create_table()

    # =========================================================
    # DATABASE CREATION (AVEC MIGRATION DE last_rob)
    # =========================================================
    def create_table(self):
        try:
            # Création de la table 'users' si elle n'existe pas.
            self.cursor.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    cash INTEGER DEFAULT 0,
                    bank INTEGER DEFAULT 0,
                    last_work INTEGER DEFAULT 0,
                    last_rob INTEGER DEFAULT 0
                )
            """)
            
            # Vérification et ajout de la colonne 'last_rob' si elle est manquante (Migration)
            self.cursor.execute("PRAGMA table_info(users)")
            columns = [info[1] for info in self.cursor.fetchall()]
            
            if "last_rob" not in columns:
                self.cursor.execute("ALTER TABLE users ADD COLUMN last_rob INTEGER DEFAULT 0")
                print("[ROB SYSTEM] Colonne 'last_rob' ajoutée à la table 'users'.")
                
            self.db.commit()
            
        except Exception as e:
            print(f"[ROB ERROR] Erreur création/migration DB : {e}")

    # =========================================================
    # UTILS
    # =========================================================
    def get_user(self, user_id):
        self.cursor.execute("SELECT cash, bank, last_work, last_rob FROM users WHERE user_id=?", (user_id,))
        row = self.cursor.fetchone()

        if not row:
            self.cursor.execute(
                "INSERT INTO users (user_id, cash, bank, last_work, last_rob) VALUES (?, 0, 0, 0, 0)",
                (user_id,)
            )
            self.db.commit()
            return (0, 0, 0, 0)

        return row

    def update_user(self, user_id, cash=None, bank=None, last_rob=None):
        try:
            cur_cash, cur_bank, _, cur_last_rob = self.get_user(user_id)

            cash = cur_cash if cash is None else cash
            bank = cur_bank if bank is None else bank
            last_rob = cur_last_rob if last_rob is None else last_rob

            # ❌ SUPPRIMER CETTE VÉRIFICATION POUR PERMETTRE LES SOLDES NÉGATIFS
            # if cash < 0 or bank < 0:
            #     return False

            self.cursor.execute(
                "UPDATE users SET cash=?, bank=?, last_rob=? WHERE user_id=?",
                (cash, bank, last_rob, user_id)
            )
            self.db.commit()
            return True

        except Exception as e:
            print(f"[ROB ERROR] Erreur update_user : {e}")
            return False

    def get_settings(self):
        core = self.bot.get_cog("Core")
        if not core:
            print("[ROB ERROR] Core non chargé !")
            return {"cooldown": 3600, "percent": 20, "success_rate": 50}

        return core.bot_data.setdefault("rob_settings", {
            "cooldown": 3600,
            "percent": 20,
            "success_rate": 50
        })

    async def save_settings(self, data):
        core = self.bot.get_cog("Core")
        if not core:
            print("[ROB ERROR] Impossible de sauvegarder : Core manquant")
            return

        core.bot_data["rob_settings"] = data
        await core.save_data()

    # =========================================================
    # SLASH COMMAND : /rob-setup
    # =========================================================
    @discord.app_commands.command(
        name="rob-setup",
        description="Configurer le cooldown, le pourcentage de vol et la chance de réussite."
    )
    @discord.app_commands.default_permissions(manage_guild=True)
    async def rob_setup_slash(
        self,
        interaction: discord.Interaction,
        cooldown: int,
        percent: int,
        success_rate: int
    ):

        # validation
        if percent < 1 or percent > 100:
            return await interaction.response.send_message(
                "❌ Le pourcentage doit être entre 1 et 100.",
                ephemeral=True
            )
        if success_rate < 1 or success_rate > 100:
            return await interaction.response.send_message(
                "❌ Le taux de réussite doit être entre 1 et 100.",
                ephemeral=True
            )

        settings = {
            "cooldown": cooldown,
            "percent": percent,
            "success_rate": success_rate
        }

        await self.save_settings(settings)

        embed = discord.Embed(
            title="🛠 Configuration mise à jour",
            color=discord.Color.gold()
        )
        embed.add_field(name="⏳ Cooldown (secondes)", value=f"`{cooldown}`")
        embed.add_field(name="💸 Pourcentage volé", value=f"`{percent}%`")
        embed.add_field(name="🎯 Taux de réussite", value=f"`{success_rate}%`")

        await interaction.response.send_message(embed=embed, ephemeral=True)

    # =========================================================
    # PREFIX COMMAND : !!rob
    # =========================================================
    @commands.command(name="rob")
    @is_eco_allowed()
    async def rob(self, ctx, user: discord.Member):
        if user.id == ctx.author.id:
            return await ctx.send("❌ Tu ne peux pas te voler toi-même.")

        attacker = ctx.author
        victim = user

        try:
            a_cash, _, _, last_rob = self.get_user(attacker.id)
            v_cash, _, _, _ = self.get_user(victim.id)
        except Exception as e:
            return await ctx.send(f"❌ **Erreur de récupération utilisateur :** `{e}`")

        settings = self.get_settings()
        cooldown = settings["cooldown"]
        percent = settings["percent"]
        success_rate = settings["success_rate"]

        now = int(time.time())
        remaining = last_rob + cooldown - now

        if remaining > 0:
            cooldown_end_timestamp = last_rob + cooldown
            
            embed = discord.Embed(
                title="⏳ Cooldown !",
                description="Tu dois encore attendre avant de pouvoir voler quelqu'un.",
                color=discord.Color.blue()
            )
            embed.add_field(
                name="Prochain vol possible", 
                value=f"**<t:{cooldown_end_timestamp}:R>**",
                inline=False
            )
            embed.set_footer(text=f"Cooldown : {cooldown} secondes")

            return await ctx.send(embed=embed)

        if v_cash < 10:
            return await ctx.send("❌ Cette personne n’a pas assez de cash pour être volée.")

        success = random.randint(1, 100) <= success_rate

        # =============================
        # SUCCESS
        # =============================
        if success:
            stolen = int(v_cash * (percent / 100))

            if not self.update_user(attacker.id, cash=a_cash + stolen, last_rob=now):
                return await ctx.send("❌ **Erreur :** impossible de mettre à jour votre argent.")

            self.update_user(victim.id, cash=v_cash - stolen)

            embed = discord.Embed(
                title="🤑 Braquage Réussi !",
                description=f"Tu as volé `{stolen:,}` cash à **{victim.display_name}** !",
                color=discord.Color.green()
            )
            embed.add_field(name="🎯 Chance", value=f"`{success_rate}%`")
            embed.add_field(name="💸 Pourcentage", value=f"`{percent}%`")
            embed.add_field(name="⏳ Cooldown", value=f"`{cooldown}s`")

            return await ctx.send(embed=embed)

        # =============================
        # FAIL
        # =============================
        penalty = min(a_cash, 50)
        self.update_user(attacker.id, cash=a_cash - penalty, last_rob=now)

        embed = discord.Embed(
            title="😵 Braquage Raté !",
            description=f"Tu t’es fait attraper en tentant de voler **{victim.display_name}**.",
            color=discord.Color.red()
        )
        embed.add_field(name="💀 Perte", value=f"`-{penalty}` cash")
        embed.add_field(name="🎯 Chance", value=f"`{success_rate}%`")

        return await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(RobSystem(bot))
