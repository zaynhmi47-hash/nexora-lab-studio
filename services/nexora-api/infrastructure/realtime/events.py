from __future__ import annotations

import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

logger = logging.getLogger(__name__)


def broadcast_conversation_event(conversation_id, payload: dict) -> None:
    """Best-effort realtime fan-out; REST remains the durable source of truth."""
    layer = get_channel_layer()
    if layer is None:
        return
    group = f"dating_conversation_{str(conversation_id).replace('-', '')}"
    try:
        async_to_sync(layer.group_send)(group, {"type": "chat.event", "payload": payload})
    except Exception:
        logger.exception("Dating realtime broadcast failed", extra={"conversation_id": str(conversation_id)})
