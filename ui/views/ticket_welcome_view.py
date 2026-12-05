from __future__ import annotations

import os
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.exceptions import UI_CALLBACK_ERRORS
from core.loggers import log_tasks
from services.ticket_access_service import TicketAccessService

# Match the tickets panel / banner purple
TICKETS_ACCENT = 0x7A23AE
ENTER_INFO_CUSTOM_ID = "viper:ticket:enter-info"


def _accent() -> discord.Color:
    return discord.Color(TICKETS_ACCENT)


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


def _format_type_line(ticket_type: str) -> str:
    if " (" in ticket_type and ticket_type.endswith(")"):
        category, rest = ticket_type.split(" (", 1)
        return f"{category} · {rest[:-1]}"
    return ticket_type


def _wait_message(ticket_type_name: str, ticket_info: dict) -> str:
    if TicketAccessService.uses_user_only_access(ticket_type_name, ticket_info):
        return "Your request has been submitted. The assigned team will review it shortly."
    return "One of our staff members will be with you shortly."


def _ticket_type_name(ticket_type: str) -> str:
    if " (" in ticket_type and ticket_type.endswith(")"):
        return ticket_type.split(" (", 1)[-1][:-1]
    return ticket_type


class EnterInformationButton(ui.Button):
    def __init__(self, ticket_type: str, ticket_info: dict) -> None:
        super().__init__(
            label="Enter Information",
            style=discord.ButtonStyle.primary,
            emoji="📝",
            custom_id=ENTER_INFO_CUSTOM_ID,
        )
        self.ticket_type = ticket_type
        self.ticket_info = ticket_info

    async def callback(self, interaction: discord.Interaction) -> None:
        from ui.modals.questions import Questions

        try:
            await interaction.response.send_modal(
                Questions(self.ticket_type, self.ticket_info)
            )
            log_tasks.info(
                "Sent the Questions modal to %s (%s)",
                interaction.user,
                interaction.user.id,
            )
        except UI_CALLBACK_ERRORS as e:
            log_tasks.error(
                "Failed to send the Questions modal to %s (%s) %s",
                interaction.user,
                interaction.user.id,
                e,
            )


class TicketWelcomeView(ui.LayoutView):
    """Components V2 welcome card posted into a newly opened ticket channel."""

    def __init__(
        self,
        *,
        user: discord.abc.User,
        ticket_type: str,
        ticket_info: dict,
        answers: list[tuple[str, str]] | None = None,
        previous_ticket_text: str | None = None,
        include_logo_thumbnail: bool = False,
    ) -> None:
        super().__init__(timeout=None)
        ticket_type_name = _ticket_type_name(ticket_type)
        guidance = str(ticket_info.get("Message") or "").strip()
        wait_line = _wait_message(ticket_type_name, ticket_info)
        type_line = _format_type_line(ticket_type)
        logo_url = _logo_attachment_url() if include_logo_thumbnail else None

        heading = (
            f"# Ticket Opened\n"
            f"Hey {user.mention} — thanks for reaching out.\n\n"
            f"**Type**\n{type_line}"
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

        if guidance:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(ui.TextDisplay(guidance))

        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(ui.TextDisplay(f"-# {wait_line}"))

        if answers:
            answer_blocks = []
            for heading_label, value in answers:
                safe_value = value or "—"
                answer_blocks.append(f"**{heading_label}**\n{safe_value}")
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(ui.TextDisplay("\n\n".join(answer_blocks)))
        else:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(
                ui.TextDisplay(
                    "Tap **Enter Information** below to answer a few quick questions."
                )
            )
            children.append(
                ui.ActionRow(EnterInformationButton(ticket_type, ticket_info))
            )

        if previous_ticket_text:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(ui.TextDisplay(f"**Recently Closed**\n{previous_ticket_text}"))

        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(ui.TextDisplay(f"-# {ConfigManager.get('FOOTER', 'Viper Bot')}"))
        self.add_item(ui.Container(*children, accent_colour=_accent()))


async def send_ticket_welcome(
    channel: discord.abc.Messageable,
    *,
    user: discord.abc.User,
    ticket_type: str,
    ticket_info: dict,
) -> discord.Message:
    logo = _logo_file()
    view = TicketWelcomeView(
        user=user,
        ticket_type=ticket_type,
        ticket_info=ticket_info,
        include_logo_thumbnail=logo is not None,
    )
    kwargs: dict[str, Any] = {"view": view}
    if logo is not None:
        kwargs["file"] = logo
    return await channel.send(**kwargs)
