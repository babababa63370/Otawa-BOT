import discord
from discord.ext import commands
from discord import app_commands
import sqlite3
import os
import asyncio
from typing import Literal, Union

# --- Constantes ---
DB_FILE = "economy.db" 

# --- Predicate de Vérification du Propriétaire ---

async def is_bot_owner(interaction: discord.Interaction) -> bool:
    """Vérifie si l'utilisateur qui a lancé l'interaction est le propriétaire du bot."""
    return await interaction.client.is_owner(interaction.user)

# --------------------------------------------------------------------------
# 🌟 FONCTIONS UTILITAIRES THREAD-SAFE (POUR LA DB)
# --------------------------------------------------------------------------

def safe_update_user_balance(db_file, user_id, cash_change=0, bank_change=0, last_work=None):
    """Ouvre une connexion, effectue la mise à jour relative (cash = cash + ?), committe et ferme."""
    conn = None
    try:
        conn = sqlite3.connect(db_file)
        cursor = conn.cursor()
        
        # 1. Assurer que l'utilisateur existe
        cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        if cursor.fetchone() is None:
            cursor.execute(
                "INSERT OR IGNORE INTO users (user_id, cash, bank, last_work) VALUES (?, 0, 0, 0)", 
                (user_id,)
            )

        # 2. Construction de la requête pour une mise à jour ATOMIQUE relative
        set_parts = []
        params = []
        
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
            # Récupérer juste le solde existant
            cursor.execute("SELECT cash, bank FROM users WHERE user_id = ?", (user_id,))
            cash, bank = cursor.fetchone()
            return cash, bank, False 
            
        # 3. Mettre à jour la base de données
        query = f"UPDATE users SET {', '.join(set_parts)} WHERE user_id = ?"
        params.append(user_id)
        
        cursor.execute(query, tuple(params))
        
        # 4. Récupération du nouveau solde pour confirmation
        cursor.execute("SELECT cash, bank FROM users WHERE user_id = ?", (user_id,))
        new_data = cursor.fetchone()
        
        # 5. Committer et retourner
        conn.commit()
        
        if new_data:
            return new_data[0], new_data[1], True
        else:
            return 0, 0, False
        
    except sqlite3.Error:
        raise
        
    finally:
        if conn:
            conn.close()

def safe_set_user_balance(db_file, user_id, amount, location, last_work=None):
    """Ouvre une connexion et définit le solde d'un utilisateur à une valeur absolue."""
    conn = None
    try:
        conn = sqlite3.connect(db_file)
        cursor = conn.cursor()
        
        # 1. Assurer que l'utilisateur existe
        cursor.execute("SELECT user_id FROM users WHERE user_id = ?", (user_id,))
        if cursor.fetchone() is None:
            cursor.execute(
                "INSERT OR IGNORE INTO users (user_id, cash, bank, last_work) VALUES (?, 0, 0, 0)", 
                (user_id,)
            )

        # 2. Construction de la requête pour la définition absolue
        set_parts = []
        params = []
        
        if location == 'cash':
            set_parts.append("cash = ?")
            params.append(amount)
        elif location == 'bank':
            set_parts.append("bank = ?")
            params.append(amount)

        if last_work is not None:
            set_parts.append("last_work = ?")
            params.append(last_work)
            
        if not set_parts:
            # Récupérer juste le solde existant
            cursor.execute("SELECT cash, bank FROM users WHERE user_id = ?", (user_id,))
            cash, bank = cursor.fetchone()
            return cash, bank, False 
            
        # 3. Mettre à jour la base de données
        query = f"UPDATE users SET {', '.join(set_parts)} WHERE user_id = ?"
        params.append(user_id)
        
        cursor.execute(query, tuple(params))
        
        # 4. Récupération du nouveau solde complet
        cursor.execute("SELECT cash, bank FROM users WHERE user_id = ?", (user_id,))
        new_data = cursor.fetchone()
        
        # 5. Committer et retourner
        conn.commit()
        
        if new_data:
            return new_data[0], new_data[1], True
        else:
            return 0, 0, False
        
    except sqlite3.Error:
        raise
        
    finally:
        if conn:
            conn.close()


# --- Classe d'erreur custom ---
class DBError(Exception):
    """Exception levée quand une erreur de DB est gérée et signalée."""
    pass


