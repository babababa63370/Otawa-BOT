import discord
from discord.ext import commands
import sqlite3
import time
import random
# CORRECTION : Utilisation de l'importation relative pour les fichiers dans le même package
from .main_economy import DB_FILE, get_user_data, update_user_balance, is_eco_allowed

# --- Constantes pour les récompenses et les cooldowns ---
COOLDOWN_HOUR = 3600      # 1 heure
COOLDOWN_TWO_HOURS = 7200 # 2 heures
COOLDOWN_FOUR_HOURS = 14400 # 4 heures

# Les montants des GAINS sont basés sur le cooldown
REWARD_HOUR_MIN = 1500
REWARD_HOUR_MAX = 2500

REWARD_TWO_HOURS_MIN = 2000
REWARD_TWO_HOURS_MAX = 3250

REWARD_FOUR_HOURS_MIN = 3000
REWARD_FOUR_HOURS_MAX = 5000

# --- CONSTANTES POUR LA PERTE ---
CHANCE_OF_LOSS_PERCENT = 40 # 20% de chance de perdre au lieu de gagner

# Montants des pertes (en pourcentage du gain potentiel pour équilibrer)
LOSS_PERCENT_MIN = 40
LOSS_PERCENT_MAX = 100 

class EconomyDaily(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db_conn = sqlite3.connect(DB_FILE)
        self.db_cursor = self.db_conn.cursor()

    
    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):
        """Gestionnaire d'erreurs local pour les cooldowns, incluant le Timestamp."""
        
        if isinstance(error, commands.CommandOnCooldown) and ctx.command.cog_name == "EconomyDaily":
            
            remaining = error.retry_after
            cooldown_end_time = int(time.time() + remaining)
            
            timestamp_relative = f"<t:{cooldown_end_time}:R>" # Format relatif (dans x temps)
            timestamp_exact = f"<t:{cooldown_end_time}:T>"   # Format heure exacte
            
            hours = int(remaining // 3600)
            minutes = int((remaining % 3600) // 60)
            seconds = int(remaining % 60)
            
            time_left_str = ""
            if hours > 0:
                time_left_str += f"{hours}h "
            if minutes > 0:
                time_left_str += f"{minutes}m "
            if seconds > 0:
                time_left_str += f"{seconds}s"
            
            
            embed = discord.Embed(
                title=f"⏳ Commande `!!{ctx.command.name}` en Cooldown !",
                color=discord.Color.orange()
            )
            embed.description = (
                f"Vous avez utilisé cette commande récemment et devez attendre avant de la réutiliser.\n\n"
                f"⏰ **Temps restant :** {timestamp_relative} (soit environ {time_left_str.strip()})\n"
                f"➡️ **Disponible à :** {timestamp_exact}"
            )

            await ctx.send(embed=embed)
        
    
    def process_daily_command(self, user_id, min_reward, max_reward):
        """Logique centralisée pour calculer le gain ou la perte (cash peut devenir négatif)."""
        
        # 1. Vérifier si l'utilisateur gagne ou perd
        if random.randint(1, 100) <= CHANCE_OF_LOSS_PERCENT:
            
            # --- Cas de la PERTE ---
            
            # Récupérer le solde total pour calculer la perte maximale possible
            cash, bank, _ = get_user_data(self.db_cursor, user_id)
            total_balance = cash + bank
            
            # Calculer la perte potentielle max et min
            max_loss_amount = int(max_reward * (LOSS_PERCENT_MAX / 100))
            min_loss_amount = int(max_reward * (LOSS_PERCENT_MIN / 100))
            
            # Si le solde total est de 0 ou moins, la perte est nulle.
            if total_balance <= 0:
                new_cash, new_bank, _ = update_user_balance(self.db_cursor, user_id, cash_change=0, bank_change=0)
                self.db_conn.commit()
                return 0, new_cash, new_bank, "ZERO_LOSS"
            
            # 2. Déterminer la perte à appliquer
            # La perte réelle est plafonnée par le solde total (pour garantir que cash + bank >= 0)
            loss_cap = min(total_balance, max_loss_amount)
            loss = random.randint(min(min_loss_amount, loss_cap), loss_cap)
            
            # --- NOUVELLE LOGIQUE : APPLIQUER TOUTE LA PERTE SUR LE CASH ---
            
            # La perte est appliquée uniquement au cash, la banque n'est pas touchée.
            # Le cash peut devenir négatif car la perte était limitée par le solde total.
            cash_change_db = -loss
            bank_change_db = 0 

            # Mettre à jour la DB
            # Il faut que la fonction update_user_balance permette au cash d'être négatif
            update_user_balance(self.db_cursor, user_id, cash_change=cash_change_db, bank_change=bank_change_db)
            self.db_conn.commit()
            
            # Récupérer les nouveaux soldes après commit
            final_cash, final_bank, _ = get_user_data(self.db_cursor, user_id)
            
            return -loss, final_cash, final_bank, "LOSS"
            
        else:
            
            # --- Cas du GAIN (Inchangé) ---
            gain = random.randint(min_reward, max_reward)
            
            # Mettre à jour le solde
            new_cash, new_bank, _ = update_user_balance(self.db_cursor, user_id, cash_change=gain)
            self.db_conn.commit()
            
            return gain, new_cash, new_bank, "GAIN"


    # ------------------------------------------------------------------
    # ⏱️ COMMANDES DE TRAVAIL AVEC COOLDOWN ⏱️
    # ------------------------------------------------------------------
    
    def _create_work_embed(self, ctx, result, new_cash, new_bank, status, work_type):
        """Fonction utilitaire pour générer l'Embed de résultat."""
        
        total_balance = new_cash + new_bank
        
        if status == "GAIN":
            embed = discord.Embed(
                title=f"✅ Travail {work_type} Terminé !",
                description=f"Vous avez **gagné** : **{result:,} 💰** en cash.",
                color=discord.Color.green()
            )
        elif status == "LOSS":
            description = f"Oups ! Vous avez **perdu** : **{-result:,} 💰** en cash."
            
            if new_cash < 0:
                description += f"\n\n🚨 **ATTENTION :** Votre cash est en négatif (**{-new_cash:,} 💰**)."
            
            embed = discord.Embed(
                title=f"❌ Échec de {work_type} !",
                description=description,
                color=discord.Color.red()
            )
        else: # ZERO_LOSS
            embed = discord.Embed(
                title="⚠️ Chance de Perte Évitée !",
                description=f"Vous n'avez rien gagné, mais heureusement votre solde total de **{total_balance:,} 💰** était trop bas pour risquer une perte.",
                color=discord.Color.gold()
            )

        embed.set_footer(text=f"Nouveau solde Cash : {new_cash:,} | Total : {total_balance:,}")
        return embed

    @commands.command(name="work", aliases=["wk"])
    @commands.cooldown(1, COOLDOWN_HOUR, commands.BucketType.user)
    @is_eco_allowed() 
    async def work_hour(self, ctx):
        result, new_cash, new_bank, status = self.process_daily_command(
            ctx.author.id, 
            REWARD_HOUR_MIN, 
            REWARD_HOUR_MAX
        )
        embed = self._create_work_embed(ctx, result, new_cash, new_bank, status, "`!!work`")
        await ctx.send(embed=embed)


    @commands.command(name="slut", aliases=["sl"])
    @commands.cooldown(1, COOLDOWN_TWO_HOURS, commands.BucketType.user)
    @is_eco_allowed() 
    async def work_two_hours(self, ctx):
        result, new_cash, new_bank, status = self.process_daily_command(
            ctx.author.id, 
            REWARD_TWO_HOURS_MIN, 
            REWARD_TWO_HOURS_MAX
        )
        embed = self._create_work_embed(ctx, result, new_cash, new_bank, status, "`!!slut`")
        await ctx.send(embed=embed)


    @commands.command(name="crime")
    @commands.cooldown(1, COOLDOWN_FOUR_HOURS, commands.BucketType.user)
    @is_eco_allowed() 
    async def work_four_hours(self, ctx):
        result, new_cash, new_bank, status = self.process_daily_command(
            ctx.author.id, 
            REWARD_FOUR_HOURS_MIN, 
            REWARD_FOUR_HOURS_MAX
        )
        embed = self._create_work_embed(ctx, result, new_cash, new_bank, status, "`!!crime`")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(EconomyDaily(bot))