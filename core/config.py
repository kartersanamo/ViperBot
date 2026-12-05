import asyncio
import json
import os
from typing import Any, Optional

from dotenv import load_dotenv

_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_project_root, ".env"))


_TICKET_META_KEYS = ("TOGGLE_STATUS", "messages")

_DEFAULT_TICKET_MESSAGES: dict[str, Any] = {
    "panel": {
        "title": "Viper Support",
        "body": (
            "Choose whichever fits. It only decides who picks it up.\n\n"
            "-# Be specific, include evidence when you can, and a staff member will help ASAP."
        ),
        "history_hint": "Want to see your previous tickets? Click **My Tickets** below.",
    },
    "welcome": {
        "greeting": "Hey {mention}!",
        "intro": "You have created a new ticket!",
        "wait_staff": "One of our staff members will be with you shortly.",
        "wait_assigned": (
            "Your request has been submitted. The assigned team will review it shortly."
        ),
    },
    "message": {
        "channel_id": None,
        "message_id": None,
    },
}


class ConfigManager:
    """Singleton access to bot configuration."""

    _instance: Optional["ConfigManager"] = None
    _extra_files: dict[str, dict] = {}
    _tickets: Optional[dict] = None

    @classmethod
    def get_instance(cls) -> "ConfigManager":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    @classmethod
    def get(cls, key: str, default: Any = None) -> Any:
        settings = cls.get_instance().settings
        if "." not in key:
            return settings.get(key, default)
        value: Any = settings
        for part in key.split("."):
            if not isinstance(value, dict):
                return default
            value = value.get(part)
            if value is None:
                return default
        return value

    @classmethod
    def all(cls) -> dict:
        return dict(cls.get_instance().settings)

    @classmethod
    def load(cls, name: str) -> dict:
        if name == "config":
            return cls.all()
        if name not in cls._extra_files:
            path = os.path.join(_project_root, f"assets/{name}.json")
            with open(path, "r", encoding="utf-8") as handle:
                cls._extra_files[name] = json.load(handle)
        return cls._extra_files[name]

    @classmethod
    def save(cls, name: str, data: dict) -> None:
        """Write an assets/*.json file and refresh the in-memory cache."""
        if name == "config":
            raise ValueError("Use settings APIs for config.json, not ConfigManager.save")
        path = os.path.join(_project_root, f"assets/{name}.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        cls._extra_files[name] = data

    @classmethod
    def get_db_config(cls) -> dict:
        if os.getenv("DB_HOST"):
            return cls._db_config_from_env()
        return cls.get_instance().settings.get("DATABASE_CONFIG") or {}

    @classmethod
    def tickets(cls) -> dict:
        if cls._tickets is None:
            cls._tickets = cls._read_tickets_file()
        return cls._tickets

    @classmethod
    def _tickets_path(cls) -> str:
        return os.path.join(_project_root, "assets/tickets.json")

    @classmethod
    def _read_tickets_file(cls) -> dict:
        with open(cls._tickets_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        for key in _TICKET_META_KEYS:
            data.pop(key, None)
        return data

    @classmethod
    def _merge_ticket_messages(cls, stored: dict | None) -> dict[str, Any]:
        raw = stored if isinstance(stored, dict) else {}
        panel = dict(_DEFAULT_TICKET_MESSAGES["panel"])
        panel.update(raw.get("panel") or {})
        welcome = dict(_DEFAULT_TICKET_MESSAGES["welcome"])
        welcome.update(raw.get("welcome") or {})
        message = dict(_DEFAULT_TICKET_MESSAGES["message"])
        message.update(raw.get("message") or {})
        return {"panel": panel, "welcome": welcome, "message": message}

    @classmethod
    def load_ticket_messages(cls) -> dict[str, Any]:
        with open(cls._tickets_path(), encoding="utf-8") as handle:
            data = json.load(handle)
        return cls._merge_ticket_messages(data.get("messages"))

    @classmethod
    def save_ticket_messages(cls, messages: dict[str, Any]) -> dict[str, Any]:
        """Persist panel/welcome copy (+ linked live message ids) in tickets.json."""
        merged = cls._merge_ticket_messages(messages)
        path = cls._tickets_path()
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        data["messages"] = merged
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=3, ensure_ascii=False)
            handle.write("\n")
        return merged

    @classmethod
    async def reload_tickets(cls) -> dict:
        """Reload ticket types from disk (used by manage-tickets UI after edits)."""
        cls._tickets = await asyncio.to_thread(cls._read_tickets_file)
        return cls._tickets

    def __init__(self):
        with open(
            os.path.join(_project_root, "assets/config.json"), "r", encoding="utf-8"
        ) as file:
            data = json.load(file)
        data["TOKEN"] = os.getenv("DISCORD_TOKEN", data.get("TOKEN", ""))
        data["SYNC_AUTH"] = os.getenv("SYNC_AUTH", data.get("SYNC_AUTH", ""))
        if os.getenv("SYNC_API_BASE"):
            data["SYNC_API_BASE"] = os.getenv("SYNC_API_BASE")
        if os.getenv("TICKET_BLACKLIST_WEBHOOK"):
            data["TICKET_BLACKLIST_WEBHOOK"] = os.getenv("TICKET_BLACKLIST_WEBHOOK")
        if os.getenv("DB_HOST"):
            data["DATABASE_CONFIG"] = self._db_config_from_env()
        self._coerce_null_ids(data)
        self.settings = data

    @staticmethod
    def _coerce_null_ids(data: dict) -> None:
        """Discord snowflake lookups reject None - treat missing IDs as 0."""
        for key in ("ROLE_IDS", "CHANNEL_IDS"):
            mapping = data.get(key)
            if isinstance(mapping, dict):
                for nested_key, value in list(mapping.items()):
                    if value is None:
                        mapping[nested_key] = 0
        categories = data.get("TICKET_CATEGORIES")
        if isinstance(categories, list):
            data["TICKET_CATEGORIES"] = [int(value) for value in categories if value]
        if data.get("GUILD_ID") is None:
            guild_from_env = os.getenv("DISCORD_GUILD_ID")
            data["GUILD_ID"] = int(guild_from_env) if guild_from_env else 0

    @staticmethod
    def _db_config_from_env() -> dict:
        return {
            "host": os.getenv("DB_HOST", "127.0.0.1"),
            "port": int(os.getenv("DB_PORT", "3306")),
            "user": os.getenv("DB_USER", ""),
            "password": os.getenv("DB_PASSWORD", ""),
            "database": os.getenv("DB_NAME", "") or os.getenv("DB_DATABASE", ""),
            "autocommit": os.getenv("DB_AUTOCOMMIT", "true").lower()
            in ("1", "true", "yes"),
        }


__all__ = ["ConfigManager"]
