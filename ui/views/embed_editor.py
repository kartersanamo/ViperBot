from __future__ import annotations

from dataclasses import dataclass, field

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks

EDITOR_HINT = (
    "**Embed Editor** — tap a button to edit. The preview updates instantly.\n"
    "-# Only you can use these controls · closes after 15 minutes of inactivity"
)

COLOR_PRESETS = [
    ("Viper Green", "2ECC71"),
    ("Blurple", "5865F2"),
    ("Red", "ED4245"),
    ("Gold", "FEE75C"),
    ("Orange", "E67E22"),
    ("White", "FFFFFF"),
    ("Dark", "2C2F33"),
    ("Pink", "EB459E"),
]


def _parse_color(raw: str | None) -> discord.Color | None:
    if not raw:
        return None
    value = raw.strip().removeprefix("#").removeprefix("0x").removeprefix("0X")
    if len(value) != 6:
        raise ValueError("Color must be a 6-digit hex code like #2ECC71")
    return discord.Color(int(value, 16))


def _clean_url(raw: str | None) -> str | None:
    if not raw:
        return None
    url = raw.strip()
    if not url:
        return None
    if not url.startswith(("http://", "https://")):
        raise ValueError("URLs must start with http:// or https://")
    return url


def _default_color() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


@dataclass
class EmbedDraft:
    title: str | None = None
    description: str | None = "Write your announcement here."
    url: str | None = None
    color: discord.Color = field(default_factory=_default_color)
    author_name: str | None = None
    author_icon: str | None = None
    author_url: str | None = None
    footer_text: str | None = None
    footer_icon: str | None = None
    image_url: str | None = None
    thumbnail_url: str | None = None
    timestamp: bool = False
    fields: list[dict] = field(default_factory=list)

    @classmethod
    def from_embed(cls, embed: discord.Embed) -> EmbedDraft:
        draft = cls(
            title=embed.title,
            description=embed.description,
            url=embed.url,
            color=embed.color or _default_color(),
            image_url=embed.image.url if embed.image else None,
            thumbnail_url=embed.thumbnail.url if embed.thumbnail else None,
            timestamp=embed.timestamp is not None,
        )
        if embed.author:
            draft.author_name = embed.author.name
            draft.author_icon = embed.author.icon_url
            draft.author_url = embed.author.url
        if embed.footer:
            draft.footer_text = embed.footer.text
            draft.footer_icon = embed.footer.icon_url
        draft.fields = [
            {"name": f.name, "value": f.value, "inline": f.inline}
            for f in embed.fields
        ]
        return draft

    def is_sendable(self) -> bool:
        return bool(
            self.title
            or self.description
            or self.fields
            or self.author_name
            or self.footer_text
            or self.image_url
            or self.thumbnail_url
        )

    def to_embed(self) -> discord.Embed:
        embed = discord.Embed(
            title=self.title,
            description=self.description,
            url=self.url,
            color=self.color,
        )
        if self.author_name:
            embed.set_author(
                name=self.author_name,
                icon_url=self.author_icon,
                url=self.author_url,
            )
        if self.footer_text:
            embed.set_footer(text=self.footer_text, icon_url=self.footer_icon)
        if self.image_url:
            embed.set_image(url=self.image_url)
        if self.thumbnail_url:
            embed.set_thumbnail(url=self.thumbnail_url)
        if self.timestamp:
            embed.timestamp = discord.utils.utcnow()
        for item in self.fields[:25]:
            embed.add_field(
                name=item["name"],
                value=item["value"],
                inline=item["inline"],
            )
        return embed


class ContentModal(ui.Modal, title="Content"):
    def __init__(self, editor: EmbedEditorView):
        super().__init__()
        self.editor = editor
        self.title_input = ui.Label(
            text="Title",
            description="Leave blank to remove",
            component=ui.TextInput(
                default=editor.draft.title or "",
                required=False,
                max_length=256,
            ),
        )
        self.description_input = ui.Label(
            text="Description",
            description="Main body text · supports markdown",
            component=ui.TextInput(
                style=discord.TextStyle.paragraph,
                default=editor.draft.description or "",
                required=False,
                max_length=4000,
            ),
        )
        self.url_input = ui.Label(
            text="Title URL",
            description="Optional link when the title is clicked",
            component=ui.TextInput(
                default=editor.draft.url or "",
                required=False,
                max_length=512,
                placeholder="https://vipermc.com",
            ),
        )
        self.add_item(self.title_input)
        self.add_item(self.description_input)
        self.add_item(self.url_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            self.editor.draft.title = self.title_input.component.value.strip() or None
            description = self.description_input.component.value.strip()
            self.editor.draft.description = description or None
            self.editor.draft.url = _clean_url(self.url_input.component.value)
            await self.editor.refresh(interaction)
        except ValueError as e:
            await interaction.response.send_message(f"`❌` {e}", ephemeral=True)
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_content_modal")
            await interaction.response.send_message(
                "`❌` Could not update content.", ephemeral=True
            )


class AuthorModal(ui.Modal, title="Author"):
    def __init__(self, editor: EmbedEditorView):
        super().__init__()
        self.editor = editor
        self.name_input = ui.Label(
            text="Author name",
            description="Leave blank to remove the author",
            component=ui.TextInput(
                default=editor.draft.author_name or "",
                required=False,
                max_length=256,
            ),
        )
        self.icon_input = ui.Label(
            text="Icon URL",
            component=ui.TextInput(
                default=editor.draft.author_icon or "",
                required=False,
                max_length=512,
                placeholder="https://...",
            ),
        )
        self.url_input = ui.Label(
            text="Author URL",
            component=ui.TextInput(
                default=editor.draft.author_url or "",
                required=False,
                max_length=512,
                placeholder="https://...",
            ),
        )
        self.add_item(self.name_input)
        self.add_item(self.icon_input)
        self.add_item(self.url_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            name = self.name_input.component.value.strip() or None
            self.editor.draft.author_name = name
            self.editor.draft.author_icon = _clean_url(self.icon_input.component.value) if name else None
            self.editor.draft.author_url = _clean_url(self.url_input.component.value) if name else None
            await self.editor.refresh(interaction)
        except ValueError as e:
            await interaction.response.send_message(f"`❌` {e}", ephemeral=True)
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_author_modal")
            await interaction.response.send_message(
                "`❌` Could not update author.", ephemeral=True
            )


class FooterModal(ui.Modal, title="Footer"):
    def __init__(self, editor: EmbedEditorView):
        super().__init__()
        self.editor = editor
        self.text_input = ui.Label(
            text="Footer text",
            description="Leave blank to remove the footer",
            component=ui.TextInput(
                default=editor.draft.footer_text or "",
                required=False,
                max_length=2048,
            ),
        )
        self.icon_input = ui.Label(
            text="Icon URL",
            component=ui.TextInput(
                default=editor.draft.footer_icon or "",
                required=False,
                max_length=512,
                placeholder="https://...",
            ),
        )
        self.add_item(self.text_input)
        self.add_item(self.icon_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            text = self.text_input.component.value.strip() or None
            self.editor.draft.footer_text = text
            self.editor.draft.footer_icon = (
                _clean_url(self.icon_input.component.value) if text else None
            )
            await self.editor.refresh(interaction)
        except ValueError as e:
            await interaction.response.send_message(f"`❌` {e}", ephemeral=True)
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_footer_modal")
            await interaction.response.send_message(
                "`❌` Could not update footer.", ephemeral=True
            )


class ColorModal(ui.Modal, title="Color"):
    def __init__(self, editor: EmbedEditorView):
        super().__init__()
        self.editor = editor
        current = f"{editor.draft.color.value:06X}"
        self.preset = ui.Label(
            text="Preset",
            description="Pick a preset or type a custom hex below",
            component=ui.Select(
                required=False,
                placeholder="Color presets",
                options=[
                    discord.SelectOption(
                        label=name,
                        value=value,
                        default=value.upper() == current.upper(),
                    )
                    for name, value in COLOR_PRESETS
                ],
            ),
        )
        self.custom = ui.Label(
            text="Custom hex",
            description=f"Current: #{current}",
            component=ui.TextInput(
                required=False,
                max_length=8,
                placeholder="#2ECC71",
            ),
        )
        self.add_item(self.preset)
        self.add_item(self.custom)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            custom = (self.custom.component.value or "").strip()
            if custom:
                color = _parse_color(custom)
            elif self.preset.component.values:
                color = _parse_color(self.preset.component.values[0])
            else:
                await interaction.response.send_message(
                    "`❌` Pick a preset or enter a hex color.", ephemeral=True
                )
                return
            self.editor.draft.color = color
            await self.editor.refresh(interaction)
        except ValueError as e:
            await interaction.response.send_message(f"`❌` {e}", ephemeral=True)
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_color_modal")
            await interaction.response.send_message(
                "`❌` Could not update color.", ephemeral=True
            )


class MediaModal(ui.Modal, title="Media"):
    def __init__(self, editor: EmbedEditorView, kind: str):
        super().__init__(title="Image" if kind == "image" else "Thumbnail")
        self.editor = editor
        self.kind = kind
        current = editor.draft.image_url if kind == "image" else editor.draft.thumbnail_url
        self.url_input = ui.Label(
            text="Image URL" if kind == "image" else "Thumbnail URL",
            description="Leave blank to remove",
            component=ui.TextInput(
                default=current or "",
                required=False,
                max_length=512,
                placeholder="https://...",
            ),
        )
        self.add_item(self.url_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            url = _clean_url(self.url_input.component.value)
            if self.kind == "image":
                self.editor.draft.image_url = url
            else:
                self.editor.draft.thumbnail_url = url
            await self.editor.refresh(interaction)
        except ValueError as e:
            await interaction.response.send_message(f"`❌` {e}", ephemeral=True)
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_media_modal")
            await interaction.response.send_message(
                "`❌` Could not update media.", ephemeral=True
            )


class FieldModal(ui.Modal, title="Field"):
    def __init__(self, editor: EmbedEditorView, index: int | None = None):
        super().__init__(title="Edit Field" if index is not None else "Add Field")
        self.editor = editor
        self.index = index
        existing = editor.draft.fields[index] if index is not None else None
        self.name_input = ui.Label(
            text="Name",
            component=ui.TextInput(
                default=(existing["name"] if existing else ""),
                required=True,
                max_length=256,
            ),
        )
        self.value_input = ui.Label(
            text="Value",
            component=ui.TextInput(
                style=discord.TextStyle.paragraph,
                default=(existing["value"] if existing else ""),
                required=True,
                max_length=1024,
            ),
        )
        self.inline_input = ui.Label(
            text="Inline",
            description="Show beside other inline fields",
            component=ui.Select(
                required=True,
                options=[
                    discord.SelectOption(
                        label="Yes",
                        value="yes",
                        default=bool(existing and existing["inline"]),
                    ),
                    discord.SelectOption(
                        label="No",
                        value="no",
                        default=not (existing and existing["inline"]),
                    ),
                ],
            ),
        )
        self.add_item(self.name_input)
        self.add_item(self.value_input)
        self.add_item(self.inline_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            item = {
                "name": self.name_input.component.value.strip()[:256],
                "value": self.value_input.component.value.strip()[:1024],
                "inline": self.inline_input.component.values[0] == "yes",
            }
            if not item["name"] or not item["value"]:
                await interaction.response.send_message(
                    "`❌` Field name and value are required.", ephemeral=True
                )
                return
            if self.index is None:
                if len(self.editor.draft.fields) >= 25:
                    await interaction.response.send_message(
                        "`❌` Embeds can only have 25 fields.", ephemeral=True
                    )
                    return
                self.editor.draft.fields.append(item)
            else:
                self.editor.draft.fields[self.index] = item
            await self.editor.refresh(interaction)
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_field_modal")
            await interaction.response.send_message(
                "`❌` Could not update field.", ephemeral=True
            )


class SendChannelView(ui.View):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(timeout=180)
        self.editor = editor

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.editor.owner_id:
            await interaction.response.send_message(
                "`❌` Only the editor owner can use this.", ephemeral=True
            )
            return False
        return True

    @ui.select(
        cls=ui.ChannelSelect,
        channel_types=[discord.ChannelType.text, discord.ChannelType.news],
        placeholder="Choose a channel to send the embed",
        min_values=1,
        max_values=1,
    )
    async def channel_select(
        self, interaction: discord.Interaction, select: ui.ChannelSelect
    ):
        channel = select.values[0]
        if not isinstance(channel, discord.abc.Messageable):
            await interaction.response.send_message(
                "`❌` That channel cannot receive messages.", ephemeral=True
            )
            return
        if not self.editor.draft.is_sendable():
            await interaction.response.send_message(
                "`❌` Add some content before sending.", ephemeral=True
            )
            return
        try:
            await channel.send(embed=self.editor.draft.to_embed())
            await self.editor.refresh(
                interaction,
                notice=f"Sent to {channel.mention}",
            )
        except discord.Forbidden as e:
            log_exception(
                log_tasks,
                e,
                bot_name="Viper",
                component="embed_send_channel",
                extra={"channel_id": channel.id},
            )
            await interaction.response.send_message(
                "`❌` I can't send messages in that channel.", ephemeral=True
            )
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_send_channel")
            await interaction.response.send_message(
                "`❌` Failed to send the embed.", ephemeral=True
            )

    @ui.button(label="Back", style=discord.ButtonStyle.secondary)
    async def back(self, interaction: discord.Interaction, button: ui.Button):
        await self.editor.refresh(interaction)


class EmbedEditorView(ui.View):
    def __init__(
        self,
        owner_id: int,
        draft: EmbedDraft | None = None,
        target_message: discord.Message | None = None,
    ):
        super().__init__(timeout=900)
        self.owner_id = owner_id
        self.draft = draft or EmbedDraft()
        self.target_message = target_message
        self.update_button.disabled = target_message is None
        self._sync_field_select()

    def _sync_field_select(self) -> None:
        self.field_select.options.clear()
        if not self.draft.fields:
            self.field_select.disabled = True
            self.field_select.placeholder = "No fields yet — use Add Field"
            self.field_select.options.append(
                discord.SelectOption(label="No fields", value="none")
            )
            return

        self.field_select.disabled = False
        self.field_select.placeholder = "Edit or remove a field"
        for index, item in enumerate(self.draft.fields[:12]):
            label = item["name"][:80] or f"Field {index + 1}"
            self.field_select.options.append(
                discord.SelectOption(
                    label=f"Edit · {label}",
                    value=f"edit:{index}",
                    description=(item["value"][:100] or None),
                )
            )
            self.field_select.options.append(
                discord.SelectOption(
                    label=f"Remove · {label}",
                    value=f"remove:{index}",
                )
            )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "`❌` Only the editor owner can use this.", ephemeral=True
            )
            return False
        return True

    async def on_timeout(self) -> None:
        for child in self.children:
            child.disabled = True

    async def refresh(
        self,
        interaction: discord.Interaction,
        *,
        notice: str | None = None,
    ) -> None:
        self._sync_field_select()
        content = EDITOR_HINT
        if notice:
            content = f"`✅` {notice}\n{EDITOR_HINT}"
        if self.target_message:
            content += (
                f"\n-# Updating message `{self.target_message.id}` "
                f"in {self.target_message.channel.mention}"
            )
        await interaction.response.edit_message(
            content=content,
            embed=self.draft.to_embed(),
            view=self,
        )

    @ui.button(label="Content", style=discord.ButtonStyle.primary, row=0)
    async def content_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ContentModal(self))

    @ui.button(label="Author", style=discord.ButtonStyle.secondary, row=0)
    async def author_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(AuthorModal(self))

    @ui.button(label="Footer", style=discord.ButtonStyle.secondary, row=0)
    async def footer_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(FooterModal(self))

    @ui.button(label="Color", style=discord.ButtonStyle.secondary, row=0)
    async def color_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(ColorModal(self))

    @ui.button(label="Image", style=discord.ButtonStyle.secondary, row=1)
    async def image_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(MediaModal(self, "image"))

    @ui.button(label="Thumbnail", style=discord.ButtonStyle.secondary, row=1)
    async def thumbnail_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(MediaModal(self, "thumbnail"))

    @ui.button(label="Timestamp", style=discord.ButtonStyle.secondary, row=1)
    async def timestamp_button(self, interaction: discord.Interaction, button: ui.Button):
        self.draft.timestamp = not self.draft.timestamp
        state = "on" if self.draft.timestamp else "off"
        await self.refresh(interaction, notice=f"Timestamp turned {state}")

    @ui.button(label="Add Field", style=discord.ButtonStyle.secondary, row=1)
    async def add_field_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(FieldModal(self))

    @ui.select(
        placeholder="No fields yet — use Add Field",
        row=2,
        min_values=1,
        max_values=1,
        options=[discord.SelectOption(label="No fields", value="none")],
    )
    async def field_select(self, interaction: discord.Interaction, select: ui.Select):
        value = select.values[0]
        if value == "none":
            await interaction.response.defer()
            return
        action, index_raw = value.split(":", 1)
        index = int(index_raw)
        if action == "remove":
            if 0 <= index < len(self.draft.fields):
                removed = self.draft.fields.pop(index)
                await self.refresh(interaction, notice=f"Removed field “{removed['name']}”")
            else:
                await self.refresh(interaction)
            return
        if action == "edit" and 0 <= index < len(self.draft.fields):
            await interaction.response.send_modal(FieldModal(self, index))
            return
        await self.refresh(interaction)

    @ui.button(label="Send Here", style=discord.ButtonStyle.success, row=3)
    async def send_here_button(self, interaction: discord.Interaction, button: ui.Button):
        if not self.draft.is_sendable():
            await interaction.response.send_message(
                "`❌` Add some content before sending.", ephemeral=True
            )
            return
        try:
            await interaction.channel.send(embed=self.draft.to_embed())
            await self.refresh(interaction, notice="Sent to this channel")
        except discord.Forbidden as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_send_here")
            await interaction.response.send_message(
                "`❌` I can't send messages here.", ephemeral=True
            )
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_send_here")
            await interaction.response.send_message(
                "`❌` Failed to send the embed.", ephemeral=True
            )

    @ui.button(label="Send to Channel", style=discord.ButtonStyle.success, row=3)
    async def send_to_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.edit_message(
            content="**Pick a channel** for this embed, or go back.",
            embed=self.draft.to_embed(),
            view=SendChannelView(self),
        )

    @ui.button(label="Update Message", style=discord.ButtonStyle.primary, row=3)
    async def update_button(self, interaction: discord.Interaction, button: ui.Button):
        if self.target_message is None:
            await interaction.response.send_message(
                "`❌` No message loaded to update. Send a new one instead.",
                ephemeral=True,
            )
            return
        if not self.draft.is_sendable():
            await interaction.response.send_message(
                "`❌` Add some content before updating.", ephemeral=True
            )
            return
        try:
            await self.target_message.edit(embed=self.draft.to_embed())
            await self.refresh(interaction, notice="Original message updated")
        except discord.Forbidden as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_update")
            await interaction.response.send_message(
                "`❌` I can't edit that message.", ephemeral=True
            )
        except discord.HTTPException as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_update")
            await interaction.response.send_message(
                "`❌` Failed to update that message.", ephemeral=True
            )

    @ui.button(label="Reset", style=discord.ButtonStyle.danger, row=3)
    async def reset_button(self, interaction: discord.Interaction, button: ui.Button):
        self.draft = EmbedDraft()
        await self.refresh(interaction, notice="Editor reset")

    @ui.button(label="Close", style=discord.ButtonStyle.danger, row=3)
    async def close_button(self, interaction: discord.Interaction, button: ui.Button):
        self.stop()
        await interaction.response.edit_message(
            content="Embed editor closed.",
            embed=None,
            view=None,
        )
