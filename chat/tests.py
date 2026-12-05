from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase

from config.asgi import application

from .models import Message


class ThreadTests(TransactionTestCase):
    async def connect(self, path):
        communicator = WebsocketCommunicator(application, path)
        connected, _ = await communicator.connect()
        self.assertTrue(connected)
        return communicator

    async def history(self, communicator):
        messages = []
        while not await communicator.receive_nothing(timeout=0.2):
            messages.append(await communicator.receive_json_from())
        return messages

    async def send(self, communicator, **data):
        await communicator.send_json_to(data)
        return await communicator.receive_json_from()

    async def test_reply_points_to_parent(self):
        chat = await self.connect("/ws/chat/task-1/")
        question = await self.send(chat, sender="a", text="question")
        reply = await self.send(chat, sender="b", text="answer", parent=question["id"])
        self.assertIsNone(question["parent"])
        self.assertEqual(reply["parent"], question["id"])
        await chat.disconnect()

    async def test_reply_to_reply_goes_to_thread_root(self):
        chat = await self.connect("/ws/chat/task-1/")
        question = await self.send(chat, sender="a", text="question")
        reply = await self.send(chat, sender="b", text="answer", parent=question["id"])
        second = await self.send(chat, sender="a", text="thanks", parent=reply["id"])
        self.assertEqual(second["parent"], question["id"])
        await chat.disconnect()

    async def test_invalid_parent_is_ignored(self):
        other = await self.connect("/ws/chat/task-2/")
        foreign = await self.send(other, sender="a", text="other room")
        chat = await self.connect("/ws/chat/task-1/")
        for parent in [foreign["id"], 999999, "1", True, 1.0, [1], 10**30]:
            await chat.send_json_to({"sender": "a", "text": "reply", "parent": parent})
        self.assertTrue(await chat.receive_nothing(timeout=0.2))
        self.assertEqual(await sync_to_async(Message.objects.filter(room="task-1").count)(), 0)
        valid = await self.send(chat, sender="a", text="still works")
        self.assertIsNone(valid["parent"])
        await chat.disconnect()
        await other.disconnect()

    async def test_history_keeps_replies_of_recent_threads(self):
        chat = await self.connect("/ws/chat/task-1/")
        old = await self.send(chat, sender="a", text="old question")
        for i in range(50):
            await self.send(chat, sender="a", text=f"question {i}")
        late_reply = await self.send(chat, sender="b", text="late answer", parent=old["id"])
        newest = await self.send(chat, sender="a", text="newest")
        reply = await self.send(chat, sender="b", text="answer", parent=newest["id"])
        await chat.disconnect()

        chat = await self.connect("/ws/chat/task-1/")
        history = await self.history(chat)
        ids = [m["id"] for m in history]
        self.assertEqual(len([m for m in history if m["parent"] is None]), 50)
        self.assertNotIn(old["id"], ids)
        self.assertNotIn(late_reply["id"], ids)
        self.assertEqual(history[-1]["id"], reply["id"])
        self.assertLess(ids.index(newest["id"]), ids.index(reply["id"]))
        await chat.disconnect()

    async def test_teacher_feed_gets_room_and_parent(self):
        teacher = await self.connect("/ws/teachers/")
        chat = await self.connect("/ws/chat/task-1/")
        question = await self.send(chat, sender="a", text="question")
        reply = await self.send(chat, sender="b", text="answer", parent=question["id"])
        first = await teacher.receive_json_from()
        second = await teacher.receive_json_from()
        self.assertEqual(first, {"room": "task-1", **question})
        self.assertEqual(second, {"room": "task-1", **reply})
        await chat.disconnect()
        await teacher.disconnect()