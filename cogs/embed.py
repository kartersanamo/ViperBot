from discord.ext import commands
from discord import app_commands
import discord

from core.errors.logging import log_exception
from core.loggers import log_tasks
from services.permission_service import is_staff
from ui.views.embed_editor import EDITOR_HINT, EmbedDraft, EmbedEditorView


class Embed(commands.Cog):
    def __init__(self, client: commands.Bot):
        self.client = client

    @app_commands.command(name="embed", description="Open the embed editor")
    @app_commands.describe(
        message_id="Optional message ID in this channel to load/edit an existing embed"
    )
    async def embed(
        self,
        interaction: discord.Interaction,
        message_id: str | None = None,
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "`❌` Use this command in a server.", ephemeral=True
            )
            return

        if not await is_staff(interaction.user, interaction.guild):
            await interaction.response.send_message(
                "`❌` Staff only.", ephemeral=True
            )
            return

        draft = EmbedDraft()
        target_message = None

        if message_id:
            if not message_id.isdigit():
                await interaction.response.send_message(
                    "`❌` Message ID must be a number.", ephemeral=True
                )
                return
            try:
                target_message = await interaction.channel.fetch_message(int(message_id))
            except discord.NotFound as e:
                log_exception(
                    log_tasks,
                    e,
                    bot_name="Viper",
                    component="embed_load_message",
                    extra={"message_id": message_id},
                )
                await interaction.response.send_message(
                    "`❌` Could not find that message in this channel.",
                    ephemeral=True,
                )
                return
            except discord.HTTPException as e:
                log_exception(
                    log_tasks,
                    e,
                    bot_name="Viper",
                    component="embed_load_message",
                    extra={"message_id": message_id},
                )
                await interaction.response.send_message(
                    "`❌` Failed to load that message.", ephemeral=True
                )
                return

            if not target_message.embeds:
                await interaction.response.send_message(
                    "`❌` That message has no embeds.", ephemeral=True
                )
                return

            draft = EmbedDraft.from_embed(target_message.embeds[0])
            if target_message.author.id != interaction.client.user.id:
                target_message = None

        view = EmbedEditorView(
            owner_id=interaction.user.id,
            draft=draft,
            target_message=target_message,
        )
        content = f"{EDITOR_HINT}\n{draft.status_line()}"
        if target_message:
            kind = "V2" if target_message.flags.components_v2 else "embed"
            content += (
                f"\n-# Updating {kind} message `{target_message.id}` "
                f"in {target_message.channel.mention}"
            )
        elif message_id:
            content += "\n-# Loaded embed preview · Send creates a new message"

        await interaction.response.send_message(
            content=content,
            embed=draft.to_embed(),
            view=view,
            ephemeral=True,
        )


async def setup(client: commands.Bot) -> None:
    await client.add_cog(Embed(client))
