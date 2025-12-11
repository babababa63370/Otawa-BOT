# cogs/ping.py

import discord
from discord.ext import commands
from discord.app_commands import describe
from typing import TYPE_CHECKING, List

if TYPE_CHECKING:
    from .core import Core 

class Ping(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
    def get_core(self) -> 'Core':
        # Récupère le cog Core pour accéder aux données persistantes
        return self.bot.get_cog('Core')

    async def autocomplete_ping_names(self, interaction: discord.Interaction, current: str) -> List[discord.app_commands.Choice]:
        """Fonction d'autocomplétion pour les noms de pings personnalisés."""
        core = self.get_core()
        ping_data = core.bot_data.get("custom_pings", {}) 

        return [
            discord.app_commands.Choice(name=name, value=name)
            for name in ping_data.keys()
            if current.lower() in name.lower()
        ]

    # --- Commande de Préfixe (+ping [nom_ping]) ---

    @commands.command(name="ping", description="Envoie un message de ping personnalisé préenregistré.")
    async def ping_prefix_command(self, ctx: commands.Context, nom_ping: str):
        core = self.get_core()
        ping_data = core.bot_data.get("custom_pings", {})

        if not nom_ping:
            await ctx.send("Veuillez spécifier le nom du ping à utiliser (ex: `+ping eco`).")
            return

        if nom_ping.lower() not in ping_data:
            # Liste des pings disponibles
            available_pings = ", ".join(ping_data.keys())
            if not available_pings:
                available_pings = "Aucun ping personnalisé n'est encore enregistré."
                
            await ctx.send(f"Le ping personnalisé **`{nom_ping}`** n'existe pas. Pings disponibles : {available_pings}")
            return

        message_contenu = ping_data[nom_ping.lower()]
        
        try:
            # Envoi du message de ping
            await ctx.send(message_contenu)
            # Supprime la commande initiale si possible (optionnel)
            # await ctx.message.delete() 
        except discord.Forbidden:
            await ctx.send("Je n'ai pas la permission d'envoyer des messages dans ce salon.")
        except Exception as e:
            await ctx.send(f"Une erreur s'est produite lors de l'envoi du ping : {e}")

    # --- Commandes Slash pour la gestion (Inchangées) ---

    @discord.app_commands.command(name="creer-ping-perso", description="Crée ou met à jour un message de ping personnalisé.")
    @describe(
        nom_ping="Le nom du ping personnalisé (ex: 'eco').",
        message_contenu="Le message qui sera envoyé lors de l'utilisation de ce ping.",
        supprimer_ancien="Si oui, supprime le ping s'il existe déjà au lieu de le modifier."
    )
    @commands.has_permissions(manage_messages=True)
    async def creer_ping_perso_slash(self, interaction: discord.Interaction, nom_ping: str, message_contenu: str = None, supprimer_ancien: bool = False):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)
        
        ping_data = core.bot_data.get("custom_pings")
        if ping_data is None:
            ping_data = {}
            core.bot_data["custom_pings"] = ping_data

        nom_ping_lower = nom_ping.lower() # Utiliser en minuscule pour la cohérence

        if supprimer_ancien:
            if nom_ping_lower in ping_data:
                del ping_data[nom_ping_lower]
                core.save_data()
                await interaction.followup.send(f"Le ping personnalisé **`{nom_ping_lower}`** a été supprimé.", ephemeral=True)
            else:
                await interaction.followup.send(f"Le ping personnalisé **`{nom_ping_lower}`** n'existe pas.", ephemeral=True)
            return

        if message_contenu is None:
            await interaction.followup.send("Vous devez fournir un contenu pour le message de ping, sauf si vous souhaitez le supprimer.", ephemeral=True)
            return

        ping_data[nom_ping_lower] = message_contenu
        await core.save_data()

        action = "mis à jour" if nom_ping_lower in ping_data else "créé"
        await interaction.followup.send(f"Le ping personnalisé **`{nom_ping_lower}`** a été {action} avec le message suivant :\n```\n{message_contenu}\n```", ephemeral=True)

    @discord.app_commands.command(name="ping-perso", description="Envoie un message de ping personnalisé défini.")
    @describe(
        nom_ping="Le nom du ping à envoyer (choisissez dans la liste).",
        salon_cible="Le salon où le message sera envoyé (par défaut, le salon actuel)."
    )
    @discord.app_commands.autocomplete(nom_ping=autocomplete_ping_names)
    async def envoyer_ping_perso_slash(self, interaction: discord.Interaction, nom_ping: str, salon_cible: discord.TextChannel = None):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)
        
        ping_data = core.bot_data.get("custom_pings", {})

        if nom_ping.lower() not in ping_data:
            await interaction.followup.send(f"Le ping personnalisé **`{nom_ping}`** n'existe pas. Utilisez `/creer-ping-perso` pour le définir.", ephemeral=True)
            return

        message_contenu = ping_data[nom_ping.lower()]
        
        if salon_cible is None:
            salon_cible = interaction.channel

        try:
            await salon_cible.send(f"**Ping personnalisé : `{nom_ping}`**\n{message_contenu}")
            
            if salon_cible.id != interaction.channel_id:
                await interaction.followup.send(f"Le ping **`{nom_ping}`** a été envoyé dans {salon_cible.mention}.", ephemeral=True)
            else:
                await interaction.followup.send("Ping envoyé avec succès !", ephemeral=True)

        except discord.Forbidden:
            await interaction.followup.send(f"Je n'ai pas la permission d'envoyer des messages dans {salon_cible.mention}.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"Une erreur s'est produite lors de l'envoi du ping : {e}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Ping(bot))