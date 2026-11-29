from __future__ import annotations

from dataclasses import dataclass, field

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks

EDITOR_HINT = (
    "**Embed Editor** — tap a button to edit. The preview updates instantly.\n"
    "-# Embed preview stays classic · **Send V2** posts a Components V2 card\n"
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
    spoiler: bool = False
    fields: list[dict] = field(default_factory=list)
    buttons: list[dict] = field(default_factory=list)
    gallery: list[str] = field(default_factory=list)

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
            or self.gallery
            or self.buttons
        )

    def status_line(self) -> str:
        parts = [
            f"Links `{len(self.buttons)}/5`",
            f"Gallery `{len(self._gallery_urls())}/10`",
            f"Spoiler `{'on' if self.spoiler else 'off'}`",
            f"Timestamp `{'on' if self.timestamp else 'off'}`",
        ]
        return "-# " + " · ".join(parts)

    def _gallery_urls(self) -> list[str]:
        urls: list[str] = []
        if self.image_url:
            urls.append(self.image_url)
        for url in self.gallery:
            if url and url not in urls:
                urls.append(url)
        return urls[:10]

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

    def to_link_view(self) -> ui.View | None:
        if not self.buttons:
            return None
        view = ui.View(timeout=None)
        for item in self.buttons[:5]:
            view.add_item(
                ui.Button(
                    style=discord.ButtonStyle.link,
                    label=item["label"][:80],
                    url=item["url"],
                )
            )
        return view

    def to_v2_layout(self) -> ui.LayoutView:
        children: list = []
        heading_lines: list[str] = []
        if self.title:
            if self.url:
                heading_lines.append(f"# [{self.title}]({self.url})")
            else:
                heading_lines.append(f"# {self.title}")
        if self.author_name:
            if self.author_url:
                heading_lines.append(f"-# [{self.author_name}]({self.author_url})")
            else:
                heading_lines.append(f"-# {self.author_name}")
        if self.description:
            heading_lines.append(self.description)

        heading = "\n".join(heading_lines) if heading_lines else "-# Viper"
        thumb = self.thumbnail_url or self.author_icon
        if thumb:
            children.append(
                ui.Section(
                    ui.TextDisplay(heading),
                    accessory=ui.Thumbnail(thumb, description="Thumbnail"),
                )
            )
        else:
            children.append(ui.TextDisplay(heading))

        if self.fields:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            field_blocks = []
            for item in self.fields[:25]:
                field_blocks.append(f"**{item['name']}**\n{item['value']}")
            children.append(ui.TextDisplay("\n\n".join(field_blocks)))

        gallery_urls = self._gallery_urls()
        if gallery_urls:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(
                ui.MediaGallery(
                    *[discord.MediaGalleryItem(url) for url in gallery_urls]
                )
            )

        footer_bits: list[str] = []
        if self.footer_text:
            footer_bits.append(self.footer_text)
        if self.timestamp:
            footer_bits.append(f"<t:{int(discord.utils.utcnow().timestamp())}:f>")
        if footer_bits:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(ui.TextDisplay("-# " + " · ".join(footer_bits)))

        if self.buttons:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            children.append(
                ui.ActionRow(
                    *[
                        ui.Button(
                            style=discord.ButtonStyle.link,
                            label=item["label"][:80],
                            url=item["url"],
                        )
                        for item in self.buttons[:5]
                    ]
                )
            )

        view = ui.LayoutView(timeout=None)
        view.add_item(
            ui.Container(
                *children,
                accent_colour=self.color,
                spoiler=self.spoiler,
            )
        )
        return view


async def _send_draft(
    destination: discord.abc.Messageable,
    draft: EmbedDraft,
    *,
    as_v2: bool,
) -> discord.Message:
    if as_v2:
        return await destination.send(view=draft.to_v2_layout())
    kwargs: dict = {"embed": draft.to_embed()}
    link_view = draft.to_link_view()
    if link_view is not None:
        kwargs["view"] = link_view
    return await destination.send(**kwargs)


