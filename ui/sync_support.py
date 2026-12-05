import discord

from core.loggers import log_tasks


def find_role_by_name(guild: discord.Guild, name: str) -> discord.Role | None:
    """Match a guild role by exact name, case-insensitive."""
    needle = (name or "").strip().casefold()
    if not needle:
        return None
    for role in guild.roles:
        if role.name.casefold() == needle:
            return role
    return None


def rank_from_payload(payload: dict) -> str | None:
    """Pull rank from a sync API success payload."""
    response = payload.get("response")
    if isinstance(response, dict):
        rank = response.get("rank")
        if isinstance(rank, str) and rank.strip():
            return rank.strip()
    rank = payload.get("rank")
    if isinstance(rank, str) and rank.strip():
        return rank.strip()
    return None


def username_from_payload(payload: dict) -> str | None:
    response = payload.get("response")
    if isinstance(response, dict):
        username = response.get("username")
        if isinstance(username, str) and username.strip():
            return username.strip()
    return None


async def refresh_verify_panel(interaction: discord.Interaction) -> None:
    """Restore sync buttons on the public verify embed (clear any leaked text)."""
    from ui.views.sync_buttons_view import SyncButtons

    message = interaction.message
    if message is None or interaction.client.user is None:
        return
    if message.author.id != interaction.client.user.id:
        return
    if message.flags.ephemeral:
        return
    try:
        edit_kwargs: dict = {"view": SyncButtons(), "content": None}
        if message.embeds:
            edit_kwargs["embed"] = message.embeds[0]
        await message.edit(**edit_kwargs)
    except discord.HTTPException as exc:
        log_tasks.debug(
            "Could not refresh verify panel on message %s: %s",
            message.id,
            exc,
        )


async def reply_ephemeral(
    interaction: discord.Interaction,
    *,
    content: str | None = None,
    embed: discord.Embed | None = None,
    view: discord.ui.View | None = None,
) -> bool:
    """Reply or follow up ephemerally; returns False if the interaction token expired."""
    kwargs: dict = {"ephemeral": True}
    if content is not None:
        kwargs["content"] = content
    if embed is not None:
        kwargs["embed"] = embed
    if view is not None:
        kwargs["view"] = view
    try:
        if interaction.response.is_done():
            await interaction.followup.send(**kwargs)
        else:
            await interaction.response.send_message(**kwargs)
        return True
    except (discord.NotFound, discord.InteractionResponded, discord.HTTPException):
        if interaction.response.is_done():
            try:
                await interaction.followup.send(**kwargs)
                return True
            except (discord.NotFound, discord.HTTPException):
                return False
        return False


async def log_sync_event(
    bot: discord.Client,
    action: str,
    *,
    fields: dict[str, str],
    summary: str | None = None,
) -> None:
    logs_cog = bot.get_cog("Logs")
    if logs_cog is None:
        return
    channel_logs = getattr(logs_cog, "logs", None)
    if channel_logs is None:
        return
    await channel_logs.send("Member", action, fields=fields, summary=summary)
