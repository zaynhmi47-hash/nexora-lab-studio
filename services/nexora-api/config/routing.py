from django.urls import path

from apps.dating_social_professional.consumers import DatingConversationConsumer

websocket_urlpatterns = [
    path("ws/v1/dating/conversations/<str:conversation_id>/", DatingConversationConsumer.as_asgi()),
]
