from __future__ import annotations

import os
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks

CUSTOM_HOWTO = "viper:info:howto"
CUSTOM_ROLES = "viper:info:roles"
CUSTOM_RULES = "viper:info:rules"
CUSTOM_HOWTO_JAVA = "viper:info:howto:java"
CUSTOM_HOWTO_BEDROCK = "viper:info:howto:bedrock"
CUSTOM_HOWTO_BACK = "viper:info:howto:back"
CUSTOM_ROLES_SELECT = "viper:info:roles:select"


def _accent() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


def _info() -> dict[str, Any]:
    return ConfigManager.load("information")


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


def _configured_roles() -> list[dict[str, Any]]:
    options = _info().get("roles", {}).get("options") or []
    return [opt for opt in options if opt.get("role_id")]


def _v2_card(
    *,
    title: str,
    body: str | None = None,
    extra_blocks: list[str] | None = None,
    image_url: str | None = None,
    footer: str | None = None,
    thumbnail_url: str | None = None,
    rows: list[ui.ActionRow] | None = None,
) -> ui.Container:
    children: list = []
    heading = f"# {title}"
    if body:
        heading = f"{heading}\n{body}"

    if thumbnail_url:
        children.append(
            ui.Section(
                ui.TextDisplay(heading),
                accessory=ui.Thumbnail(thumbnail_url, description="Viper"),
            )
        )
    else:
        children.append(ui.TextDisplay(heading))

    if extra_blocks:
        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(ui.TextDisplay("\n\n".join(extra_blocks)))

    if image_url:
        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(ui.MediaGallery(discord.MediaGalleryItem(image_url)))

    if footer:
        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(ui.TextDisplay(f"-# {footer}"))

    for row in rows or []:
        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(row)

    return ui.Container(*children, accent_colour=_accent())


def _ephemeral_layout(*items: ui.Item, timeout: float | None = 180.0) -> ui.LayoutView:
    view = ui.LayoutView(timeout=timeout)
    for item in items:
        view.add_item(item)
    return view


