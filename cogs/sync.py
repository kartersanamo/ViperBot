from discord.ext import commands


class Sync(commands.Cog):
    def __init__(self, client: commands.Bot):
        self.client = client


async def setup(client: commands.Bot) -> None:
    await client.add_cog(Sync(client))
