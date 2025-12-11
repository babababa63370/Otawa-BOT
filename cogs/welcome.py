# cogs/welcome.py

import discord
from discord.ext import commands
from discord import app_commands
from discord.app_commands import describe
from typing import TYPE_CHECKING, Optional, List
from discord.utils import utcnow 
import random
import string
import asyncio

if TYPE_CHECKING:
    from .core import Core 

class Welcome(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    # ------------------------------------------------------------------
    # --- I. Listeners de Membres (Welcome et Leave) ---
    # ------------------------------------------------------------------

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot: return
        
        core = self.get_core()
        if core is None: return

        guild = member.guild
        guild_id = str(guild.id)
        
        # 1. Tentative de récupération de l'inviteur (géré par invite.py)
        inviter_id = core.bot_data.get("pending_inviter", {}).pop(str(member.id), None)
        inviter = guild.get_member(inviter_id) if inviter_id else None
        
        # 2. Envoi du message de bienvenue public (si configuré)
        
        welcome_channel_id = core.bot_data.get("welcome_channels", {}).get(guild_id)
        if welcome_channel_id:
            welcome_channel = guild.get_channel(int(welcome_channel_id))
            
            if welcome_channel:
                
                # --- EMBED PUBLIC ---
                
                embed_title = f"✨ Nouveau Membre : {member.display_name} !"
                embed_description = f"Bienvenue {member.mention} sur **{guild.name}** ! Nous sommes ravis de vous accueillir."
                
                embed = discord.Embed(
                    title=embed_title,
                    description=embed_description,
                    color=discord.Color.from_rgb(255, 165, 0), 
                    timestamp=utcnow()
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                
                if inviter:
                    inviter_ping_id = f"{inviter.mention}\n`ID: {inviter.id}`"
                    embed.add_field(name="Invité par 📣", value=inviter_ping_id, inline=True)
                else:
                    embed.add_field(name="Invité par 📣", value="*(Lien d'invitation inconnu)*", inline=True)
                
                embed.add_field(name="Nombre de Membres Actuel 🔢", value=f"**{guild.member_count}**", inline=True)
                embed.set_footer(text=f"ID Membre: {member.id}")
                
                try:
                    await welcome_channel.send(member.mention, embed=embed)
                except discord.Forbidden:
                    print(f"Erreur: Impossible d'envoyer le message de bienvenue dans le salon {welcome_channel.name}.")


        # 3. Envoi du message de bienvenue privé (MP)
        
        join_message_data = core.join_messages.get(guild_id)
        if join_message_data:
            try:
                title = join_message_data.get("title", f"Bienvenue sur {guild.name}")
                description = join_message_data.get("description", "Nous sommes ravis de vous accueillir!")
                support_link = join_message_data.get("support_link")

                embed = discord.Embed(
                    title=title,
                    description=description,
                    color=discord.Color.green(),
                    timestamp=utcnow()
                )
                embed.set_thumbnail(url=guild.icon.url if guild.icon else None)
                embed.set_author(name=member.name, icon_url=member.display_avatar.url)
                
                if inviter:
                    embed.add_field(name="Invité par 📣", value=f"{inviter.mention} ({inviter.name})", inline=False)
                
                if support_link:
                    embed.add_field(name="Lien de Support 🔗", value=f"[Cliquez ici]({support_link})", inline=True)

                await member.send(embed=embed)
            except discord.Forbidden:
                print(f"Impossible d'envoyer le MP de bienvenue à {member.name}.")
            except Exception as e:
                print(f"Erreur lors de l'envoi du MP de bienvenue : {e}")

        # Le traitement du Captcha est maintenant dans cogs/captcha.py
                    
    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        if member.bot: return
        core = self.get_core()
        if core is None: return

        guild_id = str(member.guild.id)
        
        # Envoi du message de départ public
        leave_channel_id = core.bot_data.get("leave_channels", {}).get(guild_id)
        if leave_channel_id:
            leave_channel = member.guild.get_channel(int(leave_channel_id))
            
            if leave_channel:
                embed = discord.Embed(
                    title="😭 Au revoir!",
                    description=f"**{member.display_name}** nous a quittés. Nous sommes maintenant **{member.guild.member_count}** membres.",
                    color=discord.Color.dark_red(),
                    timestamp=utcnow()
                )
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"ID Utilisateur: {member.id}")
                    
                try:
                    await leave_channel.send(embed=embed)
                except discord.Forbidden:
                    print(f"Erreur: Impossible d'envoyer le message de départ dans le salon {leave_channel.name}.")
                except Exception as e:
                    print(f"Erreur lors de l'envoi du message de départ : {e}")
                    
        # Le nettoyage des pending_captchas se fait maintenant dans cogs/captcha.py
        await core.save_data()
        

    # ------------------------------------------------------------------
    # --- II. Commandes de Configuration (Welcome/Leave) ---
    # ------------------------------------------------------------------
    
    @app_commands.command(name="set-welcome-channel", description="Définit le salon où le message de bienvenue public sera envoyé.")
    @app_commands.default_permissions(manage_guild=True)
    async def set_welcome_channel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        core = self.get_core()
        if core is None: return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
        
        core.bot_data.setdefault("welcome_channels", {})[str(interaction.guild.id)] = str(channel.id)
        await core.save_data()
        await interaction.response.send_message(f"Le salon de bienvenue public a été défini sur {channel.mention}.", ephemeral=True)

    @app_commands.command(name="set-leave-channel", description="Définit le salon où le message de départ sera envoyé.")
    @app_commands.default_permissions(manage_guild=True)
    async def set_leave_channel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        core = self.get_core()
        if core is None: return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
        
        core.bot_data.setdefault("leave_channels", {})[str(interaction.guild.id)] = str(channel.id)
        await core.save_data()
        await interaction.response.send_message(f"Le salon de départ a été défini sur {channel.mention}.", ephemeral=True)
        
    # Les commandes et le listener Captcha ont été déplacés dans cogs/captcha.py


async def setup(bot):
    await bot.add_cog(Welcome(bot))