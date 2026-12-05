"""No-op analytics logger (Minecadia shared analytics not used by Viper)."""

from __future__ import annotations

import logging

_log = logging.getLogger("analytics")


class AnalyticsLogger:
    @classmethod
    def increment_total_stat(cls, user_id: str, field: str, delta: int = 1) -> None:
        _log.debug("analytics noop increment_total_stat(%s, %s, %s)", user_id, field, delta)

    @classmethod
    def record_ticket_message(cls, channel_id: str, *, is_staff: bool) -> None:
        _log.debug(
            "analytics noop record_ticket_message(%s, is_staff=%s)", channel_id, is_staff
        )
