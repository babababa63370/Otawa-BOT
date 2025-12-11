# cogs/custom_help.py (VERSION CORRIGÉE DU BUG DU BOUTON PRÉFIXE)

import discord
from discord.ext import commands
from discord import app_commands
from typing import Optional, List, Dict, Any, Tuple, Callable
import datetime 
from discord.utils import utcnow

# --- Configuration de l'affichage ---
COMMANDS_PER_PAGE = 5 
IGNORED_COGS = ['Core', 'BotAdmin', 'Logger'] 
SLASH_DISPLAY_NAME = "Commandes Slash (/) ✨"
PREFIX_DISPLAY_NAME = "Commandes Préfixe (+) 🏷️"
DEFAULT_COLOR = discord.Color.blue()

# =======================================================
# 🧠 Données d'aide Intégrées (HELP_DATA)
# =======================================================

HELP_DATA: Dict[str, Any] = {
    "description": "Bienvenue sur le système d'aide ! Utilisez le menu déroulant pour naviguer dans les modules du bot. Les commandes affichées peuvent exister en version slash (/) ou préfixe (+).",
    "modules": {
        # --- MODULE D'INFOS BOT ---
        "Infos Bot": {
            "emoji": "🤖",
            "description": "Informations générales, état et latence du bot.",
            "prefix_commands": [
                {"name": "bot-info", "usage": "", "description": "Affiche les statistiques et le statut du bot.", "aliases": ["info"]}, 
            ],
            "slash_commands": [
                {"name": "bot-info", "description": "Afficher les informations du bot (ping, serveurs, etc.)."},
            ]
        },
        # --- MODULE MODERATION ---
        "Moderation": {
            "emoji": "🔨",
            "description": "Commandes pour la gestion du serveur et les sanctions.",
            "prefix_commands": [
                {"name": "ban", "usage": "<membre> [raison]", "description": "Bannit un membre du serveur.", "aliases": []},
                {"name": "censure", "usage": "<membre>", "description": "Supprime immédiatement tous les messages envoyés par ce membre.", "aliases": []}, 
                {"name": "decensure", "usage": "<membre>", "description": "Retire l'effet Censure du membre (PAS DE DM).", "aliases": []}, 
                {"name": "embed", "usage": "<texte>", "description": "Envoie un message dans un embed.", "aliases": []}, 
                {"name": "kick", "usage": "<membre> [raison]", "description": "Exclut un membre du serveur.", "aliases": []},
                {"name": "lock", "usage": "", "description": "Verrouille le salon actuel.", "aliases": []}, 
                {"name": "museliere", "usage": "<membre> <durée> [raison]", "description": "Mute un membre 1 minute à chaque message envoyé (Timeout).", "aliases": []},
                {"name": "mute", "usage": "<membre> [raison]", "description": "Mute un membre indéfiniment (max 28 jours). (AVEC DM)", "aliases": []},
                {"name": "note", "usage": "<membre> [note]", "description": "Ajoute une note interne sur un membre (Note) et enregistre l'action.", "aliases": []}, 
                {"name": "tempban", "usage": "<membre> <durée> [raison]", "description": "Bannissement temporaire (AVEC DM).", "aliases": []}, 
                {"name": "tempmute", "usage": "<membre> <temps>", "description": "Mute temporairement un membre (en secondes, max 28j).", "aliases": []}, 
                {"name": "unban", "usage": "<ID_utilisateur>", "description": "Révoque le bannissement d'un utilisateur par son ID.", "aliases": []},
                {"name": "unlock", "usage": "", "description": "Déverrouille le salon actuel.", "aliases": []},
                {"name": "unmuseliere", "usage": "<membre>", "description": "Retire l'effet Muselière du membre (PAS DE DM).", "aliases": []},
                {"name": "unmute", "usage": "<membre>", "description": "Démute un membre en annulant le timeout (ENVOIE UN MP).", "aliases": []},
                {"name": "warn", "usage": "<membre> [raison]", "description": "Avertit un membre (Warn) et enregistre la sanction.", "aliases": []},
            ],
            "slash_commands": [

            ]
        },
        # --- MODULE PING ---
        "Ping": {
            "emoji": "📣",
            "description": "Gestion et envoi de pings personnalisés pré-enregistrés.",
            "prefix_commands": [
                {"name": "ping", "usage": "<nom_ping>", "description": "Envoie un message de ping personnalisé préenregistré.", "aliases": []},
            ],
            "slash_commands": [
                {"name": "creer-ping-perso", "description": "Créer ou modifier un ping personnalisé."},
                {"name": "supprimer-ping-perso", "description": "Supprimer un ping existant."},
                {"name": "envoyer-ping-perso", "description": "Envoyer un ping personnalisé dans un salon."},
            ]
        },
        # --- MODULE SANCTIONS ---
        "SanctionsViewer": {
            "emoji": "📂",
            "description": "Visualisation et gestion des antécédents de sanction.",
            "prefix_commands": [
                {"name": "list", "usage": "[membre] [page]", "description": "Affiche la liste des sanctions du serveur ou d'un membre.", "aliases": ["list-sanctions"]},
            ],
            "slash_commands": [
                {"name": "list", "usage": "[membre] [page]", "description": "Affiche la liste des sanctions du serveur ou d'un membre."},
            ]
        },
        # --- MODULE CORE ---
        "Core": {
            "emoji": "⚙️",
            "description": "Commandes de base et d'administration du bot (rôle Rainbow).",
            "prefix_commands": [
                {"name": "set-rainbow-role", "usage": "<ID_rôle>", "description": "Démarre la rotation des couleurs (Rainbow) pour un rôle.", "aliases": []}, 
                {"name": "stop-rainbow-role", "usage": "", "description": "Arrête la rotation des couleurs (Rainbow).", "aliases": []},
            ],
            "slash_commands": [
                {"name": "set-mod-logs", "description": "Définir le salon des logs de modération."},
                {"name": "set-bot-presence", "description": "Changer le statut de présence du bot."},
                {"name": "surnom", "description": "Changer le surnom du bot sur le serveur."},
            ]
        },
        # --- MODULE GIVEAWAY ---
         "Giveaway": {
            "emoji": "🎁",
            "description": "Commandes pour créer, relancer et terminer des tirages au sort.",
            "prefix_commands": [
                {"name": "gstart", "usage": "<durée> <nombre_gagnants> <prix>", "description": "Démarre un nouveau giveaway.", "aliases": ["giveaway"]},
                {"name": "greroll", "usage": "<ID_message>", "description": "Relance le tirage au sort pour un giveaway terminé.", "aliases": ["reroll"]},
            ],
            "slash_commands": [
                {"name": "gstart", "description": "Démarrer un tirage au sort."},
                {"name": "greroll", "description": "Relancer le tirage au sort."},
                {"name": "gend", "description": "Terminer un tirage au sort en cours."},
            ]
        },
        # --- MODULE WELCOME ---
        "Welcome": {
            "emoji": "👋",
            "description": "Configuration du système de bienvenue et d'invitations.",
            "prefix_commands": [
                {"name": "invites-ranking", "usage": "", "description": "Affiche le classement des membres par invitations.", "aliases": ["invites"]},
            ],
            "slash_commands": [
                {"name": "set-welcome-channel", "description": "Définir le salon de bienvenue."},
                {"name": "set-leave-channel", "description": "Définir le salon de départ."},
                {"name": "setup-join-message", "description": "Configurer le message de bienvenue envoyé en MP."},
                {"name": "set-captcha", "description": "Activer/Désactiver le système de vérification Captcha."},
            ]
        },
         # --- MODULE FUN ---
        "Fun": {
            "emoji": "🎉",
            "description": "Commandes amusantes et utilitaires.",
            "prefix_commands": [
                {"name": "embed", "usage": "<texte>", "description": "Envoie un message dans un embed.", "aliases": []}, 
            ],
            "slash_commands": [
                {"name": "autorole-panel", "description": "Envoyer un panneau de rôle par bouton."},
                {"name": "rainbow-role", "description": "Démarrer l'effet de couleur arc-en-ciel sur un rôle."},
            ]
        },
        # --- MODULE TICKET ---
        "Ticket": {
            "emoji": "🎫",
            "description": "Système de tickets de support pour le serveur.",
            "prefix_commands": [
                {"name": "ticket-panel", "usage": "[titre]", "description": "Envoie le panneau de création de tickets.", "aliases": []},
            ],
            "slash_commands": [
                {"name": "setup-ticket", "description": "Configurer le canal de logs des tickets."},
                {"name": "ticket-panel", "description": "Envoyer le panneau de tickets."},
            ]
        },
    }
}


