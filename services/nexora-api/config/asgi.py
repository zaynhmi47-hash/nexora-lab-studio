import os

from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from infrastructure.realtime.firebase_auth import FirebaseWebSocketAuthMiddleware
from infrastructure.realtime.origin import NativeAwareOriginValidator
from config.routing import websocket_urlpatterns

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
django_application = get_asgi_application()
application = ProtocolTypeRouter({
    'http': django_application,
    'websocket': NativeAwareOriginValidator(FirebaseWebSocketAuthMiddleware(URLRouter(websocket_urlpatterns))),
})
