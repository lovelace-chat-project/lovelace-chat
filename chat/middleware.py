import json
import logging
from urllib.parse import parse_qs

import redis.asyncio as redis
from django.conf import settings
from redis.exceptions import RedisError


logger = logging.getLogger(__name__)


class ChatTicketAuthMiddleware:

    def __init__(self, app):
        self.app = app
        self.client = redis.from_url(settings.LOVELACE_WS_CACHE)

    async def __call__(self, scope, receive, send):
        scope = dict(scope)
        scope["chat_user"] = None

        query = parse_qs(
            scope["query_string"].decode("utf-8")
        )

        ticket = query.get("ticket", [None])[0]

        if ticket:
            try:
                async with self.client.pipeline(transaction=True) as pipe:
                    pipe.get(ticket)
                    pipe.delete(ticket)
                    ticket_data, _ = await pipe.execute()

                if ticket_data:
                    data = json.loads(ticket_data)

                    if (
                        isinstance(data, dict)
                        and data.get("purpose") in ("chat", "teacher_chat")
                    ):
                        scope["chat_user"] = data

            except (RedisError, ValueError) as e:
                logger.warning(
                    "Chat ticket authentication failed: %s",
                    type(e).__name__
                )

        return await self.app(scope, receive, send)