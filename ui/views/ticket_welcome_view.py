from __future__ import annotations

from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.exceptions import UI_CALLBACK_ERRORS
from core.loggers import log_tasks
from services.ticket_access_service import TicketAccessService

ENTER_INFO_CUSTOM_ID = "viper:ticket:enter-info"


def _accent() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


def _ticket_type_name(ticket_type: str) -> str:
    if " (" in ticket_type and ticket_type.endswith(")"):
        return ticket_type.split(" (", 1)[-1][:-1]
    return ticket_type


def _welcome_copy() -> dict[str, Any]:
    return ConfigManager.load_ticket_messages().get("welcome", {})


def _wait_message(ticket_type_name: str, ticket_info: dict, welcome: dict[str, Any]) -> str:
    if TicketAccessService.uses_user_only_access(ticket_type_name, ticket_info):
        return str(
            welcome.get("wait_assigned")
            or "Your request has been submitted. The assigned team will review it shortly."
        ).strip()
    return str(
        welcome.get("wait_staff")
        or "One of our staff members will be with you shortly."
    ).strip()


def _build_body(
    *,
    user: discord.abc.User,
    ticket_type: str,
    ticket_info: dict,
    answers: list[tuple[str, str]] | None = None,
) -> str:
    welcome = _welcome_copy()
    ticket_type_name = _ticket_type_name(ticket_type)
    guidance = str(ticket_info.get("Message") or "").strip()
    wait_line = _wait_message(ticket_type_name, ticket_info, welcome)
    greeting = (
        str(welcome.get("greeting") or "Hey {mention}!")
        .replace("{mention}", user.mention)
        .strip()
    )
    intro = str(welcome.get("intro") or "You have created a new ticket!").strip()

    parts = [
        greeting,
        "",
        intro,
        f"**Type:** {ticket_type}",
    ]
    if guidance:
        parts.extend(["", guidance])
    if wait_line:
        parts.extend(["", f"**{wait_line}**"])

    if answers:
        parts.append("")
        for label, value in answers:
            parts.extend(["", f"**{label}**", value or "—"])

    return "\n".join(parts)


class EnterInformationButton(ui.Button):
    def __init__(self, ticket_type: str, ticket_info: dict) -> None:
        super().__init__(
            label="Enter Information",
            style=discord.ButtonStyle.secondary,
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
    """Clean Components V2 welcome card for newly opened tickets."""

    def __init__(
        self,
        *,
        user: discord.abc.User,
        ticket_type: str,
        ticket_info: dict,
        answers: list[tuple[str, str]] | None = None,
        previous_ticket_text: str | None = None,
    ) -> None:
        super().__init__(timeout=None)

        body = _build_body(
            user=user,
            ticket_type=ticket_type,
            ticket_info=ticket_info,
            answers=answers,
        )
        children: list = [ui.TextDisplay(body)]

        if not answers:
            children.append(ui.ActionRow(EnterInformationButton(ticket_type, ticket_info)))

        if previous_ticket_text:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(
                ui.TextDisplay(f"**Recently closed**\n{previous_ticket_text}")
            )

        self.add_item(ui.Container(*children, accent_colour=_accent()))


async def send_ticket_welcome(
    channel: discord.abc.Messageable,
    *,
    user: discord.abc.User,
    ticket_type: str,
    ticket_info: dict,
) -> discord.Message:
    view = TicketWelcomeView(
        user=user,
        ticket_type=ticket_type,
        ticket_info=ticket_info,
    )
    return await channel.send(view=view)