async def _update_draft_message(message: discord.Message, draft: EmbedDraft) -> None:
    if message.flags.components_v2:
        await message.edit(content=None, embed=None, view=draft.to_v2_layout())
        return
    kwargs: dict = {"embed": draft.to_embed(), "view": draft.to_link_view()}
    await message.edit(**kwargs)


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
            self.editor.draft.author_icon = (
                _clean_url(self.icon_input.component.value) if name else None
            )
            self.editor.draft.author_url = (
                _clean_url(self.url_input.component.value) if name else None
            )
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
        titles = {
            "image": "Image",
            "thumbnail": "Thumbnail",
            "gallery": "Gallery Image",
        }
        super().__init__(title=titles.get(kind, "Media"))
        self.editor = editor
        self.kind = kind
        if kind == "image":
            current = editor.draft.image_url
        elif kind == "thumbnail":
            current = editor.draft.thumbnail_url
        else:
            current = ""
        self.url_input = ui.Label(
            text="Image URL",
            description=(
                "Leave blank to remove"
                if kind != "gallery"
                else "Added to the Components V2 media gallery"
            ),
            component=ui.TextInput(
                default=current or "",
                required=kind == "gallery",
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
            elif self.kind == "thumbnail":
                self.editor.draft.thumbnail_url = url
            else:
                if not url:
                    await interaction.response.send_message(
                        "`❌` Gallery images need a URL.", ephemeral=True
                    )
                    return
                if len(self.editor.draft._gallery_urls()) >= 10:
                    await interaction.response.send_message(
                        "`❌` Galleries can only have 10 images.", ephemeral=True
                    )
                    return
                if url not in self.editor.draft.gallery and url != self.editor.draft.image_url:
                    self.editor.draft.gallery.append(url)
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


class LinkModal(ui.Modal, title="Link Button"):
    def __init__(self, editor: EmbedEditorView, index: int | None = None):
        super().__init__(title="Edit Link" if index is not None else "Add Link")
        self.editor = editor
        self.index = index
        existing = editor.draft.buttons[index] if index is not None else None
        self.label_input = ui.Label(
            text="Button label",
            component=ui.TextInput(
                default=(existing["label"] if existing else ""),
                required=True,
                max_length=80,
                placeholder="Open Store",
            ),
        )
        self.url_input = ui.Label(
            text="URL",
            component=ui.TextInput(
                default=(existing["url"] if existing else ""),
                required=True,
                max_length=512,
                placeholder="https://vipermc.com/store",
            ),
        )
        self.add_item(self.label_input)
        self.add_item(self.url_input)

    async def on_submit(self, interaction: discord.Interaction):
        try:
            item = {
                "label": self.label_input.component.value.strip()[:80],
                "url": _clean_url(self.url_input.component.value),
            }
            if not item["label"] or not item["url"]:
                await interaction.response.send_message(
                    "`❌` Link label and URL are required.", ephemeral=True
                )
                return
            if self.index is None:
                if len(self.editor.draft.buttons) >= 5:
                    await interaction.response.send_message(
                        "`❌` You can only add 5 link buttons.", ephemeral=True
                    )
                    return
                self.editor.draft.buttons.append(item)
            else:
                self.editor.draft.buttons[self.index] = item
            await self.editor.refresh(interaction, notice="Link button saved")
        except ValueError as e:
            await interaction.response.send_message(f"`❌` {e}", ephemeral=True)
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_link_modal")
            await interaction.response.send_message(
                "`❌` Could not update link button.", ephemeral=True
            )


class SendChannelView(ui.View):
    def __init__(self, editor: EmbedEditorView, *, as_v2: bool):
        super().__init__(timeout=180)
        self.editor = editor
        self.as_v2 = as_v2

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
        placeholder="Choose a channel",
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
            await _send_draft(channel, self.editor.draft, as_v2=self.as_v2)
            kind = "V2 card" if self.as_v2 else "embed"
            await self.editor.refresh(
                interaction,
                notice=f"Sent {kind} to {channel.mention}",
            )
        except discord.Forbidden as e:
            log_exception(
                log_tasks,
                e,
                bot_name="Viper",
                component="embed_send_channel",
                extra={"channel_id": channel.id, "as_v2": self.as_v2},
            )
            await interaction.response.send_message(
                "`❌` I can't send messages in that channel.", ephemeral=True
            )
        except Exception as e:
            log_exception(log_tasks, e, bot_name="Viper", component="embed_send_channel")
            await interaction.response.send_message(
                "`❌` Failed to send the message.", ephemeral=True
            )

    @ui.button(label="Back", style=discord.ButtonStyle.secondary)
    async def back(self, interaction: discord.Interaction, button: ui.Button):
        await self.editor.refresh(interaction)


class SendFormatView(ui.View):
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

    @ui.button(label="As Embed", style=discord.ButtonStyle.success)
    async def as_embed(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.edit_message(
            content="**Pick a channel** for the classic embed.",
            embed=self.editor.draft.to_embed(),
            view=SendChannelView(self.editor, as_v2=False),
        )

    @ui.button(label="As V2 Card", style=discord.ButtonStyle.primary)
    async def as_v2(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.edit_message(
            content="**Pick a channel** for the Components V2 card.",
            embed=self.editor.draft.to_embed(),
            view=SendChannelView(self.editor, as_v2=True),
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
        self._sync_manage_select()

    def _sync_manage_select(self) -> None:
        self.manage_select.options.clear()
        options: list[discord.SelectOption] = []

        for index, item in enumerate(self.draft.fields[:6]):
            label = item["name"][:70] or f"Field {index + 1}"
            options.append(
                discord.SelectOption(
                    label=f"Edit field · {label}",
                    value=f"field-edit:{index}",
                    description=(item["value"][:100] or None),
                )
            )
            options.append(
                discord.SelectOption(
                    label=f"Remove field · {label}",
                    value=f"field-remove:{index}",
                )
            )

        for index, item in enumerate(self.draft.buttons[:5]):
            label = item["label"][:70]
            options.append(
                discord.SelectOption(
                    label=f"Edit link · {label}",
                    value=f"link-edit:{index}",
                    description=item["url"][:100],
                )
            )
            options.append(
                discord.SelectOption(
                    label=f"Remove link · {label}",
                    value=f"link-remove:{index}",
                )
            )

        for index, url in enumerate(self.draft.gallery[:5]):
            options.append(
                discord.SelectOption(
                    label=f"Remove gallery image · {index + 1}",
                    value=f"gallery-remove:{index}",
                    description=url[:100],
                )
            )

        if not options:
            self.manage_select.disabled = True
            self.manage_select.placeholder = "Nothing to manage yet"
            self.manage_select.options.append(
                discord.SelectOption(label="Nothing to manage", value="none")
            )
            return

        self.manage_select.disabled = False
        self.manage_select.placeholder = "Manage fields, links & gallery"
        self.manage_select.options.extend(options[:25])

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
        self._sync_manage_select()
        content = EDITOR_HINT
        if notice:
            content = f"`✅` {notice}\n{EDITOR_HINT}"
        content += f"\n{self.draft.status_line()}"
        if self.target_message:
            kind = "V2" if self.target_message.flags.components_v2 else "embed"
            content += (
                f"\n-# Updating {kind} message `{self.target_message.id}` "
                f"in {self.target_message.channel.mention}"
            )
        await interaction.response.edit_message(
            content=content,
            embed=self.draft.to_embed(),
            view=self,
        )

    async def _send_here(self, interaction: discord.Interaction, *, as_v2: bool) -> None:
        if not self.draft.is_sendable():
            await interaction.response.send_message(
                "`❌` Add some content before sending.", ephemeral=True
            )
            return
        try:
            await _send_draft(interaction.channel, self.draft, as_v2=as_v2)
            kind = "V2 card" if as_v2 else "embed"
            await self.refresh(interaction, notice=f"Sent {kind} here")
        except discord.Forbidden as e:
            log_exception(
                log_tasks,
                e,
                bot_name="Viper",
                component="embed_send_here",
                extra={"as_v2": as_v2},
            )
            await interaction.response.send_message(
                "`❌` I can't send messages here.", ephemeral=True
            )
        except Exception as e:
            log_exception(
                log_tasks,
                e,
                bot_name="Viper",
                component="embed_send_here",
                extra={"as_v2": as_v2},
            )
            await interaction.response.send_message(
                "`❌` Failed to send the message.", ephemeral=True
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

    @ui.button(label="Add Field", style=discord.ButtonStyle.secondary, row=1)
    async def add_field_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(FieldModal(self))

    @ui.button(label="Add Link", style=discord.ButtonStyle.secondary, row=1)
    async def add_link_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(LinkModal(self))

    @ui.select(
        placeholder="Nothing to manage yet",
        row=2,
        min_values=1,
        max_values=1,
        options=[discord.SelectOption(label="Nothing to manage", value="none")],
    )
    async def manage_select(self, interaction: discord.Interaction, select: ui.Select):
        value = select.values[0]
        if value == "none":
            await interaction.response.defer()
            return
        action, index_raw = value.split(":", 1)
        index = int(index_raw)

        if action == "field-remove":
            if 0 <= index < len(self.draft.fields):
                removed = self.draft.fields.pop(index)
                await self.refresh(
                    interaction, notice=f"Removed field “{removed['name']}”"
                )
            else:
                await self.refresh(interaction)
            return
        if action == "field-edit" and 0 <= index < len(self.draft.fields):
            await interaction.response.send_modal(FieldModal(self, index))
            return
        if action == "link-remove":
            if 0 <= index < len(self.draft.buttons):
                removed = self.draft.buttons.pop(index)
                await self.refresh(
                    interaction, notice=f"Removed link “{removed['label']}”"
                )
            else:
                await self.refresh(interaction)
            return
        if action == "link-edit" and 0 <= index < len(self.draft.buttons):
            await interaction.response.send_modal(LinkModal(self, index))
            return
        if action == "gallery-remove":
            if 0 <= index < len(self.draft.gallery):
                self.draft.gallery.pop(index)
                await self.refresh(interaction, notice="Removed gallery image")
            else:
                await self.refresh(interaction)
            return
        await self.refresh(interaction)

    @ui.button(label="Send Embed", style=discord.ButtonStyle.success, row=3)
    async def send_embed_button(self, interaction: discord.Interaction, button: ui.Button):
        await self._send_here(interaction, as_v2=False)

    @ui.button(label="Send V2", style=discord.ButtonStyle.primary, row=3)
    async def send_v2_button(self, interaction: discord.Interaction, button: ui.Button):
        await self._send_here(interaction, as_v2=True)

    @ui.button(label="To Channel", style=discord.ButtonStyle.success, row=3)
    async def send_to_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.edit_message(
            content="**Send to another channel** — choose the format first.",
            embed=self.draft.to_embed(),
            view=SendFormatView(self),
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
            await _update_draft_message(self.target_message, self.draft)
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

    @ui.button(label="Gallery+", style=discord.ButtonStyle.secondary, row=4)
    async def gallery_button(self, interaction: discord.Interaction, button: ui.Button):
        await interaction.response.send_modal(MediaModal(self, "gallery"))

    @ui.button(label="Timestamp", style=discord.ButtonStyle.secondary, row=4)
    async def timestamp_button(self, interaction: discord.Interaction, button: ui.Button):
        self.draft.timestamp = not self.draft.timestamp
        state = "on" if self.draft.timestamp else "off"
        await self.refresh(interaction, notice=f"Timestamp turned {state}")

    @ui.button(label="V2 Spoiler", style=discord.ButtonStyle.secondary, row=4)
    async def spoiler_button(self, interaction: discord.Interaction, button: ui.Button):
        self.draft.spoiler = not self.draft.spoiler
        state = "on" if self.draft.spoiler else "off"
        await self.refresh(interaction, notice=f"V2 spoiler turned {state}")

    @ui.button(label="Reset", style=discord.ButtonStyle.danger, row=4)
    async def reset_button(self, interaction: discord.Interaction, button: ui.Button):
        self.draft = EmbedDraft()
        await self.refresh(interaction, notice="Editor reset")

    @ui.button(label="Close", style=discord.ButtonStyle.danger, row=4)
    async def close_button(self, interaction: discord.Interaction, button: ui.Button):
        self.stop()
        await interaction.response.edit_message(
            content="Embed editor closed.",
            embed=None,
            view=None,
        )
