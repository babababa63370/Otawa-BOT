# cogs/sanctions_viewer.py

import discord
from discord.ext import commands
from discord import app_commands # Pour les commandes slash
from datetime import datetime
from typing import TYPE_CHECKING, List, Tuple
import re # Pour extraire l'ID utilisateur du log

if TYPE_CHECKING:
    from .core import Core 

# Constantes pour la pagination
SANCTIONS_PER_PAGE = 10 

class SanctionsViewer(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.core: 'Core' = self.bot.get_cog('Core') # Référence au Cog Core

    def get_core(self) -> 'Core':
        """Permet de récupérer le Cog Core de manière fiable."""
        return self.bot.get_cog('Core')

    def _extract_member_id_from_log(self, log_string: str) -> str | None:
        """Tente d'extraire l'ID du membre à partir de la chaîne de log."""
        # Exemple de recherche : "Utilisateur: 123456789..."
        match = re.search(r"Utilisateur: (\d+)", log_string)
        if match:
            return match.group(1)
        # Gestion des logs UNBAN/KICK où l'ID peut être seul
        match_id_only = re.search(r"(BAN|UNBAN|KICK|WARN|MUTE|NOTE) - Utilisateur: (\d+)", log_string)
        if match_id_only:
             return match_id_only.group(2)
        return None

    def _get_paginated_sanctions(self, sanctions: List[Tuple[datetime, str]], page: int = 1) -> Tuple[List[Tuple[datetime, str]], int, int]:
        """Récupère une page de sanctions."""
        
        # Inverser pour avoir les plus récentes en premier (même si le log est stocké du plus ancien au plus récent)
        sanctions_reversed = list(reversed(sanctions))
        
        total_sanctions = len(sanctions_reversed)
        total_pages = (total_sanctions + SANCTIONS_PER_PAGE - 1) // SANCTIONS_PER_PAGE
        
        # S'assurer que la page est valide
        if page < 1:
            page = 1
        if page > total_pages and total_pages > 0:
            page = total_pages

        start_index = (page - 1) * SANCTIONS_PER_PAGE
        end_index = start_index + SANCTIONS_PER_PAGE
        
        paginated_list = sanctions_reversed[start_index:end_index]
        
        return paginated_list, page, total_pages


    def _create_sanctions_embed(self, ctx: commands.Context | discord.Interaction, 
                                paginated_list: List[Tuple[datetime, str]], 
                                page: int, total_pages: int, 
                                target_member: discord.Member | discord.User | None = None) -> discord.Embed:
        """Crée l'embed d'affichage des sanctions."""
        
        if target_member:
            title = f"📜 Sanctions de {target_member.display_name}"
            description = f"**ID :** `{target_member.id}`"
            color = discord.Color.orange()
        else:
            title = "📜 Dernières sanctions du serveur"
            description = "Affichage des sanctions enregistrées par le bot."
            color = discord.Color.red()
            
        embed = discord.Embed(
            title=title,
            description=description,
            color=color,
            timestamp=datetime.now()
        )
        
        if not paginated_list:
            embed.description = "Aucune sanction trouvée pour ce membre ou sur cette page."
            return embed
            
        for t, s in paginated_list:
            time_str = t.strftime("%d/%m/%Y %H:%M:%S")
            embed.add_field(
                name=f"[{time_str}]",
                value=f"**{s}**", # Mise en gras pour une meilleure visibilité
                inline=False
            )
            
        embed.set_footer(text=f"Page {page}/{total_pages} | Total des sanctions affichées : {len(paginated_list)}")
        
        return embed

    # =========================
    # 📝 Commandes de Préfixe (+list / +list <member> <page>)
    # =========================

    @commands.command(name="list", aliases=["list-sanctions", "sanctions"])
    async def list_sanctions_command(self, ctx, member: discord.Member | None = None, page: int = 1):
        """Affiche la liste des sanctions du serveur ou d'un membre avec pagination."""
        core = self.get_core()
        if not core: return await ctx.send("❌ Erreur interne: Le Cog Core est introuvable.")

        # 1. Préparation des sanctions à afficher
        sanctions_to_display = []
        
        if member:
            # Filtrer pour un membre spécifique
            target_id_str = str(member.id)
            for t, s in core.sanctions:
                if self._extract_member_id_from_log(s) == target_id_str:
                    sanctions_to_display.append((t, s))
            
            if not sanctions_to_display:
                return await ctx.send(f"📂 Aucune sanction enregistrée pour {member.mention}.")
        else:
            # Toutes les sanctions
            sanctions_to_display = core.sanctions
            if not sanctions_to_display:
                return await ctx.send("📂 Aucune sanction enregistrée sur ce serveur.")
        
        # 2. Pagination
        paginated_list, current_page, total_pages = self._get_paginated_sanctions(sanctions_to_display, page)
        
        # 3. Création et envoi de l'embed
        embed = self._create_sanctions_embed(ctx, paginated_list, current_page, total_pages, member)
        await ctx.send(embed=embed)

    # =========================
    # ⚙️ Commande Slash (/list)
    # =========================

    @app_commands.command(name="list", description="Affiche les sanctions du serveur ou d'un membre (avec pagination).")
    @app_commands.describe(member="Le membre dont vous voulez voir les sanctions (optionnel)", page="Le numéro de page à afficher (par défaut: 1)")
    @app_commands.default_permissions(kick_members=True) # Exiger au moins le droit de kick pour les commandes slash de modération
    async def list_slash_command(self, interaction: discord.Interaction, member: discord.Member | None = None, page: int = 1):
        """Affiche la liste des sanctions du serveur ou d'un membre avec pagination (commande slash)."""
        await interaction.response.defer() # Différer la réponse car le traitement peut prendre du temps

        core = self.get_core()
        if not core: 
            return await interaction.followup.send("❌ Erreur interne: Le Cog Core est introuvable.", ephemeral=True)
            
        # 1. Préparation des sanctions à afficher
        sanctions_to_display = []
        
        if member:
            # Filtrer pour un membre spécifique
            target_id_str = str(member.id)
            for t, s in core.sanctions:
                if self._extract_member_id_from_log(s) == target_id_str:
                    sanctions_to_display.append((t, s))
            
            if not sanctions_to_display:
                await interaction.followup.send(f"📂 Aucune sanction enregistrée pour {member.mention}.", ephemeral=True)
                return
        else:
            # Toutes les sanctions
            sanctions_to_display = core.sanctions
            if not sanctions_to_display:
                await interaction.followup.send("📂 Aucune sanction enregistrée sur ce serveur.", ephemeral=True)
                return
        
        # 2. Pagination
        paginated_list, current_page, total_pages = self._get_paginated_sanctions(sanctions_to_display, page)
        
        # 3. Création et envoi de l'embed
        # Note: Pour les commandes slash, 'member' peut être un discord.User si l'intent est manquant, mais c'est moins courant.
        embed = self._create_sanctions_embed(interaction, paginated_list, current_page, total_pages, member)
        await interaction.followup.send(embed=embed)


async def setup(bot):
    await bot.add_cog(SanctionsViewer(bot))
    # Note: Il faut s'assurer que vous synchronisez les commandes slash (bot.tree.sync()) après le chargement des Cogs.