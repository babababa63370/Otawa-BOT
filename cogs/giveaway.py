# cogs/giveaway.py

import discord
from discord.ext import commands, tasks
from datetime import datetime, timedelta
import random
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .core import Core 

class Giveaway(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        
    def get_core(self) -> 'Core':
        return self.bot.get_cog('Core')

    @commands.Cog.listener()
    async def on_ready(self):
        # Démarrage conditionnel de la tâche après le chargement du Core
        core = self.get_core()
        if core.giveaways and not self.check_giveaways.is_running():
            self.check_giveaways.start()

    # --- Tâche de fond ---
    
    @tasks.loop(seconds=10)
    async def check_giveaways(self):
        core = self.get_core()
        now = datetime.now()
        giveaways_to_end = []
        
        for message_id, data in list(core.giveaways.items()):
            end_time = data['end_time']
            if now >= end_time:
                giveaways_to_end.append(message_id)

        for message_id in giveaways_to_end:
            data = core.giveaways[message_id]
            await self.end_giveaway(message_id, data['channel_id'], data['winners_count'], data['prize'])
            
        if giveaways_to_end:
            await core.save_data()
            
        # Arrêter la tâche si plus de giveaway
        if not core.giveaways and self.check_giveaways.is_running():
            self.check_giveaways.stop()
            
    @check_giveaways.before_loop
    async def before_check_giveaways(self):
        await self.bot.wait_until_ready()
        
    # --- Logique d'exécution ---

    async def end_giveaway(self, message_id: int, channel_id: int, winners_count: int, prize: str):
        core = self.get_core()
        channel: Optional[discord.TextChannel] = self.bot.get_channel(channel_id)
        if not channel:
            if message_id in core.giveaways:
                del core.giveaways[message_id]
            return
        
        try:
            message = await channel.fetch_message(message_id)
        except discord.NotFound:
            if message_id in core.giveaways:
                del core.giveaways[message_id]
            return
        
        reaction = discord.utils.get(message.reactions, emoji="🎉")
        if not reaction:
            await channel.send("Le giveaway a été annulé (pas de réactions).")
            if message_id in core.giveaways:
                del core.giveaways[message_id]
            return

        users = [user async for user in reaction.users() if user != self.bot.user]
        
        if not users:
            await channel.send(f"Personne n'a participé au giveaway de **{prize}**.")
            if message_id in core.giveaways:
                del core.giveaways[message_id]
            return

        effective_winners_count = min(winners_count, len(users))
        
        winners = random.sample(users, effective_winners_count)
        winner_mentions = ' '.join([winner.mention for winner in winners])
        
        await channel.send(f"🎉 Le giveaway de **{prize}** est terminé ! 🎉\nFélicitations à {winner_mentions} !")
        
        embed = message.embeds[0]
        embed.title = "🎉 GIVEAWAY TERMINÉ 🎉"
        embed.description = f"**Prix :** {prize}\n**Gagnant(s) :** {winner_mentions}"
        embed.color = discord.Color.gold()
        await message.edit(embed=embed, view=None)

        if message_id in core.giveaways:
            del core.giveaways[message_id]

    # --- Commandes Slash ---
    
    @discord.app_commands.command(name="giveaway", description="Lance un giveaway !")
    @discord.app_commands.describe(duree="Durée du giveaway (ex: 10m, 1h, 1j).", gagnants="Nombre de gagnants.", prix="Le prix à gagner.")
    async def create_giveaway(self, interaction: discord.Interaction, duree: str, gagnants: int, prix: str):
        core = self.get_core()
        await interaction.response.defer(ephemeral=True)
        
        if gagnants <= 0:
            await interaction.followup.send("Le nombre de gagnants doit être supérieur à 0.")
            return

        # Parsing de la durée
        unit = duree[-1]
        try:
            value = int(duree[:-1])
        except ValueError:
            await interaction.followup.send("Format de durée invalide. Utilisez 's', 'm', 'h' ou 'j' (ex: 10m).")
            return
            
        duration_seconds = 0
        if unit == 's':
            duration_seconds = value
        elif unit == 'm':
            duration_seconds = value * 60
        elif unit == 'h':
            duration_seconds = value * 3600
        elif unit == 'j':
            duration_seconds = value * 86400
        else:
            await interaction.followup.send("Format de durée invalide. Utilisez 's', 'm', 'h' ou 'j' (ex: 10m).")
            return

        if duration_seconds <= 0:
            await interaction.followup.send("La durée du giveaway doit être supérieure à zéro.")
            return

        end_time = datetime.now() + timedelta(seconds=duration_seconds)
        
        embed = discord.Embed(
            title="🎉 Giveaway 🎉",
            description=f"Réagis avec 🎉 pour participer !\n\n"
                        f"**Prix :** {prix}\n"
                        f"**Gagnant(s) :** {gagnants}\n"
                        f"**Se termine :** <t:{int(end_time.timestamp())}:R>",
            color=0x2E8B57
        )
        embed.set_footer(text=f"Lancé par {interaction.user.display_name} | ID du message: {0}")
        
        giveaway_message = await interaction.channel.send(embed=embed)
        await giveaway_message.add_reaction("🎉")

        # Mise à jour de l'embed avec le vrai ID de message
        embed.set_footer(text=f"Lancé par {interaction.user.display_name} | ID du message: {giveaway_message.id}")
        await giveaway_message.edit(embed=embed)

        core.giveaways[giveaway_message.id] = {
            'channel_id': interaction.channel.id,
            'winners_count': gagnants,
            'prize': prix,
            'end_time': end_time
        }
        
        core.save_data()
        await interaction.followup.send("Giveaway lancé avec succès !")
        if not self.check_giveaways.is_running():
            self.check_giveaways.start()

    @discord.app_commands.command(name="reroll", description="Relance un giveaway terminé.")
    @discord.app_commands.describe(message_id="L'ID du message du giveaway.", gagnants="Le nombre de nouveaux gagnants (facultatif).")
    async def reroll_giveaway(self, interaction: discord.Interaction, message_id: str, gagnants: int = None):
        await interaction.response.defer(ephemeral=True)

        try:
            original_message = await interaction.channel.fetch_message(int(message_id))
        except discord.NotFound:
            await interaction.followup.send("Message non trouvé. Veuillez vérifier l'ID.")
            return
        
        if not original_message.embeds or "giveaway" not in original_message.embeds[0].title.lower():
            await interaction.followup.send("Ce n'est pas un message de giveaway.")
            return

        try:
            prize = original_message.embeds[0].description.split("**Prix :** ")[1].split("\n")[0].strip()
            reaction = discord.utils.get(original_message.reactions, emoji="🎉")
            users = [user async for user in reaction.users() if user != self.bot.user]
            
            if not users:
                await interaction.followup.send("Personne n'a participé à ce giveaway.")
                return

            if gagnants is not None:
                winners_count = gagnants
            else:
                # Tente de récupérer le nombre de gagnants original
                winners_count_text = original_message.embeds[0].description.split("**Gagnant(s) :** ")[1].split("\n")[0].strip()
                try:
                    winners_count = int(winners_count_text)
                except ValueError:
                    winners_count = len(original_message.mentions) if original_message.mentions else 1
                    await interaction.followup.send(f"⚠️ Avertissement : Impossible de trouver le nombre de gagnants original. Relance de {winners_count} gagnant(s) par défaut.", ephemeral=True)
            
            if winners_count <= 0:
                winners_count = 1
                await interaction.followup.send(f"Le nombre de gagnants spécifié est invalide. Relance de 1 gagnant par défaut.", ephemeral=True)
            
            new_winners = random.sample(users, min(winners_count, len(users)))
            new_winner_mentions = ' '.join([winner.mention for winner in new_winners])

            await interaction.channel.send(
                f"🎉 Nouveau tirage au sort pour le giveaway de **{prize}** ! 🎉\nFélicitations à {new_winner_mentions} !"
            )
            await interaction.followup.send("Giveaway relancé avec succès !")
            
        except (IndexError, ValueError) as e:
            print(f"Erreur de reroll : {e}")
            await interaction.followup.send("Une erreur est survenue lors du relancement. Le message est peut-être corrompu.")

async def setup(bot):
    await bot.add_cog(Giveaway(bot))