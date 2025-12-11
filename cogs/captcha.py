# cogs/captcha.py

import discord
from discord.ext import commands, tasks # ⬅️ tasks ajouté
from discord import app_commands
from discord.app_commands import describe
from typing import TYPE_CHECKING, Optional
from discord.utils import utcnow 
from datetime import datetime, timedelta # ⬅️ timedelta ajouté
import random
import string
import asyncio
import io 
from PIL import Image, ImageDraw, ImageFont, ImageFilter 
import math

if TYPE_CHECKING:
    from .core import Core 

CAPTCHA_LENGTH = 5
MAX_ATTEMPTS = 3

# --- Fonction utilitaire de Log (Redéfinition pour être indépendant) ---
def log_print(message):
    """Affiche un message préfixé par la date et l'heure."""
    timestamp = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    print(f"{timestamp} {message}")

class Captcha(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
        # Démarrage de la boucle de vérification du temps d'attente
        if not self.check_captcha_timeouts.is_running():
            self.check_captcha_timeouts.start()
        
    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    # ------------------------------------------------------------------
    # --- I. Fonctions Utilitaires Captcha ---
    # ------------------------------------------------------------------
    
    # Calcule et formate l'âge du compte (Inchangé)
    def _get_account_age_info(self, member: discord.Member) -> tuple[str, str, discord.Color]:
        """Calcule l'âge d'un compte Discord et détermine la couleur de l'Embed."""
        creation_date = member.created_at
        age = utcnow() - creation_date
        
        days = age.days
        years = days // 365
        months = (days % 365) // 30
        
        age_str_list = []
        if years > 0:
            age_str_list.append(f"{years} an{'s' if years > 1 else ''}")
        if months > 0 and years < 1:
            age_str_list.append(f"{months} mois")
        
        if not age_str_list:
             age_str_list.append(f"{max(1, days)} jour{'s' if max(1, days) > 1 else ''}")
            
        age_formatted = ', '.join(age_str_list)
        
        # Couleur en fonction de l'âge (Critique si très jeune)
        color = discord.Color.red() if days < 7 else discord.Color.orange() if days < 60 else discord.Color.green()
        creation_date_formatted = creation_date.strftime("%d/%m/%Y")
        
        return creation_date_formatted, age_formatted, color

    # Génère une chaîne de caractères aléatoire (retour à la méthode standard)
    def _generate_random_text_captcha(self) -> str:
        """Génère un code Captcha aléatoire de 5 caractères."""
        return ''.join(random.choices(string.ascii_uppercase + string.digits, k=CAPTCHA_LENGTH))


    # Méthode de génération d'image (Inchangée)
    def _generate_captcha_image(self, text: str) -> io.BytesIO:
        """Génère une image Captcha robuste avec rotation des caractères et fond complexe."""
        
        # 1. PARAMÈTRES D'IMAGE
        width, height = 1400, 450
        image = Image.new('RGB', (width, height), color=(255, 255, 255))
        draw = ImageDraw.Draw(image)
        
        # Taille de police basée sur 60% de la hauteur
        font_size = int(height * 0.30)           
        
        try:
            font = ImageFont.truetype("arial.ttf", font_size) 
        except IOError:
            font = ImageFont.load_default() 

        # 2. AJOUT DE BRUIT AU FOND (Arcs et Lignes)
        for _ in range(10): 
            # Lignes aléatoires
            draw.line([random.randint(0, width), random.randint(0, height),
                       random.randint(0, width), random.randint(0, height)], 
                       fill=(random.randint(180, 220), random.randint(180, 220), random.randint(180, 220)), 
                       width=3)
                       
        for _ in range(5):
            # Arcs de cercle aléatoires
            x1 = random.randint(0, width // 2)
            y1 = random.randint(0, height // 2)
            x2 = random.randint(width // 2, width)
            y2 = random.randint(height // 2, height)
            draw.arc([x1, y1, x2, y2], 
                     start=random.randint(0, 360), 
                     end=random.randint(0, 360), 
                     fill=(random.randint(150, 200), random.randint(150, 200), random.randint(150, 200)), 
                     width=4)

        # 3. DESSIN DES CARACTÈRES AVEC ROTATION ET COULEUR ALÉATOIRE
        
        # Espace horizontal alloué par caractère
        char_spacing = width // CAPTCHA_LENGTH
        
        for i, char in enumerate(text):
            # Création d'une image temporaire pour la rotation de la lettre
            char_image = Image.new('RGBA', (font_size * 2, font_size * 2), (255, 255, 255, 0))
            char_draw = ImageDraw.Draw(char_image)
            
            # Couleur aléatoire pour le caractère
            char_color = (random.randint(0, 150), random.randint(0, 150), random.randint(0, 150))
            
            # Dessin du caractère dans l'image temporaire
            # Le positionnement (0, 0) est arbitraire car on va la centrer plus tard.
            char_draw.text((0, 0), char, font=font, fill=char_color)
            
            # Rotation aléatoire (-20 à +20 degrés)
            angle = random.randint(-20, 20)
            rotated_char = char_image.rotate(angle, expand=True)

            # Calcul des positions
            # Centre horizontal du caractère sur l'image finale
            center_x = (i * char_spacing) + (char_spacing // 2)
            # Centre vertical de l'image finale
            center_y = height // 2
            
            # Coordonnées du coin supérieur gauche pour coller l'image tournée
            paste_x = center_x - (rotated_char.width // 2)
            paste_y = center_y - (rotated_char.height // 2)
            
            # Collage sur l'image principale
            image.paste(rotated_char, (paste_x, paste_y), rotated_char)

        # 4. FILTRE FINAL POUR PLUS DE BROUILLAGE
        image = image.filter(ImageFilter.SMOOTH)
        
        # 5. SAUVEGARDE DANS LE BUFFER
        buffer = io.BytesIO()
        image.save(buffer, format='PNG')
        buffer.seek(0)
        return buffer
        
    # --- Fonctions de Log ---
    
    async def _log_verification_start(self, guild: discord.Guild, member: discord.Member):
        core = self.get_core()
        log_channel_id = core.bot_data.get("captcha_log_channel", {}).get(str(guild.id))

        if log_channel_id:
            log_channel = guild.get_channel(int(log_channel_id))
            if log_channel:
                creation_date_formatted, age_formatted, color = self._get_account_age_info(member)
                bot_name = self.bot.user.name 
                
                embed = discord.Embed(
                    title=f"🚨 Vérification Captcha Démarrée",
                    description=f"Le compte a été créé le **{creation_date_formatted}** (il y a **{age_formatted}**).\n\n{bot_name} a commencé le processus de vérification.",
                    color=color
                )
                
                embed.add_field(
                    name=f"🤖 Statut de la vérification", 
                    value=f"Rôle de vérification attribué. Captcha envoyé dans le salon de vérification.", 
                    inline=False
                )
                
                embed.set_author(name=f"{member.display_name} vient de rejoindre le serveur.", icon_url=member.display_avatar.url)
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"ID: {member.id} | Statut: En attente de vérification")

                try:
                    await log_channel.send(f"{member.mention} vient de rejoindre le serveur.", embed=embed)
                except discord.Forbidden:
                    pass
                
    async def _log_verification_success(self, guild: discord.Guild, member: discord.Member, attempts: int):
        core = self.get_core()
        log_channel_id = core.bot_data.get("captcha_log_channel", {}).get(str(guild.id))

        if log_channel_id:
            log_channel = guild.get_channel(int(log_channel_id))
            if log_channel:
                embed = discord.Embed(
                    title="✅ Vérification Captcha Réussie !",
                    description=f"{member.mention} a passé la vérification.",
                    color=discord.Color.green()
                )
                embed.add_field(name="Tentatives", value=f"{attempts + 1}", inline=True)
                embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"ID: {member.id} | Statut: Vérifié")

                try:
                    await log_channel.send(f"{member.mention} a passé la vérification !", embed=embed)
                except discord.Forbidden:
                    pass

    async def _log_verification_fail_kick(self, guild: discord.Guild, member: discord.Member, code_tried: str):
        core = self.get_core()
        log_channel_id = core.bot_data.get("captcha_log_channel", {}).get(str(guild.id))

        if log_channel_id:
            log_channel = guild.get_channel(int(log_channel_id))
            if log_channel:
                embed = discord.Embed(
                    title="❌ Échec Captcha et Expulsion",
                    description=f"L'utilisateur {member.mention} a échoué la vérification Captcha après **{MAX_ATTEMPTS} tentatives** et a été **expulsé**.",
                    color=discord.Color.red()
                )
                embed.add_field(name="Dernier Code Tenté", value=f"`{code_tried}`", inline=False)
                embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
                embed.set_thumbnail(url=member.display_avatar.url)
                embed.set_footer(text=f"ID: {member.id} | Statut: Expulsé")

                try:
                    await log_channel.send(embed=embed)
                except discord.Forbidden:
                    pass

    async def _log_verification_timeout_kick(self, guild: discord.Guild, member_id: int):
        """Log l'expulsion pour timeout."""
        core = self.get_core()
        log_channel_id = core.bot_data.get("captcha_log_channel", {}).get(str(guild.id))

        if log_channel_id:
            log_channel = guild.get_channel(int(log_channel_id))
            if log_channel:
                # Tente de récupérer les infos du membre pour l'embed (peut être None si déjà parti)
                member = guild.get_member(member_id)
                member_tag = member.mention if member else f"<@{member_id}>"
                
                embed = discord.Embed(
                    title="⏰ Échec Captcha par Temps Écoulé",
                    description=f"L'utilisateur {member_tag} n'a pas répondu au Captcha dans les 10 minutes et a été **expulsé**.",
                    color=discord.Color.dark_red()
                )
                
                if member:
                    embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
                    embed.set_thumbnail(url=member.display_avatar.url)

                embed.set_footer(text=f"ID: {member_id} | Statut: Expulsé par Timeout")

                try:
                    await log_channel.send(embed=embed)
                except discord.Forbidden:
                    pass

    async def _log_verification_bypass(self, guild: discord.Guild, member: discord.Member, moderator: discord.Member):
        """Log le bypass manuel du Captcha."""
        core = self.get_core()
        log_channel_id = core.bot_data.get("captcha_log_channel", {}).get(str(guild.id))

        if log_channel_id:
            log_channel = guild.get_channel(int(log_channel_id))
            if log_channel:
                embed = discord.Embed(
                    title="🚀 Captcha Bypass",
                    description=f"L'utilisateur {member.mention} a été **validé manuellement** par {moderator.mention}.",
                    color=discord.Color.blue()
                )
                embed.add_field(name="Raison", value="Bypass manuel (e.g., bug, urgence)", inline=False)
                embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)
                embed.set_footer(text=f"ID Membre: {member.id} | ID Modérateur: {moderator.id}")

                try:
                    await log_channel.send(embed=embed)
                except discord.Forbidden:
                    pass
                
    # ------------------------------------------------------------------
    # --- II. Tâches et Listeners Captcha ---
    # ------------------------------------------------------------------

    @tasks.loop(minutes=1.0) # Vérifie toutes les minutes
    async def check_captcha_timeouts(self):
        """Vérifie si des membres en attente ont dépassé le délai de 10 minutes."""
        core = self.get_core()
        if core is None: return

        pending_captchas_copy = core.bot_data.get("pending_captchas", {}).copy()
        
        for member_id_str, data in list(pending_captchas_copy.items()):
            try:
                member_id = int(member_id_str)
                
                # Le membre doit être dans le serveur pour être kické
                member = None
                guild = None
                for g in self.bot.guilds:
                    m = g.get_member(member_id)
                    if m:
                        member = m
                        guild = g
                        break
                        
                if not member or not guild:
                    # Le membre est parti, on le retire des pending_captchas
                    core.bot_data["pending_captchas"].pop(member_id_str, None)
                    continue

                # Calcul du temps écoulé (10 minutes max)
                timestamp = datetime.fromisoformat(data["timestamp"])
                time_diff = utcnow() - timestamp
                
                if time_diff > timedelta(minutes=10):
                    
                    # 1. Log action
                    await self._log_verification_timeout_kick(guild, member_id)
                    
                    # 2. MP message
                    try:
                        await member.send(
                            f"Vous avez été expulsé(e) du serveur **{guild.name}** car vous n'avez pas complété le Captcha de vérification dans les 10 minutes imparties."
                        )
                    except discord.Forbidden:
                        pass
                    
                    # 3. Kick member
                    try:
                        await member.kick(reason="Timeout Captcha (10 minutes écoulées).")
                    except discord.Forbidden:
                        log_print(f"ATTENTION: Le bot n'a pas pu expulser le membre {member.display_name} (ID: {member.id}) pour timeout Captcha (Forbidden).")

                    # 4. Delete Captcha message (if exists)
                    message_id = data.get("message_id")
                    captcha_channel_id = core.bot_data.get("captcha_channel", {}).get(str(guild.id))
                    if message_id and captcha_channel_id:
                        captcha_channel = guild.get_channel(int(captcha_channel_id))
                        if captcha_channel:
                            try:
                                original_captcha_msg = await captcha_channel.fetch_message(int(message_id))
                                await original_captcha_msg.delete()
                            except (discord.NotFound, discord.Forbidden, AttributeError):
                                pass

                    # 5. Remove pending status
                    core.bot_data["pending_captchas"].pop(member_id_str, None)

            except Exception as e:
                log_print(f"Erreur dans la tâche check_captcha_timeouts pour le membre {member_id_str}: {e}")
                # En cas d'erreur non gérée, supprime l'entrée pour éviter de boucler à l'infini.
                core.bot_data["pending_captchas"].pop(member_id_str, None)

        await core.save_data()


    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot: return
        
        core = self.get_core()
        if core is None: return

        guild = member.guild
        guild_id = str(guild.id)
        
        captcha_active = core.bot_data.get("captcha_active", {}).get(guild_id, False)
        role_id = core.bot_data.get("captcha_role", {}).get(guild_id)
        captcha_channel_id = core.bot_data.get("captcha_channel", {}).get(guild_id) 
        
        if not captcha_active or not role_id or not captcha_channel_id: return

        captcha_role = guild.get_role(int(role_id))
        captcha_channel = guild.get_channel(int(captcha_channel_id))
        
        if captcha_role is None or captcha_channel is None: return
            
        try:
            await member.add_roles(captcha_role, reason="Capturing member for Captcha verification.")
        except discord.Forbidden:
            return

        # Génère une chaîne de texte aléatoire
        captcha_text = self._generate_random_text_captcha()

        # Prépare l'entrée dans la BDD
        core.bot_data.setdefault("pending_captchas", {})[str(member.id)] = {
            "captcha": captcha_text, 
            "attempts": 0,
            "timestamp": utcnow().isoformat(),
            "message_id": None # ⬅️ Prépare pour l'ID du message
        }
        
        await self._log_verification_start(guild, member)
        
        captcha_image = self._generate_captcha_image(captcha_text)
        file = discord.File(captcha_image, filename="captcha.png")

        try:
            embed = discord.Embed(
                title=f"🔒 Bienvenue {member.display_name} ! Vérification requise",
                description=f"Veuillez recopier le texte affiché dans l'image ci-dessous. **Respectez les majuscules/minuscules et les chiffres.**\nVous avez **{MAX_ATTEMPTS} tentatives**.",
                color=discord.Color.red()
            )
            embed.set_image(url="attachment://captcha.png")
            
            # Envoi et récupération du message
            captcha_msg = await captcha_channel.send(member.mention, embed=embed, file=file)
            
            # Sauvegarde de l'ID du message
            core.bot_data.setdefault("pending_captchas", {})[str(member.id)]["message_id"] = str(captcha_msg.id)
            await core.save_data()
            
        except discord.Forbidden:
            pass 


    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return

        core = self.get_core()
        guild = message.guild
        guild_id = str(guild.id)
        member_id = str(message.author.id)
        
        captcha_channel_id = core.bot_data.get("captcha_channel", {}).get(guild_id)
        if str(message.channel.id) != captcha_channel_id:
            return 

        pending_captchas = core.bot_data.get("pending_captchas", {})
        captcha_data = pending_captchas.get(member_id)
        
        if captcha_data:
            member = message.author 
            expected_captcha = captcha_data["captcha"]
            attempts = captcha_data["attempts"]

            is_correct = message.content == expected_captcha

            if is_correct:
                
                # --- NOUVEAU: Suppression du message Captcha du bot ---
                message_id = captcha_data.get("message_id")
                if message_id:
                    try:
                        original_captcha_msg = await message.channel.fetch_message(int(message_id))
                        await original_captcha_msg.delete()
                    except (discord.NotFound, discord.Forbidden):
                        pass 
                # --------------------------------------------------------

                pending_captchas.pop(member_id)
                await core.save_data()
                
                role_id = core.bot_data.get("captcha_role", {}).get(guild_id)
                captcha_role = guild.get_role(int(role_id))
                
                if captcha_role:
                    try:
                        await member.remove_roles(captcha_role, reason="Captcha verification successful.")
                        await message.channel.send(f"✅ {member.mention}, vérification réussie ! Vous avez maintenant accès au serveur.", delete_after=10)
                        
                        await self._log_verification_success(guild, member, attempts)
                        
                    except discord.Forbidden:
                        await message.channel.send(f"⚠️ {member.mention}, vérification réussie mais le bot n'a pas pu retirer le rôle Captcha. Contactez un modérateur.", delete_after=15)
                
            # 2. Captcha Incorrect
            else:
                attempts += 1
                captcha_data["attempts"] = attempts
                
                if attempts >= MAX_ATTEMPTS:
                    # Échec du Captcha: Expulsion
                    pending_captchas.pop(member_id)
                    await core.save_data()
                    
                    await self._log_verification_fail_kick(guild, member, message.content)
                    
                    try:
                        await member.kick(reason=f"Échec de la vérification Captcha après {MAX_ATTEMPTS} tentatives.")
                        await message.channel.send(f"❌ {member.mention}, échec de la vérification Captcha. Vous avez été expulsé(e).", delete_after=10)
                    except discord.Forbidden:
                        await message.channel.send(f"❌ {member.mention}, échec de la vérification Captcha. Le bot n'a pas pu vous expulser, contactez un modérateur.", delete_after=15)
                else:
                    await core.save_data()
                    
                    await message.channel.send(
                        f"❌ {member.mention}, code incorrect. Il vous reste **{MAX_ATTEMPTS - attempts}** tentatives.", 
                        delete_after=10
                    )
            
            # Suppression du message de l'utilisateur (dans tous les cas)
            try:
                await message.delete()
            except discord.Forbidden:
                pass

    # ------------------------------------------------------------------
    # --- III. Commandes Slash : Configuration et Bypass ---
    # ------------------------------------------------------------------

    @app_commands.command(name="bypass-captcha", description="Permet à un modérateur de valider manuellement un utilisateur en attente de Captcha.")
    @app_commands.describe(member="Le membre à valider.")
    @app_commands.default_permissions(manage_guild=True)
    async def bypass_captcha_slash(self, interaction: discord.Interaction, member: discord.Member):
        core = self.get_core()
        guild_id = str(interaction.guild.id)
        member_id_str = str(member.id)

        if core is None: 
            return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
        
        pending_captchas = core.bot_data.get("pending_captchas", {})

        if member_id_str not in pending_captchas:
            await interaction.response.send_message(f"❌ {member.display_name} n'est pas en attente de vérification Captcha.", ephemeral=True)
            return

        captcha_data = pending_captchas.get(member_id_str)
        role_id = core.bot_data.get("captcha_role", {}).get(guild_id)
        captcha_role = interaction.guild.get_role(int(role_id)) if role_id else None
        
        # 1. Suppression du message Captcha du bot
        message_id = captcha_data.get("message_id")
        captcha_channel_id = core.bot_data.get("captcha_channel", {}).get(guild_id)
        if message_id and captcha_channel_id:
            captcha_channel = interaction.guild.get_channel(int(captcha_channel_id))
            if captcha_channel:
                try:
                    original_captcha_msg = await captcha_channel.fetch_message(int(message_id))
                    await original_captcha_msg.delete()
                except (discord.NotFound, discord.Forbidden, AttributeError):
                    pass 
        
        # 2. Retrait du rôle Captcha
        if captcha_role and member in member.roles:
            try:
                await member.remove_roles(captcha_role, reason=f"Bypass Captcha par {interaction.user.name}.")
            except discord.Forbidden:
                await interaction.response.send_message(f"⚠️ Bypass effectué, mais le bot n'a pas pu retirer le rôle {captcha_role.mention}.", ephemeral=True)
                # Ne pas retourner, continuer le reste du processus
            
        # 3. Retrait du statut en attente
        core.bot_data["pending_captchas"].pop(member_id_str)
        await core.save_data()
        
        # 4. Log action
        await self._log_verification_bypass(interaction.guild, member, interaction.user)
        
        await interaction.response.send_message(
            f"✅ Le Captcha a été contourné (Bypass) pour {member.mention}. Il a maintenant accès au serveur.", 
            ephemeral=True
        )

    # COMMANDE POUR TESTER LE CAPTCHA
    @app_commands.command(name="test-captcha", description="Génère un Captcha test dans le salon actuel pour vérifier la lisibilité et l'obfuscation.")
    @app_commands.default_permissions(manage_guild=True)
    async def test_captcha_slash(self, interaction: discord.Interaction):
        await interaction.response.send_message("Génération et envoi de l'image Captcha de test (Obfuscation Avancée)...", ephemeral=True)
        
        try:
            captcha_text = self._generate_random_text_captcha()
            
            # Utilise la fonction de génération avec obfuscation avancée
            captcha_image = self._generate_captcha_image(captcha_text)
            file = discord.File(captcha_image, filename="captcha_test.png")

            embed = discord.Embed(
                title="🔍 Captcha de Test (Obfuscation Avancée)",
                description=f"Ceci est un test pour vérifier l'obfuscation (rotation, couleurs, fond complexe). Le code est: `{captcha_text}`",
                color=discord.Color.blue()
            )
            embed.set_image(url="attachment://captcha_test.png")
            
            await interaction.channel.send(embed=embed, file=file)

        except Exception as e:
            await interaction.followup.send(f"❌ Erreur lors de la génération du Captcha de test: {e}", ephemeral=True)


    @app_commands.command(name="set-captcha-logs-channel", description="Définit le salon où les logs de vérification Captcha (détails du compte) seront envoyés.")
    @app_commands.default_permissions(manage_guild=True)
    async def set_captcha_logs_channel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        core = self.get_core()
        if core is None: return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
        
        core.bot_data.setdefault("captcha_log_channel", {})[str(interaction.guild.id)] = str(channel.id)
        await core.save_data()
        await interaction.response.send_message(f"Le salon pour les **logs Captcha** (incluant l'âge du compte et la photo de profil) a été défini sur {channel.mention}.", ephemeral=True)

    @app_commands.command(name="set-captcha-channel", description="Définit le salon où les nouveaux membres devront passer le Captcha (image et réponse).")
    @app_commands.default_permissions(manage_guild=True)
    async def set_captcha_channel_slash(self, interaction: discord.Interaction, channel: discord.TextChannel):
        core = self.get_core()
        if core is None: return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
        
        core.bot_data.setdefault("captcha_channel", {})[str(interaction.guild.id)] = str(channel.id)
        await core.save_data()
        await interaction.response.send_message(f"Le salon de vérification Captcha a été défini sur {channel.mention}.", ephemeral=True)
        
    @app_commands.command(name="set-captcha-status", description="Active/Désactive la vérification Captcha pour ce serveur.")
    @app_commands.default_permissions(manage_guild=True)
    async def set_captcha_status_slash(self, interaction: discord.Interaction, activate: bool, role: Optional[discord.Role] = None):
        core = self.get_core()
        guild_id = str(interaction.guild.id)
        
        if core is None: return await interaction.response.send_message("Erreur: Le Cog Core est introuvable.", ephemeral=True)
        
        core.bot_data.setdefault("captcha_active", {})[guild_id] = activate
        
        if activate:
            if role is None:
                await interaction.response.send_message("Vous devez spécifier un rôle pour les membres non vérifiés lors de l'activation du Captcha.", ephemeral=True)
                return
            
            if role.position >= interaction.guild.me.top_role.position:
                 await interaction.response.send_message("Le rôle Captcha doit être inférieur au rôle du bot dans la hiérarchie des rôles.", ephemeral=True)
                 return
                 
            core.bot_data.setdefault("captcha_role", {})[guild_id] = str(role.id)
            await core.save_data() 
            await interaction.response.send_message(f"Le Captcha est **ACTIVÉ**. Les nouveaux membres recevront le rôle {role.mention} jusqu'à vérification (image à déchiffrer).", ephemeral=True)
        else:
            core.bot_data.get("captcha_role", {}).pop(guild_id, None)
            await core.save_data() 
            await interaction.response.send_message("Le Captcha est **DÉSACTIVÉ**.", ephemeral=True)


async def setup(bot):
    await bot.add_cog(Captcha(bot))