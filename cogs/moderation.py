# cogs/moderation.py (VERSION FINALE AVEC TOUS LES AWAIT CORRIGÉS)

import discord
from discord.ext import commands
from datetime import datetime, timedelta
import asyncio
from typing import TYPE_CHECKING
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
    # ⚠️ Utilitaires de Sanction (DM)
    # =========================

    async def _send_sanction_dm(self, member: discord.Member, sanction_type: str, reason: str, guild: discord.Guild, revoked: bool = False):
        """Envoie le message privé à la victime (ou l'informe d'une révocation)."""
        try:
            if revoked:
                title = f"✅ Votre {sanction_type.capitalize()} a été révoquée/levée."
                color = discord.Color.green()
            else:
                title = f"🚨 Vous avez reçu une {sanction_type.capitalize()} !"
                color = discord.Color.red()
                if sanction_type == "note":
                    color = discord.Color.gold()
            
            embed = discord.Embed(
                title=title,
                description=f"**Serveur :** {guild.name}\n**Raison :** ```\n{reason}\n```",
                color=color,
                timestamp=utcnow()
            )
            embed.set_footer(text="Veuillez respecter les règles du serveur." if not revoked else "Merci de votre coopération.")
            await member.send(embed=embed)
            return True
        except discord.Forbidden:
            return False
        except Exception as e:
            # print(f"Erreur lors de l'envoi du DM pour la sanction : {e}")
            return False

    # =========================
    # 📝 Commandes d'Avertissement et Note (AVEC DM)
    # =========================

    @commands.command(name="warn")
    @commands.has_permissions(kick_members=True)
    async def warn_command(self, ctx, member: discord.Member, *, reason: str):
        """Avertit un membre (Warn) et enregistre la sanction."""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")

        dm_sent = await self._send_sanction_dm(member, "avertissement", reason, ctx.guild)
        
        core.sanctions.append((utcnow(), f"WARN - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
        await core.save_data()
        
        embed = discord.Embed(title="✅ Avertissement Enregistré", description=f"{member.mention} a été **averti** pour la raison :\n```{reason}```", color=discord.Color.red())
        embed.set_footer(text=f"DM envoyé: {'Oui' if dm_sent else 'Non (bloqué)'}")
        
        await ctx.send(embed=embed)
        try: await ctx.message.delete()
        except: pass


    @commands.command(name="note")
    @commands.has_permissions(kick_members=True)
    async def note_command(self, ctx, member: discord.Member, *, reason: str):
        """Ajoute une note interne sur un membre (Note) et enregistre la sanction."""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")

        dm_sent = await self._send_sanction_dm(member, "note", reason, ctx.guild)
        
        core.sanctions.append((utcnow(), f"NOTE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Contenu: {reason}"))
        await core.save_data()
        
        embed = discord.Embed(title="✅ Note Interne Enregistrée", description=f"Une **note** a été enregistrée pour {member.mention}:\n```{reason}```", color=discord.Color.gold())
        embed.set_footer(text=f"DM envoyé: {'Oui' if dm_sent else 'Non (bloqué)'}. Note interne.")
        
        await ctx.send(embed=embed)
        try: await ctx.message.delete()
        except: pass


    # =========================
    # 🚪 Gestion des membres (Kick/Ban/Unban) (AVEC DM)
    # =========================

    @commands.command()
    @commands.has_permissions(kick_members=True)
    async def kick(self, ctx, member: discord.Member, *, reason="Aucune raison fournie"):
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        
        if member.top_role >= ctx.author.top_role:
            return await ctx.send("❌ Tu ne peux pas expulser un membre dont le rôle est supérieur ou égal au tien.")
            
        try:
            await member.kick(reason=reason)
            core.sanctions.append((utcnow(), f"KICK - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
            await core.save_data()
            await self._send_sanction_dm(member, "expulsion", reason, ctx.guild) # Ajout du DM
            await ctx.send(f"🚪 {member.mention} a été exclu. Raison : **{reason}**")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur d'Exclusion :** Je n'ai pas la permission `Expulser des membres` ou mon rôle est trop bas.")
        except Exception as e:
            await ctx.send(f"❌ **Erreur Inattendue lors de l'Exclusion :** Erreur: `{e}`")

    @commands.command()
    @commands.has_permissions(ban_members=True)
    async def ban(self, ctx, member: discord.Member, *, reason="Aucune raison fournie"):
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        
        if member.top_role >= ctx.author.top_role:
            return await ctx.send("❌ Tu ne peux pas bannir un membre dont le rôle est supérieur ou égal au tien.")

        try:
            await member.ban(reason=reason)
            core.sanctions.append((utcnow(), f"BAN - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
            await core.save_data()
            await self._send_sanction_dm(member, "bannissement", reason, ctx.guild) # Ajout du DM
            await ctx.send(f"🔨 {member.mention} a été banni. Raison : **{reason}**")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Bannissement :** Je n'ai pas la permission `Bannir des membres` ou mon rôle est trop bas.")
        except Exception as e:
            await ctx.send(f"❌ **Erreur Inattendue lors du Bannissement :** Erreur: `{e}`")

    @commands.command()
    @commands.has_permissions(ban_members=True)
    async def tempban(self, ctx, member: discord.Member, temps: int, *, reason="Aucune raison fournie"):
        """Bannissement temporaire (AVEC DM)."""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        
        if member.top_role >= ctx.author.top_role:
            return await ctx.send("❌ Tu ne peux pas bannir un membre dont le rôle est supérieur ou égal au tien.")

        try:
            expiration_time = utcnow() + timedelta(seconds=temps)
            
            await member.ban(reason=reason)
            # DM CORRIGÉ: Ajout de 'await'
            await self._send_sanction_dm(member, "bannissement temporaire", f"Durée: {temps} secondes. Raison: {reason}", ctx.guild) 
            
            core.sanctions.append((utcnow(), f"TEMPBAN - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison : {reason} | Expire: {expiration_time.isoformat()}"))
            await core.save_data()
            await ctx.send(f"⏳ {member.mention} a été banni pour {temps} secondes. Raison : **{reason}**")
            
            # Déban après sleep (Méthode de moderation_test.py)
            await asyncio.sleep(temps)
            
            try:
                # Récupère l'entrée du ban pour le déban
                banned_users = await ctx.guild.bans()
                for ban_entry in banned_users:
                    if ban_entry.user.id == member.id:
                        await ctx.guild.unban(member, reason=f"Fin de ban temporaire de {temps}s.")
                        await ctx.send(f"✅ {member.name} a été débanni automatiquement.")
                        break
            except discord.NotFound:
                pass 
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Bannissement Temporaire :** Vérifiez les permissions.")
        except Exception as e:
            await ctx.send(f"❌ **Erreur Inattendue :** Erreur: `{e}`")


    @commands.command()
    @commands.has_permissions(ban_members=True)
    async def unban(self, ctx, user_input: commands.UserConverter, *, reason="Aucune raison fournie"):
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")
        
        user = user_input
        
        try:
            # Tente de débannir l'utilisateur (Discord vérifie si l'utilisateur est bien banni)
            await ctx.guild.unban(user, reason=f"Débanni par {ctx.author.name}. Raison: {reason}")
            
            # Log de l'action
            core.sanctions.append((utcnow(), f"UNBAN - Utilisateur: {user.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
            await core.save_data()
                
            await ctx.send(f"♻️ **{str(user)}** a été débanni. Raison : **{reason}**")

        except commands.UserNotFound:
             await ctx.send("❌ Utilisateur non trouvé. Veuillez fournir l'ID ou la mention exacte de l'utilisateur banni.")
        except discord.NotFound:
            await ctx.send("❌ Cet utilisateur n'est pas banni.")
        except discord.Forbidden:
            await ctx.send("❌ Je n'ai pas la permission de débannir ce membre.")
        except Exception as e:
            await ctx.send(f"❌ Une erreur inattendue s'est produite : {e}")

    # =========================
    # 🤐 Gestion des mutes (Timeout - AVEC DM)
    # =========================

    @commands.command()
    @commands.has_permissions(moderate_members=True)
    async def mute(self, ctx, member: discord.Member, *, reason="Aucune raison fournie"):
        """Mute un membre indéfiniment (max 28 jours). (AVEC DM)"""
        core = self.get_core()
        if not core: 
            return await ctx.send("❌ Erreur de configuration : Le Cog **Core est introuvable**.")
        
        if not member or not member.guild: 
            return await ctx.send("❌ **Échec :** Membre introuvable. Activez l'Intent Members.")
        if not hasattr(member, 'timeout'): 
            return await ctx.send("❌ **Échec du Mute :** Votre version de `discord.py` est **trop ancienne**.")
        
        max_timeout_seconds = 2419200 # 28 jours
        expiration_time = utcnow() + timedelta(seconds=max_timeout_seconds)
        
        try:
            await member.timeout(expiration_time, reason=reason)
            
            # DM CORRIGÉ: Ajout de 'await' (Ceci était la cause du RuntimeWarning)
            await self._send_sanction_dm(member, "mise en sourdine", f"Durée: 28 jours. Raison: {reason}", ctx.guild, revoked=False)
            
            core.sanctions.append((utcnow(), f"MUTE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison : {reason} (Timeout 28j)"))
            await core.save_data()
            await ctx.send(f"🤐 {member.mention} a été mute (timeout de 28 jours). Raison : **{reason}**")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Mute :** Je n'ai pas la permission `Modérer les membres` ou mon rôle n'est pas assez haut. **Vérifiez la hiérarchie.**")
        except Exception as e:
             await ctx.send(f"❌ **Erreur Inattendue lors du Mute :** Erreur: `{e}`")


    @commands.command()
    @commands.has_permissions(moderate_members=True)
    async def tempmute(self, ctx, member: discord.Member, temps: int, *, reason="Aucune raison fournie"):
        """Mute temporairement un membre (en secondes, max 2419200s/28j). (AVEC DM)"""
        core = self.get_core()
        if not core: 
            return await ctx.send("❌ Erreur de configuration : Le Cog **Core est introuvable**.")

        max_timeout_seconds = 2419200
        if not (0 < temps <= max_timeout_seconds):
            return await ctx.send(f"❌ La durée du mute doit être entre 1 et {max_timeout_seconds} secondes (max 28 jours).")

        expiration_time = utcnow() + timedelta(seconds=temps)
        
        try:
            await member.timeout(expiration_time, reason=reason)
            
            # DM CORRIGÉ: Ajout de 'await'
            await self._send_sanction_dm(member, "mise en sourdine temporaire", f"Durée: {temps} secondes. Raison: {reason}", ctx.guild, revoked=False)

            core.sanctions.append((utcnow(), f"TEMPMUTE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison : {reason} | Expire: {expiration_time.isoformat()}"))
            await core.save_data()
            await ctx.send(f"⏳ {member.mention} a été mute pour {temps} secondes. Raison : **{reason}**")
        except discord.Forbidden:
            await ctx.send("❌ **Erreur de Mute :** Je n'ai pas la permission `Modérer les membres` ou mon rôle n'est pas assez haut.")
        except Exception as e:
             await ctx.send(f"❌ **Erreur Inattendue lors du Mute :** Erreur: `{e}`")


    @commands.command()
    @commands.has_permissions(moderate_members=True)
    async def unmute(self, ctx, member: discord.Member, *, reason="Aucune raison fournie"):
        """Démute un membre en annulant le timeout. (ENVOIE UN MP)"""
        core = self.get_core()
        if not core: 
            return await ctx.send("❌ Erreur de configuration : Le Cog **Core est introuvable**.")
        
        try:
            await member.timeout(None, reason=f"Unmute par {ctx.author}. Raison: {reason}")
            
            await self._send_sanction_dm(member, "mise en sourdine", reason, ctx.guild, revoked=True) # Ajout du DM pour la révocation

            core.sanctions.append((utcnow(), f"UNMUTE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
            await core.save_data()
            await ctx.send(f"♻️ {member.mention} n'est plus mute. Raison : **{reason}**")
        except discord.Forbidden:
             await ctx.send("❌ **Erreur de Démute :** Je n'ai pas la permission `Modérer les membres`.")
        except Exception as e:
             await ctx.send(f"❌ **Erreur Inattendue lors du Démute :** Erreur: `{e}`")


    # =========================
    # 🤫 Muselière / Censure (PAS DE DM)
    # =========================

    @commands.command(name="museliere")
    @commands.has_permissions(moderate_members=True)
    async def museliere_command(self, ctx, member: discord.Member, *, reason="Muselière activée"):
        """Mute un membre 1 minute à chaque message envoyé. (Timeout). (PAS DE DM)"""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur de configuration : Le Cog Core est introuvable.")

        key = f"{ctx.guild.id}-{member.id}"
        
        if key in core.muzzle_users:
            return await ctx.send(f"❌ {member.mention} a déjà la muselière.")
        if key in core.censor_users:
            return await ctx.send(f"❌ {member.mention} est déjà censuré. Utilisez `+decensure` avant.")

        core.muzzle_users[key] = True
        core.sanctions.append((utcnow(), f"MUSELIERE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
        await core.save_data()

        await ctx.send(f"🐶 **Muselière activée** pour {member.mention}. Raison : {reason}. Il sera mute 1 minute à chaque message.")
        # AUCUN DM ENVOYÉ.
        
    @commands.command(name="unmuseliere")
    @commands.has_permissions(moderate_members=True)
    async def unmuseliere_command(self, ctx, member: discord.Member, *, reason="Muselière retirée"):
        """Retire l'effet Muselière du membre. (PAS DE DM)"""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur de configuration : Le Cog Core est introuvable.")

        key = f"{ctx.guild.id}-{member.id}"
        
        if key in core.muzzle_users:
            del core.muzzle_users[key]
            core.sanctions.append((utcnow(), f"UNMUSELIERE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
            await core.save_data()
            await ctx.send(f"🔓 **Muselière retirée** pour {member.mention}.")
            
            # On tente de le démute au cas où il était sous l'effet du dernier mute
            try:
                if hasattr(member, 'timeout'):
                    await member.timeout(None, reason="Muselière retirée")
            except:
                pass
        else:
            await ctx.send(f"❌ {member.mention} n'a pas de muselière active.")
        # AUCUN DM ENVOYÉ.


    @commands.command(name="censure")
    @commands.has_permissions(manage_messages=True)
    async def censor_command(self, ctx, member: discord.Member, *, reason="Censure activée"):
        """Supprime immédiatement tous les messages envoyés par ce membre. (PAS DE DM)"""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur de configuration : Le Cog Core est introuvable.")

        key = f"{ctx.guild.id}-{member.id}"
        
        if key in core.censor_users:
            return await ctx.send(f"❌ {member.mention} est déjà censuré.")
        if key in core.muzzle_users:
            return await ctx.send(f"❌ {member.mention} a déjà la muselière. Utilisez `+unmuseliere` avant.")

        core.censor_users[key] = True
        core.sanctions.append((utcnow(), f"CENSURE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
        await core.save_data()
        
        await ctx.send(f"🤫 **Censure activée** pour {member.mention}. Raison : {reason}. Tous ses messages **futurs** seront supprimés.")
        # AUCUN DM ENVOYÉ.

    @commands.command(name="decensure") # Le fichier de l'utilisateur utilise 'decensure'
    @commands.has_permissions(manage_messages=True)
    async def uncensor_command(self, ctx, member: discord.Member, *, reason="Censure retirée"):
        """Retire l'effet Censure du membre. (PAS DE DM)"""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur de configuration : Le Cog Core est introuvable.")

        key = f"{ctx.guild.id}-{member.id}"
        
        if key in core.censor_users:
            del core.censor_users[key]
            core.sanctions.append((utcnow(), f"DENCENSURE - Utilisateur: {member.id} | Auteur: {ctx.author.id} | Raison: {reason}"))
            await core.save_data()
            await ctx.send(f"📢 **Censure retirée** pour {member.mention}. Il peut à nouveau écrire.")
        else:
            await ctx.send(f"❌ {member.mention} n'est pas censuré.")
        # AUCUN DM ENVOYÉ.


    # =========================
    # 🛠️ Commandes Utilitaires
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
        core.sanctions.append((utcnow(), f"LOCK - Salon {channel.name} verrouillé par {ctx.author.id}"))
        await core.save_data()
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
        core.sanctions.append((utcnow(), f"UNLOCK - Salon {channel.name} déverrouillé par {ctx.author.id}"))
        await core.save_data()
        await ctx.send(f"🔓 Le salon {channel.mention} est déverrouillé.")


    # =========================
    # 👂 Listeners (Exécution automatique : Muselière / Censure)
    # =========================

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        # Ignore les messages des bots et les messages hors guilde
        if message.author.bot or not message.guild:
            return
        
        core = self.get_core()
        if not core: return

        member = message.author
        key = f"{message.guild.id}-{member.id}"

        # 1. Traitement de la Censure (Suppression)
        if key in core.censor_users:
            try:
                await message.delete()
            except discord.Forbidden:
                pass 
            except Exception:
                pass
            return 

        # 2. Traitement de la Muselière (Mute + Suppression)
        if key in core.muzzle_users:
            try:
                # 1. Suppression du message
                await message.delete() 

                # 2. Application du mute de 1 minute (60 secondes)
                if hasattr(member, 'timeout'):
                    duration = 60 
                    expiration_time = utcnow() + timedelta(seconds=duration)
                    reason = "Muselière active : Mute de 1 minute pour tentative de parler."

                    await member.timeout(expiration_time, reason=reason)
                    
            except discord.Forbidden:
                pass
            except Exception:
                pass

    # ... (Autres Listeners) ...


    # =========================
    # 🔧 Gestion des erreurs
    # =========================

    async def cog_command_error(self, ctx, error):
        if isinstance(error, commands.MissingPermissions):
            await ctx.send("❌ Tu n’as pas les permissions nécessaires pour cette commande.")
        elif isinstance(error, commands.BadArgument):
            await ctx.send("❌ Argument invalide. Veuillez vérifier le format (membre, temps, raison).")
        elif isinstance(error, commands.UserNotFound):
            await ctx.send("❌ Utilisateur non trouvé. Veuillez vérifier l'ID ou le nom.")
        else:
            await ctx.send(f"❌ Une erreur non gérée s'est produite lors de la commande : `{error}`")


async def setup(bot):
    await bot.add_cog(Moderation(bot))
