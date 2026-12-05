from __future__ import annotations

import asyncio
import datetime
import json
import os
from typing import Any

import discord
import requests
from discord import ui

from core.config import ConfigManager
from core.loggers import log_tasks
from services.sync_api import parse_json_safe, sync_get
from ui.modals.enter_code_modal import EnterCode
from ui.sync_support import refresh_verify_panel, reply_ephemeral
from ui.views.confirm_buttons_view import ConfirmButtons

SYNC_BANNER = "assets/banners/sync.jpg"
# Matches the blue glow on assets/banners/sync.jpg
SYNC_ACCENT = 0x4595C7
SYNC_LINK_ID = "viper:sync:link"
SYNC_UNLINK_ID = "viper:sync:unlink"


def _accent() -> discord.Color:
    return discord.Color(SYNC_ACCENT)


def sync_banner_file() -> discord.File | None:
    if os.path.isfile(SYNC_BANNER):
        return discord.File(SYNC_BANNER, filename=os.path.basename(SYNC_BANNER))
    return None


def sync_banner_attachment_url() -> str | None:
    if os.path.isfile(SYNC_BANNER):
        return f"attachment://{os.path.basename(SYNC_BANNER)}"
    return None


async def _is_user_eligible(interaction: discord.Interaction) -> bool:
    joined_at = getattr(interaction.user, "joined_at", None)
    if joined_at is None:
        return False
    return joined_at.timestamp() + 900 <= datetime.datetime.now().timestamp()


class SyncAccountButton(ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Sync Account",
            style=discord.ButtonStyle.success,
            custom_id=SYNC_LINK_ID,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            if not await _is_user_eligible(interaction):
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
                self.label,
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
                self.label,
                error,
                exc_info=True,
            )
            await reply_ephemeral(
                interaction,
                content="An unexpected error occurred. Please try again later.",
            )


class UnsyncAccountButton(ui.Button):
    def __init__(self) -> None:
        super().__init__(
            label="Unsync Account",
            style=discord.ButtonStyle.danger,
            custom_id=SYNC_UNLINK_ID,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            if not await _is_user_eligible(interaction):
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
            except (
                requests.exceptions.JSONDecodeError,
                json.JSONDecodeError,
                ValueError,
            ) as json_err:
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
                    color=_accent(),
                )
                logo_url = interaction.client.app.embeds.get_logo_url(
                    ConfigManager.get("LOGO")
                )
                embed.set_footer(text=ConfigManager.get("FOOTER"), icon_url=logo_url)

                buttons = ConfirmButtons()
                buttons.panel_interaction = interaction
                await interaction.edit_original_response(embed=embed, view=buttons)
            else:
                await interaction.edit_original_response(
                    content="You are not currently synced."
                )

            log_tasks.info(
                "%s (%s) clicked the '%s' button",
                interaction.user,
                interaction.user.id,
                self.label,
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
                self.label,
                error,
                exc_info=True,
            )
        finally:
            await refresh_verify_panel(interaction)


SYNC_INTRO = (
    "In order to receive support from our staff team, you will need to verify yourself first. "
    "This is a quick process - do not be worried."
)
SYNC_STEPS = (
    "**Steps**\n"
    "> **1)** Connect to **`play.vipermc.com`**\n"
    "> **2)** Type **`/sync`** in one of our lobbies\n"
    "> **3)** Copy the code, return to Discord, and click the green **Sync Account** button\n"
    "> **4)** Enter your sync code in the pop-up, press submit, and you're done!"
)
SYNC_ALT = (
    "**Can't join play.vipermc.com?**\n"
    "Connect to **`sync.vipermc.com`** instead - you'll get a code on the server screen, "
    "then come back here and click **Sync Account** below."
)
SYNC_UNLINK_HINT = (
    "-# Wish to unlink your account? Press the red **Unsync Account** button."
)
SYNC_DESCRIPTION = "\n\n".join((SYNC_INTRO, SYNC_STEPS, SYNC_ALT, SYNC_UNLINK_HINT))


class SyncButtonsView(ui.View):
    """Classic Sync / Unsync buttons for ephemeral embed replies."""

    def __init__(self, *, timeout: float | None = 180.0) -> None:
        super().__init__(timeout=timeout)
        self.add_item(SyncAccountButton())
        self.add_item(UnsyncAccountButton())


def build_sync_ephemeral() -> tuple[list[discord.Embed], list[discord.File], SyncButtonsView]:
    """Banner embed + content embed in one ephemeral message."""
    embeds: list[discord.Embed] = []
    files: list[discord.File] = []
    banner = sync_banner_file()
    if banner is not None:
        files.append(banner)
        banner_embed = discord.Embed(color=_accent())
        banner_embed.set_image(url=sync_banner_attachment_url())
        embeds.append(banner_embed)
    embeds.append(
        discord.Embed(
            title="Account Verification",
            description=SYNC_DESCRIPTION,
            color=_accent(),
        )
    )
    return embeds, files, SyncButtonsView()


class SyncPanelView(ui.LayoutView):
    """Persistent Components V2 sync panel with banner + Sync/Unsync buttons."""

    def __init__(self) -> None:
        super().__init__(timeout=None)
        banner_url = sync_banner_attachment_url()
        if banner_url:
            self.add_item(ui.MediaGallery(discord.MediaGalleryItem(banner_url)))

        children: list = [
            ui.TextDisplay(f"# Account Verification\n{SYNC_INTRO}"),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(SYNC_STEPS),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(SYNC_ALT),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(SYNC_UNLINK_HINT),
            ui.ActionRow(SyncAccountButton(), UnsyncAccountButton()),
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small),
            ui.TextDisplay(f"-# {ConfigManager.get('FOOTER', 'Viper Bot')}"),
        ]
        self.add_item(ui.Container(*children, accent_colour=_accent()))


async def send_sync_panel(channel: discord.abc.Messageable) -> discord.Message:
    banner = sync_banner_file()
    view = SyncPanelView()
    kwargs: dict[str, Any] = {"view": view}
    if banner is not None:
        kwargs["file"] = banner
    return await channel.send(**kwargs)
