import discord
from discord.ext import commands
import dotenv
import os

dotenv.load_dotenv()

TOKEN = os.getenv("TOKEN")
GUILD_ID = os.getenv("MY_GUILD_ID")

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)
intents.message_content = True

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    case_insensitive=True,
    allowed_mentions=discord.AllowedMentions(everyone=True),
    )



async def setup_hook():
    await bot.load_extension("cogs.oreCommands")

    global_synced = await bot.tree.sync()
    print("Глобальная синхронизация комманд:", [cmd.name for cmd in global_synced])

    guild = discord.Object(id=GUILD_ID)
    bot.tree.copy_global_to(guild=guild)
    guild_synced = await bot.tree.sync(guild=guild)
    print("Синхронизация комманд на тестовом сервере:", [cmd.name for cmd in guild_synced])

bot.setup_hook = setup_hook

@bot.event
async def on_ready():
    print(f"Залогинился как {bot.user}")

@bot.event
async def on_guild_join(guild: discord.Guild):
    print(f"Зашел на новый сервер: {guild.name}")


bot.run(TOKEN)