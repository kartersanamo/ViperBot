"""HTTP helpers for Discord ↔ Minecraft account sync."""

from __future__ import annotations

import json
import os

import requests

from core.config import ConfigManager


def parse_json_safe(text: str):
    """Parse first JSON object from text; handles trailing data."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Empty response")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    decoder = json.JSONDecoder()
    obj, _ = decoder.raw_decode(text)
    return obj


def sync_api_base() -> str:
    return (
        os.getenv("SYNC_API_BASE")
        or ConfigManager.get("SYNC_API_BASE")
        or "https://api-public.vipermc.com"
    ).rstrip("/")


def sync_headers() -> dict[str, str]:
    return {"X-Auth-Token": ConfigManager.get("SYNC_AUTH") or ""}


def sync_url(user_id: int) -> str:
    return f"{sync_api_base()}/discord/{user_id}"


def sync_get(user_id: int) -> requests.Response:
    return requests.get(sync_url(user_id), headers=sync_headers(), timeout=15)


def sync_put(user_id: int, code: int) -> requests.Response:
    return requests.put(
        sync_url(user_id),
        headers=sync_headers(),
        json={"sync_code": code},
        timeout=15,
    )


def sync_delete(user_id: int) -> requests.Response:
    return requests.delete(sync_url(user_id), headers=sync_headers(), timeout=15)
