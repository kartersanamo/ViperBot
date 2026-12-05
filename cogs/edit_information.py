from __future__ import annotations

from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

from services.permission_service import is_staff
from ui.views.information_editor import EditorMode, InformationEditorView

_OPTION_TO_MODE: dict[str, EditorMode] = {
    "How to Play": "how_to_play",
    "Sync Account": "sync",
    "Rules": "rules",
}


class EditInformation(commands.Cog):
    def __init__(self, client: commands.Bot):
        self.client = client

    @app_commands.command(
        name="edit-information",
        description="Edit the Information hub or one of its buttons",
    )
    @app_commands.describe(
        option="Leave empty to edit the main Information message; or pick a button",
    )
    @app_commands.guild_only()
    async def edit_information(
        self,
        interaction: discord.Interaction,
        option: Literal["How to Play", "Sync Account", "Rules"] | None = None,
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "`❌` Use this command in a server.",
                ephemeral=True,
            )
            return

        if not await is_staff(interaction.user, interaction.guild):
            await interaction.response.send_message(
                "`❌` Staff only.",
                ephemeral=True,
            )
            return

        mode: EditorMode = (
            _OPTION_TO_MODE[option] if option is not None else "panel"
        )
        view = InformationEditorView(
            owner_id=interaction.user.id,
            bot=interaction.client,
            mode=mode,
        )
        await interaction.response.send_message(view=view, ephemeral=True)


async def setup(client: commands.Bot) -> None:
    await client.add_cog(EditInformation(client))
