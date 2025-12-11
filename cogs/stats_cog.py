# cogs/stats_cog.py (Mise à jour complète)

import discord
from discord.ext import commands
import time
import asyncio
from typing import Optional, Dict, Any

from stats_data import DatabaseManager, VOICE_START_TIMES 

# --- Fonctions Utilitaires ---

def format_time(seconds: int) -> str:
    """Formate les secondes en Hh Mm Ss."""
    if seconds < 60:
        return f"{seconds}s"
    minutes, seconds = divmod(seconds, 60)
    if minutes < 60:
        return f"{minutes}m {seconds}s"
    hours, minutes = divmod(minutes, 60)
    return f"{hours}h {minutes}m {seconds}s"

async def get_user_rank(db: DatabaseManager, guild_id: int, user_id: int, stat_type: str) -> str:
    """Calcule le rang d'un utilisateur pour un type de statistique donné."""
    column = 'messages_sent' if stat_type == 'text' else 'voice_time_seconds'
    
    db.cursor.execute(f"""
        SELECT user_id, {column}
        FROM user_stats
        WHERE guild_id = ? AND {column} > 0
        ORDER BY {column} DESC
    """, (guild_id,))
    
    all_ranks = db.cursor.fetchall()
    for index, (uid, _) in enumerate(all_ranks):
        if uid == user_id:
            return f"**#{index + 1}**"
    return "N/A"


