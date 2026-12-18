# lovelace-chat

Chat backend for the Lovelace chat integration project.

## How to run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=1
python manage.py migrate
python manage.py runserver 0.0.0.0:8001
```

The server runs at http://localhost:8001

## Settings

Settings are read from environment variables.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DJANGO_DEBUG` | off | `1` turns on debug mode. Never in production |
| `DJANGO_SECRET_KEY` | none | Required when debug mode is off |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma separated host names the server answers to |
| `REDIS_URL` | none | Redis channel layer, see below |
| `LOVELACE_WS_CACHE` | none | Redis where Lovelace stores the chat login tickets |

A secret key can be made with

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

## Redis

By default the chat uses an in-memory channel layer. It only works with one server process which is enough for development.
For deployment, set `REDIS_URL` so that all server processes share messages through Redis ->

```bash
REDIS_URL=redis://localhost:6379/3 python manage.py runserver 0.0.0.0:8001
```