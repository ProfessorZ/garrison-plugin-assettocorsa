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
import logging
from typing import Any, Optional

try:
    import aiohttp
except ImportError:
    aiohttp = None  # type: ignore

from schema import AssettoCorsaConfig, ServerDetails, PlayerInfo

logger = logging.getLogger(__name__)


class AssettoCorsaPlugin:
    """Garrison plugin for Assetto Corsa dedicated server."""

    game_type = "assettocorsa"
    display_name = "Assetto Corsa"

    def __init__(self, config: AssettoCorsaConfig):
        self.config = config
        self._base_url = f"http://{config.host}:{config.http_port}"
        self._session: Optional[Any] = None

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    async def _get_session(self) -> "aiohttp.ClientSession":
        if aiohttp is None:
            raise RuntimeError("aiohttp is required: pip install aiohttp")
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self):
        if self._session and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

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
        params.setdefault("pwd", self.config.admin_password)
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
    # Public API
    # ------------------------------------------------------------------

    async def get_status(self) -> dict:
        """Return server status dict, or offline indicator on failure."""
        data = await self._get("/api/details")
        if data is None:
            return {"online": False, "error": "Server unreachable"}

        return {
            "online": True,
            "name": data.get("name", ""),
            "track": data.get("track", ""),
            "cars": data.get("cars", []),
            "clients": data.get("clients", 0),
            "maxclients": data.get("maxclients", 0),
            "session": data.get("session", 0),
            "sessionlength": data.get("sessionlength", 0),
            "timeofday": data.get("timeofday", 0),
            "pickup": data.get("pickup", False),
            "loop": data.get("loop", False),
            "inverted": data.get("inverted", 0),
        }

    async def get_players(self) -> list[dict]:
        """Return list of connected players (non-empty slots only)."""
        data = await self._get("/api/cars")
        if data is None:
            return []

        players = []
        for slot in data:
            if not slot.get("IsConnected", False):
                continue
            driver = slot.get("Driver", {})
            players.append(
                {
                    "car_id": slot.get("CarId", slot.get("Id", -1)),
                    "driver_name": driver.get("Name", ""),
                    "driver_guid": driver.get("Guid", ""),
                    "car_model": slot.get("Model", ""),
                    "car_skin": slot.get("Skin", ""),
                    "is_connected": True,
                }
            )
        return players

    async def kick(self, car_id: int) -> dict:
        """Kick a player by their car slot ID."""
        result = await self._post("/api/kick", {"CarId": car_id})
        if result is None:
            return {"success": False, "error": "Server unreachable or request failed"}
        return {"success": True, "result": result}

    async def ban(self, car_id: int) -> dict:
        """Ban a player by their car slot ID."""
        result = await self._post("/api/ban", {"CarId": car_id})
        if result is None:
            return {"success": False, "error": "Server unreachable or request failed"}
        return {"success": True, "result": result}

    async def send_chat(self, message: str) -> dict:
        """Broadcast a chat message to all players."""
        result = await self._post("/api/chat", {"message": message})
        if result is None:
            return {"success": False, "error": "Server unreachable or not supported"}
        return {"success": True, "result": result}

    # ------------------------------------------------------------------
    # Garrison base interface
    # ------------------------------------------------------------------

    async def execute(self, command: str, **kwargs) -> dict:
        """
        Generic command dispatcher for Garrison.

        Supported commands:
          status                      — get server status
          players                     — list connected players
          kick car_id=<int>           — kick player
          ban  car_id=<int>           — ban player
          chat message=<str>          — broadcast chat
        """
        cmd = command.strip().lower()

        if cmd == "status":
            return await self.get_status()
        elif cmd == "players":
            return {"players": await self.get_players()}
        elif cmd == "kick":
            car_id = kwargs.get("car_id")
            if car_id is None:
                return {"success": False, "error": "car_id required"}
            return await self.kick(int(car_id))
        elif cmd == "ban":
            car_id = kwargs.get("car_id")
            if car_id is None:
                return {"success": False, "error": "car_id required"}
            return await self.ban(int(car_id))
        elif cmd == "chat":
            message = kwargs.get("message", "")
            return await self.send_chat(message)
        else:
            return {"success": False, "error": f"Unknown command: {command}"}


# ---------------------------------------------------------------------------
# Quick smoke test (python plugin.py)
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import json
    import sys

    logging.basicConfig(level=logging.INFO)

    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    http_port = int(sys.argv[2]) if len(sys.argv) > 2 else 9601
    admin_pass = sys.argv[3] if len(sys.argv) > 3 else "mypassword"

    cfg = AssettoCorsaConfig(host=host, http_port=http_port, admin_password=admin_pass)
    plugin = AssettoCorsaPlugin(cfg)

    async def main():
        status = await plugin.get_status()
        print("STATUS:", json.dumps(status, indent=2))
        players = await plugin.get_players()
        print("PLAYERS:", json.dumps(players, indent=2))
        await plugin.close()

    asyncio.run(main())
