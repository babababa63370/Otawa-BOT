# cogs/core.py

import discord
from discord.ext import commands, tasks
import json
import os 
import colorsys
from datetime import datetime
import asyncio
from typing import Dict, Any, Optional, List

# --- Fonction utilitaire de Log (Redéfinition pour être indépendant) ---
def log_print(message):
    """Affiche un message préfixé par la date et l'heure (Local)."""
    timestamp = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    print(f"{timestamp} {message}")

# Constantes
# CORRECTION DU CHEMIN: Assure que bot_data.json est toujours à la racine du projet
DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', "bot_data.json")
MUTE_ROLE_NAME = "Muted"

class Core(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
        # --- Variables d'état (Anciennes globales) ---
        self.webhooks_perso: Dict[str, Any] = {}
        self.sanctions: list = []
        self.rainbow_roles: Dict[int, Dict[str, Any]] = {}
        
        # AJOUT DE TOUTES LES CLÉS DE PERSISTANCE
        self.bot_data: Dict[str, Any] = {
            "ticket_panels": [], 
            "ticket_logs": {}, 
            "autorole_panels": [], 
            "custom_pings": {}, 
            "welcome_channels": {},         
            "leave_channels": {},           
            "server_invites": {},           
            "captcha_active": {},           
            "captcha_role": {},             
            "pending_captchas": {},
            "captcha_channel": {},          
            "presence_sync_user_id": {},    
            "invite_stats": {},
            "member_inviter_map": {},       
            "persistent_voice_channels": {}, 
            "bot_status_config": {},         
            "demote_roles": {},             
            "pending_inviter": {},          
            "leveling": {},                 
            "level_rewards": {},             
            "level_up_channel": {},         # <-- Salon d'annonce de niveau
            "eco_allowed_users": []         # <-- AJOUT : Utilisateurs autorisés pour l'éco
        } 
        
        self.giveaways: Dict[int, Dict[str, Any]] = {}
        
        # LOGS TRIPLES
        self.log_channels: Dict[str, str] = {}
        self.mod_logs: Dict[str, str] = {}
        self.msg_logs: Dict[str, str] = {}
        
        self.join_messages: Dict[str, Dict[str, str]] = {}
        self.REACTION_MESSAGE_ID: Optional[int] = None
        self.EMOJI_TO_ROLE: Dict[str, int] = {}
        
        self.muzzle_users: Dict[str, bool] = {} 
        self.censor_users: Dict[str, bool] = {}

        self.load_data()
        
        # Démarrage de la tâche de couleur si le Cog est actif
        if not self.change_role_color.is_running():
            self.change_role_color.start()
        
    # --- Fonctions Utilitaires et Persistance ---
    
    async def get_level_data(self, member_id: str, guild_id: str) -> dict:
        """Récupère ou initialise les données de niveau pour un membre."""
        guild_data = self.bot_data.setdefault("leveling", {}).setdefault(guild_id, {})
        
        # Initialisation si le membre n'existe pas
        member_data = guild_data.setdefault(member_id, {
            "level": 0,
            "xp": 0,
            "total_xp": 0,
            "last_message": 0 
        })
        return member_data
        
    def chunk_text(self, text: str, max_length: int = 1950) -> List[str]:
        """Découpe un long texte en morceaux pour l'envoi Discord (utilisé pour les logs de ticket)."""
        return [text[i:i + max_length] for i in range(0, len(text), max_length)]
        
    def _sync_save_data(self, data):
        """Fonction synchrone pour la sauvegarde réelle."""
        try:
            os.makedirs(os.path.dirname(DATA_FILE) or '.', exist_ok=True)
            
            temp_bot_data = data.get("bot_data", {}).copy()
            temp_bot_data.pop("pending_inviter", None) 
            data["bot_data"] = temp_bot_data 
            
            with open(DATA_FILE, 'w') as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            log_print(f"Erreur lors de la sauvegarde synchrone des données : {e}")

    async def save_data(self):
        """Sauvegarde toutes les données persistantes de manière asynchrone."""
        data = {
            "webhooks_perso": {
                k: {"url": v["webhook"].url, "avatar_url": v.get("avatar_url"), "channel_id": v["webhook"].channel_id} 
                for k, v in self.webhooks_perso.items() if isinstance(v.get("webhook"), discord.Webhook)
            },
            "sanctions": [(t.isoformat(), s) if isinstance(t, datetime) else (t, s) for t, s in self.sanctions], 
            "giveaways": {str(k): {**v, 'end_time': v['end_time'].timestamp()} for k, v in self.giveaways.items() if 'end_time' in v}, 
            "rainbow_roles": {
                str(k): {"role_id": v["role"].id if isinstance(v.get("role"), discord.Role) else v["role_id"], "current_hue": v["current_hue"]}
                for k, v in self.rainbow_roles.items()
            },
            
            "log_channels": self.log_channels,
            "mod_logs": self.mod_logs,    
            "msg_logs": self.msg_logs,    
            
            "join_messages": self.join_messages,
            "REACTION_MESSAGE_ID": self.REACTION_MESSAGE_ID,
            "EMOJI_TO_ROLE": self.EMOJI_TO_ROLE,
            "bot_data": self.bot_data, 
            "muzzle_users": self.muzzle_users,
            "censor_users": self.censor_users,
        }
        await asyncio.to_thread(self._sync_save_data, data)
        
    def load_data(self):
        """Charge toutes les données persistantes."""
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, 'r') as f:
                    content = f.read()
                    if content:
                        data = json.loads(content)
                        
                        self.log_channels = data.get("log_channels", {})
                        self.mod_logs = data.get("mod_logs", {})  
                        self.msg_logs = data.get("msg_logs", {})  
                        self.join_messages = data.get("join_messages", {})
                        self.REACTION_MESSAGE_ID = data.get("REACTION_MESSAGE_ID")
                        self.EMOJI_TO_ROLE = data.get("EMOJI_TO_ROLE", {})
                        self.muzzle_users = data.get("muzzle_users", {})
                        self.censor_users = data.get("censor_users", {})

                        default_bot_data = {
                            "ticket_panels": [], "ticket_logs": {}, "autorole_panels": [], 
                            "custom_pings": {}, "welcome_channels": {}, "leave_channels": {},           
                            "server_invites": {}, "captcha_active": {}, "captcha_role": {},             
                            "pending_captchas": {}, "captcha_channel": {}, "presence_sync_user_id": {},
                            "invite_stats": {},
                            "member_inviter_map": {},       
                            "persistent_voice_channels": {}, 
                            "bot_status_config": {},
                            "demote_roles": {},             
                            "pending_inviter": {},          
                            "leveling": {},                 
                            "level_rewards": {},             
                            "level_up_channel": {},         
                            "eco_allowed_users": []         # <-- Clé par défaut ajoutée
                        } 
                        self.bot_data = data.get("bot_data", default_bot_data)
                        
                        for key, default_value in default_bot_data.items():
                            if key not in self.bot_data:
                                self.bot_data[key] = default_value
                                
                        self.bot_data["pending_inviter"] = {}


                        sanctions_loaded = data.get("sanctions", [])
                        self.sanctions = [
                            (datetime.fromisoformat(t), s) if isinstance(t, str) and t.count(':') > 2 else (t, s) 
                            for t, s in sanctions_loaded
                        ]

                        giveaways_loaded = data.get("giveaways", {})
                        self.giveaways = {
                            int(k): {**v, 'end_time': datetime.fromtimestamp(v['end_time'])}
                            for k, v in giveaways_loaded.items() if 'end_time' in v
                        }
                        
                        self.rainbow_roles = {
                            int(k): v for k, v in data.get("rainbow_roles", {}).items()
                        }
                        
                        self.webhooks_perso = data.get("webhooks_perso", {})
                        
            except Exception as e:
                log_print(f"Erreur de chargement des données : {e}")
                
    # --- Tâches et Listeners du Core (Reste inchangé) ---
    @tasks.loop(seconds=5.0)
    async def change_role_color(self):
        """Met à jour les couleurs des rôles rainbow."""
        for guild_id, role_data in list(self.rainbow_roles.items()):
            guild = self.bot.get_guild(guild_id)
            if not guild: 
                self.rainbow_roles.pop(guild_id, None)
                continue
            
            role_id = role_data.get("role_id")
            role = guild.get_role(role_id)
            
            if not role:
                log_print(f"Rôle rainbow introuvable pour la guilde {guild_id}, suppression de la config.")
                self.rainbow_roles.pop(guild_id, None)
                continue
            
            h = role_data.get("current_hue", 0.0)
            h = (h + 0.01) % 1.0 
            r, g, b = colorsys.hsv_to_rgb(h, 1.0, 1.0)
            color = discord.Color.from_rgb(int(r*255), int(g*255), int(b*255))
            
            try:
                if role.position < guild.me.top_role.position:
                    await role.edit(color=color)
                    role_data["current_hue"] = h
                    await self.save_data() 
            except discord.Forbidden:
                log_print(f"Permissions insuffisantes pour éditer le rôle rainbow sur {guild.name}.")
            except Exception as e:
                log_print(f"Erreur lors de l'édition du rôle rainbow : {e}")

    @commands.Cog.listener()
    async def on_ready(self):
        """Initialisation après la connexion du bot."""
        log_print(f'{self.bot.user} est prêt. Synchronisation des données...')

        for name, info in list(self.webhooks_perso.items()):
            url = info.get("url")
            if url:
                try:
                    webhook = discord.Webhook.from_url(url, client=self.bot)
                    self.webhooks_perso[name]["webhook"] = webhook
                except Exception as e:
                    log_print(f"Erreur de réhydratation du webhook {name}: {e}")
                    self.webhooks_perso.pop(name, None) 
            else:
                self.webhooks_perso.pop(name, None)

        status_config = self.bot_data.get("bot_status_config", {})
        if status_config and not any(self.bot_data.get("presence_sync_user_id", {}).values()):
            activity = None
            type_activite = status_config.get("type")
            texte = status_config.get("text")
            url_live = status_config.get("url")
            
            if texte:
                if type_activite == "playing":
                    activity = discord.Game(name=texte)
                elif type_activite == "watching":
                    activity = discord.Activity(type=discord.ActivityType.watching, name=texte)
                elif type_activite == "listening":
                    activity = discord.Activity(type=discord.ActivityType.listening, name=texte)
                elif type_activite == "streaming" and url_live:
                    activity = discord.Streaming(name=texte, url=url_live)
            
            selected_presence = status_config.get("presence", "online")
            
            try:
                await self.bot.change_presence(activity=activity, status=discord.Status(selected_presence))
            except Exception as e:
                log_print(f"Erreur lors de l'application du statut persistant au démarrage : {e}")

        try:
            await self.bot.tree.sync()
        except Exception as e:
            log_print(f"Échec de la synchronisation des commandes slash: {e}")
            
        await self.save_data()
    
    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component:
            custom_id = interaction.data.get("custom_id")
            
            if custom_id:
                ticket_cog = self.bot.get_cog('Ticket')
                if ticket_cog and hasattr(ticket_cog, 'button_handlers') and custom_id in ticket_cog.button_handlers:
                    await ticket_cog.button_handlers[custom_id](interaction)
                    return
        pass

    @commands.Cog.listener()
    async def on_command(self, ctx: commands.Context):
        if ctx.command and ctx.guild:
            channel_id = self.log_channels.get(str(ctx.guild.id))
            if channel_id:
                log_channel = ctx.guild.get_channel(int(channel_id))
                if log_channel:
                    try:
                        await log_channel.send(f"**Commande utilisée:** `@{ctx.author.name}` a utilisé `{ctx.prefix}{ctx.command.name}` dans {ctx.channel.mention}.")
                    except discord.Forbidden:
                        pass 

    # --- Commandes de Configuration ---

    @discord.app_commands.command(name="setup-level-channel", description="Définit le salon où seront envoyés les messages de Level Up et de récompenses.")
    @discord.app_commands.describe(channel="Le salon pour les annonces de niveau (laissez vide pour désactiver).")
    @discord.app_commands.default_permissions(manage_guild=True)
    async def set_level_channel_slash(self, interaction: discord.Interaction, channel: Optional[discord.TextChannel] = None):
        guild_id = str(interaction.guild.id)
        
        if channel is None:
            if guild_id in self.bot_data["level_up_channel"]:
                self.bot_data["level_up_channel"].pop(guild_id)
                await self.save_data()
                await interaction.response.send_message("Le salon d'annonce des niveaux a été **désactivé**.", ephemeral=True)
            else:
                await interaction.response.send_message("Le salon d'annonce des niveaux n'était pas configuré.", ephemeral=True)
            return

        self.bot_data["level_up_channel"][guild_id] = str(channel.id) 
        await self.save_data()
        await interaction.response.send_message(f"Le salon pour les annonces de niveau a été défini sur **{channel.mention}**.", ephemeral=True)


    @discord.app_commands.command(name="set-message-logs", description="Définit le salon pour les logs de messages (suppression, modification, bulk delete).")
    @discord.app_commands.default_permissions(manage_guild=True)
    async def set_message_logs_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild_id = str(interaction.guild.id)
        self.msg_logs[guild_id] = str(channel.id) 
        await self.save_data()
        await interaction.response.send_message(f"Le salon pour les **logs de messages (suppression/modification)** a été défini sur **{channel.mention}**.", ephemeral=True)


    @discord.app_commands.command(name="set-command-logs", description="Définit le salon pour les logs d'utilisation des commandes du bot (préfixe et slash).")
    @discord.app_commands.default_permissions(manage_guild=True)
    async def set_command_logs_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild_id = str(interaction.guild.id)
        self.log_channels[guild_id] = str(channel.id) 
        await self.save_data()
        await interaction.response.send_message(f"Le salon pour les **logs de commandes du bot** a été défini sur **{channel.mention}**.", ephemeral=True)


    @discord.app_commands.command(name="set-mod-logs", description="Définit le salon pour les logs d'actions de modération (Ban, Mute, Kick, etc.).")
    @discord.app_commands.default_permissions(manage_guild=True)
    async def set_mod_logs_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        guild_id = str(interaction.guild.id)
        self.mod_logs[guild_id] = str(channel.id) 
        await self.save_data()
        await interaction.response.send_message(f"Le salon pour les **logs de modération** a été défini sur **{channel.mention}**.", ephemeral=True)
        
    @discord.app_commands.command(name="setup-join-message", description="Configure le message de bienvenue envoyé en MP aux nouveaux membres.")
    @discord.app_commands.describe(
        titre="Le titre de l'embed de bienvenue.",
        description_message="Le contenu du message de bienvenue.",
        lien_support="Le lien du serveur de support (facultatif)."
    )
    @discord.app_commands.default_permissions(manage_guild=True)
    async def setup_join_message_slash(self, interaction: discord.Interaction, titre: str, description_message: str, lien_support: str = None):
        guild_id = str(interaction.guild.id)
        self.join_messages[guild_id] = {
            "title": titre,
            "description": description_message,
            "support_link": lien_support
        }
        await self.save_data()
        
        await interaction.response.send_message(
            "Le message de bienvenue en MP a été configuré avec succès !",
            ephemeral=True
        )

async def setup(bot):
    cog = Core(bot)
    await bot.add_cog(cog)