# =======================================================
# ⚙️ Vues et Fonctions d'aide
# =======================================================

def get_help_embed(
    module_name: str, 
    module_data: Dict[str, Any], 
    page: int = 1, 
    type_commands: str = "slash"
) -> Tuple[discord.Embed, int, int]:
    """Génère l'embed d'aide pour un module spécifique avec pagination."""
    
    emoji = module_data.get('emoji', '❓')
    display_module_name = module_name if module_name not in ['SanctionsViewer', 'Core'] else module_name
    commands_list = module_data.get(f'{type_commands}_commands', [])
    
    if not commands_list:
        title = f"{emoji} {display_module_name} (Aucune Commande {type_commands.capitalize()})"
        description = module_data.get('description', 'Pas de description.')
        embed = discord.Embed(
            title=title, 
            description=description, 
            color=DEFAULT_COLOR
        )
        return embed, 0, 0

    start_index = (page - 1) * COMMANDS_PER_PAGE
    end_index = start_index + COMMANDS_PER_PAGE
    paginated_commands = commands_list[start_index:end_index]
    total_pages = (len(commands_list) + COMMANDS_PER_PAGE - 1) // COMMANDS_PER_PAGE

    type_display = SLASH_DISPLAY_NAME if type_commands == "slash" else PREFIX_DISPLAY_NAME
    title = f"{emoji} Module {display_module_name} - {type_display}"
    
    embed = discord.Embed(
        title=title,
        description=f"**Description :** {module_data.get('description', 'Pas de description.')}\n\n",
        color=DEFAULT_COLOR
    )

    if type_commands == "prefix":
        for command in paginated_commands:
            aliases = f" (Alias: {', '.join([f'`+{a}`' for a in command.get('aliases', [])])})" if command.get('aliases') else ""
            embed.add_field(
                name=f"**+{command['name']}** {command.get('usage', '')}",
                value=f"> *{command['description']}*{aliases}",
                inline=False
            )
    else: 
        for command in paginated_commands:
             embed.add_field(
                name=f"**/{command['name']}**",
                value=f"> *{command['description']}*",
                inline=False
            )

    embed.set_footer(text=f"Page {page}/{total_pages} | Sélectionnez un autre module ou type.")
    
    return embed, page, total_pages


