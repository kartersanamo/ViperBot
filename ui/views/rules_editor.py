from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks


def _accent() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


def _clean_url(raw: str | None) -> str | None:
    if not raw:
        return None
    url = raw.strip()
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        raise ValueError("URLs must start with http:// or https://")
    return url


@dataclass
class RulesDraft:
    title: str = "Viper Discord Rules"
    body: str | None = None
    footer: str | None = None
    image_url: str | None = None
    sections: list[dict[str, str]] = field(default_factory=list)

    @classmethod
    def from_config(cls, data: dict[str, Any] | None = None) -> RulesDraft:
        raw = data if data is not None else ConfigManager.load("rules")
        sections = [
            {"name": str(item.get("name", "")).strip(), "value": str(item.get("value", "")).strip()}
            for item in (raw.get("sections") or [])
            if item.get("name") and item.get("value")
        ]
        return cls(
            title=str(raw.get("title") or "Viper Discord Rules"),
            body=(str(raw["body"]).strip() if raw.get("body") else None),
            footer=(str(raw["footer"]).strip() if raw.get("footer") else None),
            image_url=raw.get("image_url") or None,
            sections=sections,
        )

    def to_v2_container(self) -> ui.Container:
        children: list = []
        heading = f"# {self.title}"
        if self.body:
            heading = f"{heading}\n{self.body}"
        children.append(ui.TextDisplay(heading))

        if self.sections:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            blocks = [
                f"**{item['name']}**\n{item['value']}" for item in self.sections[:25]
            ]
            children.append(ui.TextDisplay("\n\n".join(blocks)))

        if self.image_url:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(
                ui.MediaGallery(discord.MediaGalleryItem(self.image_url))
            )

        if self.footer:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(ui.TextDisplay(f"-# {self.footer}"))

        return ui.Container(*children, accent_colour=_accent())

    def to_v2_layout(self) -> ui.LayoutView:
        view = ui.LayoutView(timeout=None)
        view.add_item(self.to_v2_container())
        return view

    def status_line(self) -> str:
        return f"Rules {len(self.sections)}/25 · editable before post"


