from __future__ import annotations

import os
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.database import DatabasePool
from core.loggers import log_tasks
from services.ticket_creation_service import (
    HISTORY_CUSTOM_ID,
    TICKET_CUSTOM_PREFIX,
    TicketCreationService,
)
from ui.views.paginator import Paginator

TICKETS_BANNER = "assets/banners/tickets.jpg"


def _accent() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


def tickets_banner_file() -> discord.File | None:
    if os.path.isfile(TICKETS_BANNER):
        return discord.File(TICKETS_BANNER, filename=os.path.basename(TICKETS_BANNER))
    return None


def tickets_banner_attachment_url() -> str | None:
    if os.path.isfile(TICKETS_BANNER):
        return f"attachment://{os.path.basename(TICKETS_BANNER)}"
    return None


def _logo_file() -> discord.File | None:
    path = ConfigManager.get("LOGO")
    if path and os.path.isfile(path):
        return discord.File(path, filename=os.path.basename(path))
    return None


def _logo_attachment_url() -> str | None:
    path = ConfigManager.get("LOGO")
    if path and os.path.isfile(path):
        return f"attachment://{os.path.basename(path)}"
    return None


def _category_entries(tickets: dict[str, Any]) -> list[tuple[str, str, str, dict[str, Any]]]:
    """Return (display_title, category_name, type_name, type_info) rows for the panel."""
    entries: list[tuple[str, str, str, dict[str, Any]]] = []
    for category_name, category_info in tickets.items():
        if not isinstance(category_info, dict):
            continue
        types = [
            (type_name, type_info)
            for type_name, type_info in category_info.items()
            if type_name != "Role" and isinstance(type_info, dict)
        ]
        if not types:
            continue
        if len(types) == 1:
            type_name, type_info = types[0]
            entries.append((category_name, category_name, type_name, type_info))
            continue
        for type_name, type_info in types:
            entries.append((type_name, category_name, type_name, type_info))
    return entries


class OpenTicketButton(ui.Button):
    def __init__(self, category_name: str, ticket_type_name: str) -> None:
        super().__init__(
            style=discord.ButtonStyle.secondary,
            label="Open",
            custom_id=f"{TICKET_CUSTOM_PREFIX}{category_name}::{ticket_type_name}",
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await TicketCreationService().new_ticket(interaction)


class TicketHistoryButton(ui.Button):
    def __init__(self) -> None:
        super().__init__(
            style=discord.ButtonStyle.secondary,
            emoji="📨",
            label="My Tickets",
            custom_id=HISTORY_CUSTOM_ID,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        await _send_ticket_history(interaction)


class TicketsPanelView(ui.LayoutView):
    """Persistent Components V2 ticket panel with Open buttons (no dropdowns)."""

    def __init__(self, *, include_logo_thumbnail: bool = False) -> None:
        super().__init__(timeout=None)
        tickets = ConfigManager.tickets()
        banner_url = tickets_banner_attachment_url()
        logo_url = _logo_attachment_url() if include_logo_thumbnail else None

        if banner_url:
            self.add_item(ui.MediaGallery(discord.MediaGalleryItem(banner_url)))

        heading = (
            "# Viper Support\n"
            "Choose whichever fits. It only decides who picks it up.\n\n"
            "-# Be specific, include evidence when you can, and a staff member will help ASAP."
        )
        if logo_url:
            children: list = [
                ui.Section(
                    ui.TextDisplay(heading),
                    accessory=ui.Thumbnail(logo_url, description="Viper"),
                )
            ]
        else:
            children = [ui.TextDisplay(heading)]

        for display_title, category_name, type_name, type_info in _category_entries(tickets):
            emoji = str(type_info.get("Emoji") or "").strip()
            description = str(type_info.get("Description") or "").strip()
            heading = f"{emoji} **{display_title}**" if emoji else f"**{display_title}**"
            if description:
                heading = f"{heading}\n{description}"
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(
                ui.Section(
                    ui.TextDisplay(heading),
                    accessory=OpenTicketButton(category_name, type_name),
                )
            )

        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(
            ui.TextDisplay("Want to see your previous tickets? Click **My Tickets** below.")
        )
        children.append(ui.ActionRow(TicketHistoryButton()))
        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(ui.TextDisplay(f"-# {ConfigManager.get('FOOTER', 'Viper Bot')}"))

        self.add_item(ui.Container(*children, accent_colour=_accent()))


async def _send_ticket_history(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(content="...", ephemeral=True)
    rows = DatabasePool.execute(
        "SELECT opened_at, name, type, transcript, reason FROM viper_tickets "
        "WHERE owner_id = %s AND is_active = 0 ORDER BY opened_at",
        (interaction.user.id,),
    )
    data: list[str] = []
    for row in rows:
        opened_at = int(float(row["opened_at"]))
        data.append(
            f"`📖` **Ticket:** {row['name']} ({row['type']})\n"
            f" **Transcript:** [Ticket Transcript]({row['transcript']})\n"
            f" **Created At:** <t:{opened_at}:f>\n"
            f" **Closure Reason:** {row['reason']}\n"
        )
    if not data:
        data = ["No data found."]
    else:
        data.reverse()

    paginate = Paginator()
    paginate.title = f"{interaction.user.name}'s Tickets"
    paginate.sep = 5
    paginate.data = data
    await paginate.send(interaction)
    log_tasks.info(
        "Sent ticket history to %s (%s)", interaction.user, interaction.user.id
    )


async def send_tickets_panel(channel: discord.abc.Messageable) -> discord.Message:
    files: list[discord.File] = []
    banner = tickets_banner_file()
    logo = _logo_file()
    if banner is not None:
        files.append(banner)
    if logo is not None:
        files.append(logo)

    view = TicketsPanelView(include_logo_thumbnail=logo is not None)
    kwargs: dict[str, Any] = {"view": view}
    if files:
        kwargs["files"] = files
    return await channel.send(**kwargs)