class StatsTracker(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = DatabaseManager()

    # --- Écouteurs de Mises à Jour (Tracking) ---

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or not message.guild:
            return

        # Mise à jour des 3 compteurs en temps réel
        self.db.update_user_message_count(message.guild.id, message.author.id)
        self.db.update_channel_message_count(message.guild.id, message.channel.id)
        self.db.update_user_channel_message_count(message.guild.id, message.channel.id, message.author.id) 
        
        # 2. Détection des "commandes" (s?u, s?t, etc.)
        content = message.content.lower().strip()

        if content.startswith('s?'):
            if message.author.bot:
                return
            await self.handle_stat_command(message, content)
            
    
    @commands.Cog.listener()
    async def on_voice_state_update(self, member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
        if member.bot:
            return
        # ... (Logique on_voice_state_update inchangée)
        if before.channel is not None and (after.channel is None or after.channel.id != before.channel.id):
            if member.id in VOICE_START_TIMES:
                start_time = VOICE_START_TIMES.pop(member.id)
                time_spent = int(time.time() - start_time)
                if before.channel.id != member.guild.afk_channel.id and not before.self_mute and time_spent > 5:
                    self.db.update_user_voice_time(member.guild.id, member.id, time_spent)
        if after.channel is not None and (before.channel is None or before.channel.id != after.channel.id):
            if after.channel.id != member.guild.afk_channel.id and not after.self_mute:
                 VOICE_START_TIMES[member.id] = int(time.time())
        elif after.channel is not None and before.channel is not None and after.channel.id == before.channel.id:
            is_currently_tracked = member.id in VOICE_START_TIMES
            is_now_trackable = not after.self_mute and after.channel.id != member.guild.afk_channel.id
            if is_currently_tracked and not is_now_trackable:
                start_time = VOICE_START_TIMES.pop(member.id)
                time_spent = int(time.time() - start_time)
                if time_spent > 5:
                    self.db.update_user_voice_time(member.guild.id, member.id, time_spent)
            elif not is_currently_tracked and is_now_trackable:
                VOICE_START_TIMES[member.id] = int(time.time())


    # --- Gestion des Commandes ---

    async def handle_stat_command(self, message: discord.Message, command: str):
        
        if command.startswith('s?u'): 
            target = message.author 
            if message.mentions:
                target = message.mentions[0]
            
            stats = self.db.get_user_stats(message.guild.id, target.id)
            embed = await self.create_user_stats_embed(target, stats) 
            await message.channel.send(embed=embed)

        elif command.startswith('s?t'): 
            stat_type = 'text' 
            if 'vocal' in command or 'voice' in command:
                stat_type = 'voice'
            embed = await self.create_top_stats_embed(message.guild, stat_type)
            await message.channel.send(embed=embed)
            
        elif command.startswith('s?channel'): 
            target_channel = message.channel 
            if message.channel_mentions:
                target_channel = message.channel_mentions[0]
            if not isinstance(target_channel, discord.TextChannel):
                 await message.channel.send("❌ Veuillez mentionner un salon textuel valide (ex: `s?channel #general`).", ephemeral=True)
                 return
                 
            stats = self.db.get_channel_stats(message.guild.id, target_channel.id)
            embed = self.create_channel_stats_embed(target_channel, stats)
            await message.channel.send(embed=embed)
            
        elif command.startswith('s?server'): 
            stats = self.db.get_server_total_stats(message.guild.id)
            embed = self.create_server_stats_embed(message.guild, stats)
            await message.channel.send(embed=embed)
        

    # --- Commande pour l'historique (MISES À JOUR ICI) ---

    @commands.hybrid_command(name="init-stats", description="[OWNER-ONLY] Récupère l'historique des messages du serveur (Peut être long).")
    @commands.is_owner()
    async def init_stats_command(self, ctx: commands.Context):
        """Lance le processus de récupération des messages historiques."""
        
        await ctx.send("⏳ **Démarrage de la récupération historique des messages...** Cela peut prendre beaucoup de temps. Le bot vous notifiera quand il aura terminé.", ephemeral=True)
        
        # Dictionnaires pour les 3 tables
        user_messages: Dict[int, int] = {}
        channel_messages: Dict[int, int] = {}
        user_channel_messages: Dict[tuple, int] = {} # Clé: (channel_id, user_id)
        total_messages_processed = 0

        for channel in ctx.guild.text_channels:
            try:
                async for message in channel.history(limit=50000): 
                    if message.author.bot:
                        continue
                        
                    user_id = message.author.id
                    channel_id = channel.id
                    
                    # Remplissage des 3 dictionnaires
                    user_messages[user_id] = user_messages.get(user_id, 0) + 1
                    channel_messages[channel_id] = channel_messages.get(channel_id, 0) + 1
                    user_channel_messages[(channel_id, user_id)] = user_channel_messages.get((channel_id, user_id), 0) + 1

                    total_messages_processed += 1
                    
            except discord.Forbidden:
                continue
            except Exception as e:
                print(f"Erreur lors de la récupération de l'historique dans {channel.name}: {e}")
                continue

        # Insertion en masse des 3 dictionnaires dans les 3 tables
        self.db.insert_bulk_all(ctx.guild.id, user_messages, channel_messages, user_channel_messages)
        
        embed = discord.Embed(
            title="✅ Récupération Historique Terminée",
            description=f"**{total_messages_processed:,}** messages historiques ont été ajoutés aux statistiques du serveur.\n\nLes commandes `s?u`, `s?t` et `s?channel` sont maintenant complètes.",
            color=discord.Color.green()
        )
        await ctx.send(embed=embed)


    # --- Fonctions de Création d'Embeds (Inchangées depuis la dernière correction) ---
    
    async def create_user_stats_embed(self, user: discord.Member, stats: Dict[str, Any]) -> discord.Embed:
        """Crée l'embed pour les stats d'un utilisateur, style tableau de bord (s?u)."""
        message_rank = await get_user_rank(self.db, user.guild.id, user.id, 'text')
        voice_rank = await get_user_rank(self.db, user.guild.id, user.id, 'voice')
        top_channels_global = self.db.get_top_channels(user.guild.id, limit=2)
        
        top_channels_display = ""
        for channel_id, count in top_channels_global:
            channel = self.bot.get_channel(channel_id)
            if channel and isinstance(channel, discord.TextChannel):
                top_channels_display += f"💬 **#{channel.name}** : {count:,} messages\n"
        voice_total_formatted = format_time(stats['voice_time_seconds'])

        embed = discord.Embed(
            title=f"✨ Profil Statistiques : {user.display_name}",
            description=f"Rôle : {user.top_role.mention}\nCompte : `{user.name}#{user.discriminator}`",
            color=user.color if user.color != discord.Color.default() else discord.Color.dark_grey()
        )
        embed.set_thumbnail(url=user.display_avatar.url)
        
        embed.add_field(
            name="🏆 Rangs du Serveur", 
            value=f"**Messages:** {message_rank}\n**Vocal:** {voice_rank}", 
            inline=True
        )

        embed.add_field(
            name="📝 Messages (Total)", 
            value=f"**Total:** {stats['messages_sent']:,} messages", 
            inline=True
        )
        
        embed.add_field(
            name="🗣️ Temps Vocal (Total)", 
            value=f"**Total:** {voice_total_formatted}", 
            inline=True
        )
        
        if top_channels_display:
            embed.add_field(name="\u200b", value="\u200b", inline=False)
            embed.add_field(
                name="💬 Top Salons du Serveur (Global)",
                value=top_channels_display,
                inline=False
            )
        
        embed.set_footer(text=f"Créé le : {user.created_at.strftime('%d %b %Y')} | A rejoint le : {user.joined_at.strftime('%d %b %Y')}")
        
        return embed


    def create_channel_stats_embed(self, channel: discord.TextChannel, count: int) -> discord.Embed:
        """Crée l'embed pour les stats d'un salon (s?channel), avec le classement des membres du salon."""
        
        top_users_in_channel = self.db.get_top_channel_users(channel.guild.id, channel.id, limit=3)

        top_members_display = ""
        for index, (user_id, value) in enumerate(top_users_in_channel):
            user = channel.guild.get_member(user_id)
            if user:
                top_members_display += f"**{index+1}.** `{user.name}` : {value:,} messages\n"
        
        if not top_members_display:
            top_members_display = "Pas de données de classement pour ce salon."
            
        embed = discord.Embed(
            title=f"📊 Statistiques du Salon #{channel.name}",
            description=f"Aperçu des messages enregistrés dans {channel.mention}.",
            color=discord.Color.blue()
        )
        embed.set_thumbnail(url=channel.guild.icon.url if channel.guild.icon else None)

        embed.add_field(
            name="Total Messages (à vie)",
            value=f"**{count:,}**\nmessages",
            inline=True
        )
        
        embed.add_field(name="\u200b", value="\u200b", inline=False)
        embed.add_field(
            name="🏆 Top Membres du Salon",
            value=top_members_display,
            inline=False 
        )

        embed.set_footer(text=f"ID du Salon : {channel.id}")
        return embed

    async def create_top_stats_embed(self, guild: discord.Guild, stat_type: str) -> discord.Embed:
        """Crée l'embed pour le classement."""
        top_users = self.db.get_top_users(guild.id, stat_type)
        
        if stat_type == 'text':
            title = "🏆 Classement des Messages (Top 10)"
            unit = "messages"
        else:
            title = "🎙️ Classement du Temps Vocal (Top 10)"
            unit = "temps vocal"
            
        embed = discord.Embed(title=title, color=discord.Color.gold())
        
        description = []
        for index, (user_id, value) in enumerate(top_users):
            user = guild.get_member(user_id)
            if user:
                rank = index + 1
                display_value = f"**{value:,}** {unit}" if stat_type == 'text' else format_time(value)
                description.append(f"**{rank}.** {user.mention} - {display_value}")
                
        if not description:
            description.append("Aucune donnée de classement disponible pour le moment.")
            
        embed.description = "\n".join(description)
        return embed

    def create_server_stats_embed(self, guild: discord.Guild, stats: Dict[str, Any]) -> discord.Embed:
        """Crée l'embed pour les stats du serveur."""
        embed = discord.Embed(
            title=f"🌐 Statistiques Globales du Serveur {guild.name}",
            description="Aperçu de l'activité totale du serveur.",
            color=discord.Color.dark_teal()
        )
        
        embed.add_field(name="📝 Total Messages", value=f"**{stats['total_messages']:,}**", inline=True)
        embed.add_field(name="🗣️ Total Temps Vocal", value=f"**{format_time(stats['total_voice_time'])}**", inline=True)
        embed.add_field(name="👥 Membres", value=f"{guild.member_count:,}", inline=True)
        return embed


async def setup(bot):
    await bot.add_cog(StatsTracker(bot))