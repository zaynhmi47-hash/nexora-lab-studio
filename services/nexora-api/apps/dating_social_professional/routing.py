from django.urls import path
from .realtime import DatingConversationConsumer

websocket_urlpatterns = [
    path("ws/v1/dating/conversations/<uuid:conversation_id>/", DatingConversationConsumer.as_asgi()),
]
