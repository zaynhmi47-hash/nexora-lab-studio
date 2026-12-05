from __future__ import annotations

import logging
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def conversation_group_name(conversation_id) -> str:
    return f"dating.conversation.{conversation_id}"


def publish_conversation_event(*, conversation_id, event_type: str, payload: dict) -> None:
    """Best-effort fan-out after the database transaction has committed.

    REST remains authoritative; consumers recover missed events through the
    existing cursor-based message/read APIs.
    """
    try:
        layer = get_channel_layer()
        if layer is None:
            return
        async_to_sync(layer.group_send)(
            conversation_group_name(conversation_id),
            {"type": "dating.event", "event": {"type": event_type, **payload}},
        )
    except Exception:
        logger.exception("Could not publish dating realtime event.")
