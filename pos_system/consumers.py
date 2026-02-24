from channels.generic.websocket import AsyncJsonWebsocketConsumer


class POSConsumer(AsyncJsonWebsocketConsumer):
    group_name = "pos_realtime"

    async def connect(self):
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def pos_event(self, event):
        await self.send_json(event["data"])

