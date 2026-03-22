"""
Assetto Corsa dedicated server plugin for Garrison.

Uses the AC HTTP API (HTTP_PORT in server_cfg.ini):
  GET  /api/details         — server info + session details
  GET  /api/cars            — list of car slots with player info
  POST /api/kick            — kick player by car_id (requires ?pwd=ADMIN_PASSWORD)
  POST /api/ban             — ban player by car_id (requires ?pwd=ADMIN_PASSWORD)

Admin endpoints require the ADMIN_PASSWORD query param.
"""

import asyncio
import json
import logging
from typing import Any, Optional

try:
    import aiohttp
except ImportError:
    aiohttp = None  # type: ignore

from app.plugins.base import GamePlugin, PlayerInfo, ServerStatus, CommandDef

logger = logging.getLogger(__name__)


class AssettoCorsaPlugin(GamePlugin):
    """Garrison plugin for Assetto Corsa dedicated server."""

    custom_connection = True

    def __init__(self):
        self._host: str = "127.0.0.1"
        self._http_port: int = 8081
        self._admin_password: str = ""
        self._timeout: int = 10
        self._base_url: str = f"http://{self._host}:{self._http_port}"
        self._session: Optional[Any] = None

    @property
    def game_type(self) -> str:
        return "assettocorsa"

    @property
    def display_name(self) -> str:
        return "Assetto Corsa"

    async def parse_players(self, raw_response: str) -> list[PlayerInfo]:
        """Parse /api/cars JSON response."""
        try:
            data = json.loads(raw_response) if isinstance(raw_response, str) else raw_response
            if not data:
                return []
            players = []
            for slot in data:
                if not slot.get("IsConnected", False):
                    continue
                driver = slot.get("Driver", {})
                players.append(PlayerInfo(
                    name=driver.get("Name", "Unknown"),
                    steam_id=driver.get("Guid", ""),
                ))
            return players
        except Exception:
            return []

    async def get_status(self, send_command) -> ServerStatus:
        """Return server status."""
        data = await self._get("/api/details")
        if data is None:
            return ServerStatus(online=False)
        return ServerStatus(
            online=True,
            player_count=data.get("clients", 0),
            extra={
                "name": data.get("name", ""),
                "track": data.get("track", ""),
                "maxclients": data.get("maxclients", 0),
            },
        )

    def get_commands(self) -> list[CommandDef]:
        from schema import get_commands
        return get_commands()

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    async def connect_custom(self, host: str, port: int, password: str) -> None:
        self._host = host
        self._http_port = port
        self._admin_password = password
        self._base_url = f"http://{host}:{port}"

    async def disconnect_custom(self) -> None:
        await self._close_session()

    async def _close_session(self):
        if self._session and not self._session.closed:
            await self._session.close()
        self._session = None

    # ------------------------------------------------------------------
    # HTTP helpers
    # ------------------------------------------------------------------

    async def _get_session(self) -> "aiohttp.ClientSession":
        if aiohttp is None:
            raise RuntimeError("aiohttp is required: pip install aiohttp")
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self._timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def _get(self, path: str, **params) -> Any:
        session = await self._get_session()
        url = f"{self._base_url}{path}"
        try:
            async with session.get(url, params=params) as resp:
                resp.raise_for_status()
                return await resp.json(content_type=None)
        except aiohttp.ClientConnectionError as e:
            logger.warning("AC server unreachable at %s: %s", url, e)
            return None
        except aiohttp.ClientResponseError as e:
            logger.warning("AC HTTP error %s at %s: %s", e.status, url, e)
            return None
        except asyncio.TimeoutError:
            logger.warning("Timeout connecting to AC server at %s", url)
            return None

    async def _post(self, path: str, body: dict, **params) -> Any:
        session = await self._get_session()
        url = f"{self._base_url}{path}"
        params.setdefault("pwd", self._admin_password)
        try:
            async with session.post(url, json=body, params=params) as resp:
                resp.raise_for_status()
                return await resp.json(content_type=None)
        except aiohttp.ClientConnectionError as e:
            logger.warning("AC server unreachable at %s: %s", url, e)
            return None
        except aiohttp.ClientResponseError as e:
            logger.warning("AC HTTP error %s at %s: %s", e.status, url, e)
            return None
        except asyncio.TimeoutError:
            logger.warning("Timeout connecting to AC server at %s", url)
            return None

    # ------------------------------------------------------------------
    # Player actions
    # ------------------------------------------------------------------

    async def get_players(self, send_command) -> list[PlayerInfo]:
        data = await self._get("/api/cars")
        raw = json.dumps(data) if data is not None else "null"
        return await self.parse_players(raw)

    async def kick_player(self, send_command, player_id: str, reason: str = "") -> str:
        result = await self._post("/api/kick", {"CarId": int(player_id)})
        return str(result)

    async def ban_player(self, send_command, player_id: str, reason: str = "") -> str:
        result = await self._post("/api/ban", {"CarId": int(player_id)})
        return str(result)
