# cogs/server.py (CORRECTED: Renamed command methods to avoid starting with 'bot_')

import discord
from discord.ext import commands
from discord import app_commands
from typing import List, Optional

# Limite d'affichage dans l'embed pour le propriétaire
MAX_GUILDS_DISPLAY = 10 

class Server(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # --- Commande Slash : /bot-servers ---

    @app_commands.command(name="bot-servers", description="[OWNER-ONLY] Affiche la liste des serveurs où le bot est présent et les liens d'invitation.")
    async def servers_list_slash(self, interaction: discord.Interaction): # ✅ Correction: Renommé de bot_servers_slash
        
        # ⚠️ Vérification stricte: Seul le propriétaire du bot doit pouvoir exécuter ceci
        if not await self.bot.is_owner(interaction.user):
            await interaction.response.send_message("❌ Cette commande est réservée au propriétaire du bot.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)

        guild_data: List[str] = []
        # Triage des serveurs par nombre de membres (du plus grand au plus petit)
        guilds = sorted(self.bot.guilds, key=lambda g: g.member_count, reverse=True)
        
        total_members = sum(g.member_count for g in guilds)
        
        # Parcourir les serveurs, en se limitant à MAX_GUILDS_DISPLAY pour l'embed
        for i, guild in enumerate(guilds):
            
            invite_link: Optional[str] = "[Pas d'invitation]"
            
            # Tente de trouver ou de créer une invitation
            if guild.me.guild_permissions.manage_guild:
                try:
                    # Tente de trouver la première invitation existante
                    invites = await guild.invites()
                    if invites:
                        invite_link = f"[Rejoindre]({invites[0].url})"
                    else:
                        # Si aucune invitation, essaie d'en créer une sur le premier salon texte disponible
                        text_channel = discord.utils.get(guild.text_channels, position=0)
                        if text_channel:
                            # Crée une invitation temporaire de 5 minutes
                            new_invite = await text_channel.create_invite(max_age=300, reason="Génération d'invite pour la commande /bot-servers (Propriétaire).") 
                            invite_link = f"[Rejoindre (Temp 5m)]({new_invite.url})"
                            
                except discord.Forbidden:
                    invite_link = "[Accès Refusé]"
                except Exception:
                    invite_link = "[Erreur Invite]"
            
            line = f"**{i+1}. {guild.name}** (`{guild.member_count}` membres, ID: `{guild.id}`)\n> {invite_link}"
            guild_data.append(line)
            
            # Arrête l'affichage après le MAX_GUILDS_DISPLAY
            if i >= MAX_GUILDS_DISPLAY - 1 and len(guilds) > MAX_GUILDS_DISPLAY:
                guild_data.append(f"*(... et {len(guilds) - MAX_GUILDS_DISPLAY} autres serveurs non affichés. Console pour la liste complète.)*")
                break
        
        embed = discord.Embed(
            title="🌐 Liste des Serveurs du Bot",
            description="\n\n".join(guild_data),
            color=discord.Color.dark_purple()
        )
        embed.set_footer(text=f"Le bot est sur {len(guilds)} serveurs | Total des membres : {total_members}")
        
        await interaction.followup.send(embed=embed, ephemeral=True)
        
    
    # --- Commande Prefix (+botservers) pour la rapidité du propriétaire ---
    @commands.command(name="botservers", description="[OWNER-ONLY] Affiche la liste des serveurs du bot (sans lien).")
    @commands.is_owner()
    async def servers_list_prefix(self, ctx: commands.Context): # ✅ Correction: Renommé de bot_servers_prefix
        
        guilds = sorted(self.bot.guilds, key=lambda g: g.member_count, reverse=True)
        total_members = sum(g.member_count for g in guilds)
        
        embed = discord.Embed(
            title="🌐 Liste des Serveurs du Bot (Rapide)",
            description=f"Le bot est sur **{len(guilds)}** serveurs pour un total de **{total_members}** membres.\n\n"
                        f"**Top {min(len(guilds), 10)} Serveurs (par membres) :**\n" + 
                        "\n".join([f"**{i+1}. {g.name}** (`{g.member_count}` membres)" for i, g in enumerate(guilds[:10])]),
            color=discord.Color.dark_purple()
        )
        embed.set_footer(text="Utilisez /bot-servers pour les liens d'invitation (mode privé).")
        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(Server(bot))