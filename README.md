# garrison-plugin-assettocorsa

Assetto Corsa dedicated server plugin for [Garrison](https://github.com/ProfessorZ/garrison).

## Protocol

Uses the **AC HTTP API** built into `acServer`:

| Endpoint | Method | Auth | Description |
|---|---|---|---|
| `/api/details` | GET | — | Server info, session, track, car list |
| `/api/cars` | GET | — | All car slots with driver info |
| `/api/kick` | POST | `?pwd=ADMIN_PASSWORD` | Kick player by `CarId` |
| `/api/ban` | POST | `?pwd=ADMIN_PASSWORD` | Ban player by `CarId` |
| `/api/chat` | POST | `?pwd=ADMIN_PASSWORD` | Broadcast chat message |

Port comes from `HTTP_PORT` in `server_cfg.ini` (your server: **9601**).

## Configuration

```python
from schema import AssettoCorsaConfig
from plugin import AssettoCorsaPlugin

cfg = AssettoCorsaConfig(
    host="127.0.0.1",
    http_port=9601,
    admin_password="mypassword",
    timeout=10,
)
plugin = AssettoCorsaPlugin(cfg)
```

## Commands

```python
await plugin.execute("status")               # server info + online flag
await plugin.execute("players")              # connected players list
await plugin.execute("kick", car_id=3)       # kick car slot 3
await plugin.execute("ban",  car_id=3)       # ban car slot 3
await plugin.execute("chat", message="GGs")  # broadcast message
```

## Requirements

```
aiohttp>=3.9
pydantic>=2.0
```

## Quick test

```bash
python plugin.py <host> <http_port> <admin_password>
```
