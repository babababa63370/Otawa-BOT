# cogs/bot_admin.py

import discord
from discord.ext import commands, tasks
from discord.app_commands import describe, Choice
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .core import Core 

class BotAdmin(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.sync_loop_active = False 
        
    def get_core(self) -> 'Core':
        """Récupère le Cog Core pour l'accès aux données ou aux utilitaires."""
        return self.bot.get_cog('Core')

    # --- CHOICES ---
    
    STATUT_CHOICES = [
        Choice(name="Joue à", value="playing"),
        Choice(name="Regarde", value="watching"),
        Choice(name="Écoute", value="listening"),
        Choice(name="En streaming (Live)", value="streaming"),
        Choice(name="Réinitialiser (Aucun)", value="none"),
    ]

    PRESENCE_CHOICES = [
        Choice(name="En Ligne (Vert)", value="online"),
        Choice(name="Absent (Jaune)", value="idle"),
        Choice(name="Ne pas déranger (Rouge)", value="dnd"),
        Choice(name="Invisible (Gris)", value="invisible"),
    ]
    
    # --- UTILITIES ---
    
    def _convert_presence_to_status(self, presence: discord.Status) -> discord.Status:
        """
        Convertit la présence d'un utilisateur vers le statut de présence du bot.
        Logique: Hors-ligne (offline) -> Absent (idle), les autres passent directement.
        """
        # Le statut 'offline' d'un membre est considéré comme 'idle' pour le bot
        # pour éviter de déconnecter le bot.
        if presence == discord.Status.offline:
            return discord.Status.idle
            
        return presence
    
    # ------------------------------------------------------------------
    # --- I. Tâche de Synchronisation (Loop) ---
    # ------------------------------------------------------------------

    @tasks.loop(seconds=30.0) # Vérifie la présence toutes les 30 secondes
    async def presence_sync_loop(self):
        core = self.get_core()
        if not core: return

        # On prend la configuration du PREMIER SERVEUR trouvé avec une synchronisation active
        guild_sync_map = core.bot_data.get("presence_sync_user_id", {})
        
        active_syncs = {gid: uid for gid, uid in guild_sync_map.items() if uid}
        
        if not active_syncs:
            # Si plus aucune synchronisation n'est active, on arrête la boucle
            if self.presence_sync_loop.is_running():
                self.presence_sync_loop.stop()
                self.sync_loop_active = False
            return
            
        # On utilise le premier ID trouvé pour définir le statut du bot
        guild_id = next(iter(active_syncs)) 
        user_id = active_syncs[guild_id]
            
        guild = self.bot.get_guild(guild_id)
        if not guild: return

        member = guild.get_member(user_id)
        if not member: 
            # L'utilisateur à synchroniser a quitté le serveur. On désactive.
            core.bot_data["presence_sync_user_id"][guild_id] = None
            await core.save_data()
            await self.bot.change_presence(status=discord.Status.online)
            return
            
        # Logique de synchronisation
        new_status = self._convert_presence_to_status(member.status)
        
        try:
            # On ne modifie que le statut de présence, l'activité reste celle configurée manuellement
            # Le statut persistant (activity) sera conservé.
            await self.bot.change_presence(status=new_status)
        except Exception as e:
            print(f"Erreur lors de la synchronisation de présence : {e}")

    @commands.Cog.listener()
    async def on_ready(self):
        """Démarre la boucle de synchronisation au démarrage si nécessaire."""
        await self.bot.wait_until_ready()
        
        core = self.get_core()
        if core and any(core.bot_data.get("presence_sync_user_id", {}).values()) and not self.presence_sync_loop.is_running():
            self.presence_sync_loop.start()
            self.sync_loop_active = True

    # ------------------------------------------------------------------
    # --- II. Commande /sync-presence (Activation/Désactivation) ---
    # ------------------------------------------------------------------

    @discord.app_commands.command(name="sync-presence", description="Synchronise la présence du bot avec celle d'un utilisateur.")
    @discord.app_commands.default_permissions(administrator=True) 
    @describe(utilisateur="L'utilisateur dont la présence doit être imitée. Laisser vide pour désactiver.")
    async def sync_presence_slash(self, interaction: discord.Interaction, utilisateur: Optional[discord.Member] = None):
        
        await interaction.response.defer(ephemeral=True)

        core = self.get_core()
        if not core: return await interaction.followup.send("Erreur interne: Le Core Cog n'est pas chargé.", ephemeral=True)
        guild_id = interaction.guild.id
        
        if utilisateur is None:
            # Désactivation
            core.bot_data.get("presence_sync_user_id", {})[guild_id] = None
            await core.save_data()
            
            # Arrêter la boucle si plus aucune synchronisation n'est active
            if not any(core.bot_data.get("presence_sync_user_id", {}).values()) and self.presence_sync_loop.is_running():
                 self.presence_sync_loop.stop()
                 self.sync_loop_active = False

            # Tenter de revenir au statut enregistré ou à 'online' par défaut
            status_config = core.bot_data.get("bot_status_config", {})
            status_to_revert = status_config.get("presence", "online")
            
            try:
                await self.bot.change_presence(status=discord.Status(status_to_revert))
            except Exception:
                await self.bot.change_presence(status=discord.Status.online)


            return await interaction.followup.send("✅ Synchronisation de présence **désactivée**. Le statut du bot revient à sa configuration manuelle/persistante.", ephemeral=True)
            
        # Activation
        core.bot_data.get("presence_sync_user_id", {})[guild_id] = utilisateur.id
        await core.save_data()
        
        if not self.presence_sync_loop.is_running():
            self.presence_sync_loop.start()
            self.sync_loop_active = True
            
        # Mise à jour immédiate
        await self.bot.change_presence(status=self._convert_presence_to_status(utilisateur.status))

        await interaction.followup.send(
            f"✅ Synchronisation de présence **activée** avec **{utilisateur.display_name}**.\n"
            f"Le bot reflètera son statut (ex: Hors-ligne → Absent, Ne pas déranger → Ne pas déranger).",
            ephemeral=True
        )

    # ------------------------------------------------------------------
    # --- III. Commande /bot-statut (Contrôle du Statut) ---
    # ------------------------------------------------------------------

    @discord.app_commands.command(name="bot-statut", description="Change le statut d'activité et de présence du bot.")
    @discord.app_commands.default_permissions(administrator=True) 
    @describe(
        type_activite="Le type de statut à afficher (Joue à, Regarde, Live, etc.).",
        texte="Le texte qui sera affiché à côté du statut (ex: 'le serveur').",
        url_live="L'URL Twitch/YouTube pour le statut 'En streaming' (requis pour le mode Live).",
        statut_presence="Le petit point de couleur (En ligne, Absent, Ne pas déranger, Invisible)."
    )
    @discord.app_commands.choices(type_activite=STATUT_CHOICES)
    @discord.app_commands.choices(statut_presence=PRESENCE_CHOICES) 
    async def statut_slash(self, 
                           interaction: discord.Interaction, 
                           type_activite: Choice[str], 
                           statut_presence: Choice[str], 
                           texte: Optional[str] = None, 
                           url_live: Optional[str] = None):
        
        await interaction.response.defer(ephemeral=True)
        
        # Vérification des permissions avant toute action
        if not interaction.app_permissions.change_nickname:
             return await interaction.followup.send(
                "❌ Je n'ai pas la permission `Gérer les Surnoms` (requise pour cette commande) pour changer mon propre statut.",
                ephemeral=True
            )
        
        core = self.get_core()
        if not core: return await interaction.followup.send("Erreur interne: Le Core Cog n'est pas chargé.", ephemeral=True)

        guild_id = interaction.guild.id
        selected_type = type_activite.value
        selected_presence = statut_presence.value 
        activity: discord.Activity = None

        # 1. Désactivation de la synchronisation si active
        if core.bot_data.get("presence_sync_user_id", {}).get(guild_id):
            core.bot_data["presence_sync_user_id"][guild_id] = None
            await core.save_data()
            await interaction.followup.send("⚠️ La synchronisation de présence a été **désactivée** pour appliquer ce statut manuel.", ephemeral=True)

        # 2. Détermination du type d'activité
        if selected_type != "none" and not texte:
             return await interaction.followup.send(
                "❌ Vous devez fournir un texte pour l'activité si elle n'est pas 'Réinitialiser'.", 
                ephemeral=True
            )
            
        if selected_type == "playing":
            activity = discord.Game(name=texte)
            display_name = "Joue à"
        elif selected_type == "watching":
            activity = discord.Activity(type=discord.ActivityType.watching, name=texte)
            display_name = "Regarde"
        elif selected_type == "listening":
            activity = discord.Activity(type=discord.ActivityType.listening, name=texte)
            display_name = "Écoute"
        elif selected_type == "streaming":
            if url_live and ("twitch.tv" in url_live.lower() or "youtube.com" in url_live.lower()):
                activity = discord.Streaming(name=texte, url=url_live)
                display_name = "En streaming"
            else:
                return await interaction.followup.send(
                    "❌ Pour le type 'En streaming', vous devez fournir une URL Twitch ou YouTube valide dans le champ `url_live` (Ex: https://twitch.tv/...).", 
                    ephemeral=True
                )
        elif selected_type == "none":
            activity = None
            display_name = "Aucune (Réinitialisé)"
        else:
             return await interaction.followup.send(
                "❌ Type d'activité non géré.",
                ephemeral=True
            )
        
        # 3. Sauvegarde de la configuration persistante 💾
        core.bot_data["bot_status_config"] = {
            "type": selected_type,
            "text": texte,
            "url": url_live, 
            "presence": selected_presence 
        }
        await core.save_data() # Sauvegarde de la persistance

        # 4. Application du statut
        try:
            # Application de l'activité et du statut de présence (couleur)
            await self.bot.change_presence(activity=activity, status=discord.Status(selected_presence)) 
            
            # Affichage pour l'administrateur
            embed = discord.Embed(
                title="✅ Statut du Bot Mis à Jour",
                description=f"**Type d'activité :** {display_name}\n"
                            f"**Couleur de présence :** {statut_presence.name}\n"
                            f"*Ce statut est désormais **persistant** au redémarrage.*",
                color=discord.Color.green()
            )
            if texte:
                embed.add_field(name="Texte Affiché", value=f"```\n{texte}\n```", inline=False)
            if url_live and selected_type == "streaming":
                 embed.add_field(name="URL Live (Cliquable)", value=f"[Lien de diffusion]({url_live})", inline=False)
                 
            await interaction.followup.send(embed=embed)
            
        except Exception as e:
            await interaction.followup.send(f"❌ Erreur lors de la modification du statut : {e}", ephemeral=True)


    # ------------------------------------------------------------------
    # --- IV. Commande /bot-description (Surnom du Bot) ---
    # ------------------------------------------------------------------
    
    @discord.app_commands.command(name="bot-description", description="Change le surnom/nickname du bot sur ce serveur.")
    @discord.app_commands.default_permissions(administrator=True) 
    @describe(surnom="Le nouveau surnom du bot. Laissez vide pour retirer.")
    async def description_slash(self, interaction: discord.Interaction, surnom: Optional[str] = None):
        
        await interaction.response.defer(ephemeral=True)
        
        new_name = surnom.strip() if surnom else None
        
        try:
            if interaction.guild.me.guild_permissions.manage_nicknames:
                
                await interaction.guild.me.edit(nick=new_name)
                
                if new_name:
                    message = f"✅ Le surnom du bot a été changé pour **{new_name}** sur ce serveur."
                else:
                    message = "✅ Le surnom personnalisé du bot a été **retiré** sur ce serveur."
                
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.followup.send(
                    "❌ Je n'ai pas la permission `Gérer les Surnoms` pour changer mon nom sur ce serveur.",
                    ephemeral=True
                )

        except discord.Forbidden:
             await interaction.followup.send(
                "❌ Permission refusée. Mon rôle est peut-être inférieur à un rôle plus élevé.", 
                ephemeral=True
            )
        except Exception as e:
            await interaction.followup.send(f"❌ Une erreur s'est produite : {e}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(BotAdmin(bot))
