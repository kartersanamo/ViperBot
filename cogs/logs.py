from __future__ import annotations

import logging
from collections import Counter

import discord
from discord.ext import commands

from core.errors.logging import log_exception
from core.loggers import log_commands, log_tasks
from services.channel_log_service import ChannelLogService, DiscordLogHandler


def _avatar(user: discord.abc.User | None) -> str | None:
    if user is None:
        return None
    try:
        return user.display_avatar.url
    except Exception:
        return None


def _user_line(user: discord.abc.User | discord.Member) -> str:
    return f"{user.mention} · `{user}` · `{user.id}`"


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
                body=f"Logged in as **{user}**" if user else "Bot is ready.",
                fields=[
                    ("User ID", f"`{user.id}`" if user else "unknown"),
                    ("Guilds", str(len(self.client.guilds))),
                ],
                kind="bot",
                thumbnail_url=_avatar(user),
            ),
        )

    @commands.Cog.listener()
    async def on_disconnect(self) -> None:
        await self._safe(
            "log_disconnect",
            self.logs.send(
                "Gateway Disconnect",
                body="Lost connection to Discord. Reconnecting…",
                kind="warning",
            ),
        )

    @commands.Cog.listener()
    async def on_resumed(self) -> None:
        await self._safe(
            "log_resume",
            self.logs.send(
                "Gateway Resumed",
                body="Connection to Discord restored.",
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
                channel_line = (
                    f"{channel.mention} (`{channel.id}`)"
                    if channel and hasattr(channel, "mention")
                    else str(getattr(channel, "id", "unknown"))
                )
                log_commands.info(
                    f"{interaction.user} ({interaction.user.id}) ran {name} "
                    f"in {channel} ({getattr(channel, 'id', None)})"
                )
                await self.logs.send(
                    "Command Used",
                    fields=[
                        ("User", _user_line(interaction.user)),
                        ("Command", f"`{name}`"),
                        ("Channel", channel_line),
                    ],
                    kind="command",
                    thumbnail_url=_avatar(interaction.user),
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
        created = discord.utils.format_dt(member.created_at, "F")
        await self._safe(
            "log_member_join",
            self.logs.send(
                "Member Joined",
                fields=[
                    ("Member", _user_line(member)),
                    ("Account created", created),
                    ("Member count", str(member.guild.member_count)),
                ],
                kind="join",
                thumbnail_url=_avatar(member),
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
            discord.utils.format_dt(member.joined_at, "F")
            if member.joined_at
            else "Unknown"
        )
        roles = ", ".join(
            role.mention for role in member.roles if role != member.guild.default_role
        ) or "None"
        await self._safe(
            "log_member_leave",
            self.logs.send(
                "Member Left",
                fields=[
                    ("Member", _user_line(member)),
                    ("Joined", joined),
                    ("Roles", roles),
                    ("Member count", str(member.guild.member_count)),
                ],
                kind="leave",
                thumbnail_url=_avatar(member),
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
                "Member Banned",
                fields=[
                    ("Member", _user_line(user)),
                    ("Moderator", moderator),
                    ("Reason", reason),
                ],
                kind="ban",
                thumbnail_url=_avatar(user),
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
                "Member Unbanned",
                fields=[
                    ("Member", _user_line(user)),
                    ("Moderator", moderator),
                ],
                kind="unban",
                thumbnail_url=_avatar(user),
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
                    "Nickname Changed",
                    fields=[
                        ("Member", _user_line(after)),
                        ("Before", before.nick or before.name),
                        ("After", after.nick or after.name),
                    ],
                    kind="update",
                    thumbnail_url=_avatar(after),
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
            fields = [("Member", _user_line(after))]
            if added:
                fields.append(("Added", ", ".join(added)))
            if removed:
                fields.append(("Removed", ", ".join(removed)))
            if len(fields) > 1:
                await self._safe(
                    "log_roles",
                    self.logs.send(
                        "Roles Updated",
                        fields=fields,
                        kind="role",
                        thumbnail_url=_avatar(after),
                    ),
                )

        if before.timed_out_until != after.timed_out_until:
            if after.timed_out_until is not None:
                until = discord.utils.format_dt(after.timed_out_until, "F")
                await self._safe(
                    "log_timeout",
                    self.logs.send(
                        "Member Timed Out",
                        fields=[
                            ("Member", _user_line(after)),
                            ("Until", until),
                        ],
                        kind="ban",
                        thumbnail_url=_avatar(after),
                    ),
                )
            else:
                await self._safe(
                    "log_timeout_clear",
                    self.logs.send(
                        "Timeout Removed",
                        fields=[("Member", _user_line(after))],
                        kind="unban",
                        thumbnail_url=_avatar(after),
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
                "Message Edited",
                fields=[
                    ("Author", _user_line(before.author)),
                    ("Channel", f"{before.channel.mention} (`{before.channel.id}`)"),
                    ("Before", before.content or ""),
                    ("After", after.content or ""),
                    ("Jump", f"[Open message]({after.jump_url})"),
                ],
                kind="edit",
                thumbnail_url=_avatar(before.author),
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
        content = message.content or ""
        if message.attachments:
            content += ("\n" if content else "") + "\n".join(
                f"[Attachment]({item.url})" for item in message.attachments
            )
        await self._safe(
            "log_message_delete",
            self.logs.send(
                "Message Deleted",
                fields=[
                    ("Author", author),
                    ("Channel", f"{message.channel.mention} (`{message.channel.id}`)"),
                    ("Content", content or ""),
                ],
                kind="delete",
                thumbnail_url=_avatar(message.author),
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
                "Messages Bulk Deleted",
                fields=[
                    ("Channel", f"{channel.mention} (`{channel.id}`)"),
                    ("Count", str(len(messages))),
                ],
                kind="delete",
            ),
        )

    # ── Channels ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await self._safe(
            "log_channel_create",
            self.logs.send(
                "Channel Created",
                fields=[
                    ("Channel", f"{channel.mention} (`{channel.id}`)"),
                    ("Type", str(channel.type)),
                ],
                kind="channel",
            ),
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._safe(
            "log_channel_delete",
            self.logs.send(
                "Channel Deleted",
                fields=[
                    ("Channel", f"`#{channel.name}` (`{channel.id}`)"),
                    ("Type", str(channel.type)),
                ],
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
        await self._safe(
            "log_channel_update",
            self.logs.send(
                "Channel Updated",
                fields=[
                    ("Channel", f"{after.mention} (`{after.id}`)"),
                    *changes,
                ],
                kind="channel",
            ),
        )

    # ── Roles ───────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        await self._safe(
            "log_role_create",
            self.logs.send(
                "Role Created",
                fields=[
                    ("Role", f"{role.mention} (`{role.id}`)"),
                    ("Color", str(role.color)),
                ],
                kind="role",
            ),
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await self._safe(
            "log_role_delete",
            self.logs.send(
                "Role Deleted",
                fields=[
                    ("Role", f"`@{role.name}` (`{role.id}`)"),
                    ("Color", str(role.color)),
                ],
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
        await self._safe(
            "log_role_update",
            self.logs.send(
                "Role Updated",
                fields=[
                    ("Role", f"{after.mention} (`{after.id}`)"),
                    *changes,
                ],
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
                "Invite Created",
                fields=[
                    ("Code", f"`{invite.code}`"),
                    ("Channel", f"{invite.channel.mention}" if invite.channel else "Unknown"),
                    ("Inviter", _user_line(inviter) if inviter else "Unknown"),
                    ("Max uses", str(invite.max_uses or "Unlimited")),
                    ("Max age", f"{invite.max_age}s" if invite.max_age else "Never"),
                ],
                kind="invite",
                thumbnail_url=_avatar(inviter),
            ),
        )

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        await self._safe(
            "log_invite_delete",
            self.logs.send(
                "Invite Deleted",
                fields=[
                    ("Code", f"`{invite.code}`"),
                    ("Channel", f"{invite.channel.mention}" if invite.channel else "Unknown"),
                ],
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
            title = "Voice Joined"
            detail = f"Joined {after.channel.mention}"
        elif before.channel is not None and after.channel is None:
            title = "Voice Left"
            detail = f"Left {before.channel.mention}"
        elif (
            before.channel is not None
            and after.channel is not None
            and before.channel != after.channel
        ):
            title = "Voice Moved"
            detail = f"{before.channel.mention} → {after.channel.mention}"
        else:
            return
        await self._safe(
            "log_voice",
            self.logs.send(
                title,
                fields=[
                    ("Member", _user_line(member)),
                    ("Detail", detail),
                ],
                kind="voice",
                thumbnail_url=_avatar(member),
            ),
        )


async def setup(client: commands.Bot) -> None:
    await client.add_cog(Logs(client))
