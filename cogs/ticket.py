# cogs/ticket.py

import discord
from discord.ext import commands
from discord.ui import Button, View, Modal, TextInput, Select
from discord.app_commands import describe
import json
from typing import TYPE_CHECKING, List, Dict, Any, Optional

if TYPE_CHECKING:
    from .core import Core 

class TicketCloseModal(Modal, title="Fermer le ticket"):
    def __init__(self, bot: commands.Bot):
        super().__init__(custom_id="ticket_close_modal")
        self.bot = bot
        # Le Cog est récupéré ici car il est garanti d'être présent lorsque le Modal est envoyé
        self.ticket_cog: 'Ticket' = self.bot.get_cog('Ticket')

    raison = TextInput(
        label="Raison de la fermeture",
        style=discord.TextStyle.short,
        placeholder="Problème résolu, spam, etc.",
        required=False,
        max_length=100
    )

    async def on_submit(self, interaction: discord.Interaction):
        # Utilise la logique du Cog pour la fermeture
        if self.ticket_cog:
            await self.ticket_cog.handle_close_ticket_submission(interaction, self.raison.value)
        else:
            await interaction.response.send_message("Erreur interne: Cog Ticket non trouvé.", ephemeral=True)

class TicketSelect(Select):
    def __init__(self, category_id: int, options_json: str, roles_visibles_ids: list):
        # Custom ID est la clé pour la persistance dans le message
        super().__init__(placeholder="Choisissez la raison de votre ticket...", custom_id="ticket_select_menu") 
        self.category_id = category_id
        self.roles_visibles_ids = roles_visibles_ids
        self.options_data: List[Dict[str, Any]] = []

        if options_json:
            try:
                self.options_data = json.loads(options_json)
            except json.JSONDecodeError as e:
                print(f"Erreur de décodage JSON dans TicketSelect: {e}")

        for item in self.options_data:
            emoji_value = item.get('emoji', None)
            label = item.get('label', 'Sans label')
            description = item.get('description', None)
            
            emoji = None
            if emoji_value:
                if emoji_value.startswith('<') and emoji_value.endswith('>'):
                    try:
                        emoji = discord.PartialEmoji.from_str(emoji_value)
                    except Exception:
                        emoji = None 
                else:
                    emoji = emoji_value

            self.add_option(label=label, description=description, emoji=emoji, value=label)

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        user = interaction.user
        guild = interaction.guild
        selected_option_label = self.values[0]
        # Le cog est récupéré via le bot pour la méthode persistante
        ticket_cog: 'Ticket' = interaction.client.get_cog('Ticket') 
        
        if not ticket_cog:
            await interaction.followup.send("Erreur interne: Cog non trouvé.", ephemeral=True)
            return

        selected_option_data = next((item for item in self.options_data if item['label'] == selected_option_label), None)

        if not selected_option_data:
            await interaction.followup.send("Une erreur est survenue lors de la sélection de votre option. Données introuvables.", ephemeral=True)
            return

        await ticket_cog.create_ticket_logic(
            interaction=interaction,
            user=user,
            guild=guild,
            category_id=self.category_id,
            roles_visibles_ids=selected_option_data.get('roles_visibles_ids', self.roles_visibles_ids),
            roles_ping_ids=selected_option_data.get('roles_ping_ids', []),
            ticket_title=selected_option_label,
            is_modal=False
        )


class TicketCreationModal(Modal, title="Ouvrir un ticket"):
    def __init__(self, category_id: int, roles_ping_ids: str, roles_visibles_ids: list, ticket_cog: 'Ticket'):
        super().__init__(custom_id="ticket_creation_modal")
        self.category_id = category_id
        self.roles_ping_ids = roles_ping_ids
        self.roles_visibles_ids = roles_visibles_ids
        self.ticket_cog = ticket_cog
        self.ticket_title = TextInput(
            label="Titre du ticket (raison d'ouverture)",
            placeholder="Décrivez brièvement la raison de votre ticket.",
            required=True,
            max_length=50
        )
        self.add_item(self.ticket_title)
        
    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        
        await self.ticket_cog.create_ticket_logic(
            interaction=interaction,
            user=interaction.user,
            guild=interaction.guild,
            category_id=self.category_id,
            roles_visibles_ids=self.roles_visibles_ids,
            roles_ping_ids=self.roles_ping_ids.split(','),
            ticket_title=self.ticket_title.value,
            is_modal=True
        )


class OpenTicketButton(Button):
    def __init__(self, category_id: int, roles_ping_ids: str, roles_visibles_ids: list, ticket_cog: 'Ticket'):
        super().__init__(label="Ouvrir un Ticket", style=discord.ButtonStyle.secondary, emoji="📩", custom_id="open_ticket_button")
        self.category_id = category_id
        self.roles_ping_ids = roles_ping_ids
        self.roles_visibles_ids = roles_visibles_ids
        self.ticket_cog = ticket_cog

    async def callback(self, interaction: discord.Interaction):
        modal = TicketCreationModal(
            category_id=self.category_id,
            roles_ping_ids=self.roles_ping_ids,
            roles_visibles_ids=self.roles_visibles_ids,
            # Le Cog est accessible par le bouton
            ticket_cog=self.ticket_cog
        )
        await interaction.response.send_modal(modal)


class TicketView(View):
    def __init__(self, category_id: int, roles_ping_ids: str, mode: str, roles_visibles_ids: list, selector_content: str = None):
        # timeout=None est ESSENTIEL pour la persistance
        super().__init__(timeout=None) 
        self.category_id = category_id
        self.roles_ping_ids = roles_ping_ids
        self.roles_visibles_ids = roles_visibles_ids
        self.mode = mode
        self.selector_content = selector_content
        # Initialisé à None, sera rempli lors de l'appel depuis /ticket-setup ou lors de l'interaction persistante
        self.cog: Optional['Ticket'] = None 
        
        # Le Cog n'est pas disponible dans __init__ lors de la persistance (bot.add_view)
        # Il sera disponible via interaction.client dans les callbacks des items,
        # ou assigné manuellement dans create_instance lors de la création initiale.
        
        # Ajoute les composants DÈS L'INITIALISATION
        if mode == 'button':
            # Note: Le cog passé ici peut être None lors de la persistance, il sera rempli plus tard.
            # Le bouton le récupérera via interaction.client.get_cog('Ticket') dans son callback.
            self.add_item(OpenTicketButton(category_id, roles_ping_ids, roles_visibles_ids, self.cog))
        elif mode == 'selector':
            self.add_item(TicketSelect(category_id, selector_content, roles_visibles_ids))

    async def on_error(self, interaction: discord.Interaction, error: Exception, item: discord.ui.Item):
        print(f"Erreur dans TicketView: {error}")
        
    @classmethod
    async def create_instance(cls, bot: commands.Bot, category_id: int, roles_ping_ids: str, mode: str, roles_visibles_ids: list, selector_content: str = None):
        instance = cls(category_id, roles_ping_ids, mode, roles_visibles_ids, selector_content)
        ticket_cog = bot.get_cog('Ticket')
        
        # Si le Cog est trouvé (ce qui est le cas lors de /ticket-setup), 
        # on l'assigne manuellement aux vues et aux items pour la création initiale.
        if ticket_cog: 
            instance.cog = ticket_cog
            # On met à jour le cog dans les items si le mode est 'button'
            if mode == 'button':
                for item in instance.children:
                    if isinstance(item, OpenTicketButton):
                        item.ticket_cog = ticket_cog
        
        return instance

# --- Le Cog ---

class Ticket(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.button_handlers = {
            "ticket_close_button": self.handle_close_ticket_button,
            "ticket_claim": self.handle_claim_ticket,
            "ticket_save_and_delete": self.handle_save_and_delete_ticket,
            "ticket_reopen": self.handle_reopen_ticket,
        }

    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    # Exposer les classes pour Core.py
    TicketView = TicketView
    TicketCloseModal = TicketCloseModal
    
    # AJOUTÉ : Méthode pour recharger les vues des panneaux de ticket au redémarrage
    async def load_persistent_views(self):
        core = self.get_core()
        if not core: return

        panels = core.bot_data.get("ticket_panels", [])
        
        for data in panels:
            if not data.get("message_id") or not data.get("category_id"):
                continue

            try:
                # 1. Reconstruit la vue avec toutes ses données. 
                # L'ajout des items se fait dans __init__.
                view = await self.TicketView.create_instance(
                    bot=self.bot,
                    category_id=data["category_id"],
                    roles_ping_ids=data["roles_ping_ids"],
                    mode=data["mode"],
                    roles_visibles_ids=data["roles_visibles_ids"],
                    selector_content=data.get("selector_content")
                )
                
                # 2. Enregistre la vue auprès du bot pour qu'elle réagisse aux interactions du message
                # Si le bot n'est pas prêt, cela peut échouer, mais généralement on appelle ceci dans on_ready
                self.bot.add_view(view, message_id=data["message_id"]) 
                
            except Exception as e:
                print(f"Erreur lors du chargement d'un panneau de ticket persistant (Message ID: {data.get('message_id')}) : {e}")


    # --- Logique Interne (inchangée) ---

    async def create_ticket_logic(self, interaction: discord.Interaction, user: discord.Member, guild: discord.Guild, category_id: int, roles_visibles_ids: List[int], roles_ping_ids: List[str], ticket_title: str, is_modal: bool):
        # ... (Logique inchangée) ...
        core = self.get_core()
        
        for channel in guild.channels:
            if isinstance(channel, discord.TextChannel) and channel.topic and f"ticket-{user.id}" in channel.topic:
                await interaction.followup.send(f"Vous avez déjà un ticket ouvert dans {channel.mention}.", ephemeral=True)
                return

        overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            user: discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)
        }

        roles_ping_int_ids = [int(r) for r in roles_ping_ids if str(r).isdigit()]
        roles_visibles_int_ids = [int(r) for r in roles_visibles_ids if str(r).isdigit()]

        for role_id in roles_visibles_int_ids:
            role = guild.get_role(role_id)
            if role:
                overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, attach_files=True)

        category = discord.utils.get(guild.categories, id=category_id)
        if not category:
            await interaction.followup.send("La catégorie de tickets n'a pas été trouvée. Veuillez vérifier la configuration.", ephemeral=True)
            return

        ticket_channel = await category.create_text_channel(
            name=f"ticket-{user.name}",
            topic=f"Ticket de {user.name} (ID: {user.id}) | Raison: {ticket_title}",
            overwrites=overwrites
        )

        ticket_embed = discord.Embed(
            title=ticket_title,
            description=f"Ticket de {user.mention}",
            color=discord.Color.blue()
        )
        ticket_embed.add_field(
            name="Problème",
            value="Veuillez décrire votre problème en détail.\n\nUn membre du staff vous aidera bientôt.",
            inline=False
        )

        ticket_manage_view = View()
        ticket_manage_view.add_item(Button(label="Fermer le Ticket", style=discord.ButtonStyle.red, custom_id="ticket_close_button"))
        ticket_manage_view.add_item(Button(label="Claim", style=discord.ButtonStyle.green, custom_id="ticket_claim"))

        role_mentions = " ".join([f"<@&{r}>" for r in roles_ping_int_ids])
        await ticket_channel.send(content=f"{role_mentions} {user.mention}", embed=ticket_embed, view=ticket_manage_view)
        await interaction.followup.send(f"Votre ticket a été créé dans {ticket_channel.mention}.", ephemeral=True)

    async def handle_close_ticket_button(self, interaction: discord.Interaction):
        # ... (Logique inchangée) ...
        """Affiche la modale de fermeture de ticket."""
        if not interaction.channel.name.startswith(("ticket-", "closed-")):
            await interaction.response.send_message("Ce bouton ne peut être utilisé que dans un ticket.", ephemeral=True)
            return

        modal = TicketCloseModal(self.bot)
        await interaction.response.send_modal(modal)

    # --- Gestionnaires d'Interaction (inchangés) ---

    async def handle_close_ticket_submission(self, interaction: discord.Interaction, raison: Optional[str]):
        # ... (Logique inchangée) ...
        channel = interaction.channel
        raison = raison or "Aucune raison spécifiée."
        if not channel.name.startswith("ticket-"):
            await interaction.response.send_message("Ce salon n'est pas un ticket.", ephemeral=True)
            return
            
        await interaction.response.defer()
        
        try:
            # Tente de retrouver le créateur
            topic = str(channel.topic)
            ticket_creator_id_str = topic.split('(ID: ')[1].split(')')[0]
            ticket_creator = interaction.guild.get_member(int(ticket_creator_id_str))
        except (IndexError, ValueError, AttributeError):
            ticket_creator = None
            
        # Renomme le salon
        await channel.edit(name=f"closed-{channel.name}")
        
        # Ajuste la permission
        if ticket_creator:
            await channel.set_permissions(ticket_creator, view_channel=False)
            
        embed = discord.Embed(
            title="Ticket fermé",
            description=f"Le ticket a été fermé par {interaction.user.mention}.",
            color=discord.Color.red()
        )
        embed.add_field(name="Raison", value=raison, inline=False)
        
        # Ajout des boutons de gestion post-fermeture
        view = View()
        view.add_item(Button(label="Sauvegarder et Supprimer", style=discord.ButtonStyle.blurple, custom_id="ticket_save_and_delete"))
        view.add_item(Button(label="Réouvrir le Ticket", style=discord.ButtonStyle.green, custom_id="ticket_reopen"))
        
        await interaction.followup.send(embed=embed, view=view)

    async def handle_claim_ticket(self, interaction: discord.Interaction):
        # ... (Logique inchangée) ...
        channel: discord.TextChannel = interaction.channel
        if not channel.name.startswith("ticket-"):
            await interaction.response.send_message("Ce bouton ne peut être utilisé que dans un ticket.", ephemeral=True)
            return
        if channel.topic and "Pris en charge" in channel.topic:
            await interaction.response.send_message("Ce ticket a déjà été réclamé.", ephemeral=True)
            return
        
        new_topic = str(channel.topic) + f" | Pris en charge par {interaction.user.name}"
        await channel.edit(topic=new_topic)
        await interaction.response.send_message(f"Le ticket a été réclamé par {interaction.user.mention}.", ephemeral=False)

    async def handle_reopen_ticket(self, interaction: discord.Interaction):
        # ... (Logique inchangée) ...
        channel: discord.TextChannel = interaction.channel
        if not channel.name.startswith("closed-"):
            await interaction.response.send_message("Ce ticket n'est pas fermé.", ephemeral=True)
            return
            
        await interaction.response.defer()

        try:
            # Tente de retrouver l'ID du créateur dans le topic
            topic = str(channel.topic)
            ticket_creator_id_str = topic.split('(ID: ')[1].split(')')[0]
            ticket_creator = interaction.guild.get_member(int(ticket_creator_id_str))
        except (IndexError, ValueError, AttributeError):
            ticket_creator = None

        await channel.edit(name=channel.name.replace("closed-", "ticket-"))
        
        if ticket_creator:
            await channel.set_permissions(ticket_creator, view_channel=True, send_messages=True, attach_files=True)
            await interaction.followup.send(f"Le ticket a été réouvert par {interaction.user.mention} pour {ticket_creator.mention}.", ephemeral=False)
        else:
            await interaction.followup.send(f"Le ticket a été réouvert par {interaction.user.mention}. Impossible de retrouver le créateur pour ajuster les permissions.", ephemeral=False)


    async def handle_save_and_delete_ticket(self, interaction: discord.Interaction):
        # La logique de sauvegarde du ticket est intacte et correcte.
        core = self.get_core()
        await interaction.response.defer()
        channel: discord.TextChannel = interaction.channel
        guild_id = str(interaction.guild.id)
        
        log_channel_id = core.bot_data.get("ticket_logs", {}).get(guild_id)
        log_channel = self.bot.get_channel(int(log_channel_id)) if log_channel_id and log_channel_id.isdigit() else None

        if not log_channel:
            await interaction.followup.send("Le salon de logs n'a pas été défini. Le ticket va être supprimé sans être sauvegardé.", ephemeral=True)
            await channel.delete()
            return
        
        log_messages = []
        async for message in channel.history(limit=None, oldest_first=True):
            attachment_info = ", ".join([att.url for att in message.attachments])
            # La ligne suivante gère le formatage des logs
            log_messages.append(f"[{message.created_at.strftime('%Y-%m-%d %H:%M:%S')}] {message.author.name} (ID: {message.author.id}): {message.content} {f'[Attachments: {attachment_info}]' if attachment_info else ''}")
        
        log_content = "\n".join(log_messages)
        
        if hasattr(core, 'chunk_text'): # Si la méthode existe dans Core
            chunks = core.chunk_text(log_content)
        else:
            # Découpage par défaut pour éviter le dépassement de la limite de caractères de Discord
            chunks = [log_content[i:i + 1950] for i in range(0, len(log_content), 1950)]
        
        # Extraction d'information pour le log
        topic_info = str(channel.topic).split('(ID: ')[0].strip() if channel.topic else channel.name
        
        await log_channel.send(f"**Logs pour le ticket de {topic_info}** (Fermé par : {interaction.user.mention})")
        
        # Envoi des morceaux de log
        for chunk in chunks:
            await log_channel.send(f"```\n{chunk}\n```")
        
        await interaction.followup.send("Logs sauvegardés. Suppression du ticket en cours...", ephemeral=True)
        await channel.delete()

    # --- Commandes Slash ---

    @discord.app_commands.command(name="ticket-setup", description="Crée un panneau de ticket personnalisable.")
    @discord.app_commands.describe(
        salon_panel="Le salon où le panneau de ticket sera envoyé.",
        category_tickets="La catégorie où les tickets seront créés.",
        titre="Le titre de l'embed du panneau.",
        description_embed="La description de l'embed du panneau.",
        mode="Le mode d'ouverture (button ou selector).",
        roles_ping_ids="Les IDs des rôles à ping lors de l'ouverture (séparés par des virgules).",
        selecteur_contenu_json="Le contenu JSON pour le sélecteur (si mode=selector).",
        roles_visibles="Les IDs des rôles qui peuvent voir et interagir avec le ticket (séparés par des virgules).",
        image_url="L'URL d'une image à ajouter à l'embed.",
        couleur_hex="La couleur de l'embed en hexadécimal (ex: #FF0000).",
        profil_nom="Le nom d'un profil de webhook personnalisé (facultatif)."
    )
    @discord.app_commands.choices(
        mode=[
            discord.app_commands.Choice(name="Bouton Simple", value="button"),
            discord.app_commands.Choice(name="Menu de Sélection", value="selector"),
        ]
    )
    @discord.app_commands.default_permissions(manage_channels=True)
    async def ticket_setup_slash(
        self,
        interaction: discord.Interaction,
        salon_panel: discord.TextChannel,
        category_tickets: discord.CategoryChannel,
        titre: str,
        description_embed: str,
        mode: str,
        roles_ping_ids: str = None,
        selecteur_contenu_json: str = None,
        roles_visibles: str = None,
        image_url: str = None,
        couleur_hex: str = None,
        profil_nom: str = None
    ):
        core = self.get_core()
        if not core:
            await interaction.response.send_message("Erreur interne: Cog Core non trouvé.", ephemeral=True)
            return
            
        await interaction.response.defer(ephemeral=True)
        
        try:
            if mode == 'selector' and not selecteur_contenu_json:
                await interaction.followup.send("Vous devez fournir le contenu JSON pour le mode 'sélecteur'.", ephemeral=True)
                return
            
            color = None
            if couleur_hex:
                couleur_hex = couleur_hex.lstrip('#')
                if len(couleur_hex) == 6:
                    color = discord.Color(int(couleur_hex, 16))
                else:
                    await interaction.followup.send("La couleur hexadécimale est invalide. Utilisez le format #RRGGBB.", ephemeral=True)
                    return
                    
            embed = discord.Embed(title=titre, description=description_embed, color=color or discord.Color.default())
            if image_url:
                embed.set_image(url=image_url)
                
            roles_visibles_ids = [int(r) for r in roles_visibles.split(',') if r.isdigit()] if roles_visibles else []
            
            webhook_info = core.webhooks_perso.get(profil_nom)
            
            # Utilise la méthode de classe pour créer l'instance avec le cog, les items sont ajoutés dans __init__
            view = await self.TicketView.create_instance(
                self.bot, 
                category_tickets.id, 
                roles_ping_ids or "", 
                mode, 
                roles_visibles_ids, 
                selecteur_contenu_json
            )
            
            message = None
            if webhook_info and webhook_info.get("webhook") and webhook_info["webhook"].channel_id == salon_panel.id:
                webhook = webhook_info["webhook"]
                message = await webhook.send(embed=embed, username=profil_nom, avatar_url=webhook_info["avatar_url"], view=view, wait=True)
            else:
                message = await salon_panel.send(embed=embed, view=view)
                
                if profil_nom and not webhook_info:
                    await interaction.followup.send(f"Le profil `{profil_nom}` n'a pas été trouvé. Le panneau de ticket a été envoyé avec le profil par défaut.", ephemeral=True)
                elif profil_nom and webhook_info and webhook_info["webhook"].channel_id != salon_panel.id:
                    await interaction.followup.send(f"Le profil `{profil_nom}` a été créé dans un autre salon. Le panneau de ticket a été envoyé avec le profil par défaut.", ephemeral=True)
            
            # Stockage du message_id pour la persistance
            panel_data = {
                "channel_id": salon_panel.id,
                "message_id": message.id, 
                "category_id": category_tickets.id,
                "roles_ping_ids": roles_ping_ids or "",
                "mode": mode,
                "roles_visibles_ids": roles_visibles_ids,
                "selector_content": selecteur_contenu_json
            }
            # Initialise la liste si elle n'existe pas
            if "ticket_panels" not in core.bot_data:
                core.bot_data["ticket_panels"] = []
            
            core.bot_data["ticket_panels"].append(panel_data)
            await core.save_data()
            
            await interaction.followup.send(f"Le panneau de ticket a été envoyé dans {salon_panel.mention}.", ephemeral=True)
        
        except Exception as e:
            await interaction.followup.send(f"Une erreur s'est produite : {e}", ephemeral=True)

    @discord.app_commands.command(name="set-ticket-log-channel", description="Définit le salon où les logs de tickets seront envoyés.")
    @describe(channel="Le salon de logs des tickets.")
    @discord.app_commands.default_permissions(manage_channels=True)
    async def set_ticket_log_channel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        core = self.get_core()
        # Initialise le dict si il n'existe pas
        if "ticket_logs" not in core.bot_data:
            core.bot_data["ticket_logs"] = {}
        core.bot_data["ticket_logs"][str(interaction.guild.id)] = str(channel.id)
        await core.save_data()
        await interaction.response.send_message(f"Le salon de logs des tickets a été défini sur {channel.mention}.", ephemeral=True)

    @discord.app_commands.command(name="delete-ticket", description="Supprime un ticket (action immédiate).")
    @discord.app_commands.default_permissions(manage_channels=True)
    async def delete_ticket_slash(self, interaction: discord.Interaction):
        channel = interaction.channel
        if not channel.name.startswith("ticket-") and not channel.name.startswith("closed-"):
            await interaction.response.send_message("Cette commande ne peut être utilisée que dans un ticket.", ephemeral=True)
            return
        await interaction.response.send_message("Suppression du ticket...", ephemeral=True)
        await channel.delete()

async def setup(bot):
    cog = Ticket(bot)
    await bot.add_cog(cog)
    # AJOUTÉ: Tente de charger les vues persistantes après l'ajout du cog
    # Cela suppose que 'load_persistent_views' est appelé dans on_ready ou similaire dans votre architecture Core
    # Si le bot est déjà prêt, il faudra un mécanisme pour appeler cette fonction.
    # Pour la structure classique, on l'ajoute dans le Cog et on s'assure qu'elle est appelée après on_ready.
    # Dans ce setup, on ne peut pas garantir que le bot est prêt, donc il est préférable de l'appeler dans on_ready du bot.
    # Si le Core gère cela, c'est bon. On laisse la fonction dans le Cog.