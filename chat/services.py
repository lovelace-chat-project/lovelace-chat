from channels.db import database_sync_to_async
from django.utils import timezone

from .models import Message


def message_data(message):
    return {
        "id": message.id,
        "parent": message.parent_id,
        "sender": message.sender,
        "text": "" if message.deleted else message.text,
        "time": message.created_at.isoformat(),
        "edited": message.edited_at is not None,
        "deleted": message.deleted,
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


@database_sync_to_async
def change_message(message_id, course_instance_id, text=None, room=None, sender=None):
    messages = Message.objects.filter(
        id=message_id,
        course_instance_id=course_instance_id,
        deleted=False
    )
    if room is not None:
        messages = messages.filter(room=room)
    if sender is not None:
        messages = messages.filter(sender=sender)
    message = messages.first()
    if message is None:
        return None
    if text is None:
        message.deleted = True
        message.text = ""
    else:
        message.text = text
        message.edited_at = timezone.now()
    message.save()
    return message