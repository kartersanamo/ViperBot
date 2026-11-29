from __future__ import annotations

from dataclasses import dataclass, field

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks

EDITOR_HINT = (
    "**Embed Editor** — live **Components V2** preview above. Buttons edit the card instantly.\n"
    "-# **Send Embed** posts a classic embed · **Send V2** posts this card\n"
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

    def to_v2_container(self) -> ui.Container:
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

        heading = "\n".join(heading_lines) if heading_lines else "-# Empty preview — add content below"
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
            field_blocks = [
                f"**{item['name']}**\n{item['value']}" for item in self.fields[:25]
            ]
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

        return ui.Container(
            *children,
            accent_colour=self.color,
            spoiler=self.spoiler,
        )

    def to_v2_layout(self) -> ui.LayoutView:
        view = ui.LayoutView(timeout=None)
        view.add_item(self.to_v2_container())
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
    await message.edit(embed=draft.to_embed(), view=draft.to_link_view())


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


class _EditorButton(ui.Button):
    def __init__(
        self,
        editor: EmbedEditorView,
        *,
        label: str,
        style: discord.ButtonStyle,
        disabled: bool = False,
    ):
        super().__init__(label=label, style=style, disabled=disabled)
        self.editor = editor

    async def callback(self, interaction: discord.Interaction):
        raise NotImplementedError


class ContentButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Content", style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(ContentModal(self.editor))


class AuthorButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Author", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(AuthorModal(self.editor))


class FooterButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Footer", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(FooterModal(self.editor))


class ColorButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Color", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(ColorModal(self.editor))


class ImageButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Image", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(MediaModal(self.editor, "image"))


class ThumbnailButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Thumbnail", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(MediaModal(self.editor, "thumbnail"))


class AddFieldButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Add Field", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(FieldModal(self.editor))


class AddLinkButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Add Link", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(LinkModal(self.editor))


class ManageSelect(ui.Select):
    def __init__(self, editor: EmbedEditorView):
        options = editor.build_manage_options()
        disabled = len(options) == 1 and options[0].value == "none"
        super().__init__(
            placeholder=(
                "Nothing to manage yet"
                if disabled
                else "Manage fields, links & gallery"
            ),
            min_values=1,
            max_values=1,
            options=options,
            disabled=disabled,
        )
        self.editor = editor

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        value = self.values[0]
        if value == "none":
            await interaction.response.defer()
            return
        action, index_raw = value.split(":", 1)
        index = int(index_raw)

        if action == "field-remove":
            if 0 <= index < len(self.editor.draft.fields):
                removed = self.editor.draft.fields.pop(index)
                await self.editor.refresh(
                    interaction, notice=f"Removed field “{removed['name']}”"
                )
            else:
                await self.editor.refresh(interaction)
            return
        if action == "field-edit" and 0 <= index < len(self.editor.draft.fields):
            await interaction.response.send_modal(FieldModal(self.editor, index))
            return
        if action == "link-remove":
            if 0 <= index < len(self.editor.draft.buttons):
                removed = self.editor.draft.buttons.pop(index)
                await self.editor.refresh(
                    interaction, notice=f"Removed link “{removed['label']}”"
                )
            else:
                await self.editor.refresh(interaction)
            return
        if action == "link-edit" and 0 <= index < len(self.editor.draft.buttons):
            await interaction.response.send_modal(LinkModal(self.editor, index))
            return
        if action == "gallery-remove":
            if 0 <= index < len(self.editor.draft.gallery):
                self.editor.draft.gallery.pop(index)
                await self.editor.refresh(interaction, notice="Removed gallery image")
            else:
                await self.editor.refresh(interaction)
            return
        await self.editor.refresh(interaction)


class SendEmbedButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Send Embed", style=discord.ButtonStyle.success)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await self.editor.send_here(interaction, as_v2=False)


class SendV2Button(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Send V2", style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await self.editor.send_here(interaction, as_v2=True)


class ToChannelButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="To Channel", style=discord.ButtonStyle.success)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.edit_message(view=SendFormatLayout(self.editor))


class UpdateButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(
            editor,
            label="Update Message",
            style=discord.ButtonStyle.primary,
            disabled=editor.target_message is None,
        )

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await self.editor.update_target(interaction)


class GalleryButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Gallery+", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.send_modal(MediaModal(self.editor, "gallery"))


class TimestampButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Timestamp", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        self.editor.draft.timestamp = not self.editor.draft.timestamp
        state = "on" if self.editor.draft.timestamp else "off"
        await self.editor.refresh(interaction, notice=f"Timestamp turned {state}")


class SpoilerButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="V2 Spoiler", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        self.editor.draft.spoiler = not self.editor.draft.spoiler
        state = "on" if self.editor.draft.spoiler else "off"
        await self.editor.refresh(interaction, notice=f"V2 spoiler turned {state}")


class ResetButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Reset", style=discord.ButtonStyle.danger)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        self.editor.draft = EmbedDraft()
        await self.editor.refresh(interaction, notice="Editor reset")


class CloseButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Close", style=discord.ButtonStyle.danger)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        self.editor.stop()
        closed = ui.LayoutView(timeout=None)
        closed.add_item(ui.TextDisplay("Embed editor closed."))
        await interaction.response.edit_message(view=closed)


class SendChannelSelect(ui.ChannelSelect):
    def __init__(self, editor: EmbedEditorView, *, as_v2: bool):
        super().__init__(
            channel_types=[discord.ChannelType.text, discord.ChannelType.news],
            placeholder="Choose a channel",
            min_values=1,
            max_values=1,
        )
        self.editor = editor
        self.as_v2 = as_v2

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        channel = self.values[0]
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


class BackToEditorButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="Back", style=discord.ButtonStyle.secondary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await self.editor.refresh(interaction)


class AsEmbedFormatButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="As Embed", style=discord.ButtonStyle.success)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.edit_message(
            view=SendChannelLayout(self.editor, as_v2=False)
        )


