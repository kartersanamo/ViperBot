import asyncio
import datetime
import json

import discord
import requests

from core.config import ConfigManager
from core.loggers import log_tasks
from services.sync_api import parse_json_safe, sync_get
from ui.modals.enter_code_modal import EnterCode
from ui.sync_support import get_verified_role, refresh_verify_panel, reply_ephemeral
from ui.views.confirm_buttons_view import ConfirmButtons


class SyncButtons(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def is_user_eligible(self, interaction: discord.Interaction) -> bool:
        joined_at = getattr(interaction.user, "joined_at", None)
        if joined_at is None:
            return False
        return joined_at.timestamp() + 900 <= datetime.datetime.now().timestamp()

    @discord.ui.button(
        label="Sync Account",
        style=discord.ButtonStyle.green,
        custom_id="viper:sync:link",
    )
    async def sync_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        try:
            if not await self.is_user_eligible(interaction):
                log_tasks.warning(
                    "%s (%s) has not been in the server for 15 minutes to sync yet",
                    interaction.user,
                    interaction.user.id,
                )
                await reply_ephemeral(
                    interaction,
                    content=(
                        "You must be in this discord server for at least **fifteen minutes** "
                        "to sync. Please try again later!"
                    ),
                )
                return

            await interaction.response.send_modal(EnterCode())
            log_tasks.info(
                "%s (%s) clicked the '%s' button",
                interaction.user,
                interaction.user.id,
                button.label,
            )

        except discord.NotFound:
            log_tasks.warning(
                "Sync button interaction expired for %s (%s)",
                interaction.user,
                interaction.user.id,
            )
        except Exception as error:
            log_tasks.error(
                "%s (%s) failed to click the '%s' button: %s",
                interaction.user,
                interaction.user.id,
                button.label,
                error,
                exc_info=True,
            )
            await reply_ephemeral(
                interaction,
                content="An unexpected error occurred. Please try again later.",
            )

    @discord.ui.button(
        label="Unsync Account",
        style=discord.ButtonStyle.red,
        custom_id="viper:sync:unlink",
    )
    async def unsync_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        try:
            if not await self.is_user_eligible(interaction):
                log_tasks.warning(
                    "%s (%s) has not been in the server for 15 minutes to unsync yet",
                    interaction.user,
                    interaction.user.id,
                )
                await reply_ephemeral(
                    interaction,
                    content=(
                        "You must be in this discord server for at least **fifteen minutes** "
                        "to unsync. Please try again later!"
                    ),
                )
                return

            if not await reply_ephemeral(interaction, content="Checking sync status..."):
                return

            original_response = await asyncio.to_thread(sync_get, interaction.user.id)

            if original_response.status_code != 200:
                log_tasks.error(
                    "API returned status %s for %s",
                    original_response.status_code,
                    interaction.user.id,
                )
                role = get_verified_role(interaction.guild) if interaction.guild else None
                member = interaction.user if isinstance(interaction.user, discord.Member) else None
                if role and member and role in member.roles:
                    await member.remove_roles(role)
                    await interaction.edit_original_response(
                        content="Unsynced your account by removing your `@Verified` role."
                    )
                else:
                    await interaction.edit_original_response(content="You are not synced.")
                return

            if not original_response.text or original_response.text.strip() == "":
                log_tasks.error("Empty response from API for %s", interaction.user.id)
                await interaction.edit_original_response(
                    content="Received invalid response from sync service. Please try again later.",
                )
                return

            try:
                response = parse_json_safe(original_response.text)
            except (requests.exceptions.JSONDecodeError, json.JSONDecodeError, ValueError) as json_err:
                log_tasks.error(
                    "JSON decode error for %s: %s",
                    interaction.user.id,
                    json_err,
                    exc_info=True,
                )
                await interaction.edit_original_response(
                    content="Received invalid data from sync service. Please try again later.",
                )
                return

            if response.get("success"):
                embed = discord.Embed(
                    description="Are you sure you'd like to **unsync** your account?",
                    color=discord.Color.from_str(ConfigManager.get("EMBED_COLOR")),
                )
                logo_url = interaction.client.app.embeds.get_logo_url(
                    ConfigManager.get("LOGO")
                )
                embed.set_footer(text=ConfigManager.get("FOOTER"), icon_url=logo_url)

                buttons = ConfirmButtons()
                buttons.panel_interaction = interaction
                await interaction.edit_original_response(embed=embed, view=buttons)
            else:
                role = get_verified_role(interaction.guild) if interaction.guild else None
                member = interaction.user if isinstance(interaction.user, discord.Member) else None
                if role and member and role in member.roles:
                    await member.remove_roles(role)
                await interaction.edit_original_response(
                    content="You are not currently synced."
                )

            log_tasks.info(
                "%s (%s) clicked the '%s' button",
                interaction.user,
                interaction.user.id,
                button.label,
            )

        except requests.exceptions.Timeout:
            message = (
                "The sync service is taking too long to respond. Please try again later."
            )
            if interaction.response.is_done():
                await interaction.edit_original_response(content=message)
            else:
                await reply_ephemeral(interaction, content=message)
            log_tasks.error(
                "Timeout when checking sync status for %s (%s)",
                interaction.user,
                interaction.user.id,
            )

        except requests.exceptions.RequestException as req_err:
            message = "Unable to connect to sync service. Please try again later."
            if interaction.response.is_done():
                await interaction.edit_original_response(content=message)
            else:
                await reply_ephemeral(interaction, content=message)
            log_tasks.error(
                "Request error for %s (%s): %s",
                interaction.user,
                interaction.user.id,
                req_err,
                exc_info=True,
            )

        except discord.Forbidden:
            message = "I don't have permission to manage your roles."
            if interaction.response.is_done():
                await interaction.edit_original_response(content=message)
            else:
                await reply_ephemeral(interaction, content=message)
            log_tasks.error(
                "Missing permissions to remove role from %s (%s)",
                interaction.user,
                interaction.user.id,
            )

        except Exception as error:
            message = "An unexpected error occurred. Please try again later."
            if interaction.response.is_done():
                await interaction.edit_original_response(content=message)
            else:
                await reply_ephemeral(interaction, content=message)
            log_tasks.error(
                "%s (%s) failed to click the '%s' button: %s",
                interaction.user,
                interaction.user.id,
                button.label,
                error,
                exc_info=True,
            )
        finally:
            await refresh_verify_panel(interaction)
