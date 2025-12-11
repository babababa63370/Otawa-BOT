# main.py (ANTI-LOGS ET REDÉMARRAGE BRUTAL)

import discord
from discord.ext import commands
import os
import sys  
from dotenv import load_dotenv
import asyncio
import warnings 
import logging 
# from keep_alive import keep_alive 
import json
from datetime import datetime
import traceback 

# =========================================================
# 🌟 FILTRAGE DES LOGS ET AVERTISSEMENTS (TOP LEVEL) 🌟
# =========================================================

# 1. Masquer les logs INFO/DEBUG de la librairie discord.py (ex: discord.client)
logging.getLogger('discord').setLevel(logging.WARNING) 
logging.getLogger('discord.http').setLevel(logging.WARNING)

# 2. Masquer les avertissements spécifiques aiohttp/asyncio lors de la fermeture
def filter_warnings():
    """Ignore les avertissements aiohttp et asyncio liés à une fermeture non propre."""
    # Unclosed client session/connector (aiohttp)
    warnings.filterwarnings(
        "ignore", 
        message="unclosed client session|unclosed connector", 
        category=ResourceWarning
    )
    # Task destroyed but pending (asyncio)
    warnings.filterwarnings(
        "ignore", 
        message="Task .* was destroyed but it is pending!", 
        category=RuntimeWarning
    )

# Appel immédiat de la fonction pour appliquer le filtre au démarrage du script
filter_warnings()

# =========================================================
# --- Reste du script ---
# =========================================================

# --- Fonction utilitaire de Log (Votre propre log, qui reste visible) ---
def log_print(message):
    """Affiche un message préfixé par la date et l'heure."""
    timestamp = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    print(f"{timestamp} {message}")
    
# --- Configuration et Constantes ---
load_dotenv()
TOKEN = os.getenv('DISCORD_TOKEN')
DATA_FILE = "bot_data.json" 

if not TOKEN:
    log_print("ERREUR: Le jeton DISCORD_TOKEN n'a pas été trouvé. Assurez-vous d'avoir un fichier .env.")
    exit()

# Initialisation du fichier de données s'il n'existe pas
if not os.path.exists(DATA_FILE):
    with open(DATA_FILE, 'w') as f:
        json.dump({"eco_allowed_users": []}, f, indent=4) 
    log_print(f"Fichier de données initialisé : {DATA_FILE}")

# --- Intents (Inchangé) ---
intents = discord.Intents.default()
intents.message_content = True 
intents.reactions = True
intents.members = True      
intents.presences = True    
intents.invites = True      
intents.guilds = True       
intents.bans = True
intents.messages = True 
intents.guild_messages = True 
intents.integrations = True 

# --- Initialisation du Bot ---
bot = commands.Bot(command_prefix='+', intents=intents, help_command=None) 
bot.restart_requested = False 

# Liste des Cogs à charger (Inchangée)
COGS_TO_LOAD = [
    'cogs.core', 
    'cogs.custom_help',    
    'cogs.moderation',
    'cogs.sanctions_viewer',
    'cogs.giveaway',
    'cogs.ticket',
    'cogs.fun',
    'cogs.ping',  
    'cogs.welcome',
    'cogs.bot_admin', 
    'cogs.logger', 
    'cogs.server',
    'cogs.invite',
    'cogs.voice_bot',
    'cogs.demote',
    'cogs.captcha',
    'cogs.level',
    'cogs.embed_tools',
    'cogs.voice_counter',
    'cogs.stats_cog',
    'cogs.management_cog',           
    'cogs.prefix_management_cog',
    
    'cogs.economy.main_economy', 
    'cogs.economy.bank_actions',
    "cogs.economy.commande_daily",
    'cogs.economy.economy_admin',         
    'cogs.economy.economy_admin_money', 
    'cogs.economy.economy_admin_setup',     
    'cogs.economy.leaderboard',
    'cogs.economy.rob_system',
    'cogs.economy.blackjack_cog'                       
]

async def load_extensions():
    """Charge tous les Cogs listés."""
    log_print("--- Chargement des Cogs ---")
    for extension in COGS_TO_LOAD:
        try:
            await bot.load_extension(extension)
            log_print(f"✅ Extension chargée : {extension}")
        except Exception:
            log_print(f"❌ Échec du chargement de l'extension {extension}.")
            import traceback
            traceback.print_exc()
    
# 🌟 LOGIQUE DU DOUBLE PRÉFIXE !! 🌟 (Inchangée)
@bot.event
async def on_message(message):
    if message.author.bot:
        return

    content = message.content.lower()
    
    if content.startswith("!!"):
        
        ctx = await bot.get_context(message)
        command_name_with_args = message.content[2:].strip()
        command_name = command_name_with_args.split(' ')[0]
        
        eco_commands = [
            "bal", "balance", "money", "work", "shop", "slut", "crime",
            "dep", "depo", "depos", "deposi", "deposit", 
            "wit", "withd", "withdr", "withdra", "withdraw", "with",
            "leaderboard", "lb", 
            "eco-perm-give",
            "add-money", "add", "eco-add", 
            "remove-money", "rem", "eco-rem",
            "transfer-money", "force-pay", "eco-transfer",
            "rob", "bj", "blackjack",
            "load", "unload", "reload", "restart" 
        ]
        
        if command_name in eco_commands:
            command = bot.get_command(command_name)
            if command:
                message.content = f"+{command_name_with_args}" 
                await bot.process_commands(message)
                return 

    await bot.process_commands(message)


@bot.event
async def on_ready():
    """Événement appelé lorsque le bot est prêt."""
    log_print(f'\n--- {bot.user} est connecté ! ---')
    log_print(f'Synchronisation des commandes slash...')
    
    try:
        synced_commands = await bot.tree.sync()
        log_print(f"✅ {len(synced_commands)} commandes slash synchronisées globalement.")
    except Exception as e:
        log_print(f"❌ Erreur lors de la synchronisation des commandes slash : {e}")
        traceback.print_exc()

# La fonction main() redevient synchrone et gère l'exécution principale
def main():
    log_print("Démarrage du bot...")
    # Le chargement des extensions doit être fait dans un contexte asynchrone
    asyncio.run(load_extensions()) 
    
    try:
        # bot.run() bloque et retourne uniquement lorsque le bot est déconnecté
        bot.run(TOKEN)
    except discord.LoginFailure:
        log_print("Échec de la connexion. Vérifiez votre jeton.")
    except KeyboardInterrupt:
        pass 
    except Exception as e:
        log_print(f"Une erreur fatale est survenue pendant l'exécution: {e}")
        
    # Tentative de nettoyage de la session aiohttp
    if bot.http and getattr(bot.http, 'session', None):
        try:
            asyncio.run(bot.http.session.close())
            log_print("✅ Session aiohttp fermée.")
        except Exception:
            pass
        
    # Retourne l'état du redémarrage
    return bot.restart_requested

    
if __name__ == '__main__':
    
    # keep_alive() # Décommentez si vous utilisez keep_alive

    # Le processus principal démarre la boucle de vie du bot
    if main():
        # --- LOGIQUE DE REDÉMARRAGE BRUTALE (os.execv) ---
        log_print("\n🔥 Signal de redémarrage détecté. Redémarrage immédiat du processus...")
        
        # Redémarre le script actuel en remplaçant le processus Python en cours
        os.execv(sys.executable, ['python'] + sys.argv)
    else:
        log_print("\nLe bot s'est arrêté. Fin du processus.")