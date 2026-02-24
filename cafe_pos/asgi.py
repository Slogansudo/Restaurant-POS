# cafe_pos/asgi.py
import os
import django

# MUHIM: django.setup() BIRINCHI chaqirilishi kerak
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cafe_pos.settings")
django.setup()

# Shundan keyin boshqa importlar
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
import pos_system.routing
from pos_system.middleware import JwtAuthMiddlewareStack

django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter({
    "http": django_asgi_app,
    "websocket": JwtAuthMiddlewareStack(
        URLRouter(pos_system.routing.websocket_urlpatterns)
    ),
})