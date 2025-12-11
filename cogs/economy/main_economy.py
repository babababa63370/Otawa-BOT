import discord
from discord.ext import commands
import json
import os
import sqlite3 
import time

# --- Constantes ---
DATA_FILE = "bot_data.json"
DB_FILE = "economy.db" 

# --- Fonctions utilitaires de gestion de fichiers et permissions (Inchangé) ---

def load_data():
    """Charge les données depuis bot_data.json."""
    if not os.path.exists(DATA_FILE):
        return {"eco_allowed_users": []}
    with open(DATA_FILE, 'r') as f:
        try:
            data = json.load(f)
            # Retourne soit la liste eco_allowed_users, soit une liste vide si la clé n'existe pas
            return data
        except json.JSONDecodeError:
            return {"eco_allowed_users": []}

def save_data(data):
    """Sauvegarde les données dans bot_data.json."""
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=4)

def is_eco_allowed():
    """Vérifie si l'utilisateur est le propriétaire du bot OU dans la liste des utilisateurs autorisés pour l'éco."""
    async def predicate(ctx):
        # 1. Vérification du propriétaire du bot
        if await ctx.bot.is_owner(ctx.author):
            return True
        
        # 2. Vérification de la liste des utilisateurs autorisés (synchronisé avec le Core)
        core_cog = ctx.bot.get_cog("Core")
        if core_cog:
            allowed_users = core_cog.bot_data.get("eco_allowed_users", [])
        else:
            # Fallback (lecture locale) si le Core n'est pas chargé
            data = load_data()
            allowed_users = data.get("eco_allowed_users", [])
            
        return ctx.author.id in allowed_users
    return commands.check(predicate)

# --- Fonctions utilitaires de Base de Données (Inchangées) ---

def get_user_data(db_cursor, user_id):
    """Récupère les données d'un utilisateur ou les crée si l'utilisateur est nouveau (sans commit)."""
    db_cursor.execute(
        "SELECT cash, bank, last_work FROM users WHERE user_id = ?", 
        (user_id,)
    )
    data = db_cursor.fetchone()
    
    if data is None:
        db_cursor.execute(
            "INSERT INTO users (user_id, cash, bank, last_work) VALUES (?, ?, ?, ?)", 
            (user_id, 0, 0, 0)
        )
        return 0, 0, 0 # cash, bank, last_work
    
    return data

def update_user_balance(db_cursor, user_id, cash_change=0, bank_change=0, last_work=None):
    """Met à jour le solde (cash et bank) et/ou la date de dernier travail."""
    
    # Récupérer les données actuelles (et créer l'utilisateur si nécessaire)
    cash, bank, _ = get_user_data(db_cursor, user_id)
    
    new_cash = cash + cash_change
    new_bank = bank + bank_change
    
    # Construire la requête de mise à jour
    query = "UPDATE users SET cash = ?, bank = ?"
    params = [new_cash, new_bank]
    
    if last_work is not None:
        query += ", last_work = ?"
        params.append(last_work)
        
    query += " WHERE user_id = ?"
    params.append(user_id)
    
    db_cursor.execute(query, tuple(params))
    
    return new_cash, new_bank, True # Succès


class EconomyMain(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_conn = sqlite3.connect(DB_FILE)
        self.db_cursor = self.db_conn.cursor()
        self.create_table()

    def create_table(self):
        """Crée la table 'users' si elle n'existe pas."""
        self.db_cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                cash INTEGER DEFAULT 0,
                bank INTEGER DEFAULT 0,
                last_work INTEGER DEFAULT 0
            )
        """)
        self.db_conn.commit()
        
    # --- Gestion des Erreurs de Permissions (Inchangée) ---
    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        """Gestionnaire d'erreurs local pour ce cog."""
        if isinstance(error, commands.CheckFailure) and ctx.command.cog_name == "EconomyMain":
            await ctx.send("🚫 Vous n'avez pas la permission d'utiliser les commandes d'économie. Seul le propriétaire du bot ou un utilisateur autorisé le peut.")
            
    # ------------------------------------------------------------------
    # 🌟 COMMANDES D'ÉCONOMIE DE BASE 🌟
    # ------------------------------------------------------------------

    @commands.command(name="bal", aliases=["balance", "money"])
    @is_eco_allowed() 
    async def get_balance(self, ctx, member: discord.Member = None):
        """Affiche la balance et les statistiques d'économie de l'utilisateur."""
        
        member = member or ctx.author
        user_id = member.id
        
        # Détermination de la couleur : Doré pour le bot, Bleu pour les autres
        embed_color = discord.Color(0x007FFF) # Bleu (Deep Sky Sky)
        if member.id == ctx.bot.user.id:
             embed_color = discord.Color(0xFFD700) # Doré si on regarde la balance du bot

        # 1. Récupération des données depuis SQLite
        cash, bank, _ = get_user_data(self.db_cursor, user_id)
        self.db_conn.commit() 
        total = cash + bank
        
        # 2. Récupération du rang
        self.db_cursor.execute("SELECT user_id FROM users ORDER BY (cash + bank) DESC")
        leaderboard = [row[0] for row in self.db_cursor.fetchall()]
        try:
            leaderboard_rank = leaderboard.index(user_id) + 1
        except ValueError:
            leaderboard_rank = "N/A" 

        # 3. Création et Envoi de l'Embed
        embed = discord.Embed(
            title=f"💸 Balance de {member.display_name}",
            color=embed_color
        )
        
        embed.description = "Synthèse de votre richesse :" 

        embed.add_field(
            name="🥇 Rank Leaderboard",
            value=f"`{leaderboard_rank}e`",
            inline=False
        )
        embed.add_field(
            name="💰 Cash",
            value=f"`{cash:,}`",
            inline=True
        )
        embed.add_field(
            name="🏦 Banque",
            value=f"`{bank:,}`",
            inline=True
        )
        embed.add_field(
            name="📊 Total",
            value=f"`{total:,}`",
            inline=True
        )
        
        await ctx.send(embed=embed)


    # ❌ COMMANDE !!work SUPPRIMÉE ICI POUR ÊTRE DÉPLACÉE DANS commande_daily.py

async def setup(bot):
    await bot.add_cog(EconomyMain(bot))