class EconomyAdminMoney(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_lock = asyncio.Lock() 
        
    def cog_unload(self):
        pass

    # --- Wrapper ASYNCHRONE CLÉ pour la DB ---
    async def _execute_db_operation(self, interaction: discord.Interaction, db_function, user_id, **kwargs):
        """Appelle une fonction DB thread-safe à l'intérieur d'un thread de travail, avec verrouillage."""
        
        async with self.db_lock: 
            try:
                result = await asyncio.to_thread(
                    db_function, 
                    DB_FILE, 
                    user_id, 
                    **kwargs
                )
                return result
            
            except sqlite3.Error as e:
                error_message = f"🚨 **Erreur de Base de Données** lors de `{interaction.command.name}` : `{type(e).__name__}`"
                
                if interaction.response.is_done():
                     await interaction.followup.send(error_message, ephemeral=True)
                else:
                     await interaction.response.send_message(error_message, ephemeral=True)
                
                print(f"ERREUR SQLITE DANS {interaction.command.name}: {e}")
                
                raise DBError(error_message)


    # ------------------------------------------------------------------
    # 🌟 SLASH COMMANDS : BALANCE MANIPULATION
    # ------------------------------------------------------------------
    
    @app_commands.command(
        name="set-balance", 
        description="ADMIN: Définit le solde (cash ou bank) d'un membre ou d'un rôle."
    )
    @app_commands.check(is_bot_owner)
    async def set_balance(self, 
        interaction: discord.Interaction, 
        amount: int,
        member: discord.Member = None, 
        role: discord.Role = None,
        location: Literal['bank', 'cash'] = 'bank'
    ):
        
        if (member is None and role is None) or (member and role):
            return await interaction.response.send_message(
                "❌ Vous devez spécifier UNIQUEMENT un **membre** ou un **rôle**.", 
                ephemeral=True
            )
        
        await interaction.response.defer() 
        
        try:
            if member:
                user_id = member.id
                
                new_cash, new_bank, _ = await self._execute_db_operation(
                    interaction,
                    safe_set_user_balance, 
                    user_id, 
                    amount=amount, 
                    location=location
                )
                
                embed = discord.Embed(
                    title=f"✅ Solde Défini ({location.upper()})",
                    description=f"Le solde **{location}** de **{member.display_name}** a été défini à **{amount:,}** unités.",
                    color=discord.Color.blue()
                )
                embed.add_field(name="💰 Cash final", value=f"`{new_cash:,}`", inline=True)
                embed.add_field(name="🏦 Banque finale", value=f"`{new_bank:,}`", inline=True)
                await interaction.followup.send(embed=embed)

            elif role:
                member_count = 0
                
                async with self.db_lock:
                    for member_in_role in role.members:
                        if member_in_role.bot: continue
                        
                        await asyncio.to_thread(
                            safe_set_user_balance, 
                            DB_FILE, 
                            member_in_role.id, 
                            amount=amount, 
                            location=location
                        )
                        member_count += 1
                
                embed = discord.Embed(
                    title=f"✅ Solde Défini ({location.upper()})",
                    description=f"Solde **{location}** défini à **{amount:,}** unités pour **{member_count}** membres avec le rôle **{role.name}**.",
                    color=discord.Color.blue()
                )
                await interaction.followup.send(embed=embed)
                
        except DBError:
            pass 
        except Exception as e:
            await interaction.followup.send(f"❌ **Erreur Inattendue** : `{type(e).__name__}` lors de l'exécution.", ephemeral=True)
            raise 

    @app_commands.command(
        name="add-money", 
        description="ADMIN: Ajoute de l'argent à un membre ou à un rôle entier."
    )
    @app_commands.check(is_bot_owner)
    async def add_money(self, 
        interaction: discord.Interaction, 
        amount: app_commands.Range[int, 1],
        member: discord.Member = None, 
        role: discord.Role = None,
        location: Literal['bank', 'cash'] = 'bank'
    ):
        
        if (member is None and role is None) or (member and role):
            return await interaction.response.send_message(
                "❌ Vous devez spécifier UNIQUEMENT un **membre** ou un **rôle**.", 
                ephemeral=True
            )
        
        await interaction.response.defer() 
        
        cash_change = amount if location == "cash" else 0
        bank_change = amount if location == "bank" else 0
        
        try:
            if member:
                user_id = member.id
                
                new_cash, new_bank, _ = await self._execute_db_operation(
                    interaction,
                    safe_update_user_balance,
                    user_id, 
                    cash_change=cash_change, 
                    bank_change=bank_change
                )
                
                embed = discord.Embed(
                    title=f"✅ Ajout de {amount:,} unités",
                    description=f"L'argent a été ajouté au **{location}** de **{member.display_name}**.",
                    color=discord.Color.green()
                )
                embed.add_field(name="💰 Cash final", value=f"`{new_cash:,}`", inline=True)
                embed.add_field(name="🏦 Banque finale", value=f"`{new_bank:,}`", inline=True)
                await interaction.followup.send(embed=embed)

            elif role:
                member_count = 0
                
                async with self.db_lock:
                    for member_in_role in role.members:
                        if member_in_role.bot: continue
                        
                        await asyncio.to_thread(
                            safe_update_user_balance, 
                            DB_FILE, 
                            member_in_role.id, 
                            cash_change=cash_change, 
                            bank_change=bank_change
                        )
                        member_count += 1
                
                embed = discord.Embed(
                    title=f"✅ Ajout de {amount:,} unités par membre",
                    description=f"Argent ajouté au **{location}** pour **{member_count}** membres avec le rôle **{role.name}**.",
                    color=discord.Color.green()
                )
                await interaction.followup.send(embed=embed)
                
        except DBError:
            pass 
        except Exception as e:
            await interaction.followup.send(f"❌ **Erreur Inattendue** : `{type(e).__name__}` lors de l'exécution.", ephemeral=True)
            raise 


    @app_commands.command(
        name="remove-money", 
        description="ADMIN: Retire de l'argent à un membre ou à un rôle entier."
    )
    @app_commands.check(is_bot_owner)
    async def remove_money(self, 
        interaction: discord.Interaction, 
        amount: app_commands.Range[int, 1],
        member: discord.Member = None, 
        role: discord.Role = None,
        location: Literal['bank', 'cash'] = 'bank'
    ):
        if (member is None and role is None) or (member and role):
            return await interaction.response.send_message("❌ Vous devez spécifier UNIQUEMENT un **membre** ou un **rôle**.", ephemeral=True)

        await interaction.response.defer()
        
        cash_change = -amount if location == "cash" else 0
        bank_change = -amount if location == "bank" else 0
        
        try:
            if member:
                user_id = member.id
                
                new_cash, new_bank, _ = await self._execute_db_operation(
                    interaction,
                    safe_update_user_balance,
                    user_id, 
                    cash_change=cash_change, 
                    bank_change=bank_change
                )
                
                embed = discord.Embed(
                    title=f"🔻 Retrait de {amount:,} unités",
                    description=f"L'argent a été retiré du **{location}** de **{member.display_name}**.",
                    color=discord.Color.red()
                )
                embed.add_field(name="💰 Cash final", value=f"`{new_cash:,}`", inline=True)
                embed.add_field(name="🏦 Banque finale", value=f"`{new_bank:,}`", inline=True)
                await interaction.followup.send(embed=embed)

            elif role:
                member_count = 0
                
                async with self.db_lock:
                    for member_in_role in role.members:
                        if member_in_role.bot: continue
                        await asyncio.to_thread(
                            safe_update_user_balance, 
                            DB_FILE, 
                            member_in_role.id, 
                            cash_change=cash_change, 
                            bank_change=bank_change
                        )
                        member_count += 1
                
                embed = discord.Embed(
                    title=f"🔻 Retrait de {amount:,} unités par membre",
                    description=f"Argent retiré du **{location}** pour **{member_count}** membres avec le rôle **{role.name}**.",
                    color=discord.Color.red()
                )
                await interaction.followup.send(embed=embed)
        
        except DBError:
            pass
        except Exception as e:
            await interaction.followup.send(f"❌ **Erreur Inattendue** : `{type(e).__name__}` lors de l'exécution.", ephemeral=True)
            raise


    @app_commands.command(
        name="transfer-money", 
        description="ADMIN: Transfère de l'argent (cash) entre deux membres de force."
    )
    @app_commands.check(is_bot_owner) 
    async def transfer_money(self, 
        interaction: discord.Interaction, 
        sender: discord.Member, 
        receiver: discord.Member, 
        amount: app_commands.Range[int, 1]
    ):
        
        if sender.id == receiver.id:
            return await interaction.response.send_message("❌ L'expéditeur et le destinataire ne peuvent pas être la même personne.", ephemeral=True)
        
        await interaction.response.defer()

        try:
            await self._execute_db_operation(
                interaction,
                safe_update_user_balance,
                sender.id, 
                cash_change=-amount,
            )
            
            new_cash_receiver, _, _ = await self._execute_db_operation(
                interaction,
                safe_update_user_balance,
                receiver.id, 
                cash_change=amount,
            )

            embed = discord.Embed(
                title=f"✅ Administration : Transfert Forcé de {amount:,} unités",
                description=f"Transfert de **{sender.display_name}** vers **{receiver.display_name}** effectué avec succès.",
                color=discord.Color.green()
            )
            embed.add_field(name=f"💰 Nouveau Cash de {receiver.display_name}", value=f"`{new_cash_receiver:,}`", inline=False)
            
            await interaction.followup.send(embed=embed)
            
        except DBError:
            pass
        except Exception as e:
            await interaction.followup.send(f"❌ **Erreur Inattendue** : `{type(e).__name__}` lors de l'exécution.", ephemeral=True)
            raise


async def setup(bot):
    
    @bot.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.CheckFailure):
            if interaction.command.cog_name == "EconomyAdminMoney":
                if not interaction.response.is_done():
                    return await interaction.response.send_message("🚨 **ACCÈS REFUSÉ** : Cette commande est réservée au propriétaire du bot.", ephemeral=True)
                else:
                    return await interaction.followup.send("🚨 **ACCÈS REFUSÉ** : Cette commande est réservée au propriétaire du bot.", ephemeral=True)
        
        # Levez toutes les autres erreurs pour qu'elles soient loguées par le main.py
        raise error
        
    await bot.add_cog(EconomyAdminMoney(bot))