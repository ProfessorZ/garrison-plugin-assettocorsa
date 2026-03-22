from pydantic import BaseModel, Field
from typing import Optional


class AssettoCorsaConfig(BaseModel):
    host: str = Field(..., description="Server hostname or IP")
    http_port: int = Field(8081, description="HTTP API port (HTTP_PORT in server_cfg.ini)")
    admin_password: str = Field(..., description="Admin password (ADMIN_PASSWORD in server_cfg.ini)")
    timeout: int = Field(10, description="Request timeout in seconds")

    class Config:
        json_schema_extra = {
            "example": {
                "host": "127.0.0.1",
                "http_port": 9601,
                "admin_password": "mypassword",
                "timeout": 10,
            }
        }


class ServerDetails(BaseModel):
    name: str
    cars: list[str]
    track: str
    clients: int
    maxclients: int
    timeofday: int
    session: int
    sessionlength: int
    pickup: bool
    loop: bool
    inverted: int


class PlayerInfo(BaseModel):
    car_id: int
    driver_name: str
    driver_guid: str
    car_model: str
    car_skin: str
    is_connected: bool


class KickRequest(BaseModel):
    car_id: int


class BanRequest(BaseModel):
    car_id: int


def get_commands():
    from app.plugins.base import CommandDef, CommandParam
    return [
        CommandDef(name="status", description="Show server status and session info", category="SERVER"),
        CommandDef(name="players", description="List connected players", category="PLAYER_MGMT"),
        CommandDef(
            name="kick",
            description="Kick a player by car slot ID",
            category="PLAYER_MGMT",
            params=[CommandParam(name="car_id", type="integer", description="Car slot ID")],
        ),
        CommandDef(
            name="ban",
            description="Ban a player by car slot ID",
            category="MODERATION",
            params=[CommandParam(name="car_id", type="integer", description="Car slot ID")],
        ),
        CommandDef(
            name="chat",
            description="Broadcast a chat message",
            category="SERVER",
            params=[CommandParam(name="message", type="string", description="Message text")],
        ),
    ]
