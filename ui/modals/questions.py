import random

import discord

from core.config import ConfigManager
from core.database import DatabasePool
from core.decorators import TaskDecorator
from core.errors.exceptions import UI_CALLBACK_ERRORS
from core.loggers import log_tasks
from services.evidence_link_service import resend_evidence_links
from services.ticket_access_service import TicketAccessService


class Questions(discord.ui.Modal):
    def __init__(self, ticket_type: str, ticket_info) -> None:
        self.ticket_type = ticket_type
        self.ticket_info = ticket_info
        self.ticket_type = self.ticket_type[:45] if len(self.ticket_type) > 45 else self.ticket_type
        super().__init__(
            title=self.ticket_type,
            timeout=None,
            custom_id=str(random.randint(0, 50000000000)),
        )
        self.tickets = ConfigManager.tickets()
        self._modal_field_headings: list = []
        self.add_items()

    def add_items(self):
        try:
            for question in self.ticket_info["Questions"]:
                style = discord.TextStyle.short if question["Length"] == "Short" else discord.TextStyle.long
                q_label = question["Label"]
                input_field = discord.ui.TextInput(
                    label=q_label,
                    placeholder=question["Placeholder"],
                    style=style,
                    custom_id=str(random.randint(0, 50000)),
                )
                self.add_item(input_field)
                self._modal_field_headings.append(q_label)

        except (KeyError, TypeError, ValueError) as e:
            log_tasks.error("Failed to add items to the Questions modal %s", e)

    @TaskDecorator.task("Get Previous Ticket", False)
    async def get_previous_ticket_text(self, owner_id: int) -> str | None:
        rows = DatabasePool.execute(
            "SELECT name, number, reason, transcript, closed_at, closed_by_id, privated FROM viper_tickets "
            "WHERE owner_id = %s AND is_active = 0 ORDER BY closed_at DESC LIMIT 1",
            (owner_id,),
        )
        if not rows:
            return None
        row = rows[0]
        if row["privated"]:
            return (
                f"{row['name']}#{row['number']}\n"
                f"Closed by <@{row['closed_by_id']}> on <t:{row['closed_at']}:f> "
                f"(<t:{row['closed_at']}:R>)\n"
                f"Reason: Privated Ticket"
            )
        return (
            f"{row['name']}#{row['number']}\n"
            f"Closed by <@{row['closed_by_id']}> on <t:{row['closed_at']}:f> "
            f"(<t:{row['closed_at']}:R>)\n"
            f"Reason: {row['reason']}\n"
            f"[Ticket Transcript]({row['transcript']})"
        )

    def _format_answer(self, heading: str, value: str) -> str:
        if heading in (
            "What is your in game name?",
            "What is your in-game name?",
            "What is the offending player's IGN?",
            "Tebex transaction ID (Found in your email)",
            "Transaction ID",
        ):
            return f"`{value}`"
        return value

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            await interaction.response.defer()

            guild = interaction.guild
            channel = interaction.channel
            message = interaction.message
            user = interaction.user
            if (
                guild is None
                or not isinstance(channel, discord.TextChannel)
                or not isinstance(user, discord.Member)
                or message is None
            ):
                return

            ticket_type_name = (
                self.ticket_type.split(" (", 1)[-1].rstrip(")")
                if " (" in self.ticket_type
                else self.ticket_type
            )
            roles = await TicketAccessService.mention_strings_for_ticket_open(
                guild,
                ticket_type_name,
                self.ticket_info,
            )
            tags: discord.Message | None = None
            if roles:
                tags = await channel.send(" ".join(roles))

            answers: list[tuple[str, str]] = []
            for heading, item in zip(self._modal_field_headings, self.children):
                if not isinstance(item, discord.ui.TextInput):
                    continue
                answers.append((heading, self._format_answer(heading, item.value or "")))

            previous_ticket_text = await self.get_previous_ticket_text(owner_id=interaction.user.id)

            from ui.views.ticket_welcome_view import TicketWelcomeView

            view = TicketWelcomeView(
                user=user,
                ticket_type=self.ticket_type,
                ticket_info=self.ticket_info,
                answers=answers,
                previous_ticket_text=previous_ticket_text,
                include_logo_thumbnail=any(
                    attachment.filename.lower().startswith("logo")
                    for attachment in message.attachments
                )
                or bool(ConfigManager.get("LOGO")),
            )
            await message.edit(view=view)

            perms = channel.overwrites_for(user)
            perms.send_messages = perms.view_channel = True
            await channel.set_permissions(user, overwrite=perms)
            if tags is not None:
                await tags.delete()

            for heading, item in zip(self._modal_field_headings, self.children):
                if not isinstance(item, discord.ui.TextInput):
                    continue
                await resend_evidence_links(channel, heading, item.value or "")

            log_tasks.info(
                "%s (%s) updated the ticket welcome card with answers in #%s (%s)",
                interaction.user,
                interaction.user.id,
                channel,
                channel.id,
            )

        except UI_CALLBACK_ERRORS as e:
            log_tasks.error(
                "%s (%s) failed to add question answers into embed %s",
                interaction.user,
                interaction.user.id,
                e,
            )
