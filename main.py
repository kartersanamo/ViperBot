import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)

from discord.ext import commands
from discord import app_commands
import discord
from dotenv import load_dotenv

from core.app import BotApp
from core.bot_client import TicketsBot
from core.config import ConfigManager
from core.decorators import task
from core.loggers import log_commands, log_tasks

load_dotenv()

from core.errors.setup import wire_bot


COG_FILES = [
    file.split(".")[0].title()
    for file in os.listdir("cogs/")
    if file.endswith(".py")
]


class Client(TicketsBot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True
        intents.moderation = True
        super().__init__(command_prefix=".", intents=intents)
        wire_bot(self, bot_name="Viper", log_commands=log_commands, log_tasks=log_tasks)

    @task("Setup Cogs")
    async def setup_cogs(self):
        extensions = [
            "services.active_ticket_cache",
            *(f"cogs.{ext.lower()}" for ext in COG_FILES),
        ]
        for ext in extensions:
            log_tasks.info(f"Loaded extension {ext}")
            await self.load_extension(ext)

    @task("Add Ticket Views")
    async def add_ticket_views(self):
        from ui.views.ticket_logs_view import TicketLogs
        from ui.views.tickets_view import TicketsView
        from ui.views.tickets_view2_view import TicketsView2

        views: list[discord.ui.View] = [TicketsView(), TicketsView2(), TicketLogs()]
        for view in views:
            if len(view.children) == 0:
                continue
            self.add_view(view)
        log_tasks.info(
            "Registered persistent ticket views: %s",
            ", ".join(
                view.__class__.__name__ for view in views if len(view.children) > 0
            ),
        )

    @task("Start Dashboard HTTP")
    async def setup_dashboard_http(self):
        from assets.dashboard_http import DashboardHttp

        await DashboardHttp.start(client=self)
        log_tasks.info("Started optional tickets dashboard HTTP server")

    @task("Update Presence")
    async def update_presence(self):
        presence = ConfigManager.get("PRESENCE")
        activity = discord.Game(name=presence)
        await self.change_presence(activity=activity)
        log_tasks.info(f"Updated the bot's presence to {presence}")

    @task("Remove Help")
    async def remove_help(self):
        self.remove_command("help")

    @task("Sync Command Tree")
    async def sync_command_tree(self) -> list[discord.app_commands.AppCommand]:
        from core.guild_command_sync import sync_guild_commands

        return await sync_guild_commands(self, log=log_tasks)

    @task("Setup Hook")
    async def setup_hook(self):
        from core.errors.setup import wire_bot_async_setup

        await wire_bot_async_setup(self, bot_name="Viper", log_tasks=log_tasks)
        self.app = BotApp.from_bot(self)
        await self.setup_cogs()
        await self.add_ticket_views()
        await self.setup_dashboard_http()

    async def on_connect(self):
        log_tasks.info("Discord gateway connected")

    async def on_disconnect(self):
        log_tasks.warning("Discord gateway disconnected — awaiting reconnect")

    async def on_resume(self):
        await self.update_presence()
        log_tasks.info("Bot connection resumed")

    @task("Logging in")
    async def on_ready(self):
        await self.update_presence()
        await self.remove_help()
        await self.sync_command_tree()
        log_tasks.info(f"Logged in as {client.user} ({client.user.id})")


client = Client()


@task("Viper Reload Command", True)
async def viper_reload_command(interaction: discord.Interaction, cog: str):
    if interaction.guild is None:
        return await interaction.response.send_message(
            content="Commands cannot be ran in DMs!", ephemeral=True
        )
    if cog not in COG_FILES:
        await interaction.response.send_message(
            f"Invalid cog name **{cog}.py**", ephemeral=True
        )
        return
    await client.reload_extension(f"cogs.{cog.lower()}")
    synced = await client.sync_command_tree()
    await interaction.response.send_message(
        f"Successfully reloaded **{cog}.py** and synced **{len(synced)}** slash commands.",
        ephemeral=True,
    )


async def cog_autocomplete(_: discord.Interaction, current: str):
    return [
        app_commands.Choice(name=cog, value=cog)
        for cog in COG_FILES
        if current.lower() in cog.lower()
    ]


@client.tree.command(name="viper-reload", description="Reloads a Cog Class")
@app_commands.autocomplete(cog=cog_autocomplete)
async def viperreload(interaction: discord.Interaction, cog: str):
    await viper_reload_command(interaction, cog)


@client.tree.command(
    name="viper-sync",
    description="Re-register slash commands with Discord",
)
@app_commands.checks.has_any_role(*ConfigManager.all().get("ADMIN_ROLES", ["*"]))
async def vipersync(interaction: discord.Interaction):
    await interaction.response.defer(ephemeral=True)
    synced = await client.sync_command_tree()
    await interaction.followup.send(
        f"Synced **{len(synced)}** commands with Discord.",
        ephemeral=True,
    )


TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise ValueError("Set DISCORD_TOKEN in .env")

if __name__ == "__main__":
    client.run(TOKEN)
