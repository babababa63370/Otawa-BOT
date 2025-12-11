import discord
from discord.ext import commands
import sqlite3
import os
from typing import Literal, Union 
import traceback 

# --- Constantes ---
DB_FILE = "economy.db" 

# =========================================================
# FONCTIONS UTILITAIRES DE BASE DE DONNÉES 
# (Gardées telles quelles pour la logique)
# =========================================================

def get_user_data(db_cursor, user_id):
    """
    Récupère les données d'un utilisateur ou les crée si l'utilisateur est nouveau (sans commit).
    Retourne (cash, bank, last_work)
    """
    db_cursor.execute(
        "SELECT cash, bank, last_work FROM users WHERE user_id = ?", 
        (user_id,)
    )
    data = db_cursor.fetchone()
    
    if data is None:
        # L'utilisateur n'existe pas, on l'insère.
        try:
            db_cursor.execute(
                "INSERT OR IGNORE INTO users (user_id, cash, bank, last_work) VALUES (?, 0, 0, 0)", 
                (user_id,)
            )
        except Exception as e:
            print(f"[ADMIN ECO] Erreur lors de l'insertion de l'utilisateur {user_id}: {e}")
        # Retourne les valeurs par défaut
        return 0, 0, 0 
    
    return data # Retourne les valeurs brutes de la DB

def update_user_balance(db_cursor, user_id, cash_change=0, bank_change=0, last_work=None):
    """
    Met à jour le solde (cash et bank) et/ou la date de dernier travail de manière ATOMIQUE.
    Retourne (new_cash, new_bank, success).
    """
    
    # 1. Assure que l'utilisateur existe dans la DB
    get_user_data(db_cursor, user_id) 
    
    set_parts = []
    params = []
    
    # 2. Construction de la requête pour une mise à jour ATOMIQUE (cash = cash + ?)
    if cash_change != 0:
        set_parts.append("cash = cash + ?")
        params.append(cash_change)
        
    if bank_change != 0:
        set_parts.append("bank = bank + ?")
        params.append(bank_change)

    if last_work is not None:
        set_parts.append("last_work = ?")
        params.append(last_work)
        
    if not set_parts:
        # 3. Récupération du solde existant (si rien n'a été mis à jour)
        db_cursor.execute("SELECT cash, bank FROM users WHERE user_id = ?", (user_id,))
        new_data = db_cursor.fetchone()
        if new_data:
            return new_data[0], new_data[1], False
        return 0, 0, False # Rien à mettre à jour
        
    params.append(user_id)
    
    try:
        # Exécution de la mise à jour
        sql = f"UPDATE users SET {', '.join(set_parts)} WHERE user_id = ?"
        db_cursor.execute(sql, params)
        
        # 4. Récupération du nouveau solde pour confirmation
        db_cursor.execute("SELECT cash, bank FROM users WHERE user_id = ?", (user_id,))
        new_data = db_cursor.fetchone()
        
        if new_data:
            return new_data[0], new_data[1], True
        else:
            return 0, 0, False
            
    except Exception as e:
        print(f"[ECO ADMIN UPDATE ERROR] User {user_id}: {e}")
        traceback.print_exc()
        return 0, 0, False 

# =========================================================
# CLASSE EconomyAdmin (MISE À JOUR AVEC EMBEDS)
# =========================================================

class EconomyAdmin(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        # Database
        self.db_conn = sqlite3.connect(DB_FILE)
        self.db_cursor = self.db_conn.cursor()
        print(f"[{self.__class__.__name__}] Cog Administration Économie chargé.")

    def cog_unload(self):
        self.db_conn.close()


    @commands.command(name="add-money", aliases=["add", "eco-add"])
    @commands.is_owner()
    async def add_money(self, ctx, member: discord.Member, amount: int, balance_type: Literal['cash', 'bank'] = 'cash'):
        """ADMIN: Ajoute de l'argent (cash ou bank) à un membre."""

        if amount <= 0:
            return await ctx.send("❌ Le montant à ajouter doit être positif.")

        cash_change = amount if balance_type == 'cash' else 0
        bank_change = amount if balance_type == 'bank' else 0

        new_cash, new_bank, success = update_user_balance(
            self.db_cursor,
            member.id,
            cash_change=cash_change,
            bank_change=bank_change
        )
        self.db_conn.commit()

        if success:
            embed = discord.Embed(
                title=f"✅ Ajout de {amount:,} unités",
                description=f"L'argent a été ajouté au **{balance_type}** de **{member.display_name}**.",
                color=discord.Color.green()
            )
            embed.add_field(name="💰 Cash final", value=f"`{new_cash:,}`", inline=True)
            embed.add_field(name="🏦 Banque finale", value=f"`{new_bank:,}`", inline=True)
            await ctx.send(embed=embed)
        else:
            await ctx.send("❌ **Erreur :** Échec de l'ajout d'argent.")

    @commands.command(name="remove-money", aliases=["rem", "eco-rem"])
    @commands.is_owner()
    async def remove_money(self, ctx, member: discord.Member, amount: int, balance_type: Literal['cash', 'bank'] = 'cash'):
        """ADMIN: Retire de l'argent (cash ou bank) à un membre. Accepte les montants négatifs."""

        if amount <= 0:
            return await ctx.send("❌ Le montant à retirer doit être positif.")

        cash_change = -amount if balance_type == 'cash' else 0
        bank_change = -amount if balance_type == 'bank' else 0

        new_cash, new_bank, success = update_user_balance(
            self.db_cursor,
            member.id,
            cash_change=cash_change,
            bank_change=bank_change
        )
        self.db_conn.commit()

        if success:
            embed = discord.Embed(
                title=f"🔻 Retrait de {amount:,} unités",
                description=f"L'argent a été retiré du **{balance_type}** de **{member.display_name}**.",
                color=discord.Color.red()
            )
            embed.add_field(name="💰 Cash final", value=f"`{new_cash:,}`", inline=True)
            embed.add_field(name="🏦 Banque finale", value=f"`{new_bank:,}`", inline=True)
            await ctx.send(embed=embed)
        else:
            await ctx.send("❌ **Erreur :** Échec du retrait d'argent.")


    @commands.command(name="transfer-money", aliases=["force-pay", "eco-transfer"])
    @commands.is_owner()
    async def transfer_money(self, ctx, sender: discord.Member, receiver: discord.Member, amount: int):
        """ADMIN: Transfère de l'argent (cash) entre deux membres de force."""

        if amount <= 0:
            return await ctx.send("❌ Le montant à transférer doit être positif.")
        if sender.id == receiver.id:
            return await ctx.send("❌ L'expéditeur et le destinataire ne peuvent pas être la même personne.")

        # 1. Retrait chez l'expéditeur (Cash)
        update_user_balance(
            self.db_cursor, 
            sender.id, 
            cash_change=-amount
        )
        
        # 2. Ajout chez le destinataire (Cash)
        new_cash_receiver, _, success_receiver = update_user_balance(
            self.db_cursor, 
            receiver.id, 
            cash_change=amount
        )
        
        self.db_conn.commit()

        embed = discord.Embed(
            title=f"✅ Administration : Transfert Forcé de {amount:,} unités",
            description=f"Transfert de **{sender.display_name}** vers **{receiver.display_name}** effectué avec succès.",
            color=discord.Color.green() # Changé pour correspondre à la couleur verte du slash
        )
        embed.add_field(name=f"💰 Nouveau Cash de {receiver.display_name}", value=f"`{new_cash_receiver:,}`", inline=False)
        
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(EconomyAdmin(bot))