from __future__ import annotations

from typing import Any, Literal

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks
from ui.views.tickets_panel_view import (
    panel_heading_text,
    panel_history_hint,
    refresh_live_tickets_panel,
)

EditorMode = Literal["menu", "panel", "welcome"]

MODE_LABELS = {
    "panel": "Tickets panel",
    "welcome": "Open ticket message",
}


def _accent() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


def _truncate(text: str, limit: int = 1800) -> str:
    text = text.strip() or "_Empty_"
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


class PanelMessageModal(ui.Modal, title="Edit Tickets panel"):
    def __init__(self, editor: TicketMessagesEditorView):
        super().__init__()
        self.editor = editor
        panel = editor.panel
        self.title_input = ui.TextInput(
            label="Title",
            default=str(panel.get("title") or "")[:256],
            max_length=256,
            required=True,
        )
        self.body_input = ui.TextInput(
            label="Body",
            style=discord.TextStyle.paragraph,
            default=str(panel.get("body") or "")[:4000],
            max_length=4000,
            required=True,
        )
        self.history_input = ui.TextInput(
            label="My Tickets hint",
            style=discord.TextStyle.paragraph,
            default=str(panel.get("history_hint") or "")[:500],
            max_length=500,
            required=False,
        )
        self.add_item(self.title_input)
        self.add_item(self.body_input)
        self.add_item(self.history_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.editor.panel["title"] = self.title_input.value.strip()
            self.editor.panel["body"] = self.body_input.value.strip()
            self.editor.panel["history_hint"] = self.history_input.value.strip()
            await self.editor.persist_and_refresh(
                interaction, notice="Tickets panel updated"
            )
        except Exception as exc:
            await self.editor.fail(interaction, "ticket_edit_panel_modal", exc)


class WelcomeMessageModal(ui.Modal, title="Edit open ticket message"):
    def __init__(self, editor: TicketMessagesEditorView):
        super().__init__()
        self.editor = editor
        welcome = editor.welcome
        self.greeting_input = ui.TextInput(
            label="Greeting (use {mention})",
            default=str(welcome.get("greeting") or "")[:256],
            max_length=256,
            required=True,
        )
        self.intro_input = ui.TextInput(
            label="Intro line",
            style=discord.TextStyle.paragraph,
            default=str(welcome.get("intro") or "")[:1000],
            max_length=1000,
            required=True,
        )
        self.wait_staff_input = ui.TextInput(
            label="Staff wait line",
            style=discord.TextStyle.paragraph,
            default=str(welcome.get("wait_staff") or "")[:500],
            max_length=500,
            required=True,
        )
        self.wait_assigned_input = ui.TextInput(
            label="Assigned-team wait line",
            style=discord.TextStyle.paragraph,
            default=str(welcome.get("wait_assigned") or "")[:500],
            max_length=500,
            required=True,
        )
        self.add_item(self.greeting_input)
        self.add_item(self.intro_input)
        self.add_item(self.wait_staff_input)
        self.add_item(self.wait_assigned_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.editor.welcome["greeting"] = self.greeting_input.value.strip()
            self.editor.welcome["intro"] = self.intro_input.value.strip()
            self.editor.welcome["wait_staff"] = self.wait_staff_input.value.strip()
            self.editor.welcome["wait_assigned"] = self.wait_assigned_input.value.strip()
            await self.editor.persist_and_refresh(
                interaction, notice="Open ticket message updated"
            )
        except Exception as exc:
            await self.editor.fail(interaction, "ticket_edit_welcome_modal", exc)


class TicketMessagesEditorView(ui.LayoutView):
    """Ephemeral editor for the Tickets panel + new-ticket welcome copy."""

    def __init__(
        self,
        *,
        owner_id: int,
        bot: discord.Client,
        mode: EditorMode = "menu",
        notice: str | None = None,
    ):
        super().__init__(timeout=900.0)
        self.owner_id = owner_id
        self.bot = bot
        self.mode = mode
        self.notice = notice

        stored = ConfigManager.load_ticket_messages()
        self.panel: dict[str, Any] = dict(stored.get("panel") or {})
        self.welcome: dict[str, Any] = dict(stored.get("welcome") or {})
        self.message_meta: dict[str, Any] = dict(stored.get("message") or {})
        self.rebuild()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            "`❌` Only the staff member who ran the command can use this.",
            ephemeral=True,
        )
        return False

    async def fail(
        self,
        interaction: discord.Interaction,
        component: str,
        exc: BaseException,
    ) -> None:
        log_exception(
            log_tasks,
            exc,
            bot_name="Viper",
            interaction=interaction,
            component=component,
        )
        message = "`❌` Could not save that change."
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)

    def rebuild(self) -> None:
        self.clear_items()
        if self.mode == "menu":
            self._build_menu()
            return
        self._build_editor()

    def _build_menu(self) -> None:
        header = ["# Edit Messages"]
        if self.notice:
            header.append(f"✅ {self.notice}")
        header.append(
            "-# Edit the #Tickets panel from `/send-message Tickets`, "
            "or the message posted when someone opens a ticket."
        )
        self.add_item(
            ui.Container(
                ui.TextDisplay("\n".join(header)),
                accent_colour=_accent(),
            )
        )
        self.add_item(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        self.add_item(
            ui.Container(
                ui.TextDisplay(
                    f"**Tickets panel**\n{_truncate(panel_heading_text(self.panel), 400)}\n\n"
                    f"**Open ticket**\n{_truncate(self._welcome_preview(), 400)}"
                ),
                accent_colour=_accent(),
            )
        )
        self.add_item(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))

        panel_btn = ui.Button(
            label="Tickets Panel",
            style=discord.ButtonStyle.primary,
            emoji="🎫",
        )
        panel_btn.callback = self._open_panel
        welcome_btn = ui.Button(
            label="Open Ticket Message",
            style=discord.ButtonStyle.primary,
            emoji="💬",
        )
        welcome_btn.callback = self._open_welcome
        done = ui.Button(label="Done", style=discord.ButtonStyle.secondary, emoji="✖️")
        done.callback = self._done
        self.add_item(ui.ActionRow(panel_btn, welcome_btn))
        self.add_item(ui.ActionRow(done))

    def _build_editor(self) -> None:
        label = MODE_LABELS[self.mode]
        header = [f"# Edit {label}"]
        if self.notice:
            header.append(f"✅ {self.notice}")
        header.append("-# Changes save immediately.")
        if self.mode == "welcome":
            header.append(
                "-# Per-type guidance is still edited with **Change Message** "
                "on each ticket type."
            )
        self.add_item(
            ui.Container(
                ui.TextDisplay("\n".join(header)),
                accent_colour=_accent(),
            )
        )
        self.add_item(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        self.add_item(self._preview_container())
        self.add_item(ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small))
        self.add_item(ui.ActionRow(*self._edit_buttons()))

        back = ui.Button(label="Back", style=discord.ButtonStyle.secondary, emoji="◀️")
        back.callback = self._back_to_menu
        done = ui.Button(label="Done", style=discord.ButtonStyle.secondary, emoji="✖️")
        done.callback = self._done
        self.add_item(ui.ActionRow(back, done))

    def _welcome_preview(self) -> str:
        greeting = str(self.welcome.get("greeting") or "Hey {mention}!").replace(
            "{mention}", "@Player"
        )
        intro = str(self.welcome.get("intro") or "You have created a new ticket!")
        wait = str(
            self.welcome.get("wait_staff")
            or "One of our staff members will be with you shortly."
        )
        return (
            f"{greeting}\n\n{intro}\n**Type:** Example Help\n\n"
            f"_type guidance from Change Message_\n\n**{wait}**"
        )

    def _preview_container(self) -> ui.Container:
        if self.mode == "panel":
            body = (
                f"{panel_heading_text(self.panel)}\n\n"
                f"{panel_history_hint(self.panel)}"
            )
            return ui.Container(
                ui.TextDisplay(_truncate(body)),
                accent_colour=_accent(),
            )
        return ui.Container(
            ui.TextDisplay(_truncate(self._welcome_preview())),
            accent_colour=_accent(),
        )

    def _edit_buttons(self) -> list[ui.Button]:
        if self.mode == "panel":
            button = ui.Button(
                label="Edit panel", style=discord.ButtonStyle.primary, emoji="✏️"
            )
            button.callback = self._edit_panel
            return [button]
        button = ui.Button(
            label="Edit open ticket",
            style=discord.ButtonStyle.primary,
            emoji="✏️",
        )
        button.callback = self._edit_welcome
        return [button]

    async def _open_panel(self, interaction: discord.Interaction) -> None:
        self.mode = "panel"
        self.notice = None
        self.rebuild()
        await interaction.response.edit_message(view=self)

    async def _open_welcome(self, interaction: discord.Interaction) -> None:
        self.mode = "welcome"
        self.notice = None
        self.rebuild()
        await interaction.response.edit_message(view=self)

    async def _back_to_menu(self, interaction: discord.Interaction) -> None:
        self.mode = "menu"
        self.notice = None
        self.rebuild()
        await interaction.response.edit_message(view=self)

    async def _edit_panel(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(PanelMessageModal(self))

    async def _edit_welcome(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(WelcomeMessageModal(self))

    async def _done(self, interaction: discord.Interaction) -> None:
        self.stop()
        closed = ui.LayoutView(timeout=None)
        closed.add_item(
            ui.Container(
                ui.TextDisplay("# Done\nSaved ticket message edits."),
                accent_colour=_accent(),
            )
        )
        await interaction.response.edit_message(view=closed)

    def _write_disk(self) -> None:
        ConfigManager.save_ticket_messages(
            {
                "panel": self.panel,
                "welcome": self.welcome,
                "message": self.message_meta,
            }
        )

    async def persist_and_refresh(
        self,
        interaction: discord.Interaction,
        *,
        notice: str,
    ) -> None:
        self._write_disk()
        live_note = None
        if self.mode == "panel":
            live_note = await refresh_live_tickets_panel(self.bot)
            if live_note is None:
                self.notice = f"{notice} · live message refreshed"
            else:
                self.notice = f"{notice} · saved locally ({live_note})"
        else:
            self.notice = f"{notice} · saved (applies to newly opened tickets)"
        self.rebuild()
        if interaction.response.is_done():
            await interaction.edit_original_response(view=self)
        else:
            await interaction.response.edit_message(view=self)
        log_tasks.info(
            "%s (%s) edited ticket messages mode=%s",
            interaction.user,
            interaction.user.id,
            self.mode,
        )
