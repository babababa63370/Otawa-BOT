import discord
from discord.ext import commands
from discord import app_commands
from typing import Literal, Union

# --- Predicate de Vérification du Propriétaire ---

async def is_bot_owner(interaction: discord.Interaction) -> bool:
    """Vérifie si l'utilisateur qui a lancé l'interaction est le propriétaire du bot."""
    return await interaction.client.is_owner(interaction.user)


class EconomyAdminSetup(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        
    def cog_unload(self):
        pass

    def _get_core_cog(self, interaction: discord.Interaction):
        """Récupère le Cog Core et vérifie sa présence."""
        core_cog = self.bot.get_cog("Core")
        if not core_cog:
            raise commands.CommandError("❌ Le Cog 'Core' n'est pas chargé. Impossible de gérer les permissions/récompenses.")
        return core_cog


    @app_commands.command(
        name="eco-perm-give", 
        description="ADMIN: Donne la permission d'utiliser les commandes d'économie à un membre ou un rôle."
    )
    @app_commands.check(is_bot_owner)
    async def eco_perm_give_slash(self, 
        interaction: discord.Interaction, 
        member_or_role: Union[discord.Member, discord.Role]
    ):
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            core_cog = self._get_core_cog(interaction)
            
            allowed_users = core_cog.bot_data.setdefault("eco_allowed_users", [])
            
            if isinstance(member_or_role, discord.Member):
                user_id = member_or_role.id
                
                if user_id in allowed_users:
                    await interaction.followup.send(f"❌ **{member_or_role.display_name}** est déjà autorisé à utiliser les commandes d'économie.", ephemeral=True)
                    return
                
                allowed_users.append(user_id)
                message = f"✅ **{member_or_role.display_name}** a reçu la permission d'utiliser les commandes d'économie."

            elif isinstance(member_or_role, discord.Role):
                
                members_added = 0
                for member in member_or_role.members:
                    if member.bot: continue 
                    if member.id not in allowed_users:
                        allowed_users.append(member.id)
                        members_added += 1
                
                message = f"✅ Permission d'économie donnée à **{members_added}** membres du rôle **{member_or_role.name}**."
                if members_added == 0:
                     message = f"❌ Tous les membres du rôle **{member_or_role.name}** avaient déjà la permission d'économie (ou il n'y a que des bots)."

            else:
                await interaction.followup.send("❌ Argument invalide. Veuillez spécifier un membre ou un rôle.", ephemeral=True)
                return

            core_cog.bot_data["eco_allowed_users"] = allowed_users
            await core_cog.save_data()

            await interaction.followup.send(message, ephemeral=True)

        except commands.CommandError as e:
            await interaction.followup.send(f"❌ Erreur : {e}", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Erreur Inattendue : {type(e).__name__}", ephemeral=True)
            raise 


    @app_commands.command(
        name="eco-perm-remove", 
        description="ADMIN: Retire la permission d'utiliser les commandes d'économie à un membre ou un rôle."
    )
    @app_commands.check(is_bot_owner)
    async def eco_perm_remove_slash(self, 
        interaction: discord.Interaction, 
        member_or_role: Union[discord.Member, discord.Role]
    ):
        
        await interaction.response.defer(ephemeral=True)
        
        try:
            core_cog = self._get_core_cog(interaction)
            
            allowed_users = core_cog.bot_data.setdefault("eco_allowed_users", [])
            
            if isinstance(member_or_role, discord.Member):
                user_id = member_or_role.id
                
                if user_id not in allowed_users:
                    await interaction.followup.send(f"❌ **{member_or_role.display_name}** n'avait pas la permission d'économie.", ephemeral=True)
                    return
                
                allowed_users.remove(user_id)
                message = f"✅ Permission d'économie retirée à **{member_or_role.display_name}**."

            elif isinstance(member_or_role, discord.Role):
                
                members_removed = 0
                members_to_remove_ids = {member.id for member in member_or_role.members if not member.bot}
                
                new_allowed_users = [
                    user_id for user_id in allowed_users 
                    if user_id not in members_to_remove_ids
                ]

                members_removed = len(allowed_users) - len(new_allowed_users)
                allowed_users[:] = new_allowed_users # Met à jour la liste in-place

                message = f"✅ Permission d'économie retirée à **{members_removed}** membres du rôle **{member_or_role.name}**."
                if members_removed == 0:
                     message = f"❌ Aucun membre du rôle **{member_or_role.name}** n'avait la permission d'économie à retirer."

            else:
                await interaction.followup.send("❌ Argument invalide. Veuillez spécifier un membre ou un rôle.", ephemeral=True)
                return

            core_cog.bot_data["eco_allowed_users"] = allowed_users
            await core_cog.save_data()

            await interaction.followup.send(message, ephemeral=True)

        except commands.CommandError as e:
            await interaction.followup.send(f"❌ Erreur : {e}", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Erreur Inattendue : {type(e).__name__}", ephemeral=True)
            raise 


async def setup(bot):
    
    @bot.tree.error
    async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.CheckFailure):
            if interaction.command.cog_name == "EconomyAdminSetup":
                if not interaction.response.is_done():
                    return await interaction.response.send_message("🚨 **ACCÈS REFUSÉ** : Cette commande est réservée au propriétaire du bot.", ephemeral=True)
                else:
                    return await interaction.followup.send("🚨 **ACCÈS REFUSÉ** : Cette commande est réservée au propriétaire du bot.", ephemeral=True)
        
        # Levez toutes les autres erreurs pour qu'elles soient loguées par le main.py
        raise error
        
    await bot.add_cog(EconomyAdminSetup(bot))