from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks


def _accent(color: str | None = None) -> discord.Color:
    raw = color or ConfigManager.get("EMBED_COLOR", "0x2ECC71")
    try:
        return discord.Color.from_str(str(raw))
    except (TypeError, ValueError):
        return discord.Color.green()


def _quote_items(items: list[str]) -> str:
    lines = [f"> - {item}" for item in items if item.strip()]
    return "\n".join(lines)


@dataclass
class RulesSection:
    key: str
    banner: str
    embed_color: str = ""
    body: str = ""
    items_heading: str = ""
    items: list[str] = field(default_factory=list)
    footer: str = ""

    @classmethod
    def from_dict(cls, key: str, raw: dict[str, Any] | None) -> RulesSection:
        data = raw or {}
        items = [
            str(item).strip()
            for item in (data.get("items") or [])
            if str(item).strip()
        ]
        return cls(
            key=key,
            banner=str(data.get("banner") or ""),
            embed_color=str(data.get("embed_color") or "").strip(),
            body=str(data.get("body") or "").strip(),
            items_heading=str(data.get("items_heading") or "").strip(),
            items=items,
            footer=str(data.get("footer") or "").strip(),
        )

    def build_description(self) -> str:
        parts: list[str] = []
        if self.body:
            parts.append(self.body)
        if self.items:
            heading = self.items_heading or "Guidelines:"
            parts.append(f"**{heading}**\n{_quote_items(self.items)}")
        if self.footer:
            parts.append(self.footer)
        return "\n\n".join(parts)

    def color(self) -> discord.Color:
        return _accent(self.embed_color or None)

    def to_embed(self) -> discord.Embed:
        return discord.Embed(description=self.build_description(), color=self.color())

    def banner_path(self) -> Path | None:
        if not self.banner:
            return None
        path = Path(self.banner)
        if path.is_file():
            return path
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "banner": self.banner,
            "embed_color": self.embed_color,
            "body": self.body,
            "items_heading": self.items_heading,
            "items": list(self.items),
            "footer": self.footer,
        }


@dataclass
class RulesDraft:
    allowed: RulesSection = field(
        default_factory=lambda: RulesSection(key="allowed", banner="")
    )
    disallowed: RulesSection = field(
        default_factory=lambda: RulesSection(key="disallowed", banner="")
    )

    @classmethod
    def from_config(cls, data: dict[str, Any] | None = None) -> RulesDraft:
        raw = data if data is not None else ConfigManager.load("rules")
        return cls(
            allowed=RulesSection.from_dict("allowed", raw.get("allowed")),
            disallowed=RulesSection.from_dict("disallowed", raw.get("disallowed")),
        )

    def sections(self) -> list[RulesSection]:
        return [self.allowed, self.disallowed]

    def to_config(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed.to_dict(),
            "disallowed": self.disallowed.to_dict(),
        }

    def preview_container(self) -> ui.Container:
        chunks: list[str] = []
        for section in self.sections():
            chunks.append(section.build_description() or "_Empty section_")
            chunks.append("---")
        if chunks and chunks[-1] == "---":
            chunks.pop()
        return ui.Container(
            ui.TextDisplay("\n\n".join(chunks)),
            accent_colour=self.allowed.color(),
        )

    def to_v2_container(self) -> ui.Container:
        """Used by the Information panel Rules button preview."""
        return self.preview_container()

    def to_v2_layout(self) -> ui.LayoutView:
        view = ui.LayoutView(timeout=None)
        view.add_item(self.to_v2_container())
        return view

    def ephemeral_layout(
        self, *, timeout: float | None = 180.0
    ) -> tuple[ui.LayoutView, list[discord.File]]:
        """Full-width banner above each section card (Components V2)."""
        view = ui.LayoutView(timeout=timeout)
        files: list[discord.File] = []
        for section in self.sections():
            banner = section.banner_path()
            if banner is not None:
                filename = banner.name
                files.append(discord.File(banner, filename=filename))
                view.add_item(
                    ui.MediaGallery(
                        discord.MediaGalleryItem(f"attachment://{filename}")
                    )
                )
            view.add_item(
                ui.Container(
                    ui.TextDisplay(section.build_description() or "_Empty section_"),
                    accent_colour=section.color(),
                )
            )
        return view, files

    def status_line(self) -> str:
        return (
            f"Allowed {len(self.allowed.items)} · "
            f"Disallowed {len(self.disallowed.items)} · "
            "banner, embed, banner, embed"
        )

    async def post_to(
        self, channel: discord.TextChannel | discord.Thread
    ) -> list[discord.Message]:
        """Post as: banner → embed → banner → embed (four separate messages)."""
        messages: list[discord.Message] = []
        for section in self.sections():
            banner = section.banner_path()
            if banner is not None:
                messages.append(await channel.send(file=discord.File(banner)))
            messages.append(await channel.send(embed=section.to_embed()))
        return messages


