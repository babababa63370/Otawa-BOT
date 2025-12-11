# cogs/invite.py

import discord
from discord.ext import commands
from discord import app_commands
from typing import TYPE_CHECKING, List, Optional
from discord.utils import utcnow

if TYPE_CHECKING:
    from .core import Core 

class Invite(commands.Cog):
    """
    Gère le suivi et les statistiques des invitations.
    - Utilise le cache pour la détection du nouvel arrivant (Delta Method).
    - Les commandes de comptage et le log se basent sur l'utilisation TOTALE des liens de l'API Discord.
    - Suppression du suivi actif/départ.
    """
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
    def get_core(self) -> 'Core':
        # Assurez-vous que le Cog Core est bien chargé
        return self.bot.get_cog('Core')

    # ------------------------------------------------------------------
    # --- I. Fonctions de Cache et de Comptage API ---
    # ------------------------------------------------------------------

    async def fetch_invites(self, guild: discord.Guild) -> List[discord.Invite]:
        """Met à jour le cache des invites (codes et usages) du serveur (uniquement pour le Delta)."""
        core = self.get_core()
        if core is None: return [] 

        guild_id = str(guild.id)
        
        core.bot_data.setdefault("server_invites", {})
        core.bot_data["server_invites"].setdefault(guild_id, {})
        
        try:
            invites: List[discord.Invite] = await guild.invites()
            core.bot_data["server_invites"][guild_id] = {invite.code: invite.uses for invite in invites}
            await core.save_data() 
            return invites
        except discord.Forbidden:
            return []

    async def get_total_invite_uses(self, guild: discord.Guild, inviter: discord.Member) -> int:
        """Récupère le nombre total d'utilisations de TOUS les liens d'invitation créés par l'inviter (API en temps réel)."""
        total_uses = 0
        try:
            invites: List[discord.Invite] = await guild.invites()
            
            # Somme les utilisations de tous les liens de cet inviter
            for invite in invites:
                if invite.inviter == inviter:
                    total_uses += invite.uses
                    
            return total_uses
        except discord.Forbidden:
            return -1 # Erreur de permission
        except Exception:
            return -2 # Autre erreur

    # ------------------------------------------------------------------
    # --- II. Listeners : Détection et Log ---
    # ------------------------------------------------------------------

    @commands.Cog.listener()
    async def on_ready(self):
        """Récupère les invites de tous les serveurs au démarrage du bot pour initialiser le cache Delta."""
        await self.bot.wait_until_ready()
        for guild in self.bot.guilds:
            await self.fetch_invites(guild)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot: return
        
        core = self.get_core()
        if core is None: return

        guild = member.guild
        guild_id = str(guild.id)
        
        # 1. Détection de l'inviteur via le cache Delta
        old_invites_cache = core.bot_data.get("server_invites", {}).get(guild_id, {})
        new_invites: List[discord.Invite] = await guild.invites()
        inviter = None
        
        for invite in new_invites:
            old_uses = old_invites_cache.get(invite.code, 0)
            
            if invite.uses > old_uses:
                inviter = invite.inviter
                break
        
        # 2. Mise à jour du cache et sauvegarde
        core.bot_data["server_invites"][guild_id] = {invite.code: invite.uses for invite in new_invites}
        await core.save_data()
        
        # 3. Traitement et Log
        if inviter:
            # L'inviteur est l'objet Member trouvé (ou User si non présent)
            inviter_member = guild.get_member(inviter.id) # Tentative de récupérer l'objet Member
            inviter_name = inviter.display_name if inviter_member else inviter.name
            
            # --- Requête API en temps réel pour le compte total ---
            total_uses = await self.get_total_invite_uses(guild, inviter)
            
            # L'ID de l'inviteur est stocké temporairement pour le cog welcome/captcha
            core.bot_data.setdefault("pending_inviter", {})[str(member.id)] = inviter.id
            
            # --- LOGIC POUR LE MESSAGE DE LOG D'INVITATION ---
            log_channel_id = core.bot_data.get("invite_log_channel", {}).get(guild_id)
            
            if log_channel_id:
                log_channel = guild.get_channel(int(log_channel_id))
                
                if log_channel and total_uses >= 0:
                    # Message format: @membre a été invité par nom_du_mec_qui_invite (pas ping) et son nombre d'invites maintenant
                    log_message = (
                        f"{member.mention} a été invité par **{inviter_name}** "
                        f"et son nombre **TOTAL** d'utilisations de liens est maintenant de **{total_uses}**."
                    )
                    
                    try:
                        await log_channel.send(log_message)
                    except discord.Forbidden:
                        pass 

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        # Puisque le suivi actif/départ est supprimé, cette fonction ne fait rien.
        # Vous pouvez la supprimer complètement si elle n'est pas utilisée ailleurs.
        pass

    # ------------------------------------------------------------------
    # --- III. Commandes Slash : Configuration et Statistiques (Total Brut) ---
    # ------------------------------------------------------------------
    
    @app_commands.command(name="set-invite-channel", description="Définit le salon où les logs d'invitation seront envoyés.")
    @app_commands.default_permissions(manage_guild=True)
    async def set_invite_channel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        core = self.get_core()
        if core is None: return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
        
        # Utilisation de la clé dédiée pour le canal de log
        core.bot_data.setdefault("invite_log_channel", {})[str(interaction.guild.id)] = str(channel.id)
        await core.save_data()
        await interaction.response.send_message(f"Le salon pour les **logs d'invitation** a été défini sur {channel.mention}.", ephemeral=True)


    @app_commands.command(name="invites", description="Affiche le nombre TOTAL d'utilisations de vos liens d'invitation (requête en direct).")
    async def invites_slash(self, interaction: discord.Interaction, member: Optional[discord.Member] = None):
        target = member if member else interaction.user
        
        # Requête API en temps réel pour le compte total
        total_uses = await self.get_total_invite_uses(interaction.guild, target)
        
        if total_uses == -1:
            return await interaction.response.send_message("❌ Je n'ai pas la permission de `Gérer les invitations` pour voir les liens.", ephemeral=True)
        elif total_uses < 0:
             return await interaction.response.send_message("❌ Une erreur est survenue lors de la récupération des liens d'invitation.", ephemeral=True)
            
        embed = discord.Embed(
            title=f"📣 Utilisation Totale des Liens de {target.display_name}",
            description="Basé sur l'utilisation totale des liens actifs (pas de suivi actif/départ).",
            color=discord.Color.blue(),
            timestamp=utcnow()
        )
        embed.set_thumbnail(url=target.display_avatar.url)
        
        embed.add_field(name="Total des Utilisations (Brut)", value=f"**{total_uses}**", inline=False)
        
        await interaction.response.send_message(embed=embed, ephemeral=False)
        
    @app_commands.command(name="invites-ranking", description="Affiche le classement du nombre TOTAL d'utilisations des liens (requête en direct).")
    async def invites_ranking_slash(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=False, thinking=True)

        try:
            # 1. Récupérer tous les liens d'invitation du serveur
            all_invites: List[discord.Invite] = await interaction.guild.invites()
        except discord.Forbidden:
            return await interaction.followup.send("❌ Je n'ai pas la permission de `Gérer les invitations` pour établir le classement.", ephemeral=True)
            
        # 2. Compiler les utilisations par Inviteur ID
        invites_by_inviter = {}
        for invite in all_invites:
            if invite.inviter:
                inviter_id = str(invite.inviter.id)
                invites_by_inviter[inviter_id] = invites_by_inviter.get(inviter_id, 0) + invite.uses
                
        if not invites_by_inviter:
            return await interaction.followup.send("Aucune invitation n'a encore été utilisée sur ce serveur.", ephemeral=False)
            
        # 3. Trier le classement par nombre d'utilisations total
        ranking = sorted(invites_by_inviter.items(), key=lambda item: item[1], reverse=True)
        
        # 4. Construire l'Embed
        embed = discord.Embed(
            title="🏆 Classement des Meilleurs Inviteurs (Utilisations Totales)",
            description="Basé sur l'utilisation totale des liens actifs (pas de suivi actif/départ).",
            color=discord.Color.gold(),
            timestamp=utcnow()
        )
        
        rank_text = ""
        # Limiter aux 10 premiers
        for i, (inviter_id, total_uses) in enumerate(ranking[:10]):
            member = interaction.guild.get_member(int(inviter_id))
            name = member.display_name if member else f"Membre Introuvable (ID: {inviter_id})"
            
            emoji = {0: "🥇", 1: "🥈", 2: "🥉"}.get(i, f"{i+1}.")
            
            rank_text += f"{emoji} **{name}**: **{total_uses}** utilisations\n"
            
        embed.description = rank_text
        
        await interaction.followup.send(embed=embed, ephemeral=False)


async def setup(bot):
    await bot.add_cog(Invite(bot))