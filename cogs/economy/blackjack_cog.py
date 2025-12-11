import discord
from discord.ext import commands
import sqlite3
import random
import time
# Assurez-vous d'importer les utilitaires de main_economy.py
from .main_economy import get_user_data, update_user_balance, is_eco_allowed, DB_FILE 

# --- Constantes et Fonctions Logiques du Blackjack (Inchangées) ---
SUITS = ['♠️', '♥️', '♦️', '♣️']
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']

def create_deck():
    return [{'rank': r, 'suit': s} for s in SUITS for r in RANKS]

def shuffle_deck(deck):
    random.shuffle(deck)
    return deck

def deal_card(deck):
    if not deck:
        return None
    return deck.pop()

def calculate_hand_value(hand):
    value = 0
    num_aces = 0
    
    for card in hand:
        rank = card['rank']
        if rank.isdigit():
            value += int(rank)
        elif rank in ['J', 'Q', 'K']:
            value += 10
        elif rank == 'A':
            num_aces += 1
            value += 11
            
    while value > 21 and num_aces > 0:
        value -= 10
        num_aces -= 1
        
    return value

def is_blackjack(hand):
    return calculate_hand_value(hand) == 21 and len(hand) == 2

def display_card(card, hide=False):
    """Affiche une carte ou l'emoji de dos de carte (🂠)."""
    if hide:
        return '🂠 ' 
    return f"**{card['rank']}{card['suit']}**"

def get_hand_display(hand, hide_dealer_first=False):
    cards_display = []
    for i, card in enumerate(hand):
        if hide_dealer_first and i == 0:
            cards_display.append(display_card(card, hide=True))
        else:
            cards_display.append(display_card(card))
            
    return " | ".join(cards_display)

# -----------------------------------------------------------------

class BlackjackView(discord.ui.View):
    def __init__(self, game_cog, user_id, bet):
        super().__init__(timeout=120)  
        self.game_cog = game_cog
        self.user_id = user_id
        self.bet = bet

    def update_buttons(self, is_initial_move, cash_available):
        self.clear_items()
        
        self.add_item(self.hit_button)
        self.add_item(self.stand_button)
        
        if is_initial_move:
            game = self.game_cog.ongoing_games.get(self.user_id)
            if not game:
                return

            can_double = (self.bet * 2 <= cash_available)
            can_split = (len(game['player_hand']) == 2) and \
                        (game['player_hand'][0]['rank'] == game['player_hand'][1]['rank']) and \
                        (self.bet * 2 <= cash_available)

            if can_double:
                self.double_down_button.row = 1 
                self.add_item(self.double_down_button)
            
            if can_split:
                self.split_button.row = 1 
                self.add_item(self.split_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.user_id:
            await interaction.response.send_message("Ce n'est pas votre partie de Blackjack !", ephemeral=True)
            return False
        return True

    async def on_timeout(self):
        if self.user_id in self.game_cog.ongoing_games:
            game_message = self.game_cog.ongoing_games[self.user_id]['game_message']
            bet_amount = self.game_cog.ongoing_games[self.user_id]['bet']
            await self.game_cog.end_game_logic(self.user_id, "loss")
            try:
                 final_embed = self.game_cog._create_final_simple_embed(
                     self.game_cog.ongoing_games[self.user_id]['user'], 
                     "loss", bet_amount, 0
                 )
                 await game_message.edit(embed=final_embed, view=None)
            except:
                pass 

    @discord.ui.button(label="Hit", style=discord.ButtonStyle.green, emoji="➕", row=0)
    async def hit_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.game_cog.handle_action_request(interaction, self.user_id, "hit")

    @discord.ui.button(label="Stand", style=discord.ButtonStyle.red, emoji="🛑", row=0)
    async def stand_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.game_cog.handle_action_request(interaction, self.user_id, "stand")

    @discord.ui.button(label="Double", style=discord.ButtonStyle.primary, emoji="✖️", row=1)
    async def double_down_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.game_cog.handle_action_request(interaction, self.user_id, "double")

    @discord.ui.button(label="Split", style=discord.ButtonStyle.blurple, emoji="✂️", row=1)
    async def split_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.game_cog.handle_action_request(interaction, self.user_id, "split")


class BlackjackGame(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_conn = sqlite3.connect(DB_FILE) 
        self.db_cursor = self.db_conn.cursor()
        self.ongoing_games = {} 

    def cog_unload(self):
        self.db_conn.close()

    # --- Fonctions utilitaires d'Embed ---
    
    def _create_final_simple_embed(self, user: discord.User, result_type, bet, final_cash_change):
        """Crée un embed simple pour la fin de partie (Gagné/Perdu)."""
        profit = final_cash_change - bet if result_type != "push" else 0
        
        if result_type == "loss":
            title = "❌ Partie Terminée : Perdu !"
            description = f"Vous avez perdu votre mise de **`{bet:,}`** 💰."
            color = discord.Color.red()
        elif result_type == "push":
            title = "🤝 Partie Terminée : Pousse (Égalité) !"
            description = f"Votre mise de **`{bet:,}`** 💰 vous est rendue."
            color = discord.Color.gold()
        elif result_type in ["win", "win_bj"]:
            title = "🎉 Partie Terminée : Gagné !"
            if result_type == "win_bj":
                description = f"**BLACKJACK !** Vous avez gagné **`{profit:,}`** 💰 (Gain de 2.5x la mise)."
            else:
                description = f"Vous avez gagné **`{profit:,}`** 💰 (Gain de 1x la mise)."
            color = discord.Color.green()
            
        embed = discord.Embed(title=title, description=description, color=color)
        embed.set_footer(text=f"Solde d'économie mis à jour pour {user.display_name}")
        return embed

    def create_game_embed(self, user: discord.User, game_data, hide_dealer_first=True, status_message=""):
        """Crée l'Embed d'état de la partie. Couleur ajustée pour light_grey."""
        player_value = calculate_hand_value(game_data['player_hand'])
        dealer_value = calculate_hand_value(game_data['dealer_hand'])
        
        embed = discord.Embed(
            title="Blackjack",
            color=discord.Color.light_grey() 
        )
        
        if not status_message:
            status_message = (
                "**Usage :** Take another card `hit`, double your bet `double`, "
                "then stand on one card `double down`, or split your cards into two hands `split`."
            )

        embed.description = status_message
        
        dealer_display = get_hand_display(game_data['dealer_hand'], hide_dealer_first=hide_dealer_first)
        dealer_value_display = "?" if hide_dealer_first else dealer_value
        
        player_display = get_hand_display(game_data['player_hand'])

        value_field = (
            f"**Your Hand** {player_display}\n"
            f"Value: **{player_value}**\n\n"
            f"**Dealer Hand** {dealer_display}\n"
            f"Value: **{dealer_value_display}**"
        )
        
        embed.add_field(
            name="Cartes :",
            value=value_field,
            inline=False
        )
        
        return embed

    # --- Listener pour les commandes textuelles sans préfixe (Inchangé) ---

    @commands.Cog.listener()
    async def on_message(self, message):
        if message.author.bot:
            return
            
        user_id = message.author.id
        
        if user_id not in self.ongoing_games:
            return
            
        game = self.ongoing_games[user_id]
        
        if message.channel.id != game['channel_id']:
            return

        content = message.content.lower().strip()
        action = None
        
        if content in ["hit", "tirer"]:
            action = "hit"
        elif content in ["stand", "rester"]:
            action = "stand"
        elif content in ["double", "doubler", "double down"]:
            action = "double"
        elif content in ["split", "séparer"]:
            action = "split" 
        
        if action is None:
            return

        try:
            await message.delete()
        except discord.Forbidden:
            pass 

        await self.handle_action_request(None, user_id, action)


    # --- Commande de Démarrage (MODIFIÉ pour 'half') ---

    @commands.command(name="bj", aliases=["blackjack"])
    @is_eco_allowed() 
    async def start_blackjack(self, ctx, bet: str):
        user_id = ctx.author.id
        
        if user_id in self.ongoing_games:
            return await ctx.send(f"⏳ **{ctx.author.mention}**, vous avez déjà une partie de Blackjack en cours. Terminez-la d'abord.")
            
        cash, _, _ = get_user_data(self.db_cursor, user_id)
        
        # Détermination de la mise (y compris 'all' et 'half')
        try:
            bet_str = bet.lower().replace(',', '')
            
            if bet_str in ["all", "max"]:
                amount = cash
            elif bet_str in ["half"]: # NOUVEAU : Gère la moitié
                amount = cash // 2 
                if amount == 0 and cash > 0:
                     amount = 1 # Misez au moins 1 si le solde est 1
            elif bet_str.endswith('k'):
                amount = int(float(bet_str[:-1]) * 1000)
            elif bet_str.endswith('m'):
                amount = int(float(bet_str[:-1]) * 1000000)
            else:
                amount = int(bet_str)
                
            if amount <= 0:
                if bet_str in ["all", "max", "half"] and amount == 0 and cash > 0:
                     # Cas où 'half' est demandé avec 1 de cash, déjà géré ci-dessus par amount=1
                     pass
                elif bet_str in ["all", "max"] and cash == 0:
                     return await ctx.send("💸 Vous n'avez pas de cash à miser (Votre solde est de `0`).")
                return await ctx.send("❌ La mise doit être un nombre entier positif.")
        except ValueError:
            return await ctx.send("❌ Format de mise invalide. Utilisez `!bj <montant>`, `!bj all` ou `!bj half`.")

        if amount > cash:
            self.db_conn.commit()
            return await ctx.send(f"💸 Vous n'avez pas assez de cash (`{amount:,}` requis, vous avez `{cash:,}`).")

        deck = shuffle_deck(create_deck())
        player_hand = [deal_card(deck), deal_card(deck)]
        dealer_hand = [deal_card(deck), deal_card(deck)]
        
        self.ongoing_games[user_id] = {
            'deck': deck,
            'player_hand': player_hand,
            'dealer_hand': dealer_hand,
            'bet': amount,
            'has_hit': False, 
            'channel_id': ctx.channel.id, 
            'user': ctx.author 
        }
        
        update_user_balance(self.db_cursor, user_id, cash_change=-amount)
        self.db_conn.commit()
        
        game_data = self.ongoing_games[user_id]
        embed = self.create_game_embed(ctx.author, game_data)

        # Blackjacks immédiats
        player_bj = is_blackjack(player_hand)
        dealer_bj = is_blackjack(dealer_hand)

        if player_bj or dealer_bj:
            await self.handle_immediate_blackjack(ctx, embed, player_bj, dealer_bj)
            return

        cash_after_bet = cash - amount
        view = BlackjackView(self, user_id, amount)
        view.update_buttons(is_initial_move=True, cash_available=cash_after_bet)

        message = await ctx.send(embed=embed, view=view)
        self.ongoing_games[user_id]['game_message'] = message


    # --- Le reste des logiques (handle_action_request, _handle_hit_logic, _handle_stand_logic, etc.) reste inchangé. ---

    async def handle_action_request(self, interaction: discord.Interaction | None, user_id: int, action: str):
        game = self.ongoing_games.get(user_id)
        
        if not game:
            if interaction:
                await interaction.response.send_message("❌ Partie non trouvée.", ephemeral=True)
            return

        if action == "hit":
            await self._handle_hit_logic(user_id, interaction)
        elif action == "stand":
            if interaction:
                 await interaction.response.edit_message(view=None) 
            await self._handle_stand_logic(user_id)
        elif action == "double":
            await self._handle_double_down_logic(user_id, interaction)
        elif action == "split":
            await self._handle_split_logic(user_id, interaction)


    async def _handle_hit_logic(self, user_id, interaction: discord.Interaction | None):
        game = self.ongoing_games.get(user_id)
        game_message = game['game_message']
            
        new_card = deal_card(game['deck'])
        game['player_hand'].append(new_card)
        game['has_hit'] = True 
        player_value = calculate_hand_value(game['player_hand'])
        
        embed = self.create_game_embed(game['user'], game, status_message=f"**{game['user'].display_name} tire !**")
        
        if player_value > 21:
            final_cash_change = await self.end_game_logic(user_id, "loss")
            final_embed = self._create_final_simple_embed(game['user'], "loss", game['bet'], final_cash_change)
            
            if interaction:
                await interaction.response.edit_message(embed=final_embed, view=None)
            else:
                 await game_message.edit(embed=final_embed, view=None)

        else:
            new_view = BlackjackView(self, user_id, game['bet'])
            new_view.update_buttons(is_initial_move=False, cash_available=0) 
            
            if interaction:
                await interaction.response.edit_message(embed=embed, view=new_view)
            else:
                await game_message.edit(embed=embed, view=new_view)

            if player_value == 21:
                await self._handle_stand_logic(user_id)


    async def _handle_stand_logic(self, user_id: int):
        game = self.ongoing_games.get(user_id)
        game_message = game['game_message']
        
        dealer_value = calculate_hand_value(game['dealer_hand'])
        player_value = calculate_hand_value(game['player_hand'])

        while dealer_value < 17:
            new_card = deal_card(game['deck'])
            game['dealer_hand'].append(new_card)
            dealer_value = calculate_hand_value(game['dealer_hand'])
        
        if dealer_value > 21:
            result = "win"
        elif dealer_value > player_value:
            result = "loss"
        elif dealer_value < player_value:
            result = "win"
        else:
            result = "push"
            
        final_cash_change = await self.end_game_logic(user_id, result)
        
        final_embed = self._create_final_simple_embed(game['user'], result, game['bet'], final_cash_change)
        
        await game_message.edit(embed=final_embed, view=None)


    async def _handle_double_down_logic(self, user_id: int, interaction: discord.Interaction | None):
        game = self.ongoing_games.get(user_id)
        game_message = game['game_message']
        
        if game.get('has_hit'):
            if interaction:
                await interaction.response.send_message("❌ Double Down non autorisé après avoir tiré.", ephemeral=True)
            return
            
        cash, _, _ = get_user_data(self.db_cursor, user_id)
        current_bet = game['bet']
        
        if current_bet > cash - current_bet:
            self.db_conn.commit()
            error_msg = "💸 Vous n'avez pas assez de cash pour Doubler la mise."
            if interaction:
                 await interaction.response.send_message(error_msg, ephemeral=True)
            else:
                 await game_message.channel.send(f"⚠️ {game['user'].mention}: {error_msg}", delete_after=5)
            return

        update_user_balance(self.db_cursor, user_id, cash_change=-current_bet)
        game['bet'] *= 2
        game['has_hit'] = True 
        
        new_card = deal_card(game['deck'])
        game['player_hand'].append(new_card)
        player_value = calculate_hand_value(game['player_hand'])
        
        embed = self.create_game_embed(game['user'], game, status_message=f"**DOUBLE DOWN !** Mise totale : `{game['bet']:,}`. Carte tirée : {display_card(new_card)}")

        if player_value > 21:
            final_cash_change = await self.end_game_logic(user_id, "loss")
            final_embed = self._create_final_simple_embed(game['user'], "loss", game['bet'], final_cash_change)
            
            if interaction:
                await interaction.response.edit_message(embed=final_embed, view=None)
            else:
                await game_message.edit(embed=final_embed, view=None)
        else:
            if interaction:
                await interaction.response.edit_message(embed=embed, view=None)
            else:
                await game_message.edit(embed=embed, view=None)
                
            await self._handle_stand_logic(user_id)

    async def _handle_split_logic(self, user_id: int, interaction: discord.Interaction | None):
        game = self.ongoing_games.get(user_id)
        
        response_text = "⚠️ **Le Split n'est pas encore implémenté !** Seules les actions Hit, Stand et Double Down sont prises en charge."
        
        if interaction:
            await interaction.response.send_message(response_text, ephemeral=True)
            cash, _, _ = get_user_data(self.db_cursor, user_id)
            view = BlackjackView(self, user_id, game['bet'])
            view.update_buttons(is_initial_move=True, cash_available=cash - game['bet'])
            await interaction.edit_original_response(view=view)
        else:
            await game['game_message'].channel.send(f"⚠️ {game['user'].mention}: {response_text}", delete_after=5)

    # --- Gestion de Fin de Partie Immédiate (Blackjack 2.5x) ---

    async def handle_immediate_blackjack(self, ctx, embed, player_bj, dealer_bj):
        user_id = ctx.author.id
        bet = self.ongoing_games[user_id]['bet']
        
        result_type = None
        
        if player_bj and dealer_bj:
            result_type = "push"
        elif player_bj:
            result_type = "win_bj" 
        elif dealer_bj:
            result_type = "loss"
        
        final_cash_change = await self.end_game_logic(user_id, result_type)
        
        final_embed = self._create_final_simple_embed(ctx.author, result_type, bet, final_cash_change)

        await ctx.send(embed=final_embed, view=None)


    # --- Logique de Gain/Perte (Règles de gain définitives) ---

    async def end_game_logic(self, user_id: int, result_type: str):
        """Applique les gains/pertes et supprime la partie en cours. Retourne le changement total de cash."""
        game = self.ongoing_games.pop(user_id, None)
        
        if not game:
            return 0

        bet = game['bet']
        cash_change = 0
        
        if result_type == "win_bj":
            cash_change = bet + int(bet * 2.5) 
        
        elif result_type == "win":
            cash_change = bet * 2 
            
        elif result_type == "push":
            cash_change = bet 

        if cash_change != 0:
            update_user_balance(self.db_cursor, user_id, cash_change=cash_change)
            
        self.db_conn.commit()
        
        return cash_change


async def setup(bot):
    await bot.add_cog(BlackjackGame(bot))