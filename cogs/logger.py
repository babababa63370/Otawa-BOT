# cogs/logger.py (NOUVEAU FICHIER)

import discord
from discord.ext import commands
from typing import TYPE_CHECKING
from datetime import datetime, timedelta
from discord.utils import utcnow 
import asyncio

if TYPE_CHECKING:
    from .core import Core 

class Logger(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # Stockage temporaire des IDs de messages supprimés en bulk pour éviter un double log
        self._ignore_bulk_delete: set = set() 

    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    # --- Utilitaires ---

    async def _send_log_embed(self, guild_id: int, log_type: str, title: str, description: str, color: discord.Color):
        core = self.get_core()
        if core is None: return

        # Choisit le dictionnaire de logs approprié (mod_logs ou msg_logs)
        if log_type == "mod":
            log_dict = core.mod_logs
        elif log_type == "msg":
            log_dict = core.msg_logs
        else:
            return

        if str(guild_id) in log_dict:
            channel_id = int(log_dict[str(guild_id)])
            channel = self.bot.get_channel(channel_id)

            if channel:
                embed = discord.Embed(
                    title=title,
                    description=description,
                    color=color,
                    timestamp=utcnow()
                )
                await channel.send(embed=embed)


    # ======================================
    # 1. Logs de MODÉRATION (Capture des actions Externes via Audit Log)
    # ======================================
    
    # --- BAN/UNBAN (Via Audit Log) ---
    
    @commands.Cog.listener()
    async def on_member_ban(self, guild: discord.Guild, user: discord.User):
        await asyncio.sleep(1) # Attente pour que l'Audit Log soit mis à jour
        
        reason = "Non spécifiée"
        author_mention = "Inconnu"
        
        try:
            async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.ban):
                if entry.target.id == user.id and utcnow() - entry.created_at < timedelta(seconds=5):
                    author_mention = entry.user.mention
                    reason = entry.reason or "Non spécifiée"
                    break
        except discord.Forbidden:
            author_mention = "Inconnu (Permissions Audit Log manquantes)"
            
        description = f"**Membre :** {user.mention} (`{user.id}`)\n"
        description += f"**Auteur :** {author_mention}\n"
        description += f"**Raison :** ```\n{reason}\n```"

        await self._send_log_embed(
            guild.id,
            "mod",
            "🔨 Membre Banni",
            description,
            discord.Color.red()
        )

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User):
        await asyncio.sleep(1) # Attente pour que l'Audit Log soit mis à jour
        
        reason = "Non spécifiée"
        author_mention = "Inconnu"
        
        try:
            async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.unban):
                if entry.target.id == user.id and utcnow() - entry.created_at < timedelta(seconds=5):
                    author_mention = entry.user.mention
                    reason = entry.reason or "Non spécifiée"
                    break
        except discord.Forbidden:
            author_mention = "Inconnu (Permissions Audit Log manquantes)"
            
        description = f"**Membre :** {user.mention} (`{user.id}`)\n"
        description += f"**Auteur :** {author_mention}\n"
        description += f"**Raison :** ```\n{reason}\n```"

        await self._send_log_embed(
            guild.id,
            "mod",
            "♻️ Membre Débanni",
            description,
            discord.Color.green()
        )
        
    # --- MUTE/UNMUTE (Timeout via Audit Log) ---
    
    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.timed_out_until == after.timed_out_until:
            return 
        
        guild = after.guild
        description = f"**Membre :** {after.mention} (`{after.id}`)\n"
        author_mention = "Inconnu"
        reason = "Non spécifiée"

        await asyncio.sleep(1)
        try:
            async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.member_update):
                # Vérifie si le log d'audit concerne un changement de timeout
                if entry.target.id == after.id and 'timed_out_until' in entry.changes.before:
                    author_mention = entry.user.mention
                    reason = entry.reason or "Non spécifiée"
                    break
        except discord.Forbidden:
            pass
        
        description += f"**Auteur :** {author_mention}\n"
        
        if after.timed_out_until:
            # Mute (Timeout appliqué)
            duration = after.timed_out_until - utcnow()
            
            description += f"**Durée :** {duration.days} jours, {duration.seconds // 3600} heures\n"
            description += f"**Raison :** ```\n{reason}\n```"

            await self._send_log_embed(
                guild.id,
                "mod",
                "🤐 Membre Mute (Timeout)",
                description,
                discord.Color.orange()
            )
        else:
            # Unmute (Timeout retiré)
            description += f"**Raison de la levée :** ```\n{reason}\n```"
            
            await self._send_log_embed(
                guild.id,
                "mod",
                "🔊 Membre Démute (Timeout retiré)",
                description,
                discord.Color.dark_teal()
            )


    # ======================================
    # 2. Logs de MESSAGES (Suppression/Modification & Bulk Delete)
    # ======================================

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return
        
        # Ignore si l'ID est dans la liste de suppression massive (géré par on_bulk_message_delete)
        if message.id in self._ignore_bulk_delete:
            self._ignore_bulk_delete.remove(message.id)
            return

        description = f"**Auteur :** {message.author.mention} (`{message.author.id}`)\n"
        description += f"**Salon :** {message.channel.mention}\n"
        
        deleter = "L'auteur du message"
        await asyncio.sleep(1) 
        try:
            async for entry in message.guild.audit_logs(limit=5, action=discord.AuditLogAction.message_delete):
                if entry.target.id == message.author.id and entry.extra.channel.id == message.channel.id and utcnow() - entry.created_at < timedelta(seconds=5):
                    deleter = entry.user.mention
                    break
        except discord.Forbidden:
            deleter = "Inconnu (Permissions manquantes)"
            
        description += f"**Supprimé par :** {deleter}\n"
        description += f"**Contenu :** ```\n{message.content or '[Embed/Image/Aucun contenu textuel]'}\n```"

        await self._send_log_embed(
            message.guild.id,
            "msg",
            "🗑️ Message Supprimé",
            description,
            discord.Color.red()
        )

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]):
        if not messages or not messages[0].guild:
            return
            
        guild = messages[0].guild
        channel = messages[0].channel
        count = len(messages)
        
        # Ajout des IDs pour que on_message_delete ne les log pas
        for message in messages:
            self._ignore_bulk_delete.add(message.id)

        description = f"**Salon :** {channel.mention}\n"
        description += f"**Nombre de messages :** {count}\n"
        
        deleter = "Inconnu"
        await asyncio.sleep(1) 
        try:
            async for entry in guild.audit_logs(limit=5, action=discord.AuditLogAction.message_bulk_delete):
                if entry.extra.channel.id == channel.id and entry.extra.count == count and utcnow() - entry.created_at < timedelta(seconds=5):
                    deleter = entry.user.mention
                    break
        except discord.Forbidden:
            deleter = "Inconnu (Permissions manquantes)"

        description += f"**Supprimé par :** {deleter}\n"
        
        content_log = "--- Contenu (10 premiers messages) ---\n"
        for msg in messages[:10]:
            # Nettoyage et troncation du contenu
            content = msg.content.replace('\n', ' ') if msg.content else '[Aucun texte]'
            content_log += f"[{msg.author.name}]: {content[:50] + '...' if len(content) > 50 else content}\n"
            
        description += f"```\n{content_log}\n```"

        await self._send_log_embed(
            guild.id,
            "msg",
            "🔥 Suppression Massive de Messages (Bulk Delete)",
            description,
            discord.Color.dark_red()
        )


    @commands.Cog.listener()
    async def on_message_edit(self, before: discord.Message, after: discord.Message):
        if before.author.bot or not before.guild or before.content == after.content:
            return

        description = f"**Auteur :** {before.author.mention} (`{before.author.id}`)\n"
        description += f"**Salon :** {before.channel.mention} ([Aller au message]({after.jump_url}))\n"
        description += "\n**Avant :**\n"
        description += f"```\n{before.content or '[Contenu introuvable]'}\n```"
        description += "**Après :**\n"
        description += f"```\n{after.content or '[Contenu introuvable]'}\n```"

        await self._send_log_embed(
            before.guild.id,
            "msg",
            "📝 Message Modifié",
            description,
            discord.Color.blue()
        )

async def setup(bot):
    await bot.add_cog(Logger(bot))