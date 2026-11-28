from discord.ext import commands

from core.config import ConfigManager
from services.embed_service import EmbedService
from services.permission_service import PermissionService


class BotApp:
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.settings = ConfigManager.all()
        self.permissions = PermissionService()
        self.embeds = EmbedService()

    @classmethod
    def from_bot(cls, bot: commands.Bot) -> "BotApp":
        return cls(bot)
