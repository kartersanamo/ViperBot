import asyncio
import json

import discord
import requests

from core.loggers import log_tasks
from services.sync_api import parse_json_safe, sync_delete, sync_get
from ui.sync_support import (
    find_role_by_name,
    log_sync_event,
    rank_from_payload,
    refresh_verify_panel,
    username_from_payload,
)


class ConfirmButtons(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.panel_interaction: discord.Interaction | None = None

    async def perform_unsync(self, interaction: discord.Interaction):
        try:
            user = interaction.user
            if not isinstance(user, discord.Member):
                await interaction.edit_original_response(
                    content="This can only be used in a server."
                )
                return

            oldresponse = await asyncio.to_thread(sync_get, user.id)

            if oldresponse.status_code == 404:
                log_tasks.warning(
                    "%s (%s) attempted to unsync, but their account was not found (404).",
                    interaction.user,
                    interaction.user.id,
                )
                await interaction.edit_original_response(
                    content="Account not found. It seems your account is already not synced."
                )
                return

            try:
                oldresponse_data = parse_json_safe(oldresponse.text)
            except (
                requests.exceptions.JSONDecodeError,
                json.JSONDecodeError,
                ValueError,
            ) as error:
                log_tasks.error(
                    "JSON decode error for %s (unsync get): %s",
                    user.id,
                    error,
                    exc_info=True,
                )
                await interaction.edit_original_response(
                    content="Received invalid data from sync service. Please try again later."
                )
                return

            response = await asyncio.to_thread(sync_delete, user.id)

            if response.status_code == 404:
                log_tasks.warning(
                    "%s (%s) attempted to unsync, but their account was not found during deletion (404).",
                    interaction.user,
                    interaction.user.id,
                )
                await interaction.edit_original_response(
                    content="Account not found during unsync. It seems your account is already not synced."
                )
                return

            try:
                response_data = parse_json_safe(response.text)
            except (
                requests.exceptions.JSONDecodeError,
                json.JSONDecodeError,
                ValueError,
            ) as error:
                log_tasks.error(
                    "JSON decode error for %s (unsync delete): %s",
                    user.id,
                    error,
                    exc_info=True,
                )
                await interaction.edit_original_response(
                    content="Received invalid data from sync service. Please try again later."
                )
                return

            if response_data.get("success"):
                old_username = username_from_payload(oldresponse_data) or "unknown"
                old_rank = rank_from_payload(oldresponse_data)
                if interaction.guild is not None and old_rank:
                    role = find_role_by_name(interaction.guild, old_rank)
                    if role and role in user.roles:
                        await user.remove_roles(role, reason="Viper account unsync")
                try:
                    await user.edit(nick=None)
                except discord.Forbidden:
                    log_tasks.warning(
                        "Could not clear nickname for %s (%s) during unsync",
                        user,
                        user.id,
                    )
                await interaction.edit_original_response(
                    content="Successfully **unsynced** your account.",
                    embed=None,
                    view=None,
                )
                details = f"Unsynced from IGN **{old_username}**"
                if old_rank:
                    details += f" (rank **{old_rank}**)"
                await log_sync_event(
                    interaction.client,
                    "Account Unsynced",
                    fields={
                        "Target": f"{user.mention} (`{user.id}`)",
                        "Details": details,
                    },
                    summary=details,
                )
                log_tasks.info(
                    "Successfully unsynced %s (%s) from the IGN of '%s' (rank '%s')",
                    interaction.user,
                    interaction.user.id,
                    old_username,
                    old_rank or "unknown",
                )
            else:
                log_tasks.error(
                    "Could not unsync %s (%s) due to an invalid response from API %s",
                    interaction.user,
                    interaction.user.id,
                    response_data,
                )
                await interaction.edit_original_response(
                    content="Failed! I could not unsync your account."
                )

        except Exception as error:
            log_tasks.error(
                "Could not unsync %s (%s) due to %s",
                interaction.user,
                interaction.user.id,
                error,
                exc_info=True,
            )
            await interaction.edit_original_response(
                content="Failed! I could not unsync your account. Please try again later."
            )

    @discord.ui.button(
        emoji="👍",
        style=discord.ButtonStyle.grey,
        custom_id="viper:sync:confirm-yes",
    )
    async def confirm_yes(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        try:
            await interaction.response.defer(ephemeral=True)
            await self.perform_unsync(interaction)
            log_tasks.info(
                "%s (%s) clicked the '%s' button",
                interaction.user,
                interaction.user.id,
                button.emoji,
            )
        except Exception as error:
            await interaction.edit_original_response(
                content="Something went wrong while unsyncing. Please try again."
            )
            log_tasks.error(
                "%s (%s) failed to click the '%s' button %s",
                interaction.user,
                interaction.user.id,
                button.emoji,
                error,
                exc_info=True,
            )
        finally:
            if self.panel_interaction is not None:
                await refresh_verify_panel(self.panel_interaction)

    @discord.ui.button(
        emoji="👎",
        style=discord.ButtonStyle.grey,
        custom_id="viper:sync:confirm-no",
    )
    async def confirm_no(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ):
        try:
            await interaction.response.defer(ephemeral=True)
            await interaction.edit_original_response(
                content="Unsync cancelled.",
                embed=None,
                view=None,
            )
            log_tasks.info(
                "%s (%s) clicked the '%s' button",
                interaction.user,
                interaction.user.id,
                button.emoji,
            )
        except Exception as error:
            await interaction.edit_original_response(
                content="Something went wrong. Please try again."
            )
            log_tasks.error(
                "%s (%s) failed to click the '%s' button %s",
                interaction.user,
                interaction.user.id,
                button.emoji,
                error,
                exc_info=True,
            )
        finally:
            if self.panel_interaction is not None:
                await refresh_verify_panel(self.panel_interaction)
