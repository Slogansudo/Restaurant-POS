
from django.urls import path
from .consumers import POSConsumer

websocket_urlpatterns = [
    path("ws/pos/", POSConsumer.as_asgi()),
]
