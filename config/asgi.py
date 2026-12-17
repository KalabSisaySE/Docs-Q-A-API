"""ASGI entrypoint: HTTP goes to Django, WebSockets go to the chat consumer."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

# Initialise Django before importing anything that touches models.
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402

from apps.chat.routing import websocket_urlpatterns  # noqa: E402

# No AllowedHostsOriginValidator on purpose: the embeddable widget connects from
# third-party sites. Each knowledge base can restrict origins itself
# (KnowledgeBase.allowed_origins), which the consumer enforces.
application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": URLRouter(websocket_urlpatterns),
    }
)
