from channels.db import database_sync_to_async

from .models import Message


def message_data(message):
    return {
        "id": message.id,
        "parent": message.parent_id,
        "sender": message.sender,
        "text": message.text,
        "time": message.created_at.isoformat(),
    }


@database_sync_to_async
def save_message(room, sender, text, course_instance_id, parent_id=None):
    if parent_id is not None:
        parent = Message.objects.filter(
            id=parent_id,
            room=room,
            course_instance_id=course_instance_id
        ).first()
        if parent is None:
            return None
        parent_id = parent.parent_id or parent.id

    return Message.objects.create(
        room=room,
        sender=sender,
        text=text,
        course_instance_id=course_instance_id,
        parent_id=parent_id
    )


@database_sync_to_async
def recent_messages(room, course_instance_id, limit=50):
    threads = list(
        Message.objects.filter(
            room=room,
            course_instance_id=course_instance_id,
            parent=None
        ).order_by("-created_at", "-id")[:limit]
    )
    replies = list(Message.objects.filter(parent__in=threads))
    messages = sorted(threads + replies, key=lambda m: (m.created_at, m.id))

    return [message_data(m) for m in messages]


@database_sync_to_async
def recent_messages_all_rooms(course_instance_id, limit=100):
    messages = list(
        Message.objects.filter(
            course_instance_id=course_instance_id
        ).order_by("-created_at", "-id")[:limit]
    )

    return [{"room": m.room, **message_data(m)} for m in reversed(messages)]


@database_sync_to_async
def room_exists(room, course_instance_id):
    return Message.objects.filter(
        room=room,
        course_instance_id=course_instance_id
    ).exists()
