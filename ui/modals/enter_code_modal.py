import asyncio
import json

import discord
import requests
from discord import ui

from core.loggers import log_tasks
from services.sync_api import parse_json_safe, sync_get, sync_put
from ui.sync_support import (
    get_verified_role,
    log_sync_event,
    refresh_verify_panel,
    reply_ephemeral,
)


class EnterCode(ui.Modal, title="Enter your verification code below"):
    code = ui.TextInput(
        label="What is the code that was provided to you?",
        style=discord.TextStyle.short,
        max_length=12,
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not await reply_ephemeral(
            interaction, content="Checking your verification code..."
        ):
            return

        try:
            existing = await asyncio.to_thread(sync_get, interaction.user.id)
            if existing.status_code == 200 and existing.text.strip():
                try:
                    existing_data = parse_json_safe(existing.text)
                    if existing_data.get("success"):
                        username = existing_data.get("response", {}).get(
                            "username", "unknown"
                        )
                        await interaction.edit_original_response(
                            content=(
                                f"You're already synced with **{username}**. "
                                "Use **Unsync Account** first if you need to link a different account."
                            )
                        )
                        return
                except (json.JSONDecodeError, ValueError):
                    pass

            try:
                code = int(str(self.code.value).strip())
            except (TypeError, ValueError):
                log_tasks.warning(
                    "%s (%s) entered an invalid code '%s'",
                    interaction.user,
                    interaction.user.id,
                    self.code.value,
                )
                await interaction.edit_original_response(
                    content="Invalid verification code. Please try again."
                )
                return

            response = await asyncio.to_thread(sync_put, interaction.user.id, code)

            if response.status_code == 404:
                log_tasks.warning(
                    "%s (%s) attempted to sync, but their account was not found (404).",
                    interaction.user,
                    interaction.user.id,
                )
                await interaction.edit_original_response(
                    content="Invalid verification code. Please try again."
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
                    "JSON decode error for %s (sync submit): %s",
                    interaction.user.id,
                    error,
                    exc_info=True,
                )
                await interaction.edit_original_response(
                    content="Received invalid data from sync service. Please try again later."
                )
                return

            if not response_data.get("success"):
                log_tasks.error(
                    "Could not verify %s (%s) due to an invalid response from API %s",
                    interaction.user,
                    interaction.user.id,
                    response_data,
                )
                await interaction.edit_original_response(
                    content="Invalid verification code. Please try again."
                )
                return

            guild = interaction.guild
            if guild is None:
                await interaction.edit_original_response(
                    content="This command can only be used in a server."
                )
                return

            verified_role = get_verified_role(guild)
            if verified_role is None:
                await interaction.edit_original_response(
                    content="Verified role is not configured. Please contact staff."
                )
                return

            try:
                member = await guild.fetch_member(interaction.user.id)
            except (discord.NotFound, discord.HTTPException) as error:
                log_tasks.warning(
                    "Could not fetch member %s for sync: %s",
                    interaction.user.id,
                    error,
                    exc_info=True,
                )
                member = None
            if member is None:
                await interaction.edit_original_response(
                    content="Could not resolve your server membership. Try again."
                )
                return

            await member.add_roles(verified_role, reason="Viper account sync")
            await interaction.edit_original_response(
                content=(
                    "You have successfully completed the verification process and "
                    "**synced** your account."
                )
            )

            profile_response = await asyncio.to_thread(sync_get, interaction.user.id)
            if profile_response.status_code == 404:
                log_tasks.warning(
                    "%s (%s) attempted to fetch synced data, but their account was not found (404).",
                    interaction.user,
                    interaction.user.id,
                )
                await interaction.edit_original_response(
                    content=(
                        "Account synced, but profile lookup failed. Please contact support "
                        "if your nickname did not update."
                    )
                )
                return

            try:
                profile_data = parse_json_safe(profile_response.text)
            except (
                requests.exceptions.JSONDecodeError,
                json.JSONDecodeError,
                ValueError,
            ) as error:
                log_tasks.error(
                    "JSON decode error for %s (sync fetch): %s",
                    interaction.user.id,
                    error,
                    exc_info=True,
                )
                return

            username = profile_data.get("response", {}).get("username")
            if not username:
                return

            await log_sync_event(
                interaction.client,
                "Account Synced",
                fields={
                    "Target": f"{interaction.user.mention} (`{interaction.user.id}`)",
                    "Details": f"Synced account with IGN **{username}**",
                },
                summary=f"Synced account with IGN **{username}**",
            )

            try:
                await member.edit(nick=str(username)[:32], reason="Viper account sync")
            except discord.Forbidden:
                log_tasks.warning(
                    "Could not change %s (%s)'s nickname due to missing permissions.",
                    interaction.user,
                    interaction.user.id,
                )
                await interaction.edit_original_response(
                    content=(
                        "You have successfully completed the verification process and "
                        "**synced** your account.\n"
                        "`Note: I could not change your nickname due to missing permissions.`"
                    )
                )

            log_tasks.info(
                "Successfully synced %s (%s) with the IGN of '%s'",
                interaction.user,
                interaction.user.id,
                username,
            )

        except Exception as error:
            log_tasks.error(
                "Could not verify %s (%s) due to %s",
                interaction.user,
                interaction.user.id,
                error,
                exc_info=True,
            )
            try:
                await interaction.edit_original_response(
                    content="Failed! I could not verify your account. Please try again later."
                )
            except discord.HTTPException:
                pass
        finally:
            await refresh_verify_panel(interaction)