class AsV2FormatButton(_EditorButton):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(editor, label="As V2 Card", style=discord.ButtonStyle.primary)

    async def callback(self, interaction: discord.Interaction):
        if not await self.editor.ensure_owner(interaction):
            return
        await interaction.response.edit_message(
            view=SendChannelLayout(self.editor, as_v2=True)
        )


class SendFormatLayout(ui.LayoutView):
    def __init__(self, editor: EmbedEditorView):
        super().__init__(timeout=180)
        self.editor = editor
        self.add_item(
            ui.TextDisplay(
                "**Send to another channel** — choose the format first."
            )
        )
        self.add_item(
            ui.ActionRow(
                AsEmbedFormatButton(editor),
                AsV2FormatButton(editor),
                BackToEditorButton(editor),
            )
        )


class SendChannelLayout(ui.LayoutView):
    def __init__(self, editor: EmbedEditorView, *, as_v2: bool):
        super().__init__(timeout=180)
        self.editor = editor
        kind = "Components V2 card" if as_v2 else "classic embed"
        self.add_item(ui.TextDisplay(f"**Pick a channel** for the {kind}."))
        self.add_item(ui.ActionRow(SendChannelSelect(editor, as_v2=as_v2)))
        self.add_item(ui.ActionRow(BackToEditorButton(editor)))


class EmbedEditorView(ui.LayoutView):
    def __init__(
        self,
        owner_id: int,
        draft: EmbedDraft | None = None,
        target_message: discord.Message | None = None,
        *,
        notice: str | None = None,
        extra_hint: str | None = None,
    ):
        super().__init__(timeout=900)
        self.owner_id = owner_id
        self.draft = draft or EmbedDraft()
        self.target_message = target_message
        self.notice = notice
        self.extra_hint = extra_hint
        self.rebuild()

    def build_manage_options(self) -> list[discord.SelectOption]:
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
            return [discord.SelectOption(label="Nothing to manage", value="none")]
        return options[:25]

    def rebuild(self) -> None:
        self.clear_items()
        self.add_item(self.draft.to_v2_container())
        self.add_item(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.large)
        )

        lines = []
        if self.notice:
            lines.append(f"`✅` {self.notice}")
        lines.append(EDITOR_HINT)
        lines.append(self.draft.status_line())
        if self.target_message:
            kind = "V2" if self.target_message.flags.components_v2 else "embed"
            lines.append(
                f"-# Updating {kind} message `{self.target_message.id}` "
                f"in {self.target_message.channel.mention}"
            )
        if self.extra_hint:
            lines.append(self.extra_hint)
        self.add_item(ui.TextDisplay("\n".join(lines)))

        self.add_item(
            ui.ActionRow(
                ContentButton(self),
                AuthorButton(self),
                FooterButton(self),
                ColorButton(self),
            )
        )
        self.add_item(
            ui.ActionRow(
                ImageButton(self),
                ThumbnailButton(self),
                AddFieldButton(self),
                AddLinkButton(self),
            )
        )
        self.add_item(ui.ActionRow(ManageSelect(self)))
        self.add_item(
            ui.ActionRow(
                SendEmbedButton(self),
                SendV2Button(self),
                ToChannelButton(self),
                UpdateButton(self),
            )
        )
        self.add_item(
            ui.ActionRow(
                GalleryButton(self),
                TimestampButton(self),
                SpoilerButton(self),
                ResetButton(self),
                CloseButton(self),
            )
        )

    async def ensure_owner(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "`❌` Only the editor owner can use this.", ephemeral=True
            )
            return False
        return True

    async def on_timeout(self) -> None:
        self.clear_items()
        self.add_item(ui.TextDisplay("Embed editor timed out. Run `/embed` again."))

    async def refresh(
        self,
        interaction: discord.Interaction,
        *,
        notice: str | None = None,
    ) -> None:
        self.notice = notice
        self.rebuild()
        await interaction.response.edit_message(view=self)

    async def send_here(self, interaction: discord.Interaction, *, as_v2: bool) -> None:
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

    async def update_target(self, interaction: discord.Interaction) -> None:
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
