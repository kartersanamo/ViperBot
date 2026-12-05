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
from core.decorators import TaskDecorator
from core.discord_helpers import require_text_channel
from ui.views.tickets_panel_view import send_tickets_panel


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

        if option == "Tickets":
            await send_tickets_panel(channel)

        await interaction.edit_original_response(content="`✅` Successfully sent your message prompt!")


async def setup(client: TicketsBot) -> None:
    await client.add_cog(TicketsSend(client))
