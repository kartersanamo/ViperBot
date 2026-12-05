from __future__ import annotations

from typing import Literal

import discord
from discord import app_commands, ui
from discord.ext import commands

from core.config import ConfigManager
from core.errors.logging import log_exception
from core.loggers import log_tasks
from services.permission_service import is_staff
from ui.views.information_panel import InformationPanelView, send_information_panel
from ui.views.rules_editor import RulesDraft, RulesEditorView
from ui.views.sync_buttons_view import SyncButtons
from ui.views.tickets_panel_view import TicketsPanelView, send_tickets_panel


def _accent() -> discord.Color:
    try:
        return discord.Color.from_str(ConfigManager.get("EMBED_COLOR", "0x2ECC71"))
    except (TypeError, ValueError):
        return discord.Color.green()


def build_sync_embed() -> discord.Embed:
    embed = discord.Embed(
        title="Account Verification",
        color=_accent(),
        description=(
            "In order to receive support from our staff team, you will need to verify yourself first. "
            "This is a quick process - do not be worried.\n"
            "\n"
            "**Steps**\n"
            "> **1)** Connect to **`play.vipermc.com`**\n"
            "> **2)** Type **`/sync`** in one of our lobbies\n"
            "> **3)** Copy the code, return to Discord, and click the green **Sync Account** button\n"
            "> **4)** Enter your sync code in the pop-up, press submit, and you're done!\n"
            "\n"
            "*Wish to unlink your account? Press the red **Unsync Account** button.*"
        ),
    )
    embed.add_field(
        name="Can't join play.vipermc.com?",
        value=(
            "Connect to **`sync.vipermc.com`** instead, and you will get a code on the server screen, "
            "then come back here and click **Sync Account** below and enter the code."
        ),
        inline=False,
    )
    return embed


async def send_sync_panel(
    channel: discord.TextChannel | discord.Thread,
) -> discord.Message:
    return await channel.send(embed=build_sync_embed(), view=SyncButtons())


def _information_summary() -> str:
    data = ConfigManager.load("information")
    panel = data.get("panel", {})
    links = data.get("links") or []
    link_labels = ", ".join(
        str(link.get("label")) for link in links if link.get("label")
    ) or "None"
    role_count = sum(
        1 for opt in (data.get("roles", {}).get("options") or []) if opt.get("role_id")
    )
    return (
        f"**{panel.get('title', 'Welcome to Viper')}**\n"
        f"{panel.get('body', '')}\n\n"
        f"-# Buttons · How to Play, Roles, Rules\n"
        f"-# Links · {link_labels}\n"
        f"-# Roles configured · {role_count}"
    )


class SendConfirmView(ui.LayoutView):
    def __init__(
        self,
        *,
        owner_id: int,
        option: str,
        destination: discord.TextChannel | discord.Thread,
    ):
        super().__init__(timeout=180.0)
        self.owner_id = owner_id
        self.option = option
        self.destination = destination

        post = ui.Button(
            label=f"Post to #{destination.name}",
            style=discord.ButtonStyle.success,
            emoji="✅",
        )
        post.callback = self._post
        cancel = ui.Button(
            label="Cancel",
            style=discord.ButtonStyle.secondary,
            emoji="✖️",
        )
        cancel.callback = self._cancel

        if option == "Information":
            summary = _information_summary()
        elif option == "Sync":
            summary = (
                "**Account Verification** panel with Sync / Unsync buttons.\n"
                "Players link their Discord to their Minecraft IGN via `/sync` in-game."
            )
        elif option == "Tickets":
            summary = (
                "**Viper Support** panel with Open buttons for General / HCF / KitMap / Store.\n"
                "Includes the tickets banner in the same message."
            )
        else:
            summary = f"Unknown option `{option}`."

        self.add_item(
            ui.Container(
                ui.TextDisplay(
                    f"# Send {option}\n"
                    f"Posts the hub into {destination.mention}."
                ),
                ui.Separator(
                    visible=True,
                    spacing=discord.SeparatorSpacing.small,
                ),
                ui.TextDisplay(summary),
                ui.Separator(
                    visible=True,
                    spacing=discord.SeparatorSpacing.small,
                ),
                ui.ActionRow(post, cancel),
                accent_colour=_accent(),
            )
        )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await interaction.response.send_message(
            "`❌` Only the staff member who ran the command can use this.",
            ephemeral=True,
        )
        return False

    async def _post(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        try:
            if self.option == "Information":
                message = await send_information_panel(self.destination)
            elif self.option == "Sync":
                message = await send_sync_panel(self.destination)
            elif self.option == "Tickets":
                message = await send_tickets_panel(self.destination)
            else:
                await interaction.followup.send(
                    f"`❌` Unknown option `{self.option}`.",
                    ephemeral=True,
                )
                return
        except discord.Forbidden as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                interaction=interaction,
                component="send_message_post",
                extra={"option": self.option, "channel_id": self.destination.id},
            )
            await interaction.followup.send(
                f"`❌` Missing permission to post in {self.destination.mention}.",
                ephemeral=True,
            )
            return
        except Exception as exc:
            log_exception(
                log_tasks,
                exc,
                bot_name="Viper",
                interaction=interaction,
                component="send_message_post",
                extra={"option": self.option, "channel_id": self.destination.id},
            )
            await interaction.followup.send(
                "`❌` Failed to send that panel. Check the logs.",
                ephemeral=True,
            )
            return

        self.stop()
        log_tasks.info(
            f"{interaction.user} ({interaction.user.id}) sent '{self.option}' "
            f"to {self.destination} ({self.destination.id}) message={message.id}"
        )
        closed = ui.LayoutView(timeout=None)
        closed.add_item(
            ui.Container(
                ui.TextDisplay(
                    f"# Posted\n"
                    f"`✅` **{self.option}** is live in {self.destination.mention}.\n"
                    f"{message.jump_url}"
                ),
                accent_colour=_accent(),
            )
        )
        await interaction.edit_original_response(view=closed)

    async def _cancel(self, interaction: discord.Interaction) -> None:
        self.stop()
        closed = ui.LayoutView(timeout=None)
        closed.add_item(
            ui.Container(
                ui.TextDisplay("# Cancelled\nNo message was posted."),
                accent_colour=_accent(),
            )
        )
        await interaction.response.edit_message(view=closed)


class SendMessage(commands.Cog):
    def __init__(self, client: commands.Bot):
        self.client = client

    @app_commands.command(
        name="send-message",
        description="Post a Viper panel into a channel",
    )
    @app_commands.describe(
        option="Which panel to post",
        channel="Channel to post in (defaults to this channel)",
    )
    @app_commands.guild_only()
    async def send_message(
        self,
        interaction: discord.Interaction,
        option: Literal["Information", "Rules", "Sync", "Tickets"],
        channel: discord.TextChannel | None = None,
    ):
        if interaction.guild is None:
            await interaction.response.send_message(
                "`❌` Use this command in a server.",
                ephemeral=True,
            )
            return

        if not await is_staff(interaction.user, interaction.guild):
            await interaction.response.send_message(
                "`❌` Staff only.",
                ephemeral=True,
            )
            return

        destination = channel or interaction.channel
        if destination is None or not isinstance(
            destination, (discord.TextChannel, discord.Thread)
        ):
            await interaction.response.send_message(
                "`❌` Pick a text channel to post in.",
                ephemeral=True,
            )
            return

        me = interaction.guild.me
        if me is not None:
            perms = destination.permissions_for(me)
            if not perms.send_messages or not perms.view_channel:
                await interaction.response.send_message(
                    f"`❌` I can't post in {destination.mention}.",
                    ephemeral=True,
                )
                return

        if option == "Rules":
            view = RulesEditorView(
                owner_id=interaction.user.id,
                destination=destination,
                draft=RulesDraft.from_config(),
            )
            await interaction.response.send_message(view=view, ephemeral=True)
            return

        view = SendConfirmView(
            owner_id=interaction.user.id,
            option=option,
            destination=destination,
        )
        await interaction.response.send_message(view=view, ephemeral=True)


async def setup(client: commands.Bot) -> None:
    ConfigManager._extra_files.pop("information", None)
    ConfigManager._extra_files.pop("rules", None)
    client.add_view(InformationPanelView())
    client.add_view(SyncButtons())
    client.add_view(TicketsPanelView())
    from ui.views.confirm_buttons_view import ConfirmButtons

    client.add_view(ConfirmButtons())
    await client.add_cog(SendMessage(client))
