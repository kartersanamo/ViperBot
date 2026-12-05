from __future__ import annotations

import os
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks

CUSTOM_HOWTO = "viper:info:howto"
CUSTOM_SYNC = "viper:info:sync"
CUSTOM_ROLES = "viper:info:roles"
CUSTOM_RULES = "viper:info:rules"
CUSTOM_ROLES_SELECT = "viper:info:roles:select"
INFO_BANNER = "assets/banners/information.jpg"


def info_banner_file() -> discord.File | None:
    if os.path.isfile(INFO_BANNER):
        return discord.File(INFO_BANNER, filename=os.path.basename(INFO_BANNER))
    return None


def info_banner_attachment_url() -> str | None:
    if os.path.isfile(INFO_BANNER):
        return f"attachment://{os.path.basename(INFO_BANNER)}"
    return None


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


def _how_to_play_view() -> ui.LayoutView:
    guide = _info().get("how_to_play") or {}
    return _ephemeral_layout(
        _v2_card(
            title=guide.get("title", "How to Play"),
            body=guide.get("body"),
            image_url=guide.get("image_url"),
            footer=guide.get("footer") or "play.vipermc.com",
        )
    )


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
            + (f" - {opt['description']}" if opt.get("description") else "")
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

        action_buttons: list[ui.Button] = []

        howto = ui.Button(
            label="How to Play",
            style=discord.ButtonStyle.success,
            emoji="❓",
            custom_id=CUSTOM_HOWTO,
        )
        howto.callback = self._how_to_play
        action_buttons.append(howto)

        sync = ui.Button(
            label="Sync Account",
            style=discord.ButtonStyle.success,
            emoji="✅",
            custom_id=CUSTOM_SYNC,
        )
        sync.callback = self._sync
        action_buttons.append(sync)

        if _configured_roles():
            roles = ui.Button(
                label="Roles",
                style=discord.ButtonStyle.secondary,
                emoji="👥",
                custom_id=CUSTOM_ROLES,
            )
            roles.callback = self._roles
            action_buttons.append(roles)

        rules = ui.Button(
            label="Rules",
            style=discord.ButtonStyle.secondary,
            emoji="🗒️",
            custom_id=CUSTOM_RULES,
        )
        rules.callback = self._rules
        action_buttons.append(rules)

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

        rows = [ui.ActionRow(*action_buttons)]
        if link_buttons:
            rows.append(ui.ActionRow(*link_buttons))

        banner_url = info_banner_attachment_url()
        if banner_url:
            self.add_item(ui.MediaGallery(discord.MediaGalleryItem(banner_url)))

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
                view=_how_to_play_view(),
                ephemeral=True,
            )
            log_tasks.info(
                f"{interaction.user} ({interaction.user.id}) opened How to Play"
            )
        except Exception as exc:
            await _fail(interaction, component="info_howto", exc=exc)

    async def _sync(self, interaction: discord.Interaction) -> None:
        try:
            from ui.views.sync_panel_view import build_sync_ephemeral

            view, banner = build_sync_ephemeral()
            kwargs: dict[str, Any] = {"view": view, "ephemeral": True}
            if banner is not None:
                kwargs["file"] = banner
            await interaction.response.send_message(**kwargs)
            log_tasks.info(
                f"{interaction.user} ({interaction.user.id}) opened Sync Account"
            )
        except Exception as exc:
            await _fail(interaction, component="info_sync", exc=exc)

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
            from ui.views.rules_editor import RulesDraft

            draft = RulesDraft.from_config()
            view, files = draft.ephemeral_layout()
            kwargs: dict[str, Any] = {"view": view, "ephemeral": True}
            if files:
                kwargs["files"] = files
            await interaction.response.send_message(**kwargs)
            log_tasks.info(
                f"{interaction.user} ({interaction.user.id}) opened Rules"
            )
        except Exception as exc:
            await _fail(interaction, component="info_rules", exc=exc)


def remember_information_message(message: discord.Message) -> None:
    data = ConfigManager.load("information")
    data["message"] = {
        "channel_id": message.channel.id,
        "message_id": message.id,
    }
    ConfigManager.save("information", data)


async def refresh_live_information_panel(bot: discord.Client) -> str | None:
    """Rebuild the posted Information hub from config. Returns an error string or None."""
    data = ConfigManager.load("information")
    meta = data.get("message") or {}
    channel_id = meta.get("channel_id")
    message_id = meta.get("message_id")
    if not channel_id or not message_id:
        return "No live Information message is linked. Post one with /send-message Information."

    channel = bot.get_channel(int(channel_id))
    if channel is None:
        try:
            channel = await bot.fetch_channel(int(channel_id))
        except discord.HTTPException as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                component="info_live_fetch_channel",
                extra={"channel_id": channel_id},
            )
            return "Could not find the linked Information channel."

    try:
        message = await channel.fetch_message(int(message_id))
    except discord.HTTPException as exc:
        log_exception(
            log_tasks,
            exc,
            bot_name="Viper",
            component="info_live_fetch_message",
            extra={"channel_id": channel_id, "message_id": message_id},
        )
        return "Could not find the linked Information message. Re-post it with /send-message."

    logo_path = ConfigManager.get("LOGO")
    logo_name = os.path.basename(logo_path) if logo_path else ""
    has_logo = bool(
        logo_name and any(attachment.filename == logo_name for attachment in message.attachments)
    )
    try:
        await message.edit(view=InformationPanelView(include_logo_thumbnail=has_logo))
    except discord.HTTPException as exc:
        log_exception(
            log_tasks,
            exc,
            bot_name="Viper",
            component="info_live_edit",
            extra={"channel_id": channel_id, "message_id": message_id},
        )
        return "Failed to update the live Information message."
    return None


async def send_information_panel(
    channel: discord.abc.Messageable,
) -> discord.Message:
    banner = info_banner_file()
    logo = _logo_file()
    view = InformationPanelView(include_logo_thumbnail=logo is not None)
    files = [f for f in (banner, logo) if f is not None]
    kwargs: dict[str, Any] = {"view": view}
    if files:
        kwargs["files"] = files
    message = await channel.send(**kwargs)
    remember_information_message(message)
    return message