class SectionEditModal(ui.Modal):
    def __init__(self, editor: RulesEditorView, section: RulesSection):
        super().__init__(title=f"Edit {section.key.upper()}")
        self.editor = editor
        self.section = section
        self.body_input = ui.Label(
            text="Body",
            description="Intro text above the list",
            component=ui.TextInput(
                style=discord.TextStyle.paragraph,
                default=section.body,
                required=False,
                max_length=1500,
            ),
        )
        self.heading_input = ui.Label(
            text="List heading",
            component=ui.TextInput(
                default=section.items_heading,
                required=False,
                max_length=100,
            ),
        )
        self.items_input = ui.Label(
            text="Items",
            description="One bullet per line",
            component=ui.TextInput(
                style=discord.TextStyle.paragraph,
                default="\n".join(section.items),
                required=False,
                max_length=2000,
            ),
        )
        self.footer_input = ui.Label(
            text="Footer",
            component=ui.TextInput(
                style=discord.TextStyle.paragraph,
                default=section.footer,
                required=False,
                max_length=500,
            ),
        )
        self.add_item(self.body_input)
        self.add_item(self.heading_input)
        self.add_item(self.items_input)
        self.add_item(self.footer_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            self.section.body = self.body_input.component.value.strip()
            self.section.items_heading = self.heading_input.component.value.strip()
            self.section.items = [
                line.strip()
                for line in self.items_input.component.value.splitlines()
                if line.strip()
            ]
            self.section.footer = self.footer_input.component.value.strip()
            self.editor.notice = f"{self.section.key.upper()} updated"
            await self.editor.refresh(interaction)
        except Exception as exc:
            log_exception(
                log_tasks, exc, bot_name="Viper", component="rules_section_modal"
            )
            await interaction.response.send_message(
                "`❌` Could not update that section.", ephemeral=True
            )


class EditAllowedButton(ui.Button):
    def __init__(self, editor: RulesEditorView):
        super().__init__(
            label="Edit Allowed", style=discord.ButtonStyle.primary, emoji="✅"
        )
        self.editor = editor

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            SectionEditModal(self.editor, self.editor.draft.allowed)
        )


class EditDisallowedButton(ui.Button):
    def __init__(self, editor: RulesEditorView):
        super().__init__(
            label="Edit Disallowed", style=discord.ButtonStyle.primary, emoji="🚫"
        )
        self.editor = editor

    async def callback(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_modal(
            SectionEditModal(self.editor, self.editor.draft.disallowed)
        )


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
            messages = await self.editor.draft.post_to(self.editor.destination)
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
        first = messages[0] if messages else None
        log_tasks.info(
            "%s (%s) sent Rules to %s (%s) messages=%s",
            interaction.user,
            interaction.user.id,
            self.editor.destination,
            self.editor.destination.id,
            [message.id for message in messages],
        )
        jump = first.jump_url if first is not None else self.editor.destination.mention
        closed = ui.LayoutView(timeout=None)
        closed.add_item(
            ui.Container(
                ui.TextDisplay(
                    f"# Posted\n"
                    f"`✅` **Rules** posted (banner → embed → banner → embed) "
                    f"in {self.editor.destination.mention}.\n"
                    f"{jump}"
                ),
                accent_colour=_accent(),
            )
        )
        await interaction.edit_original_response(view=closed)


class CancelRulesButton(ui.Button):
    def __init__(self, editor: RulesEditorView):
        super().__init__(
            label="Cancel", style=discord.ButtonStyle.secondary, emoji="✖️"
        )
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

    def rebuild(self) -> None:
        self.clear_items()
        self.add_item(self.draft.preview_container())
        self.add_item(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large)
        )

        lines = [
            "# Send Rules",
            (
                f"Posts banner → embed → banner → embed "
                f"to {self.destination.mention}."
            ),
        ]
        if self.notice:
            lines.append(f"✅ {self.notice}")
        lines.append(f"-# {self.draft.status_line()}")
        self.add_item(ui.TextDisplay("\n".join(lines)))
        self.add_item(
            ui.ActionRow(EditAllowedButton(self), EditDisallowedButton(self))
        )
        self.add_item(
            ui.ActionRow(PostRulesButton(self), CancelRulesButton(self))
        )

    async def refresh(self, interaction: discord.Interaction) -> None:
        self.rebuild()
        if interaction.response.is_done():
            await interaction.edit_original_response(view=self)
        else:
            await interaction.response.edit_message(view=self)
