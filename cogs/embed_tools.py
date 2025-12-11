# cogs/embed_tools.py

import discord
from discord.ext import commands
from discord.app_commands import describe, Choice
from typing import Optional

# --- Choix pour la commande Slash /embed ---

EMBED_TYPE_CHOICES = [
    Choice(name="Basique (Titre/Description)", value="basic"),
    Choice(name="Auteur (avec cadre/footer)", value="author_frame"),
    Choice(name="Info (couleur bleue)", value="info"),
    Choice(name="Alerte (couleur rouge)", value="alert"),
]

class EmbedTools(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ===============================================
    # 1. Commandes de Préfixe
    # ===============================================
    
    @commands.command(name="send") # NOUVELLE COMMANDE +send
    @commands.has_permissions(manage_messages=True)
    async def send_simple_message_command(self, ctx: commands.Context, *, message: str):
        """
        Envoie un message simple par le bot et supprime le message de commande.
        Exemple: +send Ceci est un message simple du bot.
        """
        if not message:
            await ctx.send("Utilisation: `+send Votre message ici`.", delete_after=10)
            return
        
        try:
            await ctx.message.delete()
            # Envoie le message tel quel, sans embed.
            await ctx.send(message)
        except discord.Forbidden:
            await ctx.send("❌ Je n'ai pas la permission d'envoyer des messages ou de supprimer des messages ici.", delete_after=10)
        except Exception as e:
            await ctx.send(f"❌ Erreur lors de l'envoi du message : {e}", delete_after=10)


    @commands.command(name="embed1")
    @commands.has_permissions(manage_messages=True)
    async def embed1_command(self, ctx: commands.Context, titre: str, *, description: str):
        """
        Crée et envoie un embed simple (Titre/Description) dans le salon actuel.
        Exemple: +embed1 "Mon Titre" Ceci est ma description.
        """
        if not titre or not description:
            await ctx.send("Utilisation: `+embed1 \"Votre titre\" Votre description` (Notez les guillemets autour du titre).", delete_after=10)
            return

        try:
            embed = discord.Embed(
                title=titre,
                description=description,
                color=discord.Color.default()
            )
            await ctx.message.delete()
            await ctx.send(embed=embed)
        except Exception as e:
            await ctx.send(f"❌ Erreur lors de l'envoi de l'embed : {e}", delete_after=10)


    @commands.command(name="embed2")
    @commands.has_permissions(manage_messages=True)
    async def embed2_command(self, ctx: commands.Context, titre: str, *, description: str):
        """
        Crée et envoie un embed avec un cadre d'auteur.
        Exemple: +embed2 "Auteur du Message" Ceci est le contenu principal.
        """
        if not titre or not description:
            await ctx.send("Utilisation: `+embed2 \"Auteur\" Votre description`.", delete_after=10)
            return

        try:
            embed = discord.Embed(
                description=description,
                color=discord.Color.blue()
            )
            # Conserve l'icône de l'auteur pour cette commande de préfixe
            embed.set_author(name=titre, icon_url=ctx.author.avatar.url if ctx.author.avatar else None)
            embed.set_footer(text=f"Envoyé par {ctx.author}", icon_url=ctx.author.avatar.url if ctx.author.avatar else None)

            await ctx.message.delete()
            await ctx.send(embed=embed)
        except Exception as e:
            await ctx.send(f"❌ Erreur lors de l'envoi de l'embed : {e}", delete_after=10)


    # ===============================================
    # 2. Commande Slash
    # ===============================================

    @discord.app_commands.command(name="embed", description="Crée un embed personnalisé (Titre, Description, Couleur, Image).")
    @describe(
        embed_type="Choisissez le modèle de l'embed.",
        titre="Le titre de l'embed (utilisé comme auteur si 'author_frame').",
        description="Le contenu principal de l'embed.",
        couleur_hex="Code couleur hexadécimal (ex: FF0000 pour rouge).",
        image_url="Lien direct vers l'image à afficher (facultatif)."
    )
    @discord.app_commands.choices(embed_type=EMBED_TYPE_CHOICES)
    @discord.app_commands.default_permissions(manage_messages=True)
    async def embed_slash(self, 
                          interaction: discord.Interaction, 
                          embed_type: str, 
                          titre: str, 
                          description: str, 
                          couleur_hex: Optional[str] = None, 
                          image_url: Optional[str] = None):
        
        await interaction.response.defer(ephemeral=True)

        # --- 1. Gestion de la Couleur ---
        color = discord.Color.default()
        if couleur_hex:
            try:
                # Supprime le '#' s'il est présent et convertit en entier
                couleur_hex = couleur_hex.lstrip('#')
                if len(couleur_hex) == 6:
                    color = discord.Color(int(couleur_hex, 16))
                else:
                    await interaction.followup.send("❌ Code couleur hexadécimal invalide. Utilisez 6 caractères (ex: FF0000).", ephemeral=True)
                    return
            except ValueError:
                await interaction.followup.send("❌ Code couleur hexadécimal invalide. Entrez des chiffres et des lettres (A-F).", ephemeral=True)
                return
        
        # --- 2. Couleur par Type ---
        if embed_type == "info":
            color = discord.Color.blue()
        elif embed_type == "alert":
            color = discord.Color.red()
            
        # --- 3. Création de l'Embed ---
        embed = discord.Embed(
            description=description,
            color=color
        )
        
        # Logique spécifique au type
        if embed_type in ["basic", "info", "alert"]:
            embed.title = titre
        
        elif embed_type == "author_frame":
            # Pas d'icône pour la commande slash /embed (selon votre demande précédente)
            embed.set_author(name=titre) 

        # Ajout des éléments optionnels
        if image_url:
            embed.set_image(url=image_url)

        # Footer (commun à toutes)
        embed.set_footer(text=f"Embed créé par {interaction.user.name}")
        
        try:
            # Envoi dans le salon d'où vient l'interaction
            await interaction.channel.send(embed=embed)
            await interaction.followup.send("✅ L'embed a été envoyé avec succès.", ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("❌ Je n'ai pas la permission d'envoyer un message ou un embed dans ce salon.", ephemeral=True)
        except Exception as e:
            await interaction.followup.send(f"❌ Une erreur s'est produite lors de l'envoi : {e}", ephemeral=True)


async def setup(bot):
    await bot.add_cog(EmbedTools(bot))