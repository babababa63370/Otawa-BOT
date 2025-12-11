# cogs/demote.py (VERSION FINALE - /demote et +demote = Demotion de TOUS les rôles configurés)

import discord
from discord.ext import commands
from typing import List, TYPE_CHECKING, Optional

# Importation pour les types hints vers le Cog Core
if TYPE_CHECKING:
    from cogs.core import Core

# Constantes pour les messages
ERROR_BOT_PERMISSION = "❌ Je n'ai pas la permission de gérer tous ces rôles ou mon rôle est inférieur à celui de l'un des rôles ciblés."
ERROR_USER_PERMISSION = "❌ Vous devez avoir la permission `manage_roles` pour utiliser cette commande."
ERROR_ADMIN_PERMISSION = "❌ Vous devez avoir la permission `administrator` pour configurer cette liste."
SUCCESS_MESSAGE = "✅ Les rôles suivants ont été retirés de **{user.display_name}**: {removed_roles}"


class Demote(commands.Cog):
    """
    Contient les commandes pour retirer (démote) un ou plusieurs rôles à un utilisateur,
    y compris la démotion automatique de tous les rôles sauvegardés.
    """
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @property
    def core_cog(self) -> 'Core':
        """Accède au Cog Core pour les données persistantes."""
        core_cog = self.bot.get_cog('Core')
        if core_cog is None:
            raise commands.ExtensionNotLoaded("Le Cog 'Core' doit être chargé pour accéder aux données persistantes.")
        return core_cog

    async def _get_configured_roles(self, guild: discord.Guild) -> List[discord.Role]:
        """Récupère tous les objets Role configurés pour la démotion."""
        core_data = self.core_cog.bot_data
        guild_id_str = str(guild.id)
        demote_role_ids: List[int] = core_data.get("demote_roles", {}).get(guild_id_str, [])
        
        # Convertir les IDs en objets Role, en ignorant les IDs invalides
        roles_to_demote = [guild.get_role(role_id) for role_id in demote_role_ids if guild.get_role(role_id)]
        return roles_to_demote


    async def _process_demote(self, member: discord.Member, roles_to_remove: List[discord.Role]):
        """
        Logique principale pour la démotion.
        """
        
        # 1. Vérification des permissions du bot
        if not member.guild.me.guild_permissions.manage_roles:
            return ERROR_BOT_PERMISSION
        
        for role in roles_to_remove:
            if role.position >= member.guild.me.top_role.position:
                return ERROR_BOT_PERMISSION

        # 2. Déterminer les rôles à retirer qui sont actuellement détenus par l'utilisateur
        roles_to_take = [role for role in roles_to_remove if role in member.roles]
        
        if not roles_to_take:
            return "⚠️ L'utilisateur ne possède aucun des rôles spécifiés à retirer."

        # 3. Exécution du retrait des rôles
        try:
            await member.remove_roles(*roles_to_take, reason="Demote command executed (using configured roles).")
            
            removed_names = ", ".join([role.name for role in roles_to_take])
            return SUCCESS_MESSAGE.format(user=member, removed_roles=removed_names)
        
        except discord.Forbidden:
            return ERROR_BOT_PERMISSION
        except Exception as e:
            print(f"Erreur lors de la démotion : {e}")
            return f"Une erreur inattendue est survenue : {e}"

    # --- Commande de Configuration des Rôles (Inchagée) ---

    @discord.app_commands.command(name="config-demote-roles", description="Ajoute ou retire un rôle de la liste de démotion rapide pour ce serveur.")
    @discord.app_commands.describe(
        action="L'action à effectuer : 'ajouter', 'retirer' ou 'voir'.",
        role="Le rôle à ajouter ou retirer (facultatif, requis pour 'ajouter'/'retirer')."
    )
    @discord.app_commands.default_permissions(administrator=True)
    @discord.app_commands.checks.has_permissions(administrator=True)
    async def config_demote_roles_slash(self, interaction: discord.Interaction, action: str, role: discord.Role = None):
        
        core_data = self.core_cog.bot_data
        guild_id_str = str(interaction.guild_id)
        
        demote_role_ids: List[int] = core_data.setdefault("demote_roles", {}).setdefault(guild_id_str, [])

        if action == "voir":
            if not demote_role_ids:
                message = "⚙️ La liste des rôles de démotion rapide est actuellement **vide**."
            else:
                role_mentions = []
                for role_id in demote_role_ids:
                    r = interaction.guild.get_role(role_id)
                    role_mentions.append(r.mention if r else f"**Role Introuvable (ID: {role_id})**")
                    
                message = "⚙️ **Rôles de Démotion Rapide Configurés**:\n" + "\n".join(role_mentions)
                
            await interaction.response.send_message(message, ephemeral=True)
            return

        # Le reste de la logique 'ajouter'/'retirer'
        if role is None:
            await interaction.response.send_message("❌ L'action 'ajouter' ou 'retirer' nécessite de spécifier un rôle.", ephemeral=True)
            return

        role_id = role.id

        if action == "ajouter":
            if role.position >= interaction.guild.me.top_role.position:
                await interaction.response.send_message(ERROR_BOT_PERMISSION, ephemeral=True)
                return
                
            if role_id not in demote_role_ids:
                demote_role_ids.append(role_id)
                await self.core_cog.save_data()
                await interaction.response.send_message(f"✅ Le rôle **{role.name}** a été **ajouté** à la liste des rôles de démotion rapide.", ephemeral=True)
            else:
                await interaction.response.send_message(f"⚠️ Le rôle **{role.name}** est déjà dans la liste.", ephemeral=True)
                
        elif action == "retirer":
            if role_id in demote_role_ids:
                demote_role_ids.remove(role_id)
                await self.core_cog.save_data()
                await interaction.response.send_message(f"✅ Le rôle **{role.name}** a été **retiré** de la liste des rôles de démotion rapide.", ephemeral=True)
            else:
                await interaction.response.send_message(f"⚠️ Le rôle **{role.name}** n'est pas dans la liste.", ephemeral=True)
                
        else:
            await interaction.response.send_message("❌ Action non valide. Utilisez 'ajouter', 'retirer' ou 'voir'.", ephemeral=True)


    # --- COMMANDE SLASH /demote (Utilise les rôles configurés) ---
    
    @discord.app_commands.command(name="demote", description="Retire TOUS les rôles configurés de l'utilisateur.")
    @discord.app_commands.describe(member="L'utilisateur à déclasser.")
    @discord.app_commands.default_permissions(manage_roles=True)
    @discord.app_commands.checks.has_permissions(manage_roles=True)
    async def demote_slash(self, interaction: discord.Interaction, member: discord.Member):
        
        # Vérifications de base (hiérarchie, bot/soi-même)
        if member.bot or member == interaction.user:
            await interaction.response.send_message("❌ Vous ne pouvez pas vous déclasser vous-même ou un autre bot.", ephemeral=True)
            return
            
        if member.top_role >= interaction.user.top_role and interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message("❌ Vous ne pouvez pas déclasser un utilisateur ayant un rôle supérieur ou égal au vôtre.", ephemeral=True)
            return
            
        await interaction.response.defer(ephemeral=True)

        # Récupération des rôles configurés
        roles_to_demote = await self._get_configured_roles(interaction.guild)
        
        if not roles_to_demote:
            await interaction.followup.send("❌ **Aucun rôle de démotion n'est configuré** pour ce serveur. Utilisez `/config-demote-roles` pour en ajouter.", ephemeral=True)
            return

        # Exécution de la démotion
        result = await self._process_demote(member, roles_to_demote)

        await interaction.followup.send(result, ephemeral=True)


    # --- COMMANDE PRÉFIXÉE +demote (Utilise les rôles configurés) ---
    
    @commands.command(name="demote", help="Retire TOUS les rôles configurés à un utilisateur.")
    @commands.has_permissions(manage_roles=True)
    @commands.guild_only()
    async def demote_prefix(self, ctx: commands.Context, member: discord.Member, *args):
        # *args est ignoré car nous utilisons la liste configurée

        # Vérifications de base (hiérarchie, bot/soi-même)
        if member.bot or member == ctx.author:
            await ctx.send("❌ Vous ne pouvez pas vous déclasser vous-même ou un autre bot.")
            return
            
        if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
            await ctx.send("❌ Vous ne pouvez pas déclasser un utilisateur ayant un rôle supérieur ou égal au vôtre.")
            return

        # Récupération des rôles configurés
        roles_to_demote = await self._get_configured_roles(ctx.guild)
        
        if not roles_to_demote:
            await ctx.send("❌ **Aucun rôle de démotion n'est configuré** pour ce serveur. Utilisez `/config-demote-roles` pour en ajouter.")
            return

        # Exécution de la démotion
        result = await self._process_demote(member, roles_to_demote)

        await ctx.send(result)

    # Gestion des erreurs de permission pour la commande préfixée
    @demote_prefix.error
    async def demote_prefix_error(self, ctx: commands.Context, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send(ERROR_USER_PERMISSION)
        elif isinstance(error, commands.MemberNotFound):
            await ctx.send("❌ Utilisateur non trouvé. Veuillez mentionner un utilisateur valide.")
        else:
            # Gère les autres erreurs qui pourraient survenir (comme une erreur de connexion)
            print(f"Erreur inattendue dans +demote : {error}")
            await ctx.send("❌ Une erreur est survenue lors de l'exécution de la commande.")


async def setup(bot):
    await bot.add_cog(Demote(bot))