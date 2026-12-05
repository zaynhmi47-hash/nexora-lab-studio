import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")

from django.core.asgi import get_asgi_application

django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter
from infrastructure.realtime.authentication import NexoraFirebaseAuthStack
from apps.dating_social_professional.routing import websocket_urlpatterns

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": NexoraFirebaseAuthStack(URLRouter(websocket_urlpatterns)),
})
