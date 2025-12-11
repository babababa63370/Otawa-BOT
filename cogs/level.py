# cogs/level.py

import discord
from discord.ext import commands
from discord import app_commands
from discord.app_commands import describe
from typing import TYPE_CHECKING, Optional, Union, List
import random
import time

if TYPE_CHECKING:
    from .core import Core 

# --- CONSTANTES ---
# Délai minimum entre deux messages pour gagner de l'XP (en secondes)
XP_COOLDOWN = 60 
# Plage d'XP gagnée par message (exemple: entre 15 et 25 XP)
XP_PER_MESSAGE_MIN = 15
XP_PER_MESSAGE_MAX = 25

class Leveling(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    # ------------------------------------------------------------------
    # --- I. Fonctions Utilitaires & Formules ---
    # ------------------------------------------------------------------

    def get_required_xp(self, level: int) -> int:
        """Calcule l'XP totale requise pour passer au niveau suivant (N+1).
        Formule: 5*N^2 + 50*N + 100
        """
        if level <= 0:
            return 100 # XP requise pour passer de 0 à 1
        return 5 * level**2 + 50 * level + 100

    def get_current_level(self, total_xp: int) -> int:
        """Détermine le niveau actuel basé sur l'XP cumulée."""
        level = 0
        xp_needed = self.get_required_xp(level)
        
        while total_xp >= xp_needed:
            total_xp -= xp_needed
            level += 1
            xp_needed = self.get_required_xp(level)
        
        return level

    async def check_and_award_rewards(self, guild: discord.Guild, member: discord.Member, level: int):
        """
        Vérifie et attribue la plus haute récompense de niveau atteinte, en retirant toutes les récompenses inférieures existantes.
        """
        core = self.get_core()
        if core is None: return

        # Structure: {"niveau": "role_id", ...}
        rewards = core.bot_data.get("level_rewards", {}).get(str(guild.id), {})
        
        roles_to_remove = []
        max_qualified_role_info = None # Tuple: (level, role_object)
        
        # Récupère tous les IDs de rôles configurés comme récompenses
        all_reward_role_ids = set(int(role_id) for role_id in rewards.values() if role_id.isdigit())
        
        # 1. Identifier TOUS les rôles récompenses actuellement détenus par le membre à retirer
        for member_role in member.roles:
            if member_role.id in all_reward_role_ids:
                roles_to_remove.append(member_role) # On retire TOUS les rôles de récompense existants

        # 2. Identifier le SEUL rôle récompense le plus élevé que le membre mérite
        for level_str, role_id_str in rewards.items():
            try:
                reward_level = int(level_str)
                reward_role = guild.get_role(int(role_id_str))
            except (ValueError, TypeError):
                continue
                
            if reward_role is None: continue
            
            # Si le membre atteint le niveau
            if level >= reward_level:
                # On cherche le niveau le plus haut
                if max_qualified_role_info is None or reward_level > max_qualified_role_info[0]:
                    max_qualified_role_info = (reward_level, reward_role)

        
        # 3. Exécution des changements de rôles
        roles_to_add = []
        newly_awarded_role = None 
        
        if max_qualified_role_info:
            target_level, target_role = max_qualified_role_info
            
            if target_role.position < guild.me.top_role.position:
                roles_to_add.append(target_role)
                if target_level == level: # Le rôle vient d'être débloqué au niveau atteint
                    newly_awarded_role = target_role
            else:
                 print(f"Avertissement: Le rôle récompense {target_role.name} est trop haut pour être géré par le bot.")


        # Exécuter les retraits
        if roles_to_remove:
            # S'assurer que le rôle à ajouter n'est pas retiré s'il est déjà détenu
            final_roles_to_remove = [r for r in roles_to_remove if r not in roles_to_add]
            if final_roles_to_remove:
                try:
                    await member.remove_roles(*final_roles_to_remove, reason="Ancien rôle de niveau remplacé par la nouvelle récompense maximale.")
                except discord.Forbidden:
                    print(f"Erreur: Le bot n'a pas pu retirer les anciens rôles à {member.display_name}")

        # Exécuter les ajouts
        if roles_to_add and target_role not in member.roles:
            try:
                await member.add_roles(target_role, reason=f"Récompense de niveau (Atteinte du niveau {level}).")
            except discord.Forbidden:
                print(f"Erreur: Le bot n'a pas pu ajouter le rôle {target_role.name} au membre {member.display_name}")
        
        # 4. Annonce de Récompense (si un nouveau rôle vient d'être débloqué)
        if newly_awarded_role:
            await self.send_reward_embed(guild, member, level, newly_awarded_role)


    async def send_level_up_embed(self, guild: discord.Guild, member: discord.Member, level_data: dict):
        """Envoie un embed d'annonce de Level Up."""
        core = self.get_core()
        channel_id = core.bot_data.get("level_up_channel", {}).get(str(guild.id))
        
        if channel_id:
            channel = guild.get_channel(int(channel_id))
            if channel and isinstance(channel, discord.TextChannel):
                current_level = level_data["level"]
                current_xp = level_data["xp"]
                xp_needed_for_next_level = self.get_required_xp(current_level)
                
                embed = discord.Embed(
                    title="⬆️ LEVEL UP !",
                    description=f"Félicitations, {member.mention} ! Vous avez atteint le **Niveau {current_level}**.",
                    color=discord.Color.green()
                )
                embed.add_field(name="XP Totale", value=f"**{level_data['total_xp']}** XP", inline=True)
                embed.add_field(name="Prochain Niveau", value=f"**{current_xp} / {xp_needed_for_next_level}** XP", inline=True)
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text="Continuez à chatter pour gagner de l'XP !")
                
                try:
                    # CORRECTION 1: Ajout du ping (@mention)
                    await channel.send(content=member.mention, embed=embed)
                except discord.Forbidden:
                    print("Erreur: Le bot ne peut pas envoyer de message dans le salon d'annonce de niveau.")

    async def send_reward_embed(self, guild: discord.Guild, member: discord.Member, level: int, role: discord.Role):
        """Envoie un embed d'annonce de nouveau rôle débloqué."""
        core = self.get_core()
        channel_id = core.bot_data.get("level_up_channel", {}).get(str(guild.id))
        
        if channel_id:
            channel = guild.get_channel(int(channel_id))
            if channel and isinstance(channel, discord.TextChannel):
                embed = discord.Embed(
                    title="👑 NOUVELLE RÉCOMPENSE DÉBLOQUÉE !",
                    description=f"{member.mention} a atteint le **Niveau {level}** et a débloqué le rôle **{role.mention}** !",
                    color=role.color if role.color != discord.Color.default() else discord.Color.gold()
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"Félicitations {member.name} !")
                try:
                    await channel.send(embed=embed)
                except discord.Forbidden:
                    print("Erreur: Le bot ne peut pas envoyer de message dans le salon d'annonce de récompenses.")


    # ------------------------------------------------------------------
    # --- II. Listeners : Gain d'XP Automatique ---
    # ------------------------------------------------------------------
    
    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return

        core = self.get_core()
        if core is None: return

        guild_id = str(message.guild.id)
        member_id = str(message.author.id)

        level_data = await core.get_level_data(member_id, guild_id)
        
        current_time = int(time.time())
        last_message_time = level_data.get("last_message", 0)

        # 1. Vérification du Cooldown
        if current_time - last_message_time < XP_COOLDOWN:
            return

        # 2. Gain d'XP
        xp_gain = random.randint(XP_PER_MESSAGE_MIN, XP_PER_MESSAGE_MAX)
        
        level_data["xp"] += xp_gain
        level_data["total_xp"] += xp_gain
        level_data["last_message"] = current_time

        old_level = level_data["level"]
        xp_needed = self.get_required_xp(old_level)
        
        level_up = False
        
        # 3. Vérification du Level Up
        while level_data["xp"] >= xp_needed:
            level_data["xp"] -= xp_needed
            level_data["level"] += 1
            level_up = True
            xp_needed = self.get_required_xp(level_data["level"]) # Calcul pour le nouveau niveau
        
        # 4. Sauvegarde des données
        await core.save_data()
        
        # 5. Message de Level Up et Récompense
        if level_up:
            # Envoi de l'embed d'annonce de Level Up
            await self.send_level_up_embed(message.guild, message.author, level_data)
            
            # Vérification et attribution/retrait des rôles
            await self.check_and_award_rewards(message.guild, message.author, level_data['level'])
            

    # ------------------------------------------------------------------
    # --- III. Commandes Administrateur XP et Récompenses ---
    # ------------------------------------------------------------------

    @app_commands.command(name="xp-admin", description="Ajouter/Retirer de l'XP/Niveau à un membre ou un rôle.")
    @describe(action="Choisir l'action (Rajouter/Retirer)", 
              type="Ce que vous modifiez (XP ou Niveau)",
              value="La quantité d'XP ou le niveau à ajouter/retirer",
              member="Le membre ciblé (laisser vide si vous ciblez un rôle)",
              role="Le rôle ciblé (laisser vide si vous ciblez un membre)")
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Rajouter", value="add"),
            app_commands.Choice(name="Retirer", value="remove"),
        ],
        type=[
            app_commands.Choice(name="XP", value="xp"),
            app_commands.Choice(name="Niveau", value="level"),
        ]
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    async def xp_admin_slash(self, interaction: discord.Interaction, 
                             action: str, 
                             type: str,
                             value: int,
                             member: Optional[discord.Member] = None,
                             role: Optional[discord.Role] = None):

        core = self.get_core()
        if core is None: 
            return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)

        # 1. Vérification des cibles et des valeurs
        if value <= 0:
            return await interaction.response.send_message("La valeur doit être un nombre positif.", ephemeral=True)
            
        if member is None and role is None:
            return await interaction.response.send_message("❌ Vous devez spécifier un `membre` ou un `rôle`.", ephemeral=True)
        if member is not None and role is not None:
            return await interaction.response.send_message("❌ Vous ne pouvez pas spécifier à la fois un `membre` et un `rôle`.", ephemeral=True)
            
        await interaction.response.defer(ephemeral=True) 

        targets: List[discord.Member] = []
        target_name: str = ""
        
        if member:
            targets = [member]
            target_name = member.mention
        elif role:
            # Récupère les membres avec le rôle, en ignorant les bots
            targets = [m for m in role.members if not m.bot]
            if not targets:
                return await interaction.followup.send(f"⚠️ Aucun membre trouvé avec le rôle {role.mention} (ou tous sont des bots). Opération annulée.", ephemeral=True)
            target_name = f"tous les **{len(targets)}** membres ayant le rôle {role.mention}"
            
        guild_id = str(interaction.guild.id)
        modifier = value if action == "add" else -value
        
        # 2. Traitement pour toutes les cibles
        processed_count = 0
        for target in targets:
            # On ignore les bots, même s'ils ont été inclus par erreur
            if target.bot:
                continue 
                
            member_id = str(target.id)
            level_data = await core.get_level_data(member_id, guild_id)
            
            # Stocke l'ancien niveau avant modification
            old_level = level_data['level']
            current_total_xp = level_data['total_xp']
            
            new_total_xp: int = 0
            new_level: int = 0
            
            if type == "xp":
                
                new_total_xp = max(0, current_total_xp + modifier)
                new_level = self.get_current_level(new_total_xp)
                
                # Recalcul de l'XP résiduelle pour le nouveau niveau
                xp_at_current_level = new_total_xp
                temp_level = 0
                while temp_level < new_level:
                    xp_at_current_level -= self.get_required_xp(temp_level)
                    temp_level += 1
                    
                level_data['total_xp'] = new_total_xp
                level_data['level'] = new_level
                level_data['xp'] = xp_at_current_level
            
            elif type == "level":
                
                new_level = max(0, old_level + modifier)
                
                # Calcul de l'XP Totale correspondante (pour avoir une base saine)
                new_total_xp = 0
                for lvl in range(new_level):
                    new_total_xp += self.get_required_xp(lvl)

                level_data['level'] = new_level
                level_data['total_xp'] = new_total_xp
                level_data['xp'] = 0 
                
            # 3. Logique de récompense (retrait/ajout de rôle)
            await self.check_and_award_rewards(interaction.guild, target, level_data['level'])
            
            # CORRECTION AJOUTÉE : Vérifie si le niveau a augmenté et envoie l'annonce
            if level_data['level'] > old_level:
                await self.send_level_up_embed(interaction.guild, target, level_data)
                
            processed_count += 1
        
        # 4. Sauvegarde des données et Réponse à l'interaction
        if processed_count > 0:
            await core.save_data()
            await interaction.followup.send(
                f"✅ **{type.capitalize()}** mis à jour : **{action} {value} {type.upper()}** pour **{target_name}**.\n"
                f"**{processed_count}** membre(s) mis à jour. Le système de récompense a été exécuté.",
                ephemeral=True
            )
        else:
            await interaction.followup.send("⚠️ L'opération n'a affecté aucun membre (ils étaient peut-être tous des bots ou le rôle est vide).", ephemeral=True)


    @app_commands.command(name="level-reward", description="Ajoute/supprime un rôle récompense pour un niveau spécifique.")
    @describe(action="Choisir l'action (Ajouter/Retirer)", 
              level="Le niveau à atteindre pour la récompense.",
              role="Le rôle attribué/retiré.")
    @app_commands.choices(
        action=[
            app_commands.Choice(name="Ajouter", value="add"),
            app_commands.Choice(name="Retirer", value="remove"),
        ]
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    async def level_reward_slash(self, interaction: discord.Interaction, 
                                 action: str, 
                                 level: int,
                                 role: discord.Role):
        
        core = self.get_core()
        if core is None: 
            return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
            
        if level < 1:
            return await interaction.response.send_message("Le niveau de récompense doit être supérieur ou égal à 1.", ephemeral=True)
            
        guild_id = str(interaction.guild.id)
        
        rewards = core.bot_data.setdefault("level_rewards", {}).setdefault(guild_id, {})
        level_key = str(level)
        
        if action == "add":
            if role.position >= interaction.guild.me.top_role.position:
                return await interaction.response.send_message(
                    "❌ Le rôle récompense doit être positionné sous le rôle du bot pour pouvoir être attribué.", 
                    ephemeral=True
                )
                
            rewards[level_key] = str(role.id)
            await core.save_data()
            
            await interaction.response.send_message(
                f"✅ Rôle de récompense ajouté : **{role.mention}** sera automatiquement attribué au **Niveau {level}**.",
                ephemeral=True
            )
            
        elif action == "remove":
            if level_key in rewards:
                rewards.pop(level_key)
                await core.save_data()
                await interaction.response.send_message(
                    f"✅ Le rôle **{role.name}** a été retiré de la liste des récompenses du **Niveau {level}**.",
                    ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    f"⚠️ Aucune récompense n'est configurée pour le **Niveau {level}**.",
                    ephemeral=True
                )


    # ------------------------------------------------------------------
    # --- IV. Commandes Utilisateur (/niveau) ---
    # ------------------------------------------------------------------

    @app_commands.command(name="niveau", description="Affiche votre niveau actuel et votre progression d'XP.")
    @describe(member="Membre dont vous voulez voir le niveau (laissez vide pour vous-même).")
    async def level_slash(self, interaction: discord.Interaction, member: Optional[discord.Member] = None):
        
        target = member or interaction.user
        core = self.get_core()
        if core is None: 
            return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
            
        guild_id = str(interaction.guild.id)
        member_id = str(target.id)

        level_data = await core.get_level_data(member_id, guild_id)
        current_level = level_data["level"]
        current_xp = level_data["xp"]
        
        xp_needed_for_next_level = self.get_required_xp(current_level)
        
        xp_percent = (current_xp / xp_needed_for_next_level) * 100 if xp_needed_for_next_level > 0 else 100
        
        bar_size = 20
        filled_blocks = int((xp_percent / 100) * bar_size)
        empty_blocks = bar_size - filled_blocks
        progress_bar = "█" * filled_blocks + "░" * empty_blocks
        
        embed = discord.Embed(
            title=f"📈 Progression de niveau pour {target.display_name}",
            color=discord.Color.green() if current_level > 0 else discord.Color.blue()
        )
        
        embed.add_field(name="Niveau Actuel", value=f"**{current_level}**", inline=True)
        embed.add_field(name="XP Totale", value=f"**{level_data['total_xp']}**", inline=True)
        embed.add_field(name="Progression", value=f"`{current_xp} / {xp_needed_for_next_level} XP`\n{progress_bar} {xp_percent:.2f}%", inline=False)
        
        embed.set_thumbnail(url=target.display_avatar.url)
        embed.set_footer(text=f"Prochain niveau : {current_level + 1}")
        
        await interaction.response.send_message(embed=embed)


async def setup(bot):
    await bot.add_cog(Leveling(bot))