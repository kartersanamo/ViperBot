import discord

from core.config import ConfigManager
from core.errors.exceptions import DISCORD_API_ERRORS
from services.embed_service import EmbedService

LOGO = "assets/Logo.png"


def _embed_color() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


class Paginator(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=None)
        self.data: list
        self.title: str
        self.sorted: str | None = None
        self.sep = 5
        self.current_page = 1
        self.category: discord.abc.GuildChannel | None = None
        self.count: bool = False

    async def send(self, interaction: discord.Interaction):
        try:
            await interaction.response.send_message(view=self, content="")
        except (discord.InteractionResponded, *DISCORD_API_ERRORS):
            await interaction.edit_original_response(view=self, content="")
        await self.update_message(interaction)

    def create_embed(self):
        embed = discord.Embed(title=self.title, description="", color=_embed_color())
        footer_text = self.get_footer_text()
        description = ""
        if self.data[0] == "No data found.":
            description = "No data found."
        elif self.count:
            for index, item in enumerate(self.get_current_page_data()):
                description += f"**{(self.sep * self.current_page) - (self.sep - (index + 1))}.** {item}\n"
        else:
            for item in self.get_current_page_data():
                description += f"{item}\n"
        embed.description = description
        if footer_text is not None:
            logo_url = EmbedService.get_logo_url(LOGO) if LOGO else None
            if logo_url is not None:
                embed.set_footer(icon_url=logo_url, text=footer_text)
        return embed

    async def update_message(self, interaction: discord.Interaction):
        self.update_buttons()
        await interaction.edit_original_response(embed=self.create_embed(), view=self)

    def update_buttons(self):
        if self.data[0] == "No data found.":
            return
        total_pages = int(len(self.data) / self.sep)
        total_pages += 1 if int(len(self.data)) % self.sep != 0 else 0
        is_first_page = self.current_page == 1
        is_last_page = self.current_page == total_pages
        self.first_page_button.disabled = is_first_page
        self.prev_button.disabled = is_first_page
        self.first_page_button.style = discord.ButtonStyle.gray if is_first_page else discord.ButtonStyle.red
        self.prev_button.style = discord.ButtonStyle.gray if is_first_page else discord.ButtonStyle.red
        self.next_button.disabled = is_last_page
        self.last_page_button.disabled = is_last_page
        self.last_page_button.style = discord.ButtonStyle.gray if is_last_page else discord.ButtonStyle.red
        self.next_button.style = discord.ButtonStyle.gray if is_last_page else discord.ButtonStyle.red

    def get_current_page_data(self):
        until_item = self.current_page * self.sep
        from_item = until_item - self.sep if self.current_page != 1 else 0
        return self.data[from_item:until_item]

    def get_footer_text(self):
        total_pages = int(len(self.data) / self.sep)
        total_pages += 1 if int(len(self.data)) % self.sep != 0 else 0
        footer_text: str = f"Page {self.current_page}/{total_pages} ({len(self.data)} total) | Viper Bot"
        footer_text += self.sorted if self.sorted else ""
        return footer_text

    async def handle_page_button(self, interaction: discord.Interaction, step: int):
        await interaction.response.defer()
        self.current_page += step
        await self.update_message(interaction)

    @discord.ui.button(label="|<", style=discord.ButtonStyle.gray, disabled=True, custom_id="lskip")
    async def first_page_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await self.handle_page_button(interaction, 1 - self.current_page)

    @discord.ui.button(label="<", style=discord.ButtonStyle.gray, disabled=True, custom_id="left")
    async def prev_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await self.handle_page_button(interaction, -1)

    @discord.ui.button(label=">", style=discord.ButtonStyle.gray, disabled=True, custom_id="right")
    async def next_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        await self.handle_page_button(interaction, 1)

    @discord.ui.button(label=">|", style=discord.ButtonStyle.gray, disabled=True, custom_id="rskip")
    async def last_page_button(self, interaction: discord.Interaction, _button: discord.ui.Button):
        total_pages = int(len(self.data) / self.sep)
        total_pages += 1 if int(len(self.data)) % self.sep != 0 else 0
        await self.handle_page_button(interaction, total_pages - self.current_page)
