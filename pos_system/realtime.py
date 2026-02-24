from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def pos_broadcast(event_type: str, payload: dict):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        "pos_realtime",
        {
            "type": "pos_event",
            "data": {
                "type": event_type,
                "payload": payload
            }
        }
    )
