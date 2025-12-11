import discord
from discord.ext import commands
import os

# Liste des cogs à ne jamais décharger ou recharger (vous ne voulez pas vous auto-décharger !)
CORE_COGS = ["management_cog"]  # Ajoutez le nom de ce fichier ici (sans le .py)

class Management(commands.Cog):
    """
    Cog de gestion pour charger, décharger et recharger les modules (Cogs) du bot.
    Toutes les commandes sont limitées au propriétaire du bot.
    """
    def __init__(self, bot):
        self.bot = bot
        print(f"[{self.__class__.__name__}] Cog de gestion chargé.")

    # =========================================================
    # Fonctions de vérification
    # =========================================================
    # ... (inchangé)
    def get_cog_name(self, name: str):
        """Standardise le nom du cog pour l'utiliser dans les extensions."""
        # Convertit 'management' en 'management_cog' si c'est le cas
        if name in CORE_COGS:
            return name
        # Assurez-vous que le nom est correct, ajoutez un préfixe si nécessaire (ex: 'cogs.mon_cog')
        if not name.endswith(".py"):
            return name.lower() 
        return name[:-3].lower() # Retire l'extension .py

    def check_core_cog(self, extension_name: str):
        """Empêche de décharger ou recharger les cogs de base."""
        # Retire les éventuels préfixes de chemin pour la comparaison
        name_only = extension_name.split('.')[-1]
        return name_only in CORE_COGS

    # =========================================================
    # SLASH COMMANDS (App Commands)
    # =========================================================
    # ... (load_slash, unload_slash, reload_slash inchangés)

    @discord.app_commands.command(
        name="load", 
        description="Charge un module (Cog)."
    )
    @commands.is_owner()
    async def load_slash(self, interaction: discord.Interaction, cog_name: str):
        ext_name = self.get_cog_name(cog_name)
        
        if self.check_core_cog(ext_name):
            return await interaction.response.send_message(
                f"❌ Impossible de charger l'extension de base `{ext_name}`.", 
                ephemeral=True
            )

        try:
            await self.bot.load_extension(ext_name)
            await interaction.response.send_message(
                f"✅ Module `{ext_name}` chargé avec succès.", 
                ephemeral=True
            )
        except commands.ExtensionAlreadyLoaded:
            await interaction.response.send_message(
                f"⚠️ Module `{ext_name}` est déjà chargé.", 
                ephemeral=True
            )
        except commands.ExtensionNotFound:
            await interaction.response.send_message(
                f"❌ Module `{ext_name}` non trouvé.", 
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors du chargement de `{ext_name}`: ```{e}```", 
                ephemeral=True
            )

    @discord.app_commands.command(
        name="unload", 
        description="Décharge un module (Cog)."
    )
    @commands.is_owner()
    async def unload_slash(self, interaction: discord.Interaction, cog_name: str):
        ext_name = self.get_cog_name(cog_name)

        if self.check_core_cog(ext_name):
            return await interaction.response.send_message(
                f"❌ Impossible de décharger l'extension de base `{ext_name}`.", 
                ephemeral=True
            )
        
        try:
            await self.bot.unload_extension(ext_name)
            await interaction.response.send_message(
                f"✅ Module `{ext_name}` déchargé avec succès.", 
                ephemeral=True
            )
        except commands.ExtensionNotLoaded:
            await interaction.response.send_message(
                f"⚠️ Module `{ext_name}` n'est pas chargé.", 
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors du déchargement de `{ext_name}`: ```{e}```", 
                ephemeral=True
            )

    @discord.app_commands.command(
        name="reload", 
        description="Recharge un ou tous les modules (Cogs)."
    )
    @commands.is_owner()
    async def reload_slash(self, interaction: discord.Interaction, cog_name: str = None):
        if cog_name is None or cog_name.lower() == "all":
            # Recharge TOUS les cogs (sauf ceux de base)
            reloaded_cogs = []
            failed_cogs = []
            
            for extension in list(self.bot.extensions.keys()):
                if not self.check_core_cog(extension):
                    try:
                        await self.bot.reload_extension(extension)
                        reloaded_cogs.append(extension)
                    except Exception as e:
                        failed_cogs.append(f"{extension}: {e}")
            
            description = ""
            if reloaded_cogs:
                description += "✅ **Modules rechargés :**\n" + "\n".join(f"- `{c}`" for c in reloaded_cogs)
            if failed_cogs:
                description += "\n\n❌ **Échecs :**\n" + "\n".join(f"- `{c}`" for c in failed_cogs)
                
            embed = discord.Embed(
                title="🔄 Recharge Globale Terminée",
                description=description or "⚠️ Aucun module à recharger.",
                color=discord.Color.gold()
            )
            
            await interaction.response.send_message(embed=embed, ephemeral=True)
            return

        # Recharge un seul cog
        ext_name = self.get_cog_name(cog_name)

        if self.check_core_cog(ext_name):
            return await interaction.response.send_message(
                f"❌ Impossible de recharger l'extension de base `{ext_name}`.", 
                ephemeral=True
            )
        
        try:
            await self.bot.reload_extension(ext_name)
            await interaction.response.send_message(
                f"✅ Module `{ext_name}` rechargé avec succès.", 
                ephemeral=True
            )
        except commands.ExtensionNotFound:
            await interaction.response.send_message(
                f"❌ Module `{ext_name}` non trouvé.", 
                ephemeral=True
            )
        except Exception as e:
            await interaction.response.send_message(
                f"❌ Erreur lors du rechargement de `{ext_name}`: ```{e}```", 
                ephemeral=True
            )

    # Commande /restart CORRIGÉE ET INCLUSE
    @discord.app_commands.command(
        name="restart", 
        description="Redémarre le bot (simulé : arrête le processus)."
    )
    @commands.is_owner()
    async def restart_slash(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            "⏳ Redémarrage en cours...", 
            ephemeral=True
        )
        
        # 🌟 ESSENTIEL : Active le drapeau de redémarrage
        self.bot.restart_requested = True 
        
        # Arrête le bot, ce qui permet à main.py de reprendre et de relancer le processus
        await self.bot.close()

# =========================================================
# Configuration finale
# =========================================================
async def setup(bot):
    await bot.add_cog(Management(bot))