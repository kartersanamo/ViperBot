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

    def _match_response(self, content: str) -> tuple[str | None, str | None]:
        words = content.lower().split(" ")
        for keyword, response in ConfigManager.get("HELPER_RESPONSES", {}).items():
            if keyword in words:
                return response["Title"], response["Description"]
        return None, None

    def _build_embed(self, title: str, description: str) -> tuple[discord.Embed, discord.File | None]:
        embed = discord.Embed(
            title=title,
            description=description,
            color=discord.Color.from_str(ConfigManager.get("EMBED_COLOR")),
        )
        logo_path = ConfigManager.get("LOGO")
        logo_url = self.client.app.embeds.get_logo_url(logo_path)
        file = None
        if logo_url and logo_path and os.path.isfile(logo_path):
            embed.set_thumbnail(url=logo_url)
            embed.set_footer(text=ConfigManager.get("FOOTER"), icon_url=logo_url)
            file = discord.File(logo_path)
        else:
            embed.set_footer(text=ConfigManager.get("FOOTER"))
        return embed, file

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
            title, description = self._match_response(message.content)
            if not description:
                return

            ratelimit = self.get_ratelimit(message)
            if ratelimit:
                log_tasks.info(
                    f"Cannot send helper message {title} as {message.author} "
                    f"({message.author.id}) in {message.channel} ({message.channel.id}) "
                    f"is on cooldown"
                )
                return

            embed, file = self._build_embed(title, description)
            kwargs = {"embed": embed}
            if file is not None:
                kwargs["file"] = file
            await message.reply(**kwargs)
            log_tasks.info(
                f"Helper message {title} replied to {message.author} "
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
