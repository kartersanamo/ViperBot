"""Map exceptions and Discord errors to safe user-visible strings."""
from __future__ import annotations

import asyncio

import discord
from discord import app_commands
from discord.ext import commands

from core.errors.exceptions import UserFacingError

DEFAULT_UNEXPECTED = "Something went wrong. Please try again later."


def user_message_for(error: BaseException) -> str:
    if isinstance(error, UserFacingError):
        return error.user_message

    if isinstance(error, app_commands.CommandOnCooldown):
        retry = int(error.retry_after)
        unit = "second" if retry == 1 else "seconds"
        return f"This command is on cooldown. Try again in {retry} {unit}."

    if isinstance(error, app_commands.MissingPermissions):
        return "You don't have the required permissions to use this command."

    if isinstance(error, app_commands.BotMissingPermissions):
        return "I don't have the required permissions to run this command."

    if isinstance(error, app_commands.CheckFailure):
        return str(error) or "You cannot use this command right now."

    if isinstance(error, app_commands.CommandInvokeError) and error.original:
        return user_message_for(error.original)

    if isinstance(error, commands.CommandOnCooldown):
        retry = int(error.retry_after)
        unit = "second" if retry == 1 else "seconds"
        return f"This command is on cooldown. Try again in {retry} {unit}."

    if isinstance(error, commands.MissingPermissions):
        return "You don't have the required permissions to use this command."

    if isinstance(error, commands.BotMissingPermissions):
        return "I don't have the required permissions to run this command."

    if isinstance(error, commands.CheckFailure):
        return str(error) or "You cannot use this command right now."

    if isinstance(error, commands.CommandInvokeError) and error.original:
        return user_message_for(error.original)

    if isinstance(error, commands.UserInputError):
        return str(error) or "Invalid command usage."

    if isinstance(error, discord.Forbidden):
        return "I don't have permission to complete that action."

    if isinstance(error, discord.NotFound):
        return "That channel, message, or user could not be found."

    if isinstance(error, discord.HTTPException):
        status = getattr(error, "status", None) or getattr(error, "code", None)
        if status == 429:
            return "Discord rate limit reached. Please wait a moment and try again."
        if status == 403:
            return "I don't have permission to complete that action."
        if status == 404:
            return "That channel, message, or user could not be found."
        return DEFAULT_UNEXPECTED

    if isinstance(error, asyncio.TimeoutError):
        return "The request timed out. Please try again later."

    return DEFAULT_UNEXPECTED


class ErrorMessages:
    """Compatibility wrapper for ported ticket dashboard HTTP helpers."""

    DEFAULT_UNEXPECTED = DEFAULT_UNEXPECTED

    @classmethod
    def user_message_for(cls, error: BaseException) -> str:
        return user_message_for(error)
