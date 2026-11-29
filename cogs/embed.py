from discord.ext import commands
from discord import app_commands
import discord

from core.errors.logging import log_exception
from core.loggers import log_tasks
from services.permission_service import is_staff
from ui.views.embed_editor import EmbedDraft, EmbedEditorView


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
        extra_hint = None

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

            if target_message.embeds:
                draft = EmbedDraft.from_embed(target_message.embeds[0])
            elif target_message.flags.components_v2:
                extra_hint = (
                    "-# Loaded a V2 message · preview starts fresh; "
                    "**Update Message** will replace it"
                )
            else:
                await interaction.response.send_message(
                    "`❌` That message has no embeds.", ephemeral=True
                )
                return

            if target_message.author.id != interaction.client.user.id:
                target_message = None
                if extra_hint is None:
                    extra_hint = (
                        "-# Loaded embed preview · Send creates a new message"
                    )

        view = EmbedEditorView(
            owner_id=interaction.user.id,
            draft=draft,
            target_message=target_message,
            extra_hint=extra_hint,
        )
        await interaction.response.send_message(view=view, ephemeral=True)


async def setup(client: commands.Bot) -> None:
    await client.add_cog(Embed(client))