class HeaderModal(ui.Modal, title="Rules header"):
    def __init__(self, editor: RulesEditorView):
        super().__init__()
        self.editor = editor
        self.title_input = ui.Label(
            text="Title",
            component=ui.TextInput(
                default=editor.draft.title,
                required=True,
                max_length=256,
            ),
        )
        self.body_input = ui.Label(
            text="Intro",
            description="Shown under the title",
            component=ui.TextInput(
                style=discord.TextStyle.paragraph,
                default=editor.draft.body or "",
                required=False,
                max_length=2000,
            ),
        )
        self.footer_input = ui.Label(
            text="Footer",
            component=ui.TextInput(
                default=editor.draft.footer or "",
                required=False,
                max_length=200,
            ),
        )
        self.image_input = ui.Label(
            text="Image URL",
            description="Optional banner under the rules",
            component=ui.TextInput(
                default=editor.draft.image_url or "",
                required=False,
                max_length=512,
                placeholder="https://...",
            ),
        )
        self.add_item(self.title_input)
        self.add_item(self.body_input)
        self.add_item(self.footer_input)
        self.add_item(self.image_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.editor.draft.title = self.title_input.component.value.strip()
            body = self.body_input.component.value.strip()
            footer = self.footer_input.component.value.strip()
            self.editor.draft.body = body or None
            self.editor.draft.footer = footer or None
            self.editor.draft.image_url = _clean_url(self.image_input.component.value)
            self.editor.notice = "Header updated"
            await self.editor.refresh(interaction)
        except ValueError as exc:
            await interaction.response.send_message(f"`❌` {exc}", ephemeral=True)
        except Exception as exc:
            log_exception(
                log_tasks, exc, bot_name="Viper", component="rules_header_modal"
            )
            await interaction.response.send_message(
                "`❌` Could not update header.", ephemeral=True
            )


class SectionModal(ui.Modal):
    def __init__(self, editor: RulesEditorView, index: int | None = None):
        super().__init__(title="Edit rule" if index is not None else "Add rule")
        self.editor = editor
        self.index = index
        existing = (
            editor.draft.sections[index]
            if index is not None and 0 <= index < len(editor.draft.sections)
            else {"name": "", "value": ""}
        )
        self.name_input = ui.Label(
            text="Rule title",
            component=ui.TextInput(
                default=existing.get("name", ""),
                required=True,
                max_length=256,
                placeholder="1. Respect",
            ),
        )
        self.value_input = ui.Label(
            text="Rule text",
            component=ui.TextInput(
                style=discord.TextStyle.paragraph,
                default=existing.get("value", ""),
                required=True,
                max_length=1000,
            ),
        )
        self.add_item(self.name_input)
        self.add_item(self.value_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            item = {
                "name": self.name_input.component.value.strip(),
                "value": self.value_input.component.value.strip(),
            }
            if self.index is None:
                if len(self.editor.draft.sections) >= 25:
                    await interaction.response.send_message(
                        "`❌` You can only have 25 rules.", ephemeral=True
                    )
                    return
                self.editor.draft.sections.append(item)
                self.editor.notice = "Rule added"
            else:
                self.editor.draft.sections[self.index] = item
                self.editor.notice = "Rule updated"
            await self.editor.refresh(interaction)
        except Exception as exc:
            log_exception(
                log_tasks, exc, bot_name="Viper", component="rules_section_modal"
            )
            await interaction.response.send_message(
                "`❌` Could not save that rule.", ephemeral=True
            )


class EditHeaderButton(ui.Button):
    def __init__(self, editor: RulesEditorView):
        super().__init__(label="Edit Header", style=discord.ButtonStyle.primary, emoji="✏️")
        self.editor = editor

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(HeaderModal(self.editor))


class AddRuleButton(ui.Button):
    def __init__(self, editor: RulesEditorView):
        super().__init__(label="Add Rule", style=discord.ButtonStyle.secondary, emoji="➕")
        self.editor = editor

    async def callback(self, interaction: discord.Interaction) -> None:
        if len(self.editor.draft.sections) >= 25:
            await interaction.response.send_message(
                "`❌` You can only have 25 rules.", ephemeral=True
            )
            return
        await interaction.response.send_modal(SectionModal(self.editor))


class ManageRulesSelect(ui.Select):
    def __init__(self, editor: RulesEditorView):
        self.editor = editor
        options = editor.build_manage_options()
        super().__init__(
            placeholder="Edit or remove a rule…",
            options=options,
            min_values=1,
            max_values=1,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        value = self.values[0]
        if value == "none":
            await interaction.response.send_message(
                "`❌` No rules to manage yet.", ephemeral=True
            )
            return
        action, _, index_raw = value.partition(":")
        index = int(index_raw)
        if action == "edit":
            await interaction.response.send_modal(SectionModal(self.editor, index))
            return
        if action == "remove":
            if 0 <= index < len(self.editor.draft.sections):
                removed = self.editor.draft.sections.pop(index)
                self.editor.notice = f"Removed {removed['name']}"
            await self.editor.refresh(interaction)
            return
        await interaction.response.send_message("`❌` Unknown action.", ephemeral=True)


class PostRulesButton(ui.Button):
    def __init__(self, editor: RulesEditorView):
        super().__init__(
            label=f"Post to #{editor.destination.name}",
            style=discord.ButtonStyle.success,
            emoji="✅",
        )
        self.editor = editor

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            message = await self.editor.destination.send(
                view=self.editor.draft.to_v2_layout()
            )
        except discord.Forbidden as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                interaction=interaction,
                component="rules_post",
                extra={"channel_id": self.editor.destination.id},
            )
            await interaction.followup.send(
                f"`❌` Missing permission to post in {self.editor.destination.mention}.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                interaction=interaction,
                component="rules_post",
                extra={"channel_id": self.editor.destination.id},
            )
            await interaction.followup.send(
                "`❌` Failed to send rules. Check the logs.",
                ephemeral=True,
            )
            return

        self.editor.stop()
        log_tasks.info(
            f"{interaction.user} ({interaction.user.id}) sent Rules "
            f"to {self.editor.destination} ({self.editor.destination.id}) "
            f"message={message.id}"
        )
        closed = ui.LayoutView(timeout=None)
        closed.add_item(
            ui.Container(
                ui.TextDisplay(
                    f"# Posted\n"
                    f"`✅` **Rules** is live in {self.editor.destination.mention}.\n"
                    f"{message.jump_url}"
                ),
                accent_colour=_accent(),
            )
        )
        await interaction.edit_original_response(view=closed)


class CancelRulesButton(ui.Button):
    def __init__(self, editor: RulesEditorView):
        super().__init__(label="Cancel", style=discord.ButtonStyle.secondary, emoji="✖️")
        self.editor = editor

    async def callback(self, interaction: discord.Interaction) -> None:
        self.editor.stop()
        closed = ui.LayoutView(timeout=None)
        closed.add_item(
            ui.Container(
                ui.TextDisplay("# Cancelled\nNo message was posted."),
                accent_colour=_accent(),
            )
        )
        await interaction.response.edit_message(view=closed)


class RulesEditorView(ui.LayoutView):
    def __init__(
        self,
        *,
        owner_id: int,
        destination: discord.TextChannel | discord.Thread,
        draft: RulesDraft | None = None,
        notice: str | None = None,
    ):
        super().__init__(timeout=900.0)
        self.owner_id = owner_id
        self.destination = destination
        self.draft = draft or RulesDraft.from_config()
        self.notice = notice
        self.rebuild()

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            "`❌` Only the staff member who ran the command can use this.",
            ephemeral=True,
        )
        return False

    def build_manage_options(self) -> list[discord.SelectOption]:
        if not self.draft.sections:
            return [discord.SelectOption(label="No rules yet", value="none")]
        options: list[discord.SelectOption] = []
        for index, item in enumerate(self.draft.sections[:12]):
            label = item["name"][:70]
            options.append(
                discord.SelectOption(
                    label=f"Edit · {label}",
                    value=f"edit:{index}",
                    description=(item["value"][:100] or None),
                )
            )
            options.append(
                discord.SelectOption(
                    label=f"Remove · {label}",
                    value=f"remove:{index}",
                )
            )
        return options[:25]

    def rebuild(self) -> None:
        self.clear_items()
        self.add_item(self.draft.to_v2_container())
        self.add_item(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large)
        )

        lines = [
            f"# Send Rules",
            f"Edit anything below, then post to {self.destination.mention}.",
        ]
        if self.notice:
            lines.append(f"✅ {self.notice}")
        lines.append(f"-# {self.draft.status_line()}")
        self.add_item(ui.TextDisplay("\n".join(lines)))
        self.add_item(
            ui.ActionRow(EditHeaderButton(self), AddRuleButton(self))
        )
        self.add_item(ui.ActionRow(ManageRulesSelect(self)))
        self.add_item(
            ui.ActionRow(PostRulesButton(self), CancelRulesButton(self))
        )

    async def refresh(self, interaction: discord.Interaction) -> None:
        self.rebuild()
        if interaction.response.is_done():
            await interaction.edit_original_response(view=self)
        else:
            await interaction.response.edit_message(view=self)
