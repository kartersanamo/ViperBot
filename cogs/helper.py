from discord.ext import commands
import discord
import os
import typing

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks
from services.permission_service import is_staff


class Helper(commands.Cog):
    def __init__(self, client: commands.Bot):
        self.client = client
        self._cd = commands.CooldownMapping.from_cooldown(
            1, 180.0, commands.BucketType.member
        )

    def get_ratelimit(self, message: discord.Message) -> typing.Optional[float]:
        bucket = self._cd.get_bucket(message)
        return bucket.update_rate_limit()

    def _match_response(self, content: str) -> dict | None:
        words = content.lower().split(" ")
        for keyword, response in ConfigManager.get("HELPER_RESPONSES", {}).items():
            if keyword in words:
                return response
        return None

    def _logo_file(self) -> discord.File | None:
        logo_path = ConfigManager.get("LOGO")
        if logo_path and os.path.isfile(logo_path):
            return discord.File(logo_path, filename=os.path.basename(logo_path))
        return None

    def _build_view(
        self, response: dict, logo: discord.File | None
    ) -> discord.ui.LayoutView:
        title = response["title"]
        body = response.get("body")
        value = response.get("value")
        url = response.get("url")
        button_label = response.get("button_label")
        accent = discord.Color.from_str(ConfigManager.get("EMBED_COLOR"))

        text_parts = [f"# {title}"]
        if value:
            text_parts.append(f"`{value}`")
        if body:
            text_parts.append(f"-# {body}")

        children: list = []
        heading = discord.ui.TextDisplay("\n".join(text_parts))

        if logo is not None:
            children.append(
                discord.ui.Section(
                    heading,
                    accessory=discord.ui.Thumbnail(
                        f"attachment://{logo.filename}",
                        description="Viper",
                    ),
                )
            )
        else:
            children.append(heading)

        if url and button_label:
            children.append(
                discord.ui.Separator(
                    visible=True,
                    spacing=discord.SeparatorSpacing.small,
                )
            )
            children.append(
                discord.ui.ActionRow(
                    discord.ui.Button(
                        style=discord.ButtonStyle.link,
                        label=button_label,
                        url=url,
                    )
                )
            )

        view = discord.ui.LayoutView(timeout=None)
        view.add_item(discord.ui.Container(*children, accent_colour=accent))
        return view


    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.bot or message.guild is None:
            return
        if await is_staff(message.author, message.guild):
            return

        helper_channels = ConfigManager.get("HELPER_CHANNELS") or []
        if helper_channels and message.channel.id not in helper_channels:
            return

        try:
            response = self._match_response(message.content)
            if not response:
                return

            ratelimit = self.get_ratelimit(message)
            if ratelimit:
                log_tasks.info(
                    f"Cannot send helper message {response.get('title')} as "
                    f"{message.author} ({message.author.id}) in {message.channel} "
                    f"({message.channel.id}) is on cooldown"
                )
                return

            logo = self._logo_file()
            view = self._build_view(response, logo)
            kwargs: dict = {"view": view}
            if logo is not None:
                kwargs["file"] = logo

            await message.reply(**kwargs)
            log_tasks.info(
                f"Helper message {response.get('title')} replied to {message.author} "
                f"({message.author.id}) in {message.channel} ({message.channel.id})"
            )
        except Exception as e:
            log_exception(
                log_tasks,
                e,
                bot_name="Viper",
                component="helper_on_message",
                extra={
                    "user_id": message.author.id,
                    "channel_id": message.channel.id,
                    "guild_id": message.guild.id if message.guild else None,
                },
            )


async def setup(client: commands.Bot) -> None:
    await client.add_cog(Helper(client))
