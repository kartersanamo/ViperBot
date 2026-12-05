from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import discord

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks

CATEGORY_COLORS: dict[str, int] = {
    "Member": 0x57F287,
    "Message": 0x5865F2,
    "Channel": 0x9B59B6,
    "Role": 0x9B59B6,
    "Voice": 0x1ABC9C,
    "Moderation": 0xE67E22,
    "Security": 0xED4245,
    "Invite": 0x1ABC9C,
    "Command": 0x95A5A6,
    "Bot": 0x2ECC71,
    "Warning": 0x2ECC71,
    "Error": 0xED4245,
}

INLINE_FIELDS = ("Actor", "Target", "Channel", "Member", "Author", "Moderator")


def new_event_id() -> str:
    return str(uuid.uuid4())


def truncate(text: str | None, limit: int = 1000) -> str:
    if not text:
        return "-"
    text = str(text)
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def format_user(user: discord.abc.User | None) -> str:
    if user is None:
        return "-"
    return f"{user.mention} (`{user.id}`)"


def format_channel(
    channel: discord.abc.GuildChannel | discord.Thread | discord.abc.Messageable | None,
) -> str:
    if channel is None:
        return "-"
    mention = getattr(channel, "mention", None)
    channel_id = getattr(channel, "id", None)
    if mention and channel_id:
        return f"{mention} (`{channel_id}`)"
    name = getattr(channel, "name", None)
    if name and channel_id:
        return f"`#{name}` (`{channel_id}`)"
    if channel_id:
        return f"`{channel_id}`"
    return "-"


class ChannelLogService:
    """Posts compact Management-style embeds to the configured logs channel."""

    def __init__(self, bot: discord.Client):
        self.bot = bot
        self._queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._worker: asyncio.Task | None = None
        self._posting = False
        self._handling_log = False

    def start(self) -> None:
        if self._worker is None or self._worker.done():
            self._worker = asyncio.create_task(
                self._run_worker(), name="viper-channel-logs"
            )

    def stop(self) -> None:
        if self._worker is not None and not self._worker.done():
            self._worker.cancel()

    def channel_id(self) -> int | None:
        value = ConfigManager.get("LOGS_CHANNEL_ID")
        if value in (None, "", 0, "0"):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None

    async def get_channel(self) -> discord.TextChannel | None:
        channel_id = self.channel_id()
        if channel_id is None:
            return None
        channel = self.bot.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(channel_id)
            except (discord.NotFound, discord.HTTPException) as exc:
                log_exception(
                    log_tasks,
                    exc,
                    bot_name="Viper",
                    component="channel_log_fetch",
                    extra={"channel_id": channel_id},
                )
                return None
        if isinstance(channel, discord.TextChannel):
            return channel
        return None

    def enqueue(
        self,
        category: str,
        action: str,
        *,
        fields: dict[str, str] | None = None,
        summary: str | None = None,
        jump_url: str | None = None,
        color: int | None = None,
    ) -> None:
        self._queue.put_nowait(
            {
                "category": category,
                "action": action,
                "fields": fields or {},
                "summary": summary,
                "jump_url": jump_url,
                "color": color,
                "event_id": new_event_id(),
            }
        )

    async def send(
        self,
        category: str,
        action: str,
        *,
        fields: dict[str, str] | None = None,
        summary: str | None = None,
        jump_url: str | None = None,
        color: int | None = None,
    ) -> None:
        self.enqueue(
            category,
            action,
            fields=fields,
            summary=summary,
            jump_url=jump_url,
            color=color,
        )

    def build_embed(
        self,
        category: str,
        action: str,
        *,
        fields: dict[str, str] | None = None,
        summary: str | None = None,
        jump_url: str | None = None,
        color: int | None = None,
        event_id: str | None = None,
    ) -> discord.Embed:
        fields = fields or {}
        event_id = event_id or new_event_id()
        embed_color = discord.Color(
            color if color is not None else CATEGORY_COLORS.get(category, 0x2ECC71)
        )
        embed = discord.Embed(
            title=f"{category} · {action}",
            description=truncate(summary, 500) if summary else None,
            color=embed_color,
            timestamp=datetime.now(timezone.utc),
        )

        for key in INLINE_FIELDS:
            if key in fields and fields[key]:
                embed.add_field(
                    name=key,
                    value=truncate(fields[key], 1024),
                    inline=True,
                )

        for key, value in fields.items():
            if key in INLINE_FIELDS or not value:
                continue
            embed.add_field(name=key, value=truncate(value, 1024), inline=False)

        if jump_url:
            embed.add_field(name="Link", value=f"[Jump]({jump_url})", inline=False)

        footer = ConfigManager.get("FOOTER") or "Viper Bot"
        embed.set_footer(text=f"Event ID: {event_id[:8]} · {footer}")

        if self.bot.user is not None:
            embed.set_author(
                name=self.bot.user.display_name,
                icon_url=self.bot.user.display_avatar.url,
            )
        return embed

    async def _run_worker(self) -> None:
        while True:
            item = await self._queue.get()
            try:
                await self._post(item)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._handling_log = True
                try:
                    log_exception(
                        log_tasks,
                        exc,
                        bot_name="Viper",
                        component="channel_log_worker",
                    )
                finally:
                    self._handling_log = False
            finally:
                self._queue.task_done()

    async def _post(self, item: dict[str, Any]) -> None:
        channel = await self.get_channel()
        if channel is None:
            return
        embed = self.build_embed(
            item["category"],
            item["action"],
            fields=item.get("fields"),
            summary=item.get("summary"),
            jump_url=item.get("jump_url"),
            color=item.get("color"),
            event_id=item.get("event_id"),
        )
        self._posting = True
        try:
            await channel.send(embed=embed)
        finally:
            self._posting = False


class DiscordLogHandler(logging.Handler):
    """Mirrors WARNING+ Python logs into the Discord logs channel."""

    def __init__(self, service: ChannelLogService):
        super().__init__(level=logging.WARNING)
        self.service = service

    def emit(self, record: logging.LogRecord) -> None:
        if (
            self.service._posting
            or self.service._handling_log
            or self.service.channel_id() is None
        ):
            return
        try:
            message = self.format(record)
            category = "Error" if record.levelno >= logging.ERROR else "Warning"
            self.service.enqueue(
                "Bot",
                record.levelname.title(),
                fields={
                    "Details": f"`{record.name}`\n{truncate(message, 800)}",
                },
                color=CATEGORY_COLORS.get(category),
            )
        except Exception:
            self.handleError(record)
