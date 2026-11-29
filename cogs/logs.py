from __future__ import annotations

import logging
from collections import Counter

import discord
from discord.ext import commands

from core.errors.logging import log_exception
from core.loggers import log_commands, log_tasks
from services.channel_log_service import ChannelLogService, DiscordLogHandler


def _user_line(user: discord.abc.User | discord.Member) -> str:
    return f"{user.mention} (`{user.id}`)"


def _channel_line(channel: discord.abc.GuildChannel | discord.Thread | discord.abc.Messageable) -> str:
    mention = getattr(channel, "mention", None)
    if mention:
        return mention
    name = getattr(channel, "name", None)
    channel_id = getattr(channel, "id", None)
    if name and channel_id:
        return f"`#{name}` (`{channel_id}`)"
    if channel_id:
        return f"`{channel_id}`"
    return "unknown"


class Logs(commands.Cog):
    def __init__(self, client: commands.Bot):
        self.client = client
        self.logs = ChannelLogService(client)
        self._handler = DiscordLogHandler(self.logs)
        self._handler.setFormatter(logging.Formatter("%(message)s"))
        self._ready_logged = False

    async def cog_load(self) -> None:
        self.logs.start()
        for logger in (log_tasks, log_commands):
            if self._handler not in logger.handlers:
                logger.addHandler(self._handler)
        if self.logs.channel_id() is None:
            log_tasks.warning(
                "LOGS_CHANNEL_ID is not set — Discord event logs are disabled"
            )

    async def cog_unload(self) -> None:
        for logger in (log_tasks, log_commands):
            if self._handler in logger.handlers:
                logger.removeHandler(self._handler)
        self.logs.stop()

    def _guild_ok(self, guild: discord.Guild | None) -> bool:
        return guild is not None

    async def _safe(self, component: str, coro) -> None:
        try:
            await coro
        except Exception as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                component=component,
            )

    # ── Bot / internal ──────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        if self._ready_logged:
            return
        self._ready_logged = True
        user = self.client.user
        await self._safe(
            "log_ready",
            self.logs.send(
                "Bot Ready",
                body=(
                    f"`{user}` · `{user.id}` · {len(self.client.guilds)} guild(s)"
                    if user
                    else None
                ),
                kind="bot",
            ),
        )

    @commands.Cog.listener()
    async def on_disconnect(self) -> None:
        await self._safe(
            "log_disconnect",
            self.logs.send(
                "Disconnect",
                body="Gateway lost — reconnecting",
                kind="warning",
            ),
        )

    @commands.Cog.listener()
    async def on_resumed(self) -> None:
        await self._safe(
            "log_resume",
            self.logs.send(
                "Resume",
                body="Gateway restored",
                kind="bot",
            ),
        )

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction) -> None:
        try:
            if interaction.type == discord.InteractionType.application_command:
                name = f"/{interaction.command.name}" if interaction.command else "/?"
                options = (interaction.data or {}).get("options") or []
                for option in options:
                    if "value" in option:
                        name += f" {option['name']}:{option['value']}"
                channel = interaction.channel
                log_commands.info(
                    f"{interaction.user} ({interaction.user.id}) ran {name} "
                    f"in {channel} ({getattr(channel, 'id', None)})"
                )
                await self.logs.send(
                    "Command",
                    body=(
                        f"{_user_line(interaction.user)} · `{name}` · "
                        f"{_channel_line(channel) if channel else 'unknown'}"
                    ),
                    kind="command",
                )
            elif interaction.type == discord.InteractionType.modal_submit:
                log_tasks.info(
                    f"{interaction.user} ({interaction.user.id}) submitted a modal "
                    f"in {interaction.channel} ({getattr(interaction.channel, 'id', None)})"
                )
        except Exception as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                component="log_interaction",
                interaction=interaction,
            )

    # ── Members ─────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if not self._guild_ok(member.guild):
            return
        await self._safe(
            "log_member_join",
            self.logs.send(
                "Join",
                body=(
                    f"{_user_line(member)} · "
                    f"created {discord.utils.format_dt(member.created_at, 'R')} · "
                    f"{member.guild.member_count} members"
                ),
                kind="join",
            ),
        )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if not self._guild_ok(member.guild):
            return
        try:
            await member.guild.fetch_ban(member)
            return
        except discord.NotFound:
            pass
        except discord.HTTPException as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                component="log_member_remove_ban_check",
                extra={"user_id": member.id},
            )

        joined = (
            discord.utils.format_dt(member.joined_at, "R")
            if member.joined_at
            else "unknown"
        )
        await self._safe(
            "log_member_leave",
            self.logs.send(
                "Leave",
                body=(
                    f"{_user_line(member)} · joined {joined} · "
                    f"{member.guild.member_count} members"
                ),
                kind="leave",
            ),
        )

    @commands.Cog.listener()
    async def on_member_ban(
        self, guild: discord.Guild, user: discord.User | discord.Member
    ) -> None:
        if not self._guild_ok(guild):
            return
        reason = "Unknown"
        moderator = "Unknown"
        try:
            async for entry in guild.audit_logs(
                limit=5, action=discord.AuditLogAction.ban
            ):
                if entry.target and entry.target.id == user.id:
                    reason = entry.reason or "No reason provided"
                    moderator = (
                        _user_line(entry.user) if entry.user else "Unknown"
                    )
                    break
        except discord.HTTPException as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                component="log_member_ban_audit",
                extra={"user_id": user.id},
            )
        await self._safe(
            "log_member_ban",
            self.logs.send(
                "Ban",
                body=f"{_user_line(user)} · by {moderator} · {reason}",
                kind="ban",
            ),
        )

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        if not self._guild_ok(guild):
            return
        moderator = "Unknown"
        try:
            async for entry in guild.audit_logs(
                limit=5, action=discord.AuditLogAction.unban
            ):
                if entry.target and entry.target.id == user.id:
                    moderator = (
                        _user_line(entry.user) if entry.user else "Unknown"
                    )
                    break
        except discord.HTTPException as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                component="log_member_unban_audit",
                extra={"user_id": user.id},
            )
        await self._safe(
            "log_member_unban",
            self.logs.send(
                "Unban",
                body=f"{_user_line(user)} · by {moderator}",
                kind="unban",
            ),
        )

    @commands.Cog.listener()
    async def on_member_update(
        self, before: discord.Member, after: discord.Member
    ) -> None:
        if not self._guild_ok(after.guild):
            return

        if before.nick != after.nick:
            await self._safe(
                "log_nickname",
                self.logs.send(
                    "Nick",
                    body=(
                        f"{_user_line(after)} · "
                        f"`{before.nick or before.name}` → `{after.nick or after.name}`"
                    ),
                    kind="update",
                ),
            )

        if before.roles != after.roles:
            before_ids = Counter(role.id for role in before.roles)
            after_ids = Counter(role.id for role in after.roles)
            added_ids = list((after_ids - before_ids).elements())
            removed_ids = list((before_ids - after_ids).elements())
            added = [
                role.mention
                for role_id in added_ids
                if (role := after.guild.get_role(role_id)) is not None
            ]
            removed = [
                role.mention
                for role_id in removed_ids
                if (role := after.guild.get_role(role_id)) is not None
            ]
            bits: list[str] = [_user_line(after)]
            if added:
                bits.append(f"+{', '.join(added)}")
            if removed:
                bits.append(f"-{', '.join(removed)}")
            if added or removed:
                await self._safe(
                    "log_roles",
                    self.logs.send(
                        "Roles",
                        body=" · ".join(bits),
                        kind="role",
                    ),
                )

        if before.timed_out_until != after.timed_out_until:
            if after.timed_out_until is not None:
                until = discord.utils.format_dt(after.timed_out_until, "F")
                await self._safe(
                    "log_timeout",
                    self.logs.send(
                        "Timeout",
                        body=f"{_user_line(after)} · until {until}",
                        kind="ban",
                    ),
                )
            else:
                await self._safe(
                    "log_timeout_clear",
                    self.logs.send(
                        "Timeout Cleared",
                        body=_user_line(after),
                        kind="unban",
                    ),
                )

    # ── Messages ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_message_edit(
        self, before: discord.Message, after: discord.Message
    ) -> None:
        if before.guild is None or before.author.bot:
            return
        if before.content == after.content:
            return
        await self._safe(
            "log_message_edit",
            self.logs.send(
                "Edit",
                body=(
                    f"{_user_line(before.author)} · {_channel_line(before.channel)} · "
                    f"[jump]({after.jump_url})\n"
                    f"`{(before.content or '')[:120]}` → `{(after.content or '')[:120]}`"
                ),
                kind="edit",
            ),
        )

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.guild is None:
            return
        if message.author and message.author.bot:
            return
        author = (
            _user_line(message.author)
            if message.author
            else f"`{message.author_id}`"
            if hasattr(message, "author_id")
            else "Unknown"
        )
        content = (message.content or "").replace("\n", " ").strip()
        if message.attachments:
            content = (
                f"{content} ".strip()
                + " "
                + " ".join(f"[file]({item.url})" for item in message.attachments)
            ).strip()
        await self._safe(
            "log_message_delete",
            self.logs.send(
                "Delete",
                body=(
                    f"{author} · {_channel_line(message.channel)}"
                    + (f" · `{content[:200]}`" if content else "")
                ),
                kind="delete",
            ),
        )

    @commands.Cog.listener()
    async def on_bulk_message_delete(self, messages: list[discord.Message]) -> None:
        if not messages:
            return
        channel = messages[0].channel
        guild = messages[0].guild
        if guild is None:
            return
        await self._safe(
            "log_bulk_delete",
            self.logs.send(
                "Bulk Delete",
                body=f"{_channel_line(channel)} · {len(messages)} messages",
                kind="delete",
            ),
        )

    # ── Channels ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await self._safe(
            "log_channel_create",
            self.logs.send(
                "Channel Create",
                body=f"{channel.mention} (`{channel.id}`) · {channel.type}",
                kind="channel",
            ),
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._safe(
            "log_channel_delete",
            self.logs.send(
                "Channel Delete",
                body=f"`#{channel.name}` (`{channel.id}`) · {channel.type}",
                kind="channel",
            ),
        )

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        changes: list[tuple[str, str]] = []
        if before.name != after.name:
            changes.append(("Name", f"`{before.name}` → `{after.name}`"))
        if isinstance(before, discord.TextChannel) and isinstance(
            after, discord.TextChannel
        ):
            if before.topic != after.topic:
                changes.append(
                    (
                        "Topic",
                        f"{before.topic or 'None'} → {after.topic or 'None'}",
                    )
                )
            if before.slowmode_delay != after.slowmode_delay:
                changes.append(
                    (
                        "Slowmode",
                        f"`{before.slowmode_delay}s` → `{after.slowmode_delay}s`",
                    )
                )
            if before.nsfw != after.nsfw:
                changes.append(("NSFW", f"`{before.nsfw}` → `{after.nsfw}`"))
        if before.category != after.category:
            changes.append(
                (
                    "Category",
                    f"`{getattr(before.category, 'name', None)}` → "
                    f"`{getattr(after.category, 'name', None)}`",
                )
            )
        if not changes:
            return
        detail = " · ".join(f"{name} {value}" for name, value in changes)
        await self._safe(
            "log_channel_update",
            self.logs.send(
                "Channel Update",
                body=f"{after.mention} · {detail}",
                kind="channel",
            ),
        )

    # ── Roles ───────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        await self._safe(
            "log_role_create",
            self.logs.send(
                "Role Create",
                body=f"{role.mention} (`{role.id}`)",
                kind="role",
            ),
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await self._safe(
            "log_role_delete",
            self.logs.send(
                "Role Delete",
                body=f"`@{role.name}` (`{role.id}`)",
                kind="role",
            ),
        )

    @commands.Cog.listener()
    async def on_guild_role_update(
        self, before: discord.Role, after: discord.Role
    ) -> None:
        changes: list[tuple[str, str]] = []
        if before.name != after.name:
            changes.append(("Name", f"`{before.name}` → `{after.name}`"))
        if before.color != after.color:
            changes.append(("Color", f"`{before.color}` → `{after.color}`"))
        if before.permissions != after.permissions:
            changes.append(("Permissions", "Updated"))
        if before.hoist != after.hoist:
            changes.append(("Hoist", f"`{before.hoist}` → `{after.hoist}`"))
        if before.mentionable != after.mentionable:
            changes.append(
                ("Mentionable", f"`{before.mentionable}` → `{after.mentionable}`")
            )
        if not changes:
            return
        detail = " · ".join(f"{name} {value}" for name, value in changes)
        await self._safe(
            "log_role_update",
            self.logs.send(
                "Role Update",
                body=f"{after.mention} · {detail}",
                kind="role",
            ),
        )

    # ── Invites / voice ─────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        inviter = invite.inviter
        await self._safe(
            "log_invite_create",
            self.logs.send(
                "Invite Create",
                body=(
                    f"`{invite.code}` · "
                    f"{invite.channel.mention if invite.channel else 'unknown'} · "
                    f"{_user_line(inviter) if inviter else 'unknown'}"
                ),
                kind="invite",
            ),
        )

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        await self._safe(
            "log_invite_delete",
            self.logs.send(
                "Invite Delete",
                body=(
                    f"`{invite.code}` · "
                    f"{invite.channel.mention if invite.channel else 'unknown'}"
                ),
                kind="invite",
            ),
        )

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if before.channel is None and after.channel is not None:
            title = "Voice Join"
            detail = after.channel.mention
        elif before.channel is not None and after.channel is None:
            title = "Voice Leave"
            detail = before.channel.mention
        elif (
            before.channel is not None
            and after.channel is not None
            and before.channel != after.channel
        ):
            title = "Voice Move"
            detail = f"{before.channel.mention} → {after.channel.mention}"
        else:
            return
        await self._safe(
            "log_voice",
            self.logs.send(
                title,
                body=f"{_user_line(member)} · {detail}",
                kind="voice",
            ),
        )


async def setup(client: commands.Bot) -> None:
    await client.add_cog(Logs(client))
