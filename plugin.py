"""
Assetto Corsa dedicated server plugin for Garrison.

Uses the AC HTTP API (HTTP_PORT in server_cfg.ini):
  GET  /api/details         — server info + session details
  GET  /api/cars            — list of car slots with player info
  GET  /api/chat?msg=TEXT   — broadcast chat (requires ?pwd=ADMIN_PASSWORD)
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

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    async def connect_custom(self, host: str, port: int, password: str) -> None:
        """Test connection and store credentials."""
        self._host = host
        self._http_port = port
        self._admin_password = password
        self._base_url = f"http://{host}:{port}"
        # Validate connectivity
        data = await self._get("/api/details")
        if data is None:
            raise ConnectionError(f"Cannot reach AC server at {self._base_url}/api/details")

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
        except Exception as e:
            logger.warning("AC GET %s failed: %s", url, e)
            return None

    async def _post(self, path: str, body: dict, **params) -> Any:
        session = await self._get_session()
        url = f"{self._base_url}{path}"
        params.setdefault("pwd", self._admin_password)
        try:
            async with session.post(url, json=body, params=params) as resp:
                resp.raise_for_status()
                return await resp.json(content_type=None)
        except Exception as e:
            logger.warning("AC POST %s failed: %s", url, e)
            return None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _parse_slot(self, slot: dict) -> Optional[PlayerInfo]:
        """Parse a single car slot dict into PlayerInfo. Returns None if not connected."""
        if not slot.get("IsConnected", False):
            return None
        # AC API: Driver.Name / Driver.Guid  OR  DriverName / DriverGuid (flat)
        driver = slot.get("Driver") or {}
        name = driver.get("Name") or slot.get("DriverName") or "Unknown"
        guid = driver.get("Guid") or slot.get("DriverGuid") or ""
        car_model = slot.get("Model") or slot.get("CarModel") or ""
        car_id = slot.get("CarId", slot.get("Id", 0))
        return PlayerInfo(
            name=name,
            steam_id=guid,
        )

    async def _get_cars_raw(self):
        """Return raw /api/cars list or []."""
        data = await self._get("/api/cars")
        if isinstance(data, list):
            return data
        # Some AC builds wrap in {"Cars": [...]}
        if isinstance(data, dict):
            return data.get("Cars", data.get("cars", []))
        return []

    async def _find_car_id_by_name(self, name: str) -> Optional[int]:
        """Look up car slot ID for a connected player by name."""
        slots = await self._get_cars_raw()
        name_lower = name.lower()
        for slot in slots:
            if not slot.get("IsConnected", False):
                continue
            driver = slot.get("Driver") or {}
            driver_name = driver.get("Name") or slot.get("DriverName") or ""
            if driver_name.lower() == name_lower:
                return slot.get("CarId", slot.get("Id"))
        return None

    # ------------------------------------------------------------------
    # Plugin interface
    # ------------------------------------------------------------------

    async def parse_players(self, raw_response: str) -> list[PlayerInfo]:
        """Parse /api/cars JSON response into PlayerInfo list."""
        try:
            data = json.loads(raw_response) if isinstance(raw_response, str) else raw_response
            slots = data if isinstance(data, list) else data.get("Cars", data.get("cars", []))
            return [p for slot in slots if (p := self._parse_slot(slot)) is not None]
        except Exception:
            logger.exception("parse_players failed")
            return []

    async def get_status(self, send_command) -> ServerStatus:
        """Return server status from /api/details."""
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
                "session": data.get("session", 0),
                "timeofday": data.get("timeofday", 0),
            },
        )

    async def get_players(self, send_command) -> list[PlayerInfo]:
        """Return list of connected players."""
        slots = await self._get_cars_raw()
        return [p for slot in slots if (p := self._parse_slot(slot)) is not None]

    async def kick_player(self, send_command, name: str, reason: str = "") -> str:
        """Kick a player by name (finds car slot ID first)."""
        car_id = await self._find_car_id_by_name(name)
        if car_id is None:
            return f"Player '{name}' not found"
        result = await self._post("/api/kick", {"CarId": car_id}, pwd=self._admin_password)
        return f"Kicked {name} (car {car_id}): {result}"

    async def ban_player(self, send_command, name: str, reason: str = "") -> str:
        """Ban a player by name (finds car slot ID first)."""
        car_id = await self._find_car_id_by_name(name)
        if car_id is None:
            return f"Player '{name}' not found"
        result = await self._post("/api/ban", {"CarId": car_id}, pwd=self._admin_password)
        return f"Banned {name} (car {car_id}): {result}"

    async def message_player(self, send_command, name: str, message: str) -> str:
        """AC only supports global chat; broadcasts to all players."""
        result = await self._get("/api/chat", msg=message, pwd=self._admin_password)
        return f"Broadcast sent: {result}"

    def get_player_roles(self) -> list:
        """AC has no admin tiers for players."""
        return []

    async def poll_events(self, send_command, since: float = 0.0) -> list:
        """AC HTTP API has no event log endpoint; return empty list."""
        return []

    def get_commands(self) -> list[CommandDef]:
        from schema import get_commands
        return get_commands()
