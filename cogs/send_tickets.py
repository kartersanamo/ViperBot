"""
send_tickets.py

This file is the cog for the send tickets command.
It is used to send a message prompt to the ticket channel.

Copyright (c) 2026 Karter Sanamo
License: MIT
"""

from typing import Literal, Optional

import discord
from discord import app_commands
from discord.ext import commands

from core.bot_client import TicketsBot
from core.config import ConfigManager
from core.decorators import TaskDecorator
from core.discord_helpers import require_text_channel
from ui.views.ticket_logs_view import TicketLogs
from ui.views.tickets_view import TicketsView
from ui.views.tickets_view2_view import TicketsView2


class TicketsSend(commands.Cog):
    def __init__(self, client: TicketsBot):
        self.client: TicketsBot = client

    @app_commands.guild_only()
    @app_commands.command(name="send-tickets", description="Sends a message prompt.")
    @app_commands.describe(option="The message that you'd wish to send")
    async def send_tickets(
        self,
        interaction: discord.Interaction,
        option: Literal["Tickets"],
        channel: Optional[discord.TextChannel] = None,
    ) -> None:
        target = channel if channel is not None else require_text_channel(interaction.channel)
        await self.send_tickets_command(interaction, option, target)

    @TaskDecorator.task("SendTickets Command", True)
    async def send_tickets_command(
        self, interaction: discord.Interaction, option: str, channel: discord.TextChannel
    ) -> None:
        if not interaction.response.is_done():
            await interaction.response.send_message(content="`🔃` Sending your message...", ephemeral=True)

        embeds = {
            "Tickets": [
                {
                    "embed": discord.Embed(
                        color=discord.Color.from_str(ConfigManager.get("EMBED_COLOR")),
                        description=(
                            "**Select a category that best represents your ticket reasoning**:\n\n"
                            "**-** Be as specific and detailed as possible in your ticket.\n"
                            "**-** Upload visual evidence to "
                            "[Imgur](https://imgur.com/upload) or [YouTube](https://www.youtube.com/).\n"
                            "**-** A staff member will be with you as soon as possible.\n"
                            "**-** Server IP: `play.vipermc.com`"
                        ),
                    ),
                    "view": TicketsView(),
                    "image": None,
                },
                {"embed": None, "view": TicketsView2(), "image": None},
                {
                    "embed": discord.Embed(
                        color=discord.Color.from_str(ConfigManager.get("EMBED_COLOR")),
                        description="**Want to see your previous tickets? Click the envelope down below!**",
                    ),
                    "view": TicketLogs(),
                    "image": None,
                },
            ]
        }
        chosen_message: list[dict] = embeds.get(option, [])
        for message in chosen_message:
            view = message["view"]
            if view is not None and len(view.children) == 0:
                continue
            embed = message["embed"]
            if embed is not None and message["image"]:
                embed.set_image(url=message["image"])
            kwargs: dict = {"view": view} if view is not None else {}
            if embed is not None:
                kwargs["embed"] = embed
            await channel.send(**kwargs)

        await interaction.edit_original_response(content="`✅` Successfully sent your message prompt!")


async def setup(client: TicketsBot) -> None:
    await client.add_cog(TicketsSend(client))
