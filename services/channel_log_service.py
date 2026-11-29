from __future__ import annotations

import asyncio
import logging
from typing import Any

import discord
from discord import ui

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks


def _accent(color: discord.Color | None = None) -> discord.Color:
    if color is not None:
        return color
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


def _truncate(text: str | None, limit: int = 900) -> str:
    if not text:
        return "-# *(empty)*"
    text = text.replace("```", "`\u200b``")
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


class ChannelLogService:
    """Posts Components V2 log cards to the configured logs channel."""

    COLORS = {
        "join": discord.Color.green(),
        "leave": discord.Color.orange(),
        "ban": discord.Color.red(),
        "unban": discord.Color.dark_green(),
        "edit": discord.Color.blurple(),
        "delete": discord.Color.dark_orange(),
        "update": discord.Color.gold(),
        "voice": discord.Color.teal(),
        "channel": discord.Color.dark_blue(),
        "role": discord.Color.purple(),
        "invite": discord.Color.dark_teal(),
        "bot": discord.Color.from_str("0x2ECC71"),
        "command": discord.Color.blurple(),
        "error": discord.Color.red(),
        "warning": discord.Color.gold(),
        "info": discord.Color.light_grey(),
    }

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
        title: str,
        *,
        body: str | None = None,
        fields: list[tuple[str, str]] | None = None,
        kind: str = "info",
        thumbnail_url: str | None = None,
    ) -> None:
        self._queue.put_nowait(
            {
                "title": title,
                "body": body,
                "fields": fields or [],
                "kind": kind,
                "thumbnail_url": thumbnail_url,
            }
        )

    async def send(
        self,
        title: str,
        *,
        body: str | None = None,
        fields: list[tuple[str, str]] | None = None,
        kind: str = "info",
        thumbnail_url: str | None = None,
    ) -> None:
        self.enqueue(
            title,
            body=body,
            fields=fields,
            kind=kind,
            thumbnail_url=thumbnail_url,
        )

    def build_view(
        self,
        title: str,
        *,
        body: str | None = None,
        fields: list[tuple[str, str]] | None = None,
        kind: str = "info",
        thumbnail_url: str | None = None,
    ) -> ui.LayoutView:
        color = self.COLORS.get(kind, _accent())
        heading = f"# {title}"
        if body:
            heading = f"{heading}\n{body}"

        children: list = []
        if thumbnail_url:
            children.append(
                ui.Section(
                    ui.TextDisplay(heading),
                    accessory=ui.Thumbnail(thumbnail_url, description="Log"),
                )
            )
        else:
            children.append(ui.TextDisplay(heading))

        if fields:
            children.append(
                ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
            )
            blocks = [f"**{name}**\n{_truncate(value)}" for name, value in fields[:12]]
            children.append(ui.TextDisplay("\n\n".join(blocks)))

        children.append(
            ui.Separator(visible=True, spacing=discord.SeparatorSpacing.small)
        )
        children.append(
            ui.TextDisplay(
                f"-# <t:{int(discord.utils.utcnow().timestamp())}:f> · Viper Logs"
            )
        )

        view = ui.LayoutView(timeout=None)
        view.add_item(ui.Container(*children, accent_colour=color))
        return view

    async def _run_worker(self) -> None:
        while True:
            item = await self._queue.get()
            try:
                await self._post(item)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # Avoid recursive Discord log mirroring on post failures.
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
        view = self.build_view(
            item["title"],
            body=item.get("body"),
            fields=item.get("fields"),
            kind=item.get("kind", "info"),
            thumbnail_url=item.get("thumbnail_url"),
        )
        self._posting = True
        try:
            await channel.send(view=view)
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
            kind = "error" if record.levelno >= logging.ERROR else "warning"
            self.service.enqueue(
                f"Bot {record.levelname.title()}",
                body=f"`{record.name}`",
                fields=[("Message", message)],
                kind=kind,
            )
        except Exception:
            self.handleError(record)
