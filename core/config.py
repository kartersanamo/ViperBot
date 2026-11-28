import json
import os
from typing import Any, Optional

from dotenv import load_dotenv

_project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(_project_root, ".env"))


class ConfigManager:
    """Singleton access to bot configuration."""

    _instance: Optional["ConfigManager"] = None
    _extra_files: dict[str, dict] = {}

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

    def __init__(self):
        with open(
            os.path.join(_project_root, "assets/config.json"), "r", encoding="utf-8"
        ) as file:
            data = json.load(file)
        data["TOKEN"] = os.getenv("DISCORD_TOKEN", data.get("TOKEN", ""))
        self.settings = data


__all__ = ["ConfigManager"]
