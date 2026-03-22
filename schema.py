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