class HelpMasterView(discord.ui.View):
    """Vue unique gérant la sélection du module, le type de commande et la pagination."""
    
    def __init__(self, original_interaction: discord.Interaction):
        super().__init__(timeout=180) 
        self.original_interaction = original_interaction
        
        self.module_name: Optional[str] = None
        self.module_data: Optional[Dict[str, Any]] = None
        self.current_page: int = 1
        self.total_pages: int = 1
        self.type_commands: str = 'slash' 

        self.select_menu = self._create_select()
        self.add_item(self.select_menu)
        
        self.prev_button = self._create_button("⬅️ Précédent", "prev_page", self.go_to_previous_page)
        self.next_button = self._create_button("Suivant ➡️", "next_page", self.go_to_next_page)
        self.switch_button = self._create_button("🔄 Afficher Préfixe", "switch_type", self.switch_command_type, style=discord.ButtonStyle.secondary)
        
        self.add_item(self.prev_button)
        self.add_item(self.next_button)
        self.add_item(self.switch_button)
        
        self._set_button_visibility(False)


    def _create_select(self):
        options = []
        for name, data in HELP_DATA['modules'].items(): 
            display_name = name 
            if name == "SanctionsViewer": display_name = "Sanctions (Logs)"
            if name == "Core": display_name = "Core (Admin/Base)"

            options.append(
                discord.SelectOption(
                    label=display_name,
                    description=data.get('description', 'Module sans description.'),
                    emoji=data.get('emoji', '📚'),
                    value=name 
                )
            )
        
        select = discord.ui.Select(
            placeholder="Sélectionnez un module d'aide...",
            options=options,
            custom_id="help_module_select"
        )
        select.callback = self.select_callback
        return select

    def _create_button(self, label: str, custom_id: str, callback: Callable, style=discord.ButtonStyle.primary) -> discord.ui.Button:
        button = discord.ui.Button(label=label, style=style, custom_id=custom_id)
        button.callback = callback
        return button

    def _set_button_visibility(self, visible: bool):
        """Ajuste l'état des boutons au besoin."""
        if not visible:
            # Désactiver et masquer les boutons
            self.prev_button.disabled = True
            self.next_button.disabled = True
            self.switch_button.disabled = True 
        else:
             # Rendre les boutons visibles et ajuster selon l'état
             self._update_buttons()

    def _update_buttons(self):
        """Met à jour l'état (disabled) des boutons de navigation (après sélection/changement de page)."""
        
        # Pagination
        self.prev_button.disabled = self.current_page == 1
        self.next_button.disabled = self.current_page == self.total_pages or self.total_pages == 0
        
        # Type Switch
        # ✅ CORRECTION DU BUG : Réactivation explicite du bouton
        self.switch_button.disabled = False
        new_type = 'prefix' if self.type_commands == 'slash' else 'slash'
        self.switch_button.label = f"🔄 Afficher {new_type.capitalize()}"


    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """S'assure que seul l'utilisateur initial peut interagir."""
        if interaction.user != self.original_interaction.user:
            await interaction.response.send_message("Seul l'utilisateur qui a exécuté la commande peut interagir avec ce menu d'aide.", ephemeral=True)
            return False
        return True

    async def select_callback(self, interaction: discord.Interaction):
        """Gère la sélection d'un module."""
        self.module_name = interaction.data['values'][0]
        self.module_data = HELP_DATA['modules'].get(self.module_name)
        
        if not self.module_data:
            await interaction.response.send_message("❌ Module introuvable.", ephemeral=True)
            return

        self.current_page = 1 
        self.type_commands = 'slash' 
        
        display_name = self.module_name
        if self.module_name == "SanctionsViewer": display_name = "Sanctions (Logs)"
        if self.module_name == "Core": display_name = "Core (Admin/Base)"
        self.select_menu.placeholder = f"Module actuel : {display_name}"
        
        if self.module_name == "Infos Bot":
            await self._render_bot_info(interaction)
        else:
            await self._render_embed(interaction)


    async def go_to_previous_page(self, interaction: discord.Interaction):
        """Passe à la page précédente."""
        self.current_page -= 1
        await self._render_embed(interaction)

    async def go_to_next_page(self, interaction: discord.Interaction):
        """Passe à la page suivante."""
        self.current_page += 1
        await self._render_embed(interaction)

    async def switch_command_type(self, interaction: discord.Interaction):
        """Bascule entre les commandes slash et préfixe."""
        self.type_commands = 'prefix' if self.type_commands == 'slash' else 'slash'
        self.current_page = 1 
        await self._render_embed(interaction)
        
    async def _render_embed(self, interaction: discord.Interaction):
        
        if not self.module_data: return 
        
        embed, self.current_page, self.total_pages = get_help_embed(
            self.module_name, self.module_data, self.current_page, self.type_commands
        )
        
        self._set_button_visibility(True)
        
        await interaction.response.edit_message(embed=embed, view=self)
        
    async def _render_bot_info(self, interaction: discord.Interaction):
        
        bot = interaction.client
        if not hasattr(bot, 'uptime'): bot.uptime = utcnow() 
             
        ping = round(bot.latency * 1000)
        uptime = utcnow() - bot.uptime 
        
        days = uptime.days
        hours, remainder = divmod(uptime.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        uptime_str = f"{days}j {hours}h {minutes}m {seconds}s"
        
        embed = discord.Embed(
            title="🤖 Informations Générales sur le Bot",
            description="Statistiques en temps réel et détails techniques.",
            color=discord.Color.dark_green(),
            timestamp=utcnow()
        )
        
        embed.add_field(name="🌐 Latence (Ping)", value=f"`{ping} ms`", inline=True)
        embed.add_field(name="⌚ En Ligne depuis", value=f"`{uptime_str}`", inline=True)
        embed.add_field(name="💻 Serveurs", value=f"`{len(bot.guilds)}`", inline=True)
        embed.add_field(name="⚙️ Version Discord.py", value=f"`{discord.__version__}`", inline=True)
        embed.add_field(name="🔑 ID du Bot", value=f"`{bot.user.id}`", inline=True)
        embed.add_field(name="👤 Développeur", value=f"**<@1243206708604702791>**", inline=True)
        
        embed.set_thumbnail(url=bot.user.display_avatar.url)
        embed.set_footer(text=f"Module actuel : Infos Bot")
        
        self._set_button_visibility(False)
        
        await interaction.response.edit_message(embed=embed, view=self)


    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        try:
            await self.original_interaction.edit_original_response(view=self)
        except Exception:
            pass 


class CustomHelp(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.bot.uptime = utcnow() 

    # =======================================================
    # 🌟 Commande Slash Principale (/help)
    # =======================================================

    @app_commands.command(name="help", description="Affiche le système d'aide interactif du bot.")
    @app_commands.default_permissions(manage_messages=False) 
    async def help_slash(self, interaction: discord.Interaction):
        
        embed = discord.Embed(
            title="📖 Guide d'Aide du Bot",
            description=HELP_DATA['description'],
            color=DEFAULT_COLOR
        )
        
        help_view = HelpMasterView(interaction)
        
        await interaction.response.send_message(embed=embed, view=help_view, ephemeral=False) 

    # =======================================================
    # 🏷️ Commandes Préfixes
    # =======================================================
    
    # 1. Commande +bot-info
    @commands.command(name="bot-info", aliases=["info"], description="Affiche les statistiques et le statut du bot.")
    async def display_bot_info_prefix(self, ctx: commands.Context): 
        
        bot = self.bot
        if not hasattr(bot, 'uptime'): bot.uptime = utcnow()
             
        ping = round(bot.latency * 1000)
        uptime = utcnow() - bot.uptime 
        
        days = uptime.days
        hours, remainder = divmod(uptime.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        uptime_str = f"{days}j {hours}h {minutes}m {seconds}s"
        
        embed = discord.Embed(
            title="🤖 Informations Générales sur le Bot (Attention, certaines commandes / n'existent pas encore)",
            description="Statistiques en temps réel et détails techniques.",
            color=discord.Color.dark_green(),
            timestamp=utcnow()
        )
        
        embed.add_field(name="🌐 Latence (Ping)", value=f"`{ping} ms`", inline=True)
        embed.add_field(name="⌚ En Ligne depuis", value=f"`{uptime_str}`", inline=True)
        embed.add_field(name="💻 Serveurs", value=f"`{len(bot.guilds)}`", inline=True)
        embed.add_field(name="⚙️ Version Discord.py", value=f"`{discord.__version__}`", inline=True)
        embed.add_field(name="🔑 ID du Bot", value=f"`{bot.user.id}`", inline=True)
        embed.add_field(name="👤 Développeur", value=f"**<@1243206708604702791>**", inline=True)
        
        embed.set_thumbnail(url=bot.user.display_avatar.url)
        
        await ctx.send(embed=embed)
        
    # 2. Commande +help (Redirection)
    @commands.command(name="help")
    async def help_prefix(self, ctx: commands.Context, *, command_or_module: str = None):
        if command_or_module:
            await ctx.send(f"Pour une aide détaillée sur `{command_or_module}`, veuillez utiliser la **commande slash `/help`** et naviguer dans le menu interactif.", delete_after=15)
        else:
            module_names = []
            for name, data in HELP_DATA['modules'].items():
                display_name = name
                if name == "SanctionsViewer": display_name = "Sanctions (Logs)"
                if name == "Core": display_name = "Core (Admin/Base)"

                module_names.append(f"{data['emoji']} **{display_name}**")
            
            embed = discord.Embed(
                title="📖 Aide rapide - Modules",
                description=f"Utilisez la **commande slash `/help`** pour le menu interactif !\n## Modules disponibles :\n" + "\n".join(module_names),
                color=DEFAULT_COLOR
            )
            embed.set_footer(text="Ex: /help pour le menu complet.")
            await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(CustomHelp(bot))