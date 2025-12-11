# cogs/moderation.py

import discord
from discord.ext import commands
from datetime import datetime, timedelta
import asyncio
from typing import TYPE_CHECKING
# NOUVEL IMPORT CRITIQUE : Utile pour les dates "aware" (avec fuseau horaire)
from discord.utils import utcnow 

if TYPE_CHECKING:
    from .core import Core 

class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.core: 'Core' = self.bot.get_cog('Core') 

    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    # =========================
    # 📝 Commande Embed
    # =========================
    
    @commands.command(name="embed")
    @commands.has_permissions(manage_messages=True)
    async def create_embed(self, ctx, *, message):
        """Envoie un message dans un embed."""
        if not self.get_core(): return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        try:
            await ctx.message.delete()
        except:
            pass
        
        embed = discord.Embed(
            description=message,
            color=discord.Color.blue(),
            timestamp=datetime.now()
        )
        embed.set_author(name=ctx.author.display_name, icon_url=ctx.author.avatar.url)
        
        await ctx.send(embed=embed)


    # =========================
    # 🚪 Gestion des membres (Kick/Ban/Unban)
    # =========================

    @commands.command()
    @commands.has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason="Aucune raison fournie"):
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        
        try:
            await member.kick(reason=reason)
            core.sanctions.append((datetime.now(), f"🚪 {member} exclu par {ctx.author} | Raison : {reason}"))
            core.save_data()
            await ctx.send(f"🚪 {member.mention} a été exclu. Raison : {reason}")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur d'Exclusion :** Je n'ai pas la permission `Expulser des membres` ou mon rôle est trop bas.")
        except Exception as e:
            await ctx.send(f"❌ **Erreur Inattendue lors de l'Exclusion :** Erreur: `{e}`")

    @commands.command()
    @commands.has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason="Aucune raison fournie"):
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        
        try:
            await member.ban(reason=reason)
            core.sanctions.append((datetime.now(), f"🔨 {member} banni par {ctx.author} | Raison : {reason}"))
            core.save_data()
            await ctx.send(f"🔨 {member.mention} a été banni. Raison : {reason}")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Bannissement :** Je n'ai pas la permission `Bannir des membres` ou mon rôle est trop bas.")
        except Exception as e:
            await ctx.send(f"❌ **Erreur Inattendue lors du Bannissement :** Erreur: `{e}`")

    @commands.command()
    @commands.has_permissions(ban_members=True)
    async def tempban(self, ctx, member: discord.Member, temps: int, *, reason="Aucune raison fournie"):
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        
        try:
            expiration_time = datetime.now() + timedelta(seconds=temps)
            
            await member.ban(reason=reason)
            core.sanctions.append((datetime.now(), f"⏳ {member} banni {temps}s par {ctx.author} | Raison : {reason} | Expire: {expiration_time.isoformat()}"))
            core.save_data()
            await ctx.send(f"⏳ {member.mention} a été banni pour {temps} secondes. Raison : {reason}")
            
            await asyncio.sleep(temps)
            
            try:
                await ctx.guild.unban(member)
                await ctx.send(f"✅ {member.mention} a été débanni après {temps} secondes.")
            except discord.NotFound:
                pass 
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Bannissement Temporaire :** Vérifiez les permissions.")
        except Exception as e:
            await ctx.send(f"❌ **Erreur Inattendue :** Erreur: `{e}`")


    @commands.command()
    @commands.has_permissions(ban_members=True)
    async def unban(self, ctx, user: str):
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        banned_users = await ctx.guild.bans()
        for ban_entry in banned_users:
            if user in (str(ban_entry.user), str(ban_entry.user.id)):
                try:
                    await ctx.guild.unban(ban_entry.user)
                    core.sanctions.append((datetime.now(), f"♻️ {ban_entry.user} débanni par {ctx.author}"))
                    core.save_data()
                    return await ctx.send(f"♻️ {ban_entry.user} a été débanni.")
                except discord.Forbidden:
                    return await ctx.send("❌ Je n'ai pas la permission de débannir.")
        await ctx.send("❌ Utilisateur non trouvé dans la liste des bannis.")

    # =========================
    # 🤐 Gestion des mutes (Timeout - CORRIGÉE)
    # =========================

    @commands.command()
    @commands.has_permissions(moderate_members=True)
    async def mute(self, ctx, member: discord.Member, *, reason="Aucune raison fournie"):
        """Mute un membre indéfiniment (max 28 jours)."""
        core = self.get_core()
        if not core: 
            return await ctx.send("❌ Erreur de configuration : Le Cog **Core est introuvable**.")
        
        if not member or not member.guild: 
            return await ctx.send("❌ **Échec :** Membre introuvable. Activez l'Intent Members.")
        if not hasattr(member, 'timeout'): 
            return await ctx.send("❌ **Échec du Mute :** Votre version de `discord.py` est **trop ancienne**.")
        
        max_timeout_seconds = 2419200
        # FIX : Utilisation de utcnow() pour un datetime aware
        expiration_time = utcnow() + timedelta(seconds=max_timeout_seconds)
        
        try:
            await member.timeout(expiration_time, reason=reason)
            core.sanctions.append((datetime.now(), f"🤐 {member} mute par {ctx.author} | Raison : {reason} (Timeout 28j)"))
            core.save_data()
            await ctx.send(f"🤐 {member.mention} a été mute (timeout de 28 jours). Raison : {reason}")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Mute :** Je n'ai pas la permission `Modérer les membres` ou mon rôle n'est pas assez haut. **Vérifiez la hiérarchie.**")
        except Exception as e:
             await ctx.send(f"❌ **Erreur Inattendue lors du Mute :** Erreur: `{e}`")


    @commands.command()
    @commands.has_permissions(moderate_members=True)
    async def tempmute(self, ctx, member: discord.Member, temps: int, *, reason="Aucune raison fournie"):
        """Mute temporairement un membre (en secondes, max 2419200s/28j)."""
        core = self.get_core()
        if not core: 
            return await ctx.send("❌ Erreur de configuration : Le Cog **Core est introuvable**.")

        if not member or not member.guild:
            return await ctx.send("❌ **Échec :** Membre introuvable. Activez l'Intent Members.")
        if not hasattr(member, 'timeout'):
            return await ctx.send("❌ **Échec du Mute :** Votre version de `discord.py` est **trop ancienne**.")

        max_timeout_seconds = 2419200
        if not (0 < temps <= max_timeout_seconds):
            return await ctx.send(f"❌ La durée du mute doit être entre 1 et {max_timeout_seconds} secondes (max 28 jours).")

        # FIX : Utilisation de utcnow() pour un datetime aware
        expiration_time = utcnow() + timedelta(seconds=temps)
        
        try:
            await member.timeout(expiration_time, reason=reason)
            core.sanctions.append((datetime.now(), f"⏳ {member} mute {temps}s par {ctx.author} | Raison : {reason} | Expire: {expiration_time.isoformat()}"))
            core.save_data()
            await ctx.send(f"⏳ {member.mention} a été mute pour {temps} secondes. Raison : {reason}")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Mute :** Je n'ai pas la permission `Modérer les membres` ou mon rôle n'est pas assez haut.")
        except Exception as e:
             await ctx.send(f"❌ **Erreur Inattendue lors du Mute :** Erreur: `{e}`")


    @commands.command()
    @commands.has_permissions(moderate_members=True)
    async def unmute(self, ctx, member: discord.Member):
        """Démute un membre en annulant le timeout."""
        core = self.get_core()
        if not core: 
            return await ctx.send("❌ Erreur de configuration : Le Cog **Core est introuvable**.")
        
        if not member or not member.guild:
            return await ctx.send("❌ **Échec :** Membre introuvable.")

        if not hasattr(member, 'timeout'):
            return await ctx.send("❌ **Échec du Démute :** Votre version de `discord.py` est **trop ancienne**.")
        
        try:
            # FIX : Le paramètre None est toujours compatible avec la fonction
            await member.timeout(None, reason=f"Unmute par {ctx.author}")
            core.sanctions.append((datetime.now(), f"♻️ {member} unmute par {ctx.author}"))
            core.save_data()
            await ctx.send(f"♻️ {member.mention} n'est plus mute.")
        except discord.Forbidden:
             await ctx.send("❌ **Erreur de Démute :** Je n'ai pas la permission `Modérer les membres`.")
        except Exception as e:
             await ctx.send(f"❌ **Erreur Inattendue lors du Démute :** Erreur: `{e}`")


    # =========================
    # 📜 Liste des sanctions (Commande +list)
    # =========================

    @commands.command(name="list", aliases=["list-sanctions"])
    async def list_sanctions(self, ctx):
        core = self.get_core()
        
        if not core: 
            return await ctx.send("❌ Erreur de configuration : Le Cog **Core est introuvable**.")

        if not core.sanctions:
            return await ctx.send("📂 Aucune sanction enregistrée.")

        embed = discord.Embed(
            title="📜 Dernières sanctions",
            color=discord.Color.red(),
            timestamp=datetime.now()
        )
        for t, s in core.sanctions[-10:]:
            embed.add_field(
                name=t.strftime("%d/%m %H:%M"),
                value=s,
                inline=False
            )
        await ctx.send(embed=embed)


    # =========================
    # 🔒 Gestion des salons
    # =========================

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def lock(self, ctx, channel: discord.TextChannel = None):
        core = self.get_core()
        if not core: return await ctx.send("❌ Le Cog Core est introuvable.")
        channel = channel or ctx.channel
        overwrite = channel.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = False
        await channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)
        core.sanctions.append((datetime.now(), f"🔒 {channel} verrouillé par {ctx.author}"))
        core.save_data()
        await ctx.send(f"🔒 Le salon {channel.mention} est verrouillé.")

    @commands.command()
    @commands.has_permissions(manage_channels=True)
    async def unlock(self, ctx, channel: discord.TextChannel = None):
        core = self.get_core()
        if not core: return await ctx.send("❌ Le Cog Core est introuvable.")
        channel = channel or ctx.channel
        overwrite = channel.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = None
        await channel.set_permissions(ctx.guild.default_role, overwrite=overwrite)
        core.sanctions.append((datetime.now(), f"🔓 {channel} déverrouillé par {ctx.author}"))
        core.save_data()
        await ctx.send(f"🔓 Le salon {channel.mention} est déverrouillé.")


    # =========================
    # 🔧 Gestion des erreurs et Logs d'événements
    # =========================
    
    # Listener pour les erreurs de commandes
    async def cog_command_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ Tu n’as pas les permissions nécessaires pour cette commande.")
        elif isinstance(error, commands.BadArgument):
            await ctx.send("❌ Argument invalide. Veuillez vérifier le format (membre, temps, raison).")
        else:
            await ctx.send(f"❌ Une erreur non gérée s'est produite lors de la commande : `{error}`")


    @commands.Cog.listener()
    async def on_message_delete(self, message):
        """Log un message supprimé."""
        core = self.get_core()
        if core is None or message.author.bot or not message.guild: return
        
        guild_id = str(message.guild.id)
        if guild_id in core.log_channels:
            log_channel = self.bot.get_channel(int(core.log_channels[guild_id]))
            
            if log_channel:
                embed = discord.Embed(
                    title="🗑️ Message supprimé",
                    description=f"**Contenu :**\n{message.content}\n\n",
                    color=discord.Color.red(),
                    timestamp=datetime.now()
                )
                embed.set_author(name=message.author.display_name, icon_url=message.author.avatar.url)
                embed.add_field(name="Salon", value=message.channel.mention, inline=True)
                embed.add_field(name="ID Utilisateur", value=message.author.id, inline=True)
                
                await log_channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_message_edit(self, before, after):
        """Log un message modifié."""
        core = self.get_core()
        if core is None or before.author.bot or before.content == after.content or not before.guild: return
        
        guild_id = str(before.guild.id)
        if guild_id in core.log_channels:
            log_channel = self.bot.get_channel(int(core.log_channels[guild_id]))
            
            if log_channel:
                embed = discord.Embed(
                    title="✍️ Message modifié",
                    description=f"**Ancien contenu :**\n{before.content}\n\n"
                                f"**Nouveau contenu :**\n{after.content}\n\n",
                    color=discord.Color.orange(),
                    timestamp=datetime.now()
                )
                embed.set_author(name=before.author.display_name, icon_url=before.author.avatar.url)
                embed.add_field(name="Salon", value=before.channel.mention, inline=True)
                embed.add_field(name="ID Utilisateur", value=before.author.id, inline=True)
                
                await log_channel.send(embed=embed)

    @commands.Cog.listener()
    async def on_command_completion(self, ctx):
        """Log une commande exécutée avec succès."""
        core = self.get_core()
        if core is None or not ctx.guild: return
            
        guild_id = str(ctx.guild.id)
        if guild_id in core.log_channels:
            channel = self.bot.get_channel(int(core.log_channels[guild_id]))
            if channel and ctx.command.qualified_name not in ['set-log-channel', 'list']:
                embed = discord.Embed(
                    title="✨ Commande utilisée",
                    description=f"**Auteur :** {ctx.author.mention}\n"
                                f"**Salon :** {ctx.channel.mention}\n"
                                f"**Commande :** `{ctx.command.qualified_name}`\n"
                                f"**Arguments :** `{ctx.message.content}`",
                    color=discord.Color.purple(),
                    timestamp=datetime.now()
                )
                await channel.send(embed=embed)

async def setup(bot):
    await bot.add_cog(Moderation(bot))