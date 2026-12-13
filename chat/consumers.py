import hashlib
import json

from channels.generic.websocket import AsyncWebsocketConsumer

from .services import (
    change_message,
    message_data,
    recent_messages,
    recent_messages_all_rooms,
    save_message,
    room_exists,
)

MAX_MESSAGE_LENGTH = 2000


async def apply_change(data, course_instance_id, room=None, sender=None):
    message_id = data.get("id")
    if not isinstance(message_id, int) or isinstance(message_id, bool):
        return None
    text = None
    if data["action"] == "edit":
        text = data.get("text")
        if not isinstance(text, str):
            return None
        text = text.strip()
        if not text or len(text) > MAX_MESSAGE_LENGTH:
            return None
    return await change_message(message_id, course_instance_id, text=text, room=room, sender=sender)


async def broadcast_change(channel_layer, course_instance_id, message):
    payload = message_data(message)
    room_group = "room_" + hashlib.sha256(
        f"{course_instance_id}:{message.room}".encode()
    ).hexdigest()
    await channel_layer.group_send(
        room_group,
        {"type": "chat.message", "message": payload},
    )
    await channel_layer.group_send(
        f"teachers_{course_instance_id}",
        {"type": "chat.message", "message": {"room": message.room, **payload}},
    )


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

        if data.get("action") in ("edit", "delete"):
            message = await apply_change(
                data,
                self.course_instance_id,
                room=self.room,
                sender=self.chat_user["student_id"],
            )
            if message is not None:
                await broadcast_change(self.channel_layer, self.course_instance_id, message)
            return

        text = data.get("text")
        if not isinstance(text, str):
            return
        text = text.strip()
        if not text or len(text) > MAX_MESSAGE_LENGTH:
            return

        parent = data.get("parent")
        if parent is not None and (not isinstance(parent, int) or isinstance(parent, bool)):
            return

        sender = self.chat_user["student_id"]

        message = await save_message(
            room=self.room,
            sender=sender,
            text=text,
            course_instance_id=self.chat_user["course_instance_id"],
            parent_id=parent,
        )
        if message is None:
            return

        payload = message_data(message)

        await self.channel_layer.group_send(
            self.group,
            {"type": "chat.message", "message": payload},
        )
        await self.channel_layer.group_send(
            f"teachers_{self.course_instance_id}",
            {"type": "chat.message", "message": {"room": self.room, **payload}},
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps(event["message"]))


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



    async def receive(self, text_data=None, bytes_data=None):
        if text_data is None:
            return

        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            return

        if not isinstance(data, dict):
            return

        if data.get("action") in ("edit", "delete"):
            message = await apply_change(
                data,
                self.course_instance_id,
                sender="Teacher" if data["action"] == "edit" else None,
            )
            if message is not None:
                await broadcast_change(self.channel_layer, self.course_instance_id, message)
            return

        room = data.get("room")
        text = data.get("text")
        parent = data.get("parent")

        if not isinstance(room, str) or not room or len(room) > 200:
            return

        if not isinstance(text, str):
            return

        text = text.strip()

        if not text or len(text) > MAX_MESSAGE_LENGTH:
            return

        if parent is not None and (
            not isinstance(parent, int) or isinstance(parent, bool)
        ):
            return

        if not await room_exists(room, self.course_instance_id):
            return

        message = await save_message(
            room=room,
            sender="Teacher",
            text=text,
            course_instance_id=self.course_instance_id,
            parent_id=parent,
        )

        if message is None:
            return

        payload = message_data(message)

        room_group = "room_" + hashlib.sha256(
            f"{self.course_instance_id}:{room}".encode()
        ).hexdigest()

        await self.channel_layer.group_send(
            room_group,
            {"type": "chat.message", "message": payload},
        )

        await self.channel_layer.group_send(
            self.group,
            {"type": "chat.message", "message": {"room": room, **payload}},
        )


    async def chat_message(self, event):
        await self.send(text_data=json.dumps(event["message"]))