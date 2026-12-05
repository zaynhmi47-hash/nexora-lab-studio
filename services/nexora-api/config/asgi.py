import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")

from django.core.asgi import get_asgi_application

django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter
from config.routing import websocket_urlpatterns
from infrastructure.realtime.firebase_auth import FirebaseWebSocketAuthMiddleware
from infrastructure.realtime.origin import NativeAwareOriginValidator

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": NativeAwareOriginValidator(
        FirebaseWebSocketAuthMiddleware(URLRouter(websocket_urlpatterns))
    ),
})
