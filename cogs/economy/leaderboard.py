import discord
from discord.ext import commands
import sqlite3
import os
import json
import math # Pour le calcul du nombre total de pages
from .main_economy import is_eco_allowed
# --- Constantes ---
DB_FILE = "economy.db"
DATA_FILE = "bot_data.json" 
PAGE_SIZE = 10 # Nombre d'utilisateurs par page

# --- Fonctions utilitaires (pour l'autonomie du cog) ---

# --- Fonction Utilitaires de Base de Données pour le Leaderboard ---

def fetch_leaderboard_data(db_cursor, order_by_sql):
    """Récupère toutes les données nécessaires pour le classement, triées par le critère SQL."""
    # On sélectionne user_id, cash, bank, et on calcule total (cash + bank)
    db_cursor.execute(f"""
        SELECT user_id, cash, bank, (cash + bank) AS total
        FROM users 
        WHERE (cash + bank) > 0 
        ORDER BY {order_by_sql} DESC 
    """)
    return db_cursor.fetchall()


# --- Classe View pour la Pagination ---

class LeaderboardView(discord.ui.View):
    def __init__(self, bot, ctx, data, field_name, title_text, value_index):
        super().__init__(timeout=180) # Timeout après 3 minutes d'inactivité
        self.bot = bot
        self.ctx = ctx
        self.data = data # Tous les résultats du classement
        self.field_name = field_name
        self.title_text = title_text
        self.value_index = value_index
        self.current_page = 0
        self.max_pages = math.ceil(len(data) / PAGE_SIZE)

        # Désactiver les boutons de navigation initiale si une seule page
        if self.max_pages <= 1:
            self.first_page_button.disabled = True
            self.previous_page_button.disabled = True
            self.next_page_button.disabled = True
            self.last_page_button.disabled = True
        else:
            # Initialiser l'état des boutons pour la première page
            self.first_page_button.disabled = True
            self.previous_page_button.disabled = True
            
        self.update_page_label()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Vérifie que seul l'utilisateur ayant appelé la commande peut interagir."""
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("❌ Vous n'êtes pas autorisé à interagir avec cette commande.", ephemeral=True)
            return False
        return True

    def create_page_embed(self):
        """Génère l'Embed pour la page actuelle."""
        
        start_index = self.current_page * PAGE_SIZE
        end_index = start_index + PAGE_SIZE
        page_data = self.data[start_index:end_index]
        
        description = "Voici les 10 utilisateurs les plus riches sur ce serveur :\n\n"
        leaderboard_list = []
        
        for index_in_page, row in enumerate(page_data):
            # Index global = start_index + index_in_page
            global_index = start_index + index_in_page
            user_id = row[0]
            score = row[self.value_index]
            
            # Détermination de l'icône de rang
            if global_index == 0:
                rank_emoji = "🥇"
            elif global_index == 1:
                rank_emoji = "🥈"
            elif global_index == 2:
                rank_emoji = "🥉"
            else:
                rank_emoji = f"{global_index + 1}."
                
            # Récupération du nom de l'utilisateur
            user = self.bot.get_user(user_id)
            user_name = user.display_name if user else f"Utilisateur Introuvable ({user_id})"
            
            leaderboard_list.append(
                f"{rank_emoji} **{user_name}** : `{score:,}` unités"
            )

        description += '\n'.join(leaderboard_list)
        
        # Création de l'Embed (Doré)
        embed = discord.Embed(
            title=self.title_text,
            description=description,
            color=discord.Color(0xFFD700)
        )
        embed.set_footer(text=f"Trié par : {self.field_name}. Page {self.current_page + 1}/{self.max_pages}")
        
        return embed

    def update_page_label(self):
        """Met à jour le label du bouton de page pour refléter la page actuelle."""
        self.page_label.label = f"Page {self.current_page + 1}/{self.max_pages}"

    def update_buttons(self):
        """Mise à jour de l'état des boutons (désactivés/activés)."""
        if self.max_pages <= 1:
            return # Ne rien faire si une seule page
            
        self.first_page_button.disabled = (self.current_page == 0)
        self.previous_page_button.disabled = (self.current_page == 0)
        self.next_page_button.disabled = (self.current_page == self.max_pages - 1)
        self.last_page_button.disabled = (self.current_page == self.max_pages - 1)

    # --- Définition des Boutons ---

    @discord.ui.button(label="<< Première", style=discord.ButtonStyle.secondary, custom_id="first_page")
    async def first_page_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page = 0
        self.update_buttons()
        self.update_page_label()
        await interaction.response.edit_message(embed=self.create_page_embed(), view=self)

    @discord.ui.button(label="< Précédent", style=discord.ButtonStyle.secondary, custom_id="prev_page")
    async def previous_page_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current_page > 0:
            self.current_page -= 1
        self.update_buttons()
        self.update_page_label()
        await interaction.response.edit_message(embed=self.create_page_embed(), view=self)

    @discord.ui.button(label="Page X/Y", style=discord.ButtonStyle.blurple, disabled=True, custom_id="page_label")
    async def page_label(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Ce bouton est juste un indicateur, il ne fait rien.
        await interaction.response.send_message(f"Vous êtes sur la page {self.current_page + 1} du classement.", ephemeral=True)

    @discord.ui.button(label="Suivant >", style=discord.ButtonStyle.secondary, custom_id="next_page")
    async def next_page_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.current_page < self.max_pages - 1:
            self.current_page += 1
        self.update_buttons()
        self.update_page_label()
        await interaction.response.edit_message(embed=self.create_page_embed(), view=self)

    @discord.ui.button(label="Dernière >>", style=discord.ButtonStyle.secondary, custom_id="last_page")
    async def last_page_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.current_page = self.max_pages - 1
        self.update_buttons()
        self.update_page_label()
        await interaction.response.edit_message(embed=self.create_page_embed(), view=self)


class EconomyLeaderboard(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_conn = sqlite3.connect(DB_FILE)
        self.db_cursor = self.db_conn.cursor()

    # ------------------------------------------------------------------
    # 🌟 COMMANDE : CLASSEMENT (!!leaderboard / !!lb) 🌟
    # ------------------------------------------------------------------

    @commands.command(name="leaderboard", aliases=["lb"])
    @is_eco_allowed() 
    async def leaderboard(self, ctx, sort_by: str = "-total"):
        """Affiche le classement des utilisateurs avec pagination.
        
        Utilisation : !!lb [-total|-cash|-bank] (Défaut : -total)"""

        sort_by = sort_by.lower()
        
        # 1. Définir le critère de tri SQL et le texte du classement
        order_by_sql = "(cash + bank)"
        title_text = "💰 CLASSEMENT GÉNÉRAL (Total)"
        field_name = "Total"
        value_index = 3 # Index de 'total' dans le résultat SQL (user_id, cash, bank, total)

        if sort_by in ["-cash", "cash"]:
            order_by_sql = "cash"
            title_text = "💵 CLASSEMENT CASH"
            field_name = "Cash"
            value_index = 1
        elif sort_by in ["-bank", "bank"]:
            order_by_sql = "bank"
            title_text = "🏦 CLASSEMENT BANQUE"
            field_name = "Banque"
            value_index = 2
        
        # 2. Récupérer TOUTES les données triées (nécessaire pour la pagination)
        data = fetch_leaderboard_data(self.db_cursor, order_by_sql)
        
        if not data:
            return await ctx.send("❌ Aucun utilisateur n'a d'argent à afficher dans le classement.")

        # 3. Initialiser la View et l'Embed
        view = LeaderboardView(self.bot, ctx, data, field_name, title_text, value_index)
        embed = view.create_page_embed()
        
        # 4. Envoyer le message avec la View
        await ctx.send(embed=embed, view=view)


async def setup(bot):
    await bot.add_cog(EconomyLeaderboard(bot))