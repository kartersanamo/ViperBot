from __future__ import annotations

import logging
from collections import Counter

import discord
from discord.ext import commands

from core.errors.logging import log_exception
from core.loggers import log_commands, log_tasks
from services.channel_log_service import (
    ChannelLogService,
    DiscordLogHandler,
    format_channel,
    format_user,
    truncate,
)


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
                "Bot",
                "Ready",
                fields={
                    "Details": (
                        f"{format_user(user)}\nGuilds: {len(self.client.guilds)}"
                        if user
                        else f"Guilds: {len(self.client.guilds)}"
                    ),
                },
            ),
        )

    @commands.Cog.listener()
    async def on_disconnect(self) -> None:
        await self._safe(
            "log_disconnect",
            self.logs.send(
                "Bot",
                "Disconnected",
                summary="Gateway lost — Discord will usually reconnect automatically.",
            ),
        )

    @commands.Cog.listener()
    async def on_resumed(self) -> None:
        await self._safe(
            "log_resume",
            self.logs.send("Bot", "Resumed", summary="Gateway connection restored."),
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
                    "Used",
                    fields={
                        "Actor": format_user(interaction.user),
                        "Channel": format_channel(channel),
                        "Details": f"`{name}`",
                    },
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
                "Member",
                "Joined",
                fields={
                    "Target": format_user(member),
                    "Details": (
                        f"Created: {discord.utils.format_dt(member.created_at, 'R')}\n"
                        f"Members: {member.guild.member_count}"
                    ),
                },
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
            else "—"
        )
        await self._safe(
            "log_member_leave",
            self.logs.send(
                "Member",
                "Left",
                fields={
                    "Target": format_user(member),
                    "Details": (
                        f"Joined: {joined}\nMembers: {member.guild.member_count}"
                    ),
                },
            ),
        )

    @commands.Cog.listener()
    async def on_member_ban(
        self, guild: discord.Guild, user: discord.User | discord.Member
    ) -> None:
        if not self._guild_ok(guild):
            return
        reason = "No reason provided"
        moderator = "—"
        try:
            async for entry in guild.audit_logs(
                limit=5, action=discord.AuditLogAction.ban
            ):
                if entry.target and entry.target.id == user.id:
                    reason = entry.reason or "No reason provided"
                    moderator = format_user(entry.user)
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
                "Moderation",
                "Banned",
                fields={
                    "Target": format_user(user),
                    "Actor": moderator,
                    "Details": reason,
                },
            ),
        )

    @commands.Cog.listener()
    async def on_member_unban(self, guild: discord.Guild, user: discord.User) -> None:
        if not self._guild_ok(guild):
            return
        moderator = "—"
        try:
            async for entry in guild.audit_logs(
                limit=5, action=discord.AuditLogAction.unban
            ):
                if entry.target and entry.target.id == user.id:
                    moderator = format_user(entry.user)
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
                "Moderation",
                "Unbanned",
                fields={
                    "Target": format_user(user),
                    "Actor": moderator,
                },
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
                    "Member",
                    "Nickname Changed",
                    fields={
                        "Target": format_user(after),
                        "Details": (
                            f"Before: {before.nick or before.name}\n"
                            f"After: {after.nick or after.name}"
                        ),
                    },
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
            lines: list[str] = []
            if added:
                lines.append(f"Added: {', '.join(added)}")
            if removed:
                lines.append(f"Removed: {', '.join(removed)}")
            if lines:
                await self._safe(
                    "log_roles",
                    self.logs.send(
                        "Member",
                        "Roles Updated",
                        fields={
                            "Target": format_user(after),
                            "Details": "\n".join(lines),
                        },
                    ),
                )

        if before.timed_out_until != after.timed_out_until:
            if after.timed_out_until is not None:
                until = discord.utils.format_dt(after.timed_out_until, "F")
                await self._safe(
                    "log_timeout",
                    self.logs.send(
                        "Moderation",
                        "Timed Out",
                        fields={
                            "Target": format_user(after),
                            "Details": f"Until: {until}",
                        },
                    ),
                )
            else:
                await self._safe(
                    "log_timeout_clear",
                    self.logs.send(
                        "Moderation",
                        "Timeout Removed",
                        fields={"Target": format_user(after)},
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
                "Message",
                "Edited",
                fields={
                    "Target": format_user(before.author),
                    "Channel": format_channel(before.channel),
                    "Details": (
                        f"Before: {truncate(before.content, 400)}\n"
                        f"After: {truncate(after.content, 400)}"
                    ),
                },
                jump_url=after.jump_url,
            ),
        )

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message) -> None:
        if message.guild is None:
            return
        if message.author and message.author.bot:
            return
        content = message.content or ""
        if message.attachments:
            files = " ".join(f"[file]({item.url})" for item in message.attachments)
            content = f"{content}\n{files}".strip()
        await self._safe(
            "log_message_delete",
            self.logs.send(
                "Message",
                "Deleted",
                fields={
                    "Target": format_user(message.author),
                    "Channel": format_channel(message.channel),
                    "Details": truncate(content, 500),
                },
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
                "Message",
                "Bulk Deleted",
                fields={
                    "Channel": format_channel(channel),
                    "Details": f"Count: {len(messages)}",
                },
            ),
        )

    # ── Channels ────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await self._safe(
            "log_channel_create",
            self.logs.send(
                "Channel",
                "Created",
                fields={
                    "Channel": format_channel(channel),
                    "Details": f"Type: {channel.type}",
                },
            ),
        )

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._safe(
            "log_channel_delete",
            self.logs.send(
                "Channel",
                "Deleted",
                fields={
                    "Channel": f"`#{channel.name}` (`{channel.id}`)",
                    "Details": f"Type: {channel.type}",
                },
            ),
        )

    @commands.Cog.listener()
    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        lines: list[str] = []
        if before.name != after.name:
            lines.append(f"Before: {before.name}\nAfter: {after.name}")
            action = "Name Changed"
        else:
            action = "Updated"
            if isinstance(before, discord.TextChannel) and isinstance(
                after, discord.TextChannel
            ):
                if before.topic != after.topic:
                    lines.append(
                        f"Topic Before: {before.topic or '—'}\n"
                        f"Topic After: {after.topic or '—'}"
                    )
                if before.slowmode_delay != after.slowmode_delay:
                    lines.append(
                        f"Slowmode: `{before.slowmode_delay}s` → `{after.slowmode_delay}s`"
                    )
                if before.nsfw != after.nsfw:
                    lines.append(f"NSFW: `{before.nsfw}` → `{after.nsfw}`")
            if before.category != after.category:
                lines.append(
                    f"Category: `{getattr(before.category, 'name', None)}` → "
                    f"`{getattr(after.category, 'name', None)}`"
                )
        if not lines:
            return
        await self._safe(
            "log_channel_update",
            self.logs.send(
                "Channel",
                action,
                fields={
                    "Channel": format_channel(after),
                    "Details": "\n".join(lines),
                },
            ),
        )

    # ── Roles ───────────────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_guild_role_create(self, role: discord.Role) -> None:
        await self._safe(
            "log_role_create",
            self.logs.send(
                "Role",
                "Created",
                fields={"Details": f"{role.mention} (`{role.id}`)"},
            ),
        )

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role) -> None:
        await self._safe(
            "log_role_delete",
            self.logs.send(
                "Role",
                "Deleted",
                fields={"Details": f"`@{role.name}` (`{role.id}`)"},
            ),
        )

    @commands.Cog.listener()
    async def on_guild_role_update(
        self, before: discord.Role, after: discord.Role
    ) -> None:
        lines: list[str] = []
        action = "Updated"
        if before.name != after.name:
            action = "Name Changed"
            lines.append(f"Before: {before.name}\nAfter: {after.name}")
        if before.color != after.color:
            lines.append(f"Color: `{before.color}` → `{after.color}`")
        if before.permissions != after.permissions:
            lines.append("Permissions updated")
        if before.hoist != after.hoist:
            lines.append(f"Hoist: `{before.hoist}` → `{after.hoist}`")
        if before.mentionable != after.mentionable:
            lines.append(
                f"Mentionable: `{before.mentionable}` → `{after.mentionable}`"
            )
        if not lines:
            return
        await self._safe(
            "log_role_update",
            self.logs.send(
                "Role",
                action,
                fields={
                    "Details": f"{after.mention} (`{after.id}`)\n" + "\n".join(lines),
                },
            ),
        )

    # ── Invites / voice ─────────────────────────────────────────────

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        await self._safe(
            "log_invite_create",
            self.logs.send(
                "Invite",
                "Created",
                fields={
                    "Actor": format_user(invite.inviter),
                    "Channel": format_channel(invite.channel),
                    "Details": (
                        f"Code: `{invite.code}`\n"
                        f"Max uses: {invite.max_uses or 'Unlimited'}\n"
                        f"Max age: {f'{invite.max_age}s' if invite.max_age else 'Never'}"
                    ),
                },
            ),
        )

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        await self._safe(
            "log_invite_delete",
            self.logs.send(
                "Invite",
                "Deleted",
                fields={
                    "Channel": format_channel(invite.channel),
                    "Details": f"Code: `{invite.code}`",
                },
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
            action = "Joined"
            details = format_channel(after.channel)
        elif before.channel is not None and after.channel is None:
            action = "Left"
            details = format_channel(before.channel)
        elif (
            before.channel is not None
            and after.channel is not None
            and before.channel != after.channel
        ):
            action = "Moved"
            details = (
                f"Before: {format_channel(before.channel)}\n"
                f"After: {format_channel(after.channel)}"
            )
        else:
            return
        await self._safe(
            "log_voice",
            self.logs.send(
                "Voice",
                action,
                fields={
                    "Target": format_user(member),
                    "Details": details,
                },
            ),
        )


async def setup(client: commands.Bot) -> None:
    await client.add_cog(Logs(client))
