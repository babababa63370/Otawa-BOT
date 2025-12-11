import discord
from discord.ext import commands
import sqlite3
import json
import os
import re 

# --- Constantes ---
DATA_FILE = "bot_data.json"
DB_FILE = "economy.db" 

# --- Fonctions utilitaires (Dupliquées pour assurer l'accès aux données) (Inchangées) ---

def load_data():
    """Charge les données depuis bot_data.json."""
    if not os.path.exists(DATA_FILE):
        return {"eco_allowed_users": []}
    with open(DATA_FILE, 'r') as f:
        try:
            return json.load(f)
        except json.JSONDecodeError:
            return {"eco_allowed_users": []}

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

def get_user_data(db_cursor, user_id):
    """Récupère les données d'un utilisateur ou les crée si l'utilisateur est nouveau."""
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
    
    cash, bank, _ = get_user_data(db_cursor, user_id)
    
    new_cash = cash + cash_change
    new_bank = bank + bank_change
    
    if new_cash < 0 or new_bank < 0:
        return cash, bank, False 
    
    query = "UPDATE users SET cash = ?, bank = ?"
    params = [new_cash, new_bank]
    
    if last_work is not None:
        query += ", last_work = ?"
        params.append(last_work)
        
    query += " WHERE user_id = ?"
    params.append(user_id)
    
    db_cursor.execute(query, tuple(params))
    
    return new_cash, new_bank, True 


class DepositWithdraw(commands.Cog):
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


    # ------------------------------------------------------------------
    # 🌟 COMMANDE : !!dep (DÉPÔT) - VERT 🌟
    # ------------------------------------------------------------------
    @commands.command(name="dep", 
        aliases=["depo", "depos", "deposi", "deposit"] )
    @is_eco_allowed()
    async def deposit_money(self, ctx, amount: str):
        """Dépose de l'argent de votre cash à votre banque.
        
        Utilisation : !!dep <montant> ou !!dep all"""
        
        user_id = ctx.author.id
        cash, bank, _ = get_user_data(self.db_cursor, user_id)
        self.db_conn.commit()

        # 1. Parsing du montant
        if amount.lower() == 'all':
            deposit_amount = cash
        else:
            try:
                sanitized_amount = amount.replace(',', '').replace('.', '')
                deposit_amount = int(sanitized_amount)
            except ValueError:
                return await ctx.send("❌ Veuillez spécifier un montant valide (nombre entier) ou 'all'.")
        
        # 2. Vérifications
        if deposit_amount <= 0:
            return await ctx.send("❌ Le montant du dépôt doit être supérieur à zéro.")

        if deposit_amount > cash:
            return await ctx.send(f"❌ Vous n'avez que `{cash:,}` en cash. Vous ne pouvez pas déposer `{deposit_amount:,}`.")

        # 3. Transaction
        new_cash, new_bank, success = update_user_balance(
            self.db_cursor, 
            user_id, 
            cash_change=-deposit_amount, 
            bank_change=deposit_amount
        )
        
        if success:
            self.db_conn.commit()
            
            # Embed de Succès (Vert)
            embed = discord.Embed(
                title=f"✅ Dépôt Réussi : {deposit_amount:,} unités",
                description="Votre argent est maintenant en sécurité à la banque.",
                color=discord.Color(0x32CD32) # Vert (Lime Green)
            )
            embed.add_field(name="💰 Nouveau Cash", value=f"`{new_cash:,}`", inline=True)
            embed.add_field(name="🏦 Nouvelle Banque", value=f"`{new_bank:,}`", inline=True)
            
            await ctx.send(embed=embed)
        else:
            await ctx.send("❌ Erreur de transaction. Échec de la mise à jour.")


    # ------------------------------------------------------------------
    # 🌟 COMMANDE : !!wit (RETRAIT) - VERT (CORRIGÉ) 🌟
    # ------------------------------------------------------------------
    @commands.command(name="with", 
        aliases=["withd", "withdr", "withdra", "withdraw"] )
    @is_eco_allowed()
    async def withdraw_money(self, ctx, amount: str):
        """Retire de l'argent de votre banque vers votre cash.
        
        Utilisation : !!with <montant> ou !!with all"""
        
        user_id = ctx.author.id
        cash, bank, _ = get_user_data(self.db_cursor, user_id)
        self.db_conn.commit()

        # 1. Parsing du montant
        if amount.lower() == 'all':
            withdraw_amount = bank
        else:
            try:
                sanitized_amount = amount.replace(',', '').replace('.', '')
                withdraw_amount = int(sanitized_amount)
            except ValueError:
                return await ctx.send("❌ Veuillez spécifier un montant valide (nombre entier) ou 'all'.")
        
        # 2. Vérifications
        if withdraw_amount <= 0:
            return await ctx.send("❌ Le montant du retrait doit être supérieur à zéro.")

        if withdraw_amount > bank:
            return await ctx.send(f"❌ Vous n'avez que `{bank:,}` en banque. Vous ne pouvez pas retirer `{withdraw_amount:,}`.")

        # 3. Transaction
        new_cash, new_bank, success = update_user_balance(
            self.db_cursor, 
            user_id, 
            cash_change=withdraw_amount, 
            bank_change=-withdraw_amount
        )
        
        if success:
            self.db_conn.commit()
            
            # Embed de Succès (Vert - CORRIGÉ)
            embed = discord.Embed(
                title=f"✅ Retrait Réussi : {withdraw_amount:,} unités",
                description="L'argent a été transféré de votre banque à votre cash.",
                color=discord.Color(0x32CD32) # Vert (Lime Green)
            )
            embed.add_field(name="💰 Nouveau Cash", value=f"`{new_cash:,}`", inline=True)
            embed.add_field(name="🏦 Nouvelle Banque", value=f"`{new_bank:,}`", inline=True)
            
            await ctx.send(embed=embed)
        else:
            await ctx.send("❌ Erreur de transaction. Échec de la mise à jour.")


async def setup(bot):
    await bot.add_cog(DepositWithdraw(bot))