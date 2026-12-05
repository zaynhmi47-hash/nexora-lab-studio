import os

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")


def build_application():
    django_asgi_app = get_asgi_application()

    from config.routing import websocket_urlpatterns
    from infrastructure.realtime.firebase_auth import FirebaseWebSocketAuthMiddleware
    from infrastructure.realtime.origin import NativeAwareOriginValidator

    return ProtocolTypeRouter({
        "http": django_asgi_app,
        "websocket": NativeAwareOriginValidator(
            FirebaseWebSocketAuthMiddleware(URLRouter(websocket_urlpatterns))
        ),
    })


application = build_application()