async def _fail(
    interaction: discord.Interaction,
    *,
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
    message = "`❌` Something went wrong. Try again in a moment."
    if interaction.response.is_done():
        await interaction.followup.send(message, ephemeral=True)
    else:
        await interaction.response.send_message(message, ephemeral=True)


class HowToPlaySelectView(ui.LayoutView):
    def __init__(self):
        super().__init__(timeout=180.0)
        data = _info().get("how_to_play", {})
        java_btn = ui.Button(
            label="Java Edition",
            style=discord.ButtonStyle.success,
            emoji="🖥️",
            custom_id=CUSTOM_HOWTO_JAVA,
        )
        java_btn.callback = self._java
        bedrock_btn = ui.Button(
            label="Bedrock Edition",
            style=discord.ButtonStyle.primary,
            emoji="📱",
            custom_id=CUSTOM_HOWTO_BEDROCK,
        )
        bedrock_btn.callback = self._bedrock
        self.add_item(
            _v2_card(
                title=data.get("prompt_title", "How do you play?"),
                body=data.get("prompt_body"),
                rows=[ui.ActionRow(java_btn, bedrock_btn)],
            )
        )

    async def _java(self, interaction: discord.Interaction) -> None:
        await self._show_guide(interaction, "java")

    async def _bedrock(self, interaction: discord.Interaction) -> None:
        await self._show_guide(interaction, "bedrock")

    async def _show_guide(self, interaction: discord.Interaction, edition: str) -> None:
        try:
            guide = (_info().get("how_to_play") or {}).get(edition) or {}
            back = ui.Button(
                label="Back",
                style=discord.ButtonStyle.secondary,
                emoji="⬅️",
                custom_id=CUSTOM_HOWTO_BACK,
            )
            back.callback = self._back
            view = _ephemeral_layout(
                _v2_card(
                    title=guide.get("title", edition.title()),
                    body=guide.get("body"),
                    image_url=guide.get("image_url"),
                    footer="play.vipermc.com",
                    rows=[ui.ActionRow(back)],
                )
            )
            await interaction.response.edit_message(view=view)
            log_tasks.info(
                f"{interaction.user} ({interaction.user.id}) opened how-to {edition}"
            )
        except Exception as exc:
            await _fail(interaction, component="info_howto_guide", exc=exc)

    async def _back(self, interaction: discord.Interaction) -> None:
        try:
            await interaction.response.edit_message(view=HowToPlaySelectView())
        except Exception as exc:
            await _fail(interaction, component="info_howto_back", exc=exc)


class RoleToggleSelect(ui.Select):
    def __init__(self, member: discord.Member):
        self._member = member
        configured = _configured_roles()
        options: list[discord.SelectOption] = []
        for opt in configured[:25]:
            role_id = int(opt["role_id"])
            has_role = discord.utils.get(member.roles, id=role_id) is not None
            label = str(opt.get("label", "Role"))[:100]
            description = str(opt.get("description") or "")[:100]
            if has_role:
                description = ("✓ Equipped · " + description)[:100]
            options.append(
                discord.SelectOption(
                    label=label,
                    value=str(role_id),
                    emoji=opt.get("emoji"),
                    description=description or None,
                    default=has_role,
                )
            )
        super().__init__(
            placeholder="Toggle notification roles…",
            custom_id=CUSTOM_ROLES_SELECT,
            min_values=0,
            max_values=len(options),
            options=options,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        try:
            if not isinstance(interaction.user, discord.Member):
                await interaction.response.send_message(
                    "`❌` Roles can only be managed in a server.",
                    ephemeral=True,
                )
                return

            member = interaction.user
            configured = _configured_roles()
            wanted = {int(value) for value in self.values}
            added: list[str] = []
            removed: list[str] = []
            skipped: list[str] = []

            for opt in configured:
                role_id = int(opt["role_id"])
                role = interaction.guild.get_role(role_id) if interaction.guild else None
                label = str(opt.get("label", role_id))
                if role is None:
                    skipped.append(label)
                    continue

                has_role = role in member.roles
                should_have = role_id in wanted
                if should_have and not has_role:
                    await member.add_roles(role, reason="Viper information role toggle")
                    added.append(f"{opt.get('emoji', '')} {label}".strip())
                elif not should_have and has_role:
                    await member.remove_roles(
                        role, reason="Viper information role toggle"
                    )
                    removed.append(f"{opt.get('emoji', '')} {label}".strip())

            lines = ["**Roles updated**"]
            lines.append(
                f"**Added**\n{chr(10).join(added) if added else '-# None'}"
            )
            lines.append(
                f"**Removed**\n{chr(10).join(removed) if removed else '-# None'}"
            )
            if skipped:
                lines.append(
                    f"**Unavailable**\n{chr(10).join(skipped)}\n"
                    "-# Ask staff to fix role IDs in config."
                )

            refreshed = RoleMenuView(member)
            await interaction.response.edit_message(view=refreshed)
            await interaction.followup.send(
                view=_ephemeral_layout(
                    _v2_card(title="Done", body="\n\n".join(lines[1:]), footer="Viper"),
                    timeout=60.0,
                ),
                ephemeral=True,
            )
            log_tasks.info(
                f"{member} ({member.id}) toggled info roles "
                f"added={added} removed={removed}"
            )
        except discord.Forbidden as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                interaction=interaction,
                component="info_roles_forbidden",
            )
            message = "`❌` I can't manage those roles. Check my role hierarchy."
            if interaction.response.is_done():
                await interaction.followup.send(message, ephemeral=True)
            else:
                await interaction.response.send_message(message, ephemeral=True)
        except Exception as exc:
            await _fail(interaction, component="info_roles_select", exc=exc)


class RoleMenuView(ui.LayoutView):
    def __init__(self, member: discord.Member):
        super().__init__(timeout=180.0)
        data = _info().get("roles", {})
        configured = _configured_roles()
        if not configured:
            self.add_item(
                _v2_card(
                    title=data.get("title", "Notification Roles"),
                    body=(
                        "Notification roles aren't configured yet.\n"
                        "-# Staff: set `role_id` values in `assets/information.json`."
                    ),
                )
            )
            return

        lines = [
            f"{opt.get('emoji', '•')} **{opt.get('label')}**"
            + (f" — {opt['description']}" if opt.get("description") else "")
            for opt in configured
        ]
        select = RoleToggleSelect(member)
        self.add_item(
            _v2_card(
                title=data.get("title", "Notification Roles"),
                body=data.get("body"),
                extra_blocks=["\n".join(lines)],
                rows=[ui.ActionRow(select)],
            )
        )


class InformationPanelView(ui.LayoutView):
    """Persistent Components V2 hub posted by /send-message Information."""

    def __init__(self, *, include_logo_thumbnail: bool = False):
        super().__init__(timeout=None)
        data = _info()
        panel = data.get("panel", {})
        links = data.get("links") or []

        howto = ui.Button(
            label="How to Play",
            style=discord.ButtonStyle.success,
            emoji="❓",
            custom_id=CUSTOM_HOWTO,
        )
        howto.callback = self._how_to_play
        roles = ui.Button(
            label="Roles",
            style=discord.ButtonStyle.secondary,
            emoji="👥",
            custom_id=CUSTOM_ROLES,
        )
        roles.callback = self._roles
        rules = ui.Button(
            label="Rules",
            style=discord.ButtonStyle.secondary,
            emoji="🗒️",
            custom_id=CUSTOM_RULES,
        )
        rules.callback = self._rules

        link_buttons: list[ui.Button] = []
        for link in links[:5]:
            url = link.get("url")
            label = link.get("label")
            if not url or not label:
                continue
            link_buttons.append(
                ui.Button(
                    style=discord.ButtonStyle.link,
                    label=str(label)[:80],
                    emoji=link.get("emoji"),
                    url=str(url),
                )
            )

        rows = [ui.ActionRow(howto, roles, rules)]
        if link_buttons:
            rows.append(ui.ActionRow(*link_buttons))

        thumb = _logo_attachment_url() if include_logo_thumbnail else None
        self.add_item(
            _v2_card(
                title=panel.get("title", "Welcome to Viper"),
                body=panel.get("body"),
                image_url=panel.get("image_url"),
                footer=panel.get("footer") or ConfigManager.get("FOOTER"),
                thumbnail_url=thumb,
                rows=rows,
            )
        )

    async def _how_to_play(self, interaction: discord.Interaction) -> None:
        try:
            await interaction.response.send_message(
                view=HowToPlaySelectView(),
                ephemeral=True,
            )
            log_tasks.info(
                f"{interaction.user} ({interaction.user.id}) opened How to Play"
            )
        except Exception as exc:
            await _fail(interaction, component="info_howto", exc=exc)

    async def _roles(self, interaction: discord.Interaction) -> None:
        try:
            if not isinstance(interaction.user, discord.Member):
                await interaction.response.send_message(
                    "`❌` Roles can only be managed in a server.",
                    ephemeral=True,
                )
                return
            await interaction.response.send_message(
                view=RoleMenuView(interaction.user),
                ephemeral=True,
            )
            log_tasks.info(
                f"{interaction.user} ({interaction.user.id}) opened Roles menu"
            )
        except Exception as exc:
            await _fail(interaction, component="info_roles", exc=exc)

    async def _rules(self, interaction: discord.Interaction) -> None:
        try:
            data = _info().get("rules", {})
            sections = data.get("sections") or []
            blocks = [
                f"**{section.get('name')}**\n{section.get('value')}"
                for section in sections
                if section.get("name") and section.get("value")
            ]
            await interaction.response.send_message(
                view=_ephemeral_layout(
                    _v2_card(
                        title=data.get("title", "Rules"),
                        body=data.get("body"),
                        extra_blocks=blocks,
                        footer=data.get("footer"),
                    )
                ),
                ephemeral=True,
            )
            log_tasks.info(
                f"{interaction.user} ({interaction.user.id}) opened Rules"
            )
        except Exception as exc:
            await _fail(interaction, component="info_rules", exc=exc)


async def send_information_panel(
    channel: discord.abc.Messageable,
) -> discord.Message:
    logo = _logo_file()
    view = InformationPanelView(include_logo_thumbnail=logo is not None)
    kwargs: dict[str, Any] = {"view": view}
    if logo is not None:
        kwargs["file"] = logo
    return await channel.send(**kwargs)
