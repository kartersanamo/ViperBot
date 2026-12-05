from __future__ import annotations

import os
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.database import DatabasePool
from core.errors.logging import log_exception
from core.loggers import log_tasks
from services.ticket_creation_service import (
    HISTORY_CUSTOM_ID,
    TICKET_CUSTOM_PREFIX,
    TicketCreationService,
)
from ui.views.paginator import Paginator

TICKETS_BANNER = "assets/banners/tickets.jpg"
# Matches the vibrant purple glow on assets/banners/tickets.jpg
TICKETS_ACCENT = 0x7A23AE


def _accent() -> discord.Color:
    return discord.Color(TICKETS_ACCENT)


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


def panel_heading_text(panel: dict[str, Any] | None = None) -> str:
    copy = panel or ConfigManager.load_ticket_messages().get("panel", {})
    title = str(copy.get("title") or "Viper Support").strip()
    body = str(copy.get("body") or "").strip()
    if body:
        return f"# {title}\n{body}"
    return f"# {title}"


def panel_history_hint(panel: dict[str, Any] | None = None) -> str:
    copy = panel or ConfigManager.load_ticket_messages().get("panel", {})
    return str(
        copy.get("history_hint")
        or "Want to see your previous tickets? Click **My Tickets** below."
    ).strip()


class TicketsPanelView(ui.LayoutView):
    """Persistent Components V2 ticket panel with Open buttons (no dropdowns)."""

    def __init__(self, *, include_logo_thumbnail: bool = False) -> None:
        super().__init__(timeout=None)
        tickets = ConfigManager.tickets()
        panel = ConfigManager.load_ticket_messages().get("panel", {})
        banner_url = tickets_banner_attachment_url()
        logo_url = _logo_attachment_url() if include_logo_thumbnail else None

        if banner_url:
            self.add_item(ui.MediaGallery(discord.MediaGalleryItem(banner_url)))

        heading = panel_heading_text(panel)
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
            entry_heading = f"{emoji} **{display_title}**" if emoji else f"**{display_title}**"
            if description:
                entry_heading = f"{entry_heading}\n{description}"
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(
                ui.Section(
                    ui.TextDisplay(entry_heading),
                    accessory=OpenTicketButton(category_name, type_name),
                )
            )

        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(ui.TextDisplay(panel_history_hint(panel)))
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


def remember_tickets_message(message: discord.Message) -> None:
    messages = ConfigManager.load_ticket_messages()
    messages["message"] = {
        "channel_id": message.channel.id,
        "message_id": message.id,
    }
    ConfigManager.save_ticket_messages(messages)


async def refresh_live_tickets_panel(bot: discord.Client) -> str | None:
    """Rebuild the posted Tickets panel from config. Returns an error string or None."""
    meta = ConfigManager.load_ticket_messages().get("message") or {}
    channel_id = meta.get("channel_id")
    message_id = meta.get("message_id")
    if not channel_id or not message_id:
        return "No live Tickets message is linked. Post one with /send-message Tickets."

    channel = bot.get_channel(int(channel_id))
    if channel is None:
        try:
            channel = await bot.fetch_channel(int(channel_id))
        except discord.HTTPException as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                component="tickets_live_fetch_channel",
                extra={"channel_id": channel_id},
            )
            return "Could not find the linked Tickets channel."

    try:
        message = await channel.fetch_message(int(message_id))
    except discord.HTTPException as exc:
        log_exception(
            log_tasks,
            exc,
            bot_name="Viper",
            component="tickets_live_fetch_message",
            extra={"channel_id": channel_id, "message_id": message_id},
        )
        return "Could not find the linked Tickets message. Re-post it with /send-message."

    logo_path = ConfigManager.get("LOGO")
    logo_name = os.path.basename(logo_path) if logo_path else ""
    has_logo = bool(
        logo_name and any(attachment.filename == logo_name for attachment in message.attachments)
    )
    try:
        await message.edit(view=TicketsPanelView(include_logo_thumbnail=has_logo))
    except discord.HTTPException as exc:
        log_exception(
            log_tasks,
            exc,
            bot_name="Viper",
            component="tickets_live_edit",
            extra={"channel_id": channel_id, "message_id": message_id},
        )
        return "Failed to update the live Tickets message."
    return None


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
    message = await channel.send(**kwargs)
    remember_tickets_message(message)
    return message
