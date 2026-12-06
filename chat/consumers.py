import hashlib
import json

from channels.generic.websocket import AsyncWebsocketConsumer

from .services import recent_messages, recent_messages_all_rooms, save_message

MAX_MESSAGE_LENGTH = 2000

class EchoConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.accept()

    async def receive(self, text_data):
        await self.send(text_data=text_data)


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room = self.scope["url_route"]["kwargs"]["room"]
        self.chat_user = self.scope.get("chat_user")

        if not self.chat_user:
            await self.close(code=4401)
            return
        if self.chat_user.get("purpose") != "chat":
            await self.close(code=4403)
            return

        if self.chat_user.get("room") != self.room:
            await self.close(code=4403)
            return

        self.course_instance_id = self.chat_user.get("course_instance_id")

        if not self.course_instance_id:
            await self.close(code=4403)
            return

        self.group = "room_" + hashlib.sha256(
            f"{self.course_instance_id}:{self.room}".encode()
        ).hexdigest()

        await self.channel_layer.group_add(
            self.group, self.channel_name
        )
        await self.accept()

        for message in await recent_messages(self.room, self.course_instance_id):
            await self.send(text_data=json.dumps(message))

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(
                self.group, self.channel_name
            )

    async def receive(self, text_data):
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return
        if not isinstance(data, dict):
            return

        text = data.get("text")
        if not isinstance(text, str):
            return
        text = text.strip()
        if not text or len(text) > MAX_MESSAGE_LENGTH:
            return

        sender = self.chat_user["student_id"]

        message = await save_message(
            room=self.room,
            sender=sender,
            text=text,
            course_instance_id=self.chat_user["course_instance_id"],
        )

        time = message.created_at.isoformat()

        await self.channel_layer.group_send(
            self.group,
            {"type": "chat.message", "sender": sender, "text": text, "time": time},
        )
        await self.channel_layer.group_send(
            f"teachers_{self.course_instance_id}",
            {
                "type": "chat.message",
                "room": self.room,
                "sender": sender,
                "text": text,
                "time": time
            },
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({"sender": event["sender"], "text": event["text"], "time": event["time"]}))


class TeacherConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.chat_user = self.scope.get("chat_user")

        if not self.chat_user:
            await self.close(code=4401)
            return

        if (
            self.chat_user.get("purpose") != "teacher_chat"
            or self.chat_user.get("is_staff") is not True
        ):
            await self.close(code=4403)
            return

        self.course_instance_id = self.chat_user.get("course_instance_id")

        if not self.course_instance_id:
            await self.close(code=4403)
            return

        self.group = f"teachers_{self.course_instance_id}"

        await self.channel_layer.group_add(
            self.group, self.channel_name
        )
        await self.accept()

        for message in await recent_messages_all_rooms(
            self.course_instance_id
        ):
            await self.send(text_data=json.dumps(message))

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(
                self.group, self.channel_name
            )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps({
            "room": event["room"],
            "sender": event["sender"],
            "text": event["text"],
            "time": event["time"]
        }))