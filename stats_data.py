# stats_data.py (Gestion de la base de données SQLite - FINAL)

import sqlite3
from typing import Dict, Any

class DatabaseManager:
    """Gère la connexion et les opérations de la base de données SQLite."""
    
    def __init__(self, db_path='bot_stats.db'):
        self.conn = sqlite3.connect(db_path)
        self.cursor = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        """Crée les tables nécessaires si elles n'existent pas."""
        # 1. Table principale des utilisateurs (Messages et Vocal - Global)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_stats (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                messages_sent INTEGER DEFAULT 0,
                voice_time_seconds INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
        """)
        # 2. Table des statistiques par salon (Messages - Global)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS channel_stats (
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                messages_sent INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, channel_id)
            )
        """)
        # 3. NOUVELLE TABLE: Statistiques par utilisateur et par salon (Messages - Détaillé)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_channel_stats (
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                messages_sent INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, channel_id, user_id)
            )
        """)
        self.conn.commit()

    # --- Fonctions de Tracking en Temps Réel (utilisées par on_message/on_voice_state_update) ---

    def update_user_message_count(self, guild_id: int, user_id: int):
        """Incrémente le nombre de messages globaux par utilisateur."""
        self.cursor.execute("""
            INSERT INTO user_stats (guild_id, user_id, messages_sent)
            VALUES (?, ?, 1)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET 
                messages_sent = messages_sent + 1
        """, (guild_id, user_id))
        self.conn.commit()

    def update_channel_message_count(self, guild_id: int, channel_id: int):
        """Incrémente le nombre de messages globaux par salon."""
        self.cursor.execute("""
            INSERT INTO channel_stats (guild_id, channel_id, messages_sent)
            VALUES (?, ?, 1)
            ON CONFLICT(guild_id, channel_id) DO UPDATE SET 
                messages_sent = messages_sent + 1
        """, (guild_id, channel_id))
        self.conn.commit()
        
    def update_user_channel_message_count(self, guild_id: int, channel_id: int, user_id: int):
        """Incrémente le nombre de messages pour un utilisateur dans un salon spécifique."""
        self.cursor.execute("""
            INSERT INTO user_channel_stats (guild_id, channel_id, user_id, messages_sent)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(guild_id, channel_id, user_id) DO UPDATE SET 
                messages_sent = messages_sent + 1
        """, (guild_id, channel_id, user_id))
        self.conn.commit()

    def update_user_voice_time(self, guild_id: int, user_id: int, time_spent: int):
        """Ajoute du temps vocal (en secondes) à un utilisateur."""
        self.cursor.execute("""
            INSERT INTO user_stats (guild_id, user_id, voice_time_seconds)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET 
                voice_time_seconds = voice_time_seconds + ?
        """, (guild_id, user_id, time_spent, time_spent))
        self.conn.commit()

    # --- Fonctions de Récupération (utilisées par les commandes s?u, s?t, s?channel) ---

    def get_user_stats(self, guild_id: int, user_id: int) -> Dict[str, Any]:
        # ... (inchangé)
        self.cursor.execute("""
            SELECT messages_sent, voice_time_seconds 
            FROM user_stats 
            WHERE guild_id = ? AND user_id = ?
        """, (guild_id, user_id))
        row = self.cursor.fetchone()
        return {'messages_sent': row[0], 'voice_time_seconds': row[1]} if row else {'messages_sent': 0, 'voice_time_seconds': 0}

    def get_channel_stats(self, guild_id: int, channel_id: int) -> int:
        # ... (inchangé)
        self.cursor.execute("""
            SELECT messages_sent
            FROM channel_stats
            WHERE guild_id = ? AND channel_id = ?
        """, (guild_id, channel_id))
        row = self.cursor.fetchone()
        return row[0] if row else 0

    def get_top_channel_users(self, guild_id: int, channel_id: int, limit: int = 5):
        """Récupère le classement des utilisateurs pour un salon donné."""
        # ... (inchangé)
        self.cursor.execute("""
            SELECT user_id, messages_sent
            FROM user_channel_stats
            WHERE guild_id = ? AND channel_id = ? AND messages_sent > 0
            ORDER BY messages_sent DESC
            LIMIT ?
        """, (guild_id, channel_id, limit))
        return self.cursor.fetchall()
        
    def get_top_channels(self, guild_id: int, limit: int = 5):
        # ... (inchangé)
        self.cursor.execute("""
            SELECT channel_id, messages_sent
            FROM channel_stats
            WHERE guild_id = ? AND messages_sent > 0
            ORDER BY messages_sent DESC
            LIMIT ?
        """, (guild_id, limit))
        return self.cursor.fetchall()

    # --- Fonction d'Insertion en Masse pour l'Historique (MISES À JOUR ICI) ---

    def insert_bulk_all(self, guild_id: int, user_data: Dict[int, int], channel_data: Dict[int, int], user_channel_data: Dict[tuple, int]):
        """Insère les données historiques dans les trois tables principales."""
        
        # 1. Mise à jour de user_stats (Globale par utilisateur)
        user_updates = [(guild_id, user_id, count) for user_id, count in user_data.items()]
        self.cursor.executemany("""
            INSERT INTO user_stats (guild_id, user_id, messages_sent)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, user_id) DO UPDATE SET 
                messages_sent = messages_sent + excluded.messages_sent
        """, user_updates)
        
        # 2. Mise à jour de channel_stats (Globale par salon)
        channel_updates = [(guild_id, channel_id, count) for channel_id, count in channel_data.items()]
        self.cursor.executemany("""
            INSERT INTO channel_stats (guild_id, channel_id, messages_sent)
            VALUES (?, ?, ?)
            ON CONFLICT(guild_id, channel_id) DO UPDATE SET 
                messages_sent = messages_sent + excluded.messages_sent
        """, channel_updates)

        # 3. Mise à jour de user_channel_stats (Détaillé par utilisateur/salon)
        user_channel_updates = [(guild_id, key[0], key[1], count) for key, count in user_channel_data.items()]
        self.cursor.executemany("""
            INSERT INTO user_channel_stats (guild_id, channel_id, user_id, messages_sent)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(guild_id, channel_id, user_id) DO UPDATE SET 
                messages_sent = messages_sent + excluded.messages_sent
        """, user_channel_updates)
        
        self.conn.commit()


# Un dictionnaire pour suivre l'heure d'entrée en vocal
# {user_id: start_time_timestamp}
VOICE_START_TIMES: Dict[int, int] = {}