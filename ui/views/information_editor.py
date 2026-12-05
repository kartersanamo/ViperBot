from __future__ import annotations

from typing import Any, Literal

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks
from ui.views.information_panel import refresh_live_information_panel
from ui.views.rules_editor import RulesDraft, RulesSection
from ui.views.sync_panel_view import sync_copy

EditorMode = Literal["panel", "how_to_play", "sync", "rules"]

MODE_LABELS = {
    "panel": "Information panel",
    "how_to_play": "How to Play",
    "sync": "Sync Account",
    "rules": "Rules",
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


class PanelEditModal(ui.Modal, title="Edit Information panel"):
    def __init__(self, editor: InformationEditorView):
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
            label="Description",
            style=discord.TextStyle.paragraph,
            default=str(panel.get("body") or "")[:4000],
            max_length=4000,
            required=True,
        )
        self.footer_input = ui.TextInput(
            label="Footer",
            style=discord.TextStyle.paragraph,
            default=str(panel.get("footer") or "")[:500],
            max_length=500,
            required=False,
        )
        self.add_item(self.title_input)
        self.add_item(self.body_input)
        self.add_item(self.footer_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.editor.panel["title"] = self.title_input.value.strip()
            self.editor.panel["body"] = self.body_input.value.strip()
            self.editor.panel["footer"] = self.footer_input.value.strip()
            await self.editor.persist_and_refresh(
                interaction, notice="Panel updated"
            )
        except Exception as exc:
            await self.editor.fail(interaction, "info_edit_panel_modal", exc)


class HowToPlayEditModal(ui.Modal, title="Edit How to Play"):
    def __init__(self, editor: InformationEditorView):
        super().__init__()
        self.editor = editor
        guide = editor.how_to_play
        self.title_input = ui.TextInput(
            label="Title",
            default=str(guide.get("title") or "")[:256],
            max_length=256,
            required=True,
        )
        self.body_input = ui.TextInput(
            label="Body",
            style=discord.TextStyle.paragraph,
            default=str(guide.get("body") or "")[:4000],
            max_length=4000,
            required=True,
        )
        self.footer_input = ui.TextInput(
            label="Footer",
            style=discord.TextStyle.paragraph,
            default=str(guide.get("footer") or "")[:500],
            max_length=500,
            required=False,
        )
        self.add_item(self.title_input)
        self.add_item(self.body_input)
        self.add_item(self.footer_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.editor.how_to_play["title"] = self.title_input.value.strip()
            self.editor.how_to_play["body"] = self.body_input.value.strip()
            self.editor.how_to_play["footer"] = self.footer_input.value.strip()
            await self.editor.persist_and_refresh(
                interaction, notice="How to Play updated"
            )
        except Exception as exc:
            await self.editor.fail(interaction, "info_edit_howto_modal", exc)


class SyncEditModal(ui.Modal, title="Edit Sync Account"):
    def __init__(self, editor: InformationEditorView):
        super().__init__()
        self.editor = editor
        sync = editor.sync
        self.title_input = ui.TextInput(
            label="Title",
            default=str(sync.get("title") or "")[:256],
            max_length=256,
            required=True,
        )
        self.intro_input = ui.TextInput(
            label="Intro",
            style=discord.TextStyle.paragraph,
            default=str(sync.get("intro") or "")[:1000],
            max_length=1000,
            required=True,
        )
        self.steps_input = ui.TextInput(
            label="Steps",
            style=discord.TextStyle.paragraph,
            default=str(sync.get("steps") or "")[:1500],
            max_length=1500,
            required=True,
        )
        self.alt_input = ui.TextInput(
            label="Alternate join tip",
            style=discord.TextStyle.paragraph,
            default=str(sync.get("alt") or "")[:1000],
            max_length=1000,
            required=True,
        )
        self.unlink_input = ui.TextInput(
            label="Unsync hint",
            style=discord.TextStyle.paragraph,
            default=str(sync.get("unlink_hint") or "")[:500],
            max_length=500,
            required=False,
        )
        self.add_item(self.title_input)
        self.add_item(self.intro_input)
        self.add_item(self.steps_input)
        self.add_item(self.alt_input)
        self.add_item(self.unlink_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.editor.sync["title"] = self.title_input.value.strip()
            self.editor.sync["intro"] = self.intro_input.value.strip()
            self.editor.sync["steps"] = self.steps_input.value.strip()
            self.editor.sync["alt"] = self.alt_input.value.strip()
            self.editor.sync["unlink_hint"] = self.unlink_input.value.strip()
            await self.editor.persist_and_refresh(
                interaction, notice="Sync Account updated"
            )
        except Exception as exc:
            await self.editor.fail(interaction, "info_edit_sync_modal", exc)


class RulesSectionModal(ui.Modal):
    def __init__(self, editor: InformationEditorView, section: RulesSection):
        super().__init__(title=f"Edit {section.key.upper()}")
        self.editor = editor
        self.section = section
        self.body_input = ui.TextInput(
            label="Body",
            style=discord.TextStyle.paragraph,
            default=section.body[:1500],
            max_length=1500,
            required=False,
        )
        self.heading_input = ui.TextInput(
            label="List heading",
            default=section.items_heading[:100],
            max_length=100,
            required=False,
        )
        self.items_input = ui.TextInput(
            label="Items (one per line)",
            style=discord.TextStyle.paragraph,
            default="\n".join(section.items)[:2000],
            max_length=2000,
            required=False,
        )
        self.footer_input = ui.TextInput(
            label="Footer",
            style=discord.TextStyle.paragraph,
            default=section.footer[:500],
            max_length=500,
            required=False,
        )
        self.add_item(self.body_input)
        self.add_item(self.heading_input)
        self.add_item(self.items_input)
        self.add_item(self.footer_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.section.body = self.body_input.value.strip()
            self.section.items_heading = self.heading_input.value.strip()
            self.section.items = [
                line.strip()
                for line in self.items_input.value.splitlines()
                if line.strip()
            ]
            self.section.footer = self.footer_input.value.strip()
            await self.editor.persist_and_refresh(
                interaction, notice=f"{self.section.key.upper()} updated"
            )
        except Exception as exc:
            await self.editor.fail(interaction, "info_edit_rules_modal", exc)


class InformationEditorView(ui.LayoutView):
    """Ephemeral editor that saves to disk immediately and can refresh the live hub."""

    def __init__(
        self,
        *,
        owner_id: int,
        bot: discord.Client,
        mode: EditorMode,
        notice: str | None = None,
    ):
        super().__init__(timeout=900.0)
        self.owner_id = owner_id
        self.bot = bot
        self.mode = mode
        self.notice = notice

        info = ConfigManager.load("information")
        self.info_data: dict[str, Any] = info
        self.panel: dict[str, Any] = dict(info.get("panel") or {})
        self.how_to_play: dict[str, Any] = dict(info.get("how_to_play") or {})
        self.sync: dict[str, str] = sync_copy()
        self.rules = RulesDraft.from_config()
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
        label = MODE_LABELS[self.mode]
        header = [f"# Edit {label}"]
        if self.notice:
            header.append(f"✅ {self.notice}")
        header.append("-# Changes save immediately.")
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
        done = ui.Button(label="Done", style=discord.ButtonStyle.secondary, emoji="✖️")
        done.callback = self._done
        self.add_item(ui.ActionRow(done))

    def _preview_container(self) -> ui.Container:
        if self.mode == "panel":
            body = (
                f"# {self.panel.get('title', 'Welcome to Viper')}\n"
                f"{self.panel.get('body') or ''}\n\n"
                f"-# {self.panel.get('footer') or ''}"
            )
            return ui.Container(
                ui.TextDisplay(_truncate(body)),
                accent_colour=_accent(),
            )
        if self.mode == "how_to_play":
            body = (
                f"# {self.how_to_play.get('title', 'How to Play')}\n"
                f"{self.how_to_play.get('body') or ''}\n\n"
                f"-# {self.how_to_play.get('footer') or ''}"
            )
            return ui.Container(
                ui.TextDisplay(_truncate(body)),
                accent_colour=_accent(),
            )
        if self.mode == "sync":
            body = (
                f"# {self.sync.get('title')}\n{self.sync.get('intro')}\n\n"
                f"{self.sync.get('steps')}\n\n"
                f"{self.sync.get('alt')}\n\n"
                f"{self.sync.get('unlink_hint')}"
            )
            return ui.Container(
                ui.TextDisplay(_truncate(body)),
                accent_colour=_accent(),
            )
        return self.rules.preview_container()

    def _edit_buttons(self) -> list[ui.Button]:
        if self.mode == "panel":
            button = ui.Button(
                label="Edit panel", style=discord.ButtonStyle.primary, emoji="✏️"
            )
            button.callback = self._edit_panel
            return [button]
        if self.mode == "how_to_play":
            button = ui.Button(
                label="Edit How to Play",
                style=discord.ButtonStyle.primary,
                emoji="✏️",
            )
            button.callback = self._edit_howto
            return [button]
        if self.mode == "sync":
            button = ui.Button(
                label="Edit Sync", style=discord.ButtonStyle.primary, emoji="✏️"
            )
            button.callback = self._edit_sync
            return [button]

        allowed = ui.Button(
            label="Edit Allowed", style=discord.ButtonStyle.primary, emoji="✅"
        )
        allowed.callback = self._edit_allowed
        disallowed = ui.Button(
            label="Edit Disallowed", style=discord.ButtonStyle.primary, emoji="🚫"
        )
        disallowed.callback = self._edit_disallowed
        return [allowed, disallowed]

    async def _edit_panel(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(PanelEditModal(self))

    async def _edit_howto(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(HowToPlayEditModal(self))

    async def _edit_sync(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(SyncEditModal(self))

    async def _edit_allowed(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            RulesSectionModal(self, self.rules.allowed)
        )

    async def _edit_disallowed(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            RulesSectionModal(self, self.rules.disallowed)
        )

    async def _done(self, interaction: discord.Interaction) -> None:
        self.stop()
        closed = ui.LayoutView(timeout=None)
        closed.add_item(
            ui.Container(
                ui.TextDisplay(
                    f"# Done\nSaved **{MODE_LABELS[self.mode]}** edits."
                ),
                accent_colour=_accent(),
            )
        )
        await interaction.response.edit_message(view=closed)

    def _write_disk(self) -> None:
        if self.mode == "rules":
            ConfigManager.save("rules", self.rules.to_config())
            return

        data = ConfigManager.load("information")
        if self.mode == "panel":
            data["panel"] = self.panel
        elif self.mode == "how_to_play":
            data["how_to_play"] = self.how_to_play
        elif self.mode == "sync":
            data["sync"] = dict(self.sync)
        ConfigManager.save("information", data)
        self.info_data = data

    async def persist_and_refresh(
        self,
        interaction: discord.Interaction,
        *,
        notice: str,
    ) -> None:
        self._write_disk()
        live_note = None
        if self.mode == "panel":
            live_note = await refresh_live_information_panel(self.bot)
        if live_note is None and self.mode == "panel":
            self.notice = f"{notice} · live message refreshed"
        elif live_note:
            self.notice = f"{notice} · saved locally ({live_note})"
        else:
            self.notice = f"{notice} · saved (applies next time players open it)"
        self.rebuild()
        if interaction.response.is_done():
            await interaction.edit_original_response(view=self)
        else:
            await interaction.response.edit_message(view=self)
        log_tasks.info(
            "%s (%s) edited information mode=%s",
            interaction.user,
            interaction.user.id,
            self.mode,
        )
