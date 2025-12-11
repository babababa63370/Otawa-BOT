# cogs/voice_bot.py

import discord
from discord.ext import commands
from discord import app_commands
from typing import Optional, Dict

class VoiceBot(commands.Cog):
    """
    Gestion des fonctionnalités vocales du bot, incluant la connexion persistante.
    """
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.core_cog = self.bot.get_cog('Core') # Accès au Cog Core
        
        # Structure de donnée dans bot_data: {"guild_id": "channel_id"}
        # Initialisation via Core
        self.persistent_voice_channels: Dict[str, str] = {} 

    @commands.Cog.listener()
    async def on_ready(self):
        """
        Tente de rejoindre les salons vocaux enregistrés au démarrage.
        """
        # S'assurer que le Cog Core est chargé et que les données sont disponibles
        if self.core_cog:
            # Assurez-vous d'avoir initialisé 'persistent_voice_channels' dans core.py
            self.persistent_voice_channels = self.core_cog.bot_data.get("persistent_voice_channels", {})
            print(f"Tentative de reconnexion à {len(self.persistent_voice_channels)} salons vocaux persistants.")
            
            for guild_id_str, channel_id_str in self.persistent_voice_channels.items():
                guild_id = int(guild_id_str)
                channel_id = int(channel_id_str)
                
                guild = self.bot.get_guild(guild_id)
                channel = self.bot.get_channel(channel_id)

                if guild and isinstance(channel, discord.VoiceChannel):
                    # Vérifier si le bot est déjà connecté
                    if guild.voice_client and guild.voice_client.channel.id == channel_id:
                        continue

                    try:
                        # Rejoindre le salon vocal
                        await channel.connect(reconnect=True)
                        print(f"✅ Rejoint le salon vocal {channel.name} ({guild.name})")
                    except discord.Forbidden:
                        print(f"❌ Pas de permission pour rejoindre {channel.name} ({guild.name}).")
                    except Exception as e:
                        print(f"❌ Erreur de connexion vocale : {e}")
                elif guild_id_str in self.persistent_voice_channels:
                    # Si le salon ou la guilde n'existe plus, on retire l'entrée
                    del self.persistent_voice_channels[guild_id_str]
                    self.core_cog.bot_data["persistent_voice_channels"] = self.persistent_voice_channels
                    await self.core_cog.save_data()
            
            # Mise à jour de la référence dans core_cog pour les commandes
            self.core_cog.bot_data["persistent_voice_channels"] = self.persistent_voice_channels
        else:
            print("❌ Le Cog Core n'est pas chargé. Les fonctionnalités vocales persistantes pourraient ne pas fonctionner.")
            
    # --- Commandes ---

    @app_commands.command(name="voice-bot", description="Configure le bot pour rejoindre et rester dans ce salon vocal au démarrage.")
    @app_commands.describe(channel="Le salon vocal où le bot doit rester (facultatif, utilise le salon actuel si omis).")
    @app_commands.default_permissions(administrator=True)
    async def voice_bot_slash(self, interaction: discord.Interaction, channel: Optional[discord.VoiceChannel] = None):
        
        guild_id = str(interaction.guild.id)

        # 1. Déterminer le salon cible
        if channel:
            target_channel = channel
        elif interaction.user.voice and interaction.user.voice.channel:
            target_channel = interaction.user.voice.channel
        else:
            # Si aucune des deux conditions n'est remplie
            await interaction.response.send_message(
                "Vous devez spécifier un salon vocal ou être vous-même connecté à un salon vocal.",
                ephemeral=True
            )
            return

        # 2. Vérification des permissions
        perms = target_channel.permissions_for(interaction.guild.me)
        if not perms.connect or not perms.speak:
             await interaction.response.send_message(
                f"Je n'ai pas les permissions de **connexion** et/ou de **parole** dans le salon {target_channel.mention}.",
                ephemeral=True
            )
             return

        # 3. Connexion (si pas déjà connecté au bon salon)
        try:
            if interaction.guild.voice_client:
                # Si déjà connecté, se déplace seulement si ce n'est pas le bon salon
                if interaction.guild.voice_client.channel.id != target_channel.id:
                     await interaction.guild.voice_client.move_to(target_channel)
            else:
                # Sinon, se connecte
                await target_channel.connect()

        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors de la connexion au salon vocal : {e}",
                ephemeral=True
            )
            return

        # 4. Sauvegarde des données
        self.persistent_voice_channels[guild_id] = str(target_channel.id)
        if self.core_cog:
            self.core_cog.bot_data["persistent_voice_channels"] = self.persistent_voice_channels
            await self.core_cog.save_data()
        
        await interaction.response.send_message(
            f"**✅ Configuration vocale persistante définie !**\n"
            f"Le bot rejoindra et restera désormais dans le salon vocal **{target_channel.mention}** à chaque démarrage.",
            ephemeral=False
        )
        
    @app_commands.command(name="voice-bot-stop", description="Arrête la connexion vocale persistante et déconnecte le bot.")
    @app_commands.default_permissions(administrator=True)
    async def voice_bot_stop_slash(self, interaction: discord.Interaction):
        guild_id = str(interaction.guild.id)
        
        # 1. Déconnexion
        if interaction.guild.voice_client:
            await interaction.guild.voice_client.disconnect()
            
        # 2. Suppression des données
        if guild_id in self.persistent_voice_channels:
            del self.persistent_voice_channels[guild_id]
            
            if self.core_cog:
                self.core_cog.bot_data["persistent_voice_channels"] = self.persistent_voice_channels
                await self.core_cog.save_data()
                
            await interaction.response.send_message(
                "**🛑 Connexion vocale persistante désactivée !**\n"
                "Le bot s'est déconnecté et ne rejoindra plus ce salon au redémarrage.",
                ephemeral=False
            )
        else:
            await interaction.response.send_message(
                "Aucun salon vocal persistant n'était configuré pour ce serveur.",
                ephemeral=True
            )

async def setup(bot):
    await bot.add_cog(VoiceBot(bot))