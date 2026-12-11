import discord
from discord import app_commands
from discord.ext import commands

from services.ore_finder import build_ore_maps, OreMapError


class OreCommands(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ore", description="Карты руды сервера Rust")
    @app_commands.describe(server_name="Точное название сервера")
    async def ore(self, interaction: discord.Interaction, server_name: str):
        await interaction.response.defer(thinking=True)
        try:
            result = await build_ore_maps(server_name, interaction)
            files = [discord.File(p) for p in result.images.values()]
            await interaction.followup.send(
                content=f"Карты руды: **{result.server_name}**",
                files=files,
            )
        except OreMapError as e:
            await interaction.followup.send(str(e))


async def setup(bot: commands.Bot):
    await bot.add_cog(OreCommands(bot))