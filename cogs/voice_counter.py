import discord
from discord.ext import commands, tasks
import asyncio
from typing import Dict, Union

# Un dictionnaire pour stocker les IDs des salons compteurs pour chaque guilde.
# Format: {guild_id: {channel_type: channel_id}}
# channel_type peut être 'member_count' ou 'bot_count'
VOICE_COUNTERS: Dict[int, Dict[str, int]] = {}

# Le préfixe utilisé pour les compteurs, vous pouvez le personnaliser.
# Utilisez un caractère spécial (comme 👥) pour rendre le nom lisible.
COUNTER_PREFIX = "👥 Membres : "


class VoiceCounter(commands.Cog):
    """Gère l'actualisation des salons vocaux compteurs."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # Démarre la tâche de fond pour la mise à jour des noms (pour le démarrage et les redémarrages)
        self.update_all_counters.start()
        print("VoiceCounter Cog initialisé.")

    def cog_unload(self):
        """Arrête la tâche quand le cog est déchargé."""
        self.update_all_counters.cancel()
        print("VoiceCounter Cog arrêté.")
    
    # --- Fonctions Utilitaires ---

    def get_member_count(self, guild: discord.Guild, include_bots: bool = True) -> int:
        """
        Calcule le nombre de membres visibles/non-bots sur le serveur.
        (Nécessite l'Intent members=True, que vous avez déjà dans main.py)
        """
        if not include_bots:
            # Compte tous les membres qui ne sont PAS des bots
            count = sum(1 for member in guild.members if not member.bot)
        else:
            # Compte tous les membres (y compris les bots)
            count = len(guild.members)
        return count
    
    async def update_channel_name(self, channel_id: int, new_name: str):
        """Tente de modifier le nom d'un salon et gère les erreurs."""
        channel = self.bot.get_channel(channel_id)
        if not channel or not isinstance(channel, discord.VoiceChannel):
            # Le salon n'existe plus ou n'est pas vocal. On le retire du dictionnaire.
            for guild_id, counters in VOICE_COUNTERS.items():
                for type_name, c_id in list(counters.items()):
                    if c_id == channel_id:
                        del VOICE_COUNTERS[guild_id][type_name]
                        return
            return

        try:
            if channel.name != new_name:
                await channel.edit(name=new_name, reason="Actualisation du compteur de membres")
        except discord.Forbidden:
            print(f"Erreur de permission pour modifier le salon {channel.id} dans la guilde {channel.guild.id}")
        except discord.HTTPException as e:
            # Gère l'erreur de rate-limit (nom changé trop rapidement)
            if e.status == 429:
                # La mise à jour par les événements ou la tâche de fond gèrera cela naturellement.
                pass 
            else:
                print(f"Erreur HTTP inattendue : {e}")

    # --- Tâche de Fond (Pour le démarrage et la robustesse) ---
    
    @tasks.loop(minutes=30.0)
    async def update_all_counters(self):
        """Mise à jour périodique de tous les compteurs pour la robustesse."""
        await self.bot.wait_until_ready()
        
        for guild_id, counters in VOICE_COUNTERS.items():
            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue

            # Compteur de membres (sans les bots)
            if 'member_count' in counters:
                count = self.get_member_count(guild, include_bots=False)
                new_name = f"{COUNTER_PREFIX}{count}"
                await self.update_channel_name(counters['member_count'], new_name)
            
            # Compteur de membres (avec les bots)
            if 'total_count' in counters:
                count = self.get_member_count(guild, include_bots=True)
                new_name = f"🤖👥 Membres + Bots : {count}"
                await self.update_channel_name(counters['total_count'], new_name)

    # --- Événements (Actualisation en temps réel) ---

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        """Actualise les compteurs quand un membre rejoint."""
        await self.handle_counter_update(member.guild)

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member):
        """Actualise les compteurs quand un membre quitte."""
        await self.handle_counter_update(member.guild)

    async def handle_counter_update(self, guild: discord.Guild):
        """Logique d'actualisation basée sur les IDs stockés."""
        if guild.id in VOICE_COUNTERS:
            counters = VOICE_COUNTERS[guild.id]
            
            # Mise à jour du compteur "Membres sans Bot"
            if 'member_count' in counters:
                count = self.get_member_count(guild, include_bots=False)
                new_name = f"{COUNTER_PREFIX}{count}"
                await self.update_channel_name(counters['member_count'], new_name)

            # Mise à jour du compteur "Total Membres"
            if 'total_count' in counters:
                count = self.get_member_count(guild, include_bots=True)
                new_name = f"🤖👥 Membres + Bots : {count}"
                await self.update_channel_name(counters['total_count'], new_name)

    # --- Commandes ---

    @commands.hybrid_command(name="set-voice-counter", description="Définit le salon pour afficher le nombre de membres SANS bot (👥 Membres : X)")
    @commands.has_permissions(manage_channels=True)
    async def set_voice_counter(self, ctx: commands.Context, channel: discord.VoiceChannel):
        """
        Définit le salon vocal pour afficher le nombre de membres SANS bot.
        """
        guild_id = ctx.guild.id
        
        if guild_id not in VOICE_COUNTERS:
            VOICE_COUNTERS[guild_id] = {}
            
        VOICE_COUNTERS[guild_id]['member_count'] = channel.id
        
        # Lance la première mise à jour immédiate
        await self.handle_counter_update(ctx.guild)
        
        embed = discord.Embed(
            title="✅ Compteur de Membres SANS Bot défini",
            description=f"Le salon vocal {channel.mention} affichera désormais le nombre de membres du serveur (bots exclus).\n\n**Format :** `{COUNTER_PREFIX}X`",
            color=discord.Color.green()
        )
        await ctx.send(embed=embed, ephemeral=True)
        
    @commands.hybrid_command(name="set-total-counter", description="Définit le salon pour afficher le nombre total de membres (AVEC les bots)")
    @commands.has_permissions(manage_channels=True)
    async def set_total_counter(self, ctx: commands.Context, channel: discord.VoiceChannel):
        """
        Définit le salon vocal pour afficher le nombre total de membres (AVEC les bots).
        """
        guild_id = ctx.guild.id
        
        if guild_id not in VOICE_COUNTERS:
            VOICE_COUNTERS[guild_id] = {}
            
        VOICE_COUNTERS[guild_id]['total_count'] = channel.id
        
        # Lance la première mise à jour immédiate
        await self.handle_counter_update(ctx.guild)
        
        # Correction de la description du format pour correspondre au code (l'ancien était 'Total Membres : X')
        embed = discord.Embed(
            title="✅ Compteur Total de Membres défini",
            description=f"Le salon vocal {channel.mention} affichera désormais le nombre **total** de membres (bots inclus).\n\n**Format :** `🤖👥 Membres + Bots : X`",
            color=discord.Color.blue()
        )
        await ctx.send(embed=embed, ephemeral=True)


    @commands.hybrid_command(name="voice-counter-test", description="Teste la modification du nom d'un salon pendant 10 secondes.")
    @commands.has_permissions(manage_channels=True)
    async def voice_counter_test(self, ctx: commands.Context, channel: discord.VoiceChannel, value: int):
        """
        Teste si le bot peut changer le nom du salon avec une valeur donnée, 
        puis revient à l'état normal.
        """
        original_name = channel.name
        test_name = f"TEST: {value} (10s)"
        
        # 1. Changement pour la valeur de test
        await self.update_channel_name(channel.id, test_name)
        
        embed = discord.Embed(
            description=f"⏱️ Le salon **{channel.name}** a été renommé en `{test_name}` pour 10 secondes. Vérifiez !.",
            color=discord.Color.orange()
        )
        await ctx.send(embed=embed, ephemeral=True)
        
        # 2. Attente de 10 secondes
        await asyncio.sleep(10)
        
        # 3. Retour au nom réel (Actualisation)
        
        # On vérifie si ce salon est un compteur connu pour le mettre à jour
        if channel.id in VOICE_COUNTERS.get(ctx.guild.id, {}).values():
             await self.handle_counter_update(ctx.guild)
             final_message = "Test terminé. Le nom du salon est revenu à sa valeur réelle (actualisée)."
        else:
             # S'il n'est pas un compteur, on le remet à son nom original
             await self.update_channel_name(channel.id, original_name)
             final_message = "Test terminé. Le nom du salon a été restauré à son nom original."
             
        await ctx.send(f"✅ **Test de compteur terminé** : {final_message}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(VoiceCounter(bot))