import discord
from discord.ext import commands
from discord.ui import Button, View 
from discord.app_commands import describe
import json
import asyncio
from typing import TYPE_CHECKING, List, Optional

if TYPE_CHECKING:
    from .core import Core 

class RoleButtonView(View):
    def __init__(self, role_id: int):
        super().__init__(timeout=None)
        self.role_id = role_id

    @discord.ui.button(label="Obtenir le Rôle", style=discord.ButtonStyle.primary, custom_id="role_button")
    async def role_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        role = interaction.guild.get_role(self.role_id)
        if not role:
            await interaction.response.send_message("Le rôle n'a pas été trouvé.", ephemeral=True)
            return

        if role in interaction.user.roles:
            await interaction.user.remove_roles(role)
            await interaction.response.send_message(f"Le rôle **{role.name}** vous a été retiré.", ephemeral=True)
        else:
            await interaction.user.add_roles(role)
            await interaction.response.send_message(f"Le rôle **{role.name}** vous a été donné.", ephemeral=True)

class Fun(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    # Exposer la classe pour Core.py
    RoleButtonView = RoleButtonView

    # --- Webhooks ---

    @discord.app_commands.command(name="creer-profil-webhook", description="Crée un profil de message personnalisé via un webhook.")
    @discord.app_commands.describe(
        nom_profil="Le nom du profil à créer.",
        salon="Le salon où le webhook sera créé.",
        avatar_url="URL de l'avatar du profil (facultatif)."
    )
    async def creer_profil_webhook_slash(self, interaction: discord.Interaction, nom_profil: str, salon: discord.TextChannel, avatar_url: str = None):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)
        if nom_profil in core.webhooks_perso:
            await interaction.followup.send(f"Un profil nommé `{nom_profil}` existe déjà.", ephemeral=True)
            return
        try:
            webhook = await salon.create_webhook(name=nom_profil)
            core.webhooks_perso[nom_profil] = {"webhook": webhook, "avatar_url": avatar_url, "channel_id": salon.id}
            await core.save_data()
            await interaction.followup.send(f"Le profil `{nom_profil}` a été créé avec succès dans le salon {salon.mention}.", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("Je n'ai pas la permission de créer de webhooks dans ce salon.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Une erreur est survenue lors de la création du webhook : {e}", ephemeral=True)

    async def autocomplete_profils(self, interaction: discord.Interaction, current: str) -> List[discord.app_commands.Choice]:
        core = self.get_core()
        return [
            discord.app_commands.Choice(name=profil_name, value=profil_name)
            for profil_name in core.webhooks_perso.keys()
            if current.lower() in profil_name.lower()
        ]

    @discord.app_commands.command(name="envoyer-message-profil", description="Envoie un message en utilisant un profil personnalisé.")
    @discord.app_commands.describe(
        nom_profil="Le nom du profil à utiliser (choisissez dans la liste).",
        salon_cible="Le salon où le message sera envoyé.",
        message="Le contenu du message."
    )
    @discord.app_commands.autocomplete(nom_profil=autocomplete_profils)
    async def envoyer_message_profil_slash(self, interaction: discord.Interaction, nom_profil: str, salon_cible: discord.TextChannel, message: str):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)
        if nom_profil not in core.webhooks_perso:
            await interaction.followup.send(f"Le profil `{nom_profil}` n'existe pas.", ephemeral=True)
            return
            
        webhook_info = core.webhooks_perso[nom_profil]
        webhook: discord.Webhook = webhook_info["webhook"]
        avatar_url = webhook_info["avatar_url"]
        
        if avatar_url is None:
            avatar_url = self.bot.user.avatar.url if self.bot.user.avatar else None

        try:
            if webhook.channel_id != salon_cible.id:
                # Si le webhook est dans un autre salon, vérifie si un webhook portant le même nom existe dans le salon cible
                webhooks = await salon_cible.webhooks()
                webhook_found = discord.utils.get(webhooks, name=nom_profil)
                
                if webhook_found:
                    webhook = webhook_found
                else:
                    await interaction.followup.send(f"Le profil `{nom_profil}` ne peut pas être utilisé dans ce salon car il a été créé dans <#{webhook.channel_id}>.", ephemeral=True)
                    return
                    
            await webhook.send(
                message,
                username=nom_profil,
                avatar_url=avatar_url,
            )
            await interaction.followup.send("Message envoyé avec succès !", ephemeral=True)
        except discord.NotFound:
            del core.webhooks_perso[nom_profil]
            await core.save_data()
            await interaction.followup.send(f"Le webhook pour le profil `{nom_profil}` n'existe plus.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Une erreur est survenue lors de l'envoi du message : {e}", ephemeral=True)

    @discord.app_commands.command(name="supprimer-profil-webhook", description="Supprime un profil de message webhook.")
    @discord.app_commands.describe(nom_profil="Le nom du profil à supprimer.")
    @discord.app_commands.autocomplete(nom_profil=autocomplete_profils)
    async def supprimer_profil_webhook_slash(self, interaction: discord.Interaction, nom_profil: str):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)
        if nom_profil not in core.webhooks_perso:
            await interaction.followup.send(f"Le profil `{nom_profil}` n'existe pas.", ephemeral=True)
            return
            
        webhook_info = core.webhooks_perso[nom_profil]
        webhook: discord.Webhook = webhook_info["webhook"]
        
        try:
            await webhook.delete()
            del core.webhooks_perso[nom_profil]
            await core.save_data()
            await interaction.followup.send(f"Le profil `{nom_profil}` a été supprimé avec succès.", ephemeral=True)
        except discord.NotFound:
            del core.webhooks_perso[nom_profil]
            await core.save_data()
            await interaction.followup.send(f"Le webhook pour le profil `{nom_profil}` n'existait plus sur Discord. Il a été retiré de la liste.", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("Je n'ai pas la permission de supprimer ce webhook.", ephemeral=True)
        except Exception as e:
            await interaction.response.send_message(f"Une erreur est survenue lors de la suppression du webhook : {e}", ephemeral=True)

    # --- Rainbow Role ---

    @discord.app_commands.command(name="creer-rainbow-role", description="Applique un effet arc-en-ciel à un rôle existant.")
    @discord.app_commands.describe(role="Le rôle à qui appliquer l'effet arc-en-ciel.")
    @discord.app_commands.default_permissions(manage_roles=True)
    async def create_rainbow_role_slash(self, interaction: discord.Interaction, role: discord.Role):
        core = self.get_core()
        guild_id = interaction.guild.id
        await interaction.response.defer(ephemeral=True)

        if role.id == interaction.guild.me.top_role.id:
            await interaction.followup.send("Je ne peux pas m'appliquer l'effet arc-en-ciel à moi-même.", ephemeral=True)
            return
        if guild_id in core.rainbow_roles:
            await interaction.followup.send("Un effet arc-en-ciel est déjà actif sur un rôle. Utilisez `/arreter-rainbow-role` pour l'arrêter.", ephemeral=True)
            return
        if role.position >= interaction.guild.me.top_role.position:
            await interaction.followup.send(f"Je ne peux pas modifier le rôle **{role.name}** car il est au-dessus de mon rôle dans la hiérarchie.", ephemeral=True)
            return
        try:
            core.rainbow_roles[guild_id] = {"role": role, "role_id": role.id, "current_hue": 0.0}
            if not core.change_role_color.is_running():
                core.change_role_color.start()
            await core.save_data()
            await interaction.followup.send(f"Le rôle **{role.name}** a désormais un cycle de couleurs arc-en-ciel ! 🌈", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("Je n'ai pas la permission de gérer les rôles.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Une erreur s'est produite : {e}", ephemeral=True)

    @discord.app_commands.command(name="arreter-rainbow-role", description="Arrête le cycle de couleurs et retire l'effet du rôle.")
    @discord.app_commands.default_permissions(manage_roles=True)
    async def stop_rainbow_role_slash(self, interaction: discord.Interaction):
        core = self.get_core()
        guild_id = interaction.guild.id
        if guild_id not in core.rainbow_roles:
            await interaction.response.send_message("Il n'y a pas de rôle arc-en-ciel actif sur ce serveur.", ephemeral=True)
            return
        del core.rainbow_roles[guild_id]
        if not core.rainbow_roles:
            core.change_role_color.stop()
        await core.save_data()
        await interaction.response.send_message("L'effet arc-en-ciel a été retiré du rôle et le cycle de couleurs a été arrêté.", ephemeral=True)

    # --- Auto-Rôle Réaction ---

    @discord.app_commands.command(name="setup-reaction-role", description="Configure un panneau d'autorôle basé sur les réactions.")
    @describe(
        message_text="Le texte du panneau d'autorôle.",
        roles_json="Une chaîne JSON qui définit les emojis et les rôles (ex: [{'emoji':'🎉','role_id':123456789012345678}])"
    )
    # AJOUT DE LA SÉCURITÉ ADMIN
    @discord.app_commands.default_permissions(administrator=True) 
    async def setup_reaction_role_slash(self, interaction: discord.Interaction, message_text: str, roles_json: str):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)

        try:
            roles_data = json.loads(roles_json)
            core.EMOJI_TO_ROLE.clear()

            embed = discord.Embed(
                title="Système d'Auto-Rôle",
                description=message_text,
                color=discord.Color.blue()
            )
            
            reaction_text = ""
            for item in roles_data:
                emoji = item.get('emoji')
                role_id = item.get('role_id')
                
                role = interaction.guild.get_role(role_id)
                if not role:
                    await interaction.followup.send(f"Le rôle avec l'ID {role_id} n'a pas été trouvé.", ephemeral=True)
                    return
                
                core.EMOJI_TO_ROLE[emoji] = role_id
                reaction_text += f"{emoji}: **{role.name}**\n"
            
            embed.add_field(name="Rôles Disponibles", value=reaction_text)

            message = await interaction.channel.send(embed=embed)
            for emoji in core.EMOJI_TO_ROLE.keys():
                await message.add_reaction(emoji)
            
            core.REACTION_MESSAGE_ID = message.id
            await core.save_data()
            await interaction.followup.send("Le panneau d'autorôle a été configuré avec succès !", ephemeral=True)

        except json.JSONDecodeError:
            await interaction.followup.send("Format JSON invalide. Veuillez vérifier la syntaxe.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Une erreur est survenue : {e}", ephemeral=True)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        core = self.get_core()
        if payload.message_id != core.REACTION_MESSAGE_ID or payload.member is None or payload.member.bot:
            return

        guild = self.bot.get_guild(payload.guild_id)
        if guild is None:
            return
            
        role_id = core.EMOJI_TO_ROLE.get(str(payload.emoji))
        if role_id:
            member = guild.get_member(payload.user_id)
            role = guild.get_role(role_id)
            if member and role:
                try:
                    await member.add_roles(role)
                except discord.Forbidden:
                    pass 

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        core = self.get_core()
        if payload.message_id != core.REACTION_MESSAGE_ID:
            return
        
        guild = self.bot.get_guild(payload.guild_id)
        if guild is None:
            return
            
        role_id = core.EMOJI_TO_ROLE.get(str(payload.emoji))
        if role_id:
            # fetch_member est nécessaire car l'événement raw_reaction_remove ne donne pas l'objet membre
            member = guild.get_member(payload.user_id) or await guild.fetch_member(payload.user_id)
            role = guild.get_role(role_id)
            if member and role:
                try:
                    await member.remove_roles(role)
                except discord.Forbidden:
                    pass 

    # --- Auto-Rôle Bouton ---

    @discord.app_commands.command(name="role-button", description="Crée un panneau pour obtenir un rôle via un bouton.")
    @describe(
        salon="Le salon où le panneau sera envoyé.",
        titre="Le titre de l'embed du panneau de rôles.",
        description_message="Le contenu du message.",
        role="Le rôle à donner/retirer.",
        texte_bouton="Le texte affiché sur le bouton.",
        couleur_bouton="La couleur du bouton (bleu, gris, vert, rouge).",
        profil_nom="Le nom du profil webhook personnalisé (facultatif)."
    )
    @discord.app_commands.choices(couleur_bouton=[
        discord.app_commands.Choice(name="Bleu (Primaire)", value="primary"),
        discord.app_commands.Choice(name="Gris (Secondaire)", value="secondary"),
        discord.app_commands.Choice(name="Vert (Succès)", value="success"),
        discord.app_commands.Choice(name="Rouge (Danger)", value="danger")
    ])
    # AJOUT DE LA SÉCURITÉ ADMIN
    @discord.app_commands.default_permissions(administrator=True)
    async def role_button_command_slash(
        self,
        interaction: discord.Interaction,
        salon: discord.TextChannel,
        titre: str,
        description_message: str,
        role: discord.Role,
        texte_bouton: str,
        couleur_bouton: str,
        profil_nom: str = None
    ):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)

        try:
            if role.position >= interaction.guild.me.top_role.position:
                await interaction.followup.send("Je ne peux pas gérer ce rôle car il est au-dessus du mien dans la hiérarchie.", ephemeral=True)
                return

            button_style_map = {
                "primary": discord.ButtonStyle.primary,
                "secondary": discord.ButtonStyle.secondary,
                "success": discord.ButtonStyle.success,
                "danger": discord.ButtonStyle.danger
            }
            
            view = self.RoleButtonView(role_id=role.id)
            view.children[0].label = texte_bouton
            view.children[0].style = button_style_map.get(couleur_bouton, discord.ButtonStyle.primary)
            
            embed = discord.Embed(
                title=titre,
                description=description_message,
                color=role.color
            )

            webhook_info = core.webhooks_perso.get(profil_nom)
            if webhook_info and webhook_info.get("webhook") and webhook_info["webhook"].channel_id == salon.id:
                webhook = webhook_info["webhook"]
                message = await webhook.send(
                    embed=embed,
                    username=profil_nom,
                    avatar_url=webhook_info["avatar_url"],
                    view=view,
                    wait=True
                )
            else:
                message = await salon.send(embed=embed, view=view)
                
            panel_data = {
                "channel_id": salon.id,
                "message_id": message.id,
                "role_id": role.id,
                "texte_bouton": texte_bouton,
                "couleur_bouton": couleur_bouton
            }
            core.bot_data["autorole_panels"].append(panel_data)
            await core.save_data()
            
            if profil_nom and (not webhook_info or webhook_info["webhook"].channel_id != salon.id):
                await interaction.followup.send(f"Le profil '{profil_nom}' n'a pas été trouvé ou n'est pas dans le bon salon. Le panneau a été envoyé avec le profil par défaut du bot.", ephemeral=True)
            else:
                await interaction.followup.send("Panneau de rôle envoyé avec succès !", ephemeral=True)
            
        except Exception as e:
            await interaction.followup.send(f"Une erreur s'est produite lors de la création du panneau : {e}", ephemeral=True)
            
    # --- Autres Commandes ---

    @discord.app_commands.command(
        name="get_messages_du_salon",
        description="Récupère et concatène tous les messages d'un salon."
    )
    @discord.app_commands.describe(salon="Le salon dont il faut lire les messages.")
    async def get_messages_command_slash(self, interaction: discord.Interaction, salon: discord.TextChannel):
        core = self.get_core()
        await interaction.response.defer()
        try:
            messages = [message.content async for message in salon.history(limit=None)]
            if not messages:
                await interaction.followup.send(f"Je n'ai pas trouvé de message dans {salon.mention}.")
                return
            messages.reverse()
            messages_concatenees = " ".join(messages)
            message_chunks = core.chunk_text(messages_concatenees)
            header = f"**Messages de {salon.mention} :**"
            await interaction.followup.send(f"{header}\n```\n{message_chunks[0]}\n```")
            for chunk in message_chunks[1:]:
                await interaction.channel.send(f"```\n{chunk}\n```")
        except discord.Forbidden:
            await interaction.followup.send(f"Je n'ai pas la permission de lire les messages dans {salon.mention}.")
        except Exception as e:
            await interaction.followup.send(f"Une erreur s'est produite : {e}")


async def setup(bot):
    await bot.add_cog(Fun(bot))