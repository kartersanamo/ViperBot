import discord

from core.errors.logging import log_exception
from core.loggers import log_commands


class ManageTicketsSupport:
    @staticmethod
    async def noop_refresh(_interaction: discord.Interaction) -> None:
        """Placeholder when no public ticket panel refresh is configured."""

    @staticmethod
    async def update_msg(interaction: discord.Interaction) -> None:
        """Refresh the public Tickets panel after config edits."""
        from ui.views.tickets_panel_view import refresh_live_tickets_panel

        try:
            note = await refresh_live_tickets_panel(interaction.client)
            if note is not None:
                log_commands.info("Tickets panel refresh skipped: %s", note)
        except Exception as exc:
            log_exception(
                log_commands,
                exc,
                bot_name="Viper",
                interaction=interaction,
                component="manage_tickets_panel_refresh",
            )
