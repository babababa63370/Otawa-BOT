import discord
from discord.ext import commands
import os

# Liste des cogs à ne jamais décharger ou recharger
# IMPORTANT : Assurez-vous que le nom de CE fichier (sans le .py) est dans cette liste
CORE_COGS = ["management_cog", "prefix_management_cog"] 

class PrefixManagement(commands.Cog):
    """
    Cog de gestion pour charger, décharger et recharger les modules (Cogs) du bot.
    Utilise les commandes basées sur le préfixe principal (+).
    Toutes les commandes sont limitées au propriétaire du bot.
    """
    def __init__(self, bot):
        self.bot = bot
        print(f"[{self.__class__.__name__}] Cog de gestion par préfixe chargé.")

    # =========================================================
    # GESTIONNAIRE D'ERREURS DU COG (POUR AFFICHER LES ARGUMENTS MANQUANTS)
    # =========================================================
    @commands.Cog.listener()
    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError):
        # Vérifiez si l'erreur provient d'une commande de ce cog si vous voulez isoler le traitement
        # Sinon, laissez le gestionnaire d'erreurs global (si vous en avez un).
        # Nous allons implémenter ici la gestion des erreurs de base pour la clarté.
        
        if isinstance(error, commands.MissingRequiredArgument):
            # Affiche l'argument manquant (ex: cog_name)
            return await ctx.send(f"❌ **Argument Manquant :** Il manque l'argument `{error.param.name}`. Utilisation : `{ctx.prefix}{ctx.command.name} <nom_du_cog>`")
        
        if isinstance(error, commands.NotOwner):
             # Gère l'erreur si l'utilisateur n'est pas le propriétaire
             return await ctx.send("❌ **Accès Refusé :** Seul le propriétaire du bot peut exécuter cette commande.")
             
        # Optionnel : Affiche les autres erreurs (comme ExtensionNotFound)
        if hasattr(ctx.command, 'cog') and ctx.command.cog == self:
            print(f"Erreur non gérée dans PrefixManagement : {error}")
            # await ctx.send(f"❌ **Erreur de Commande :** {error}")
            
    # =========================================================
    # Fonctions de vérification
    # =========================================================

    def get_cog_name(self, name: str):
        """Standardise le nom du cog pour l'utiliser dans les extensions."""
        # Retire l'extension .py si présente
        if name.endswith(".py"):
            return name[:-3].lower() 
        return name.lower()

    def check_core_cog(self, extension_name: str):
        """Empêche de décharger ou recharger les cogs de base."""
        # Retire les éventuels préfixes de chemin pour la comparaison
        name_only = extension_name.split('.')[-1]
        return name_only in CORE_COGS

    # =========================================================
    # PREFIX COMMANDS (+load, +unload, etc.)
    # =========================================================

    @commands.command(name="load")
    @commands.is_owner()
    async def load_prefix(self, ctx: commands.Context, cog_name: str):
        """Charge un module (Cog) : +load <nom_du_cog>"""
        ext_name = self.get_cog_name(cog_name)
        
        if self.check_core_cog(ext_name):
            return await ctx.send(f"❌ Impossible de charger l'extension de base `{ext_name}`.")

        try:
            # Assurez-vous d'utiliser le nom complet du chemin si nécessaire (ex: 'cogs.mon_cog')
            # L'implémentation de get_cog_name ci-dessus suppose que les chemins complets sont gérés ailleurs
            await self.bot.load_extension(ext_name)
            await ctx.send(f"✅ Module `{ext_name}` chargé avec succès.")
        except commands.ExtensionAlreadyLoaded:
            await ctx.send(f"⚠️ Module `{ext_name}` est déjà chargé.")
        except commands.ExtensionNotFound:
            await ctx.send(f"❌ Module `{ext_name}` non trouvé.")
        except Exception as e:
            await ctx.send(f"❌ Erreur lors du chargement de `{ext_name}`: ```{type(e).__name__}: {e}```")

    @commands.command(name="unload")
    @commands.is_owner()
    async def unload_prefix(self, ctx: commands.Context, cog_name: str):
        """Décharge un module (Cog) : +unload <nom_du_cog>"""
        ext_name = self.get_cog_name(cog_name)

        if self.check_core_cog(ext_name):
            return await ctx.send(f"❌ Impossible de décharger l'extension de base `{ext_name}`.")
        
        try:
            await self.bot.unload_extension(ext_name)
            await ctx.send(f"✅ Module `{ext_name}` déchargé avec succès.")
        except commands.ExtensionNotLoaded:
            await ctx.send(f"⚠️ Module `{ext_name}` n'est pas chargé.")
        except Exception as e:
            await ctx.send(f"❌ Erreur lors du déchargement de `{ext_name}`: ```{type(e).__name__}: {e}```")

    @commands.command(name="reload")
    @commands.is_owner()
    # Ici, cog_name est optionnel, donc on définit None comme valeur par défaut
    async def reload_prefix(self, ctx: commands.Context, cog_name: str = None):
        """Recharge un ou tous les modules (Cogs) : +reload [nom_du_cog/all]"""
        
        if cog_name is None or cog_name.lower() == "all":
            # Recharge TOUS les cogs (sauf ceux de base)
            reloaded_cogs = []
            failed_cogs = []
            
            # Utilise une copie des clés pour pouvoir itérer sans erreur
            for extension in list(self.bot.extensions.keys()): 
                if not self.check_core_cog(extension):
                    try:
                        await self.bot.reload_extension(extension)
                        reloaded_cogs.append(extension)
                    except Exception as e:
                        failed_cogs.append(f"{extension}: {type(e).__name__}")
            
            message = ""
            if reloaded_cogs:
                message += "✅ **Modules rechargés :**\n" + "\n".join(f"- `{c}`" for c in reloaded_cogs)
            if failed_cogs:
                message += "\n\n❌ **Échecs :**\n" + "\n".join(f"- `{c}`" for c in failed_cogs)
                
            await ctx.send(message or "⚠️ Aucun module à recharger.")
            return

        # Recharge un seul cog
        ext_name = self.get_cog_name(cog_name)

        if self.check_core_cog(ext_name):
            return await ctx.send(f"❌ Impossible de recharger l'extension de base `{ext_name}`.")
        
        try:
            await self.bot.reload_extension(ext_name)
            await ctx.send(f"✅ Module `{ext_name}` rechargé avec succès.")
        except commands.ExtensionNotFound:
            await ctx.send(f"❌ Module `{ext_name}` non trouvé.")
        except commands.ExtensionNotLoaded:
            # Tente de charger si non trouvé
            try:
                await self.bot.load_extension(ext_name)
                await ctx.send(f"✅ Module `{ext_name}` n'était pas chargé, mais a été chargé avec succès.")
            except Exception as e:
                await ctx.send(f"❌ Module `{ext_name}` non chargé et erreur lors du chargement : ```{type(e).__name__}: {e}```")
        except Exception as e:
            await ctx.send(f"❌ Erreur lors du rechargement de `{ext_name}`: ```{type(e).__name__}: {e}```")

    @commands.command(name="restart")
    @commands.is_owner()
    async def restart_prefix(self, ctx: commands.Context):
        """Redémarre le bot (simulé : arrête le processus) : +restart"""
        await ctx.send("⏳ Redémarrage en cours...")
        
        # 🌟 ESSENTIEL : Active le drapeau de redémarrage
        self.bot.restart_requested = True 
        
        await self.bot.close() # Arrête le bot

# =========================================================
# Configuration finale
# =========================================================
async def setup(bot):
    await bot.add_cog(PrefixManagement(bot))