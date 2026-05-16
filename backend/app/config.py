import os
from typing import List


class Settings:
    PLC1_HOST: str = os.environ.get("PLC1_HOST", "10.130.40.10")
    PLC2_HOST: str = os.environ.get("PLC2_HOST", "10.130.40.20")
    PLC_PORT: int = int(os.environ.get("PLC_PORT", "502"))
    HOST: str = os.environ.get("HOST", "0.0.0.0")
    PORT: int = int(os.environ.get("PORT", "8000"))
    LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "info")
    MODBUS_TIMEOUT: float = float(os.environ.get("MODBUS_TIMEOUT", "5.0"))
    MODBUS_RETRIES: int = int(os.environ.get("MODBUS_RETRIES", "3"))
    MODBUS_SLAVE_ID: int = int(os.environ.get("MODBUS_SLAVE_ID", "1"))
    INPUT_REGISTER_ADDRESS: int = int(os.environ.get("INPUT_REGISTER_ADDRESS", "0"))
    INPUT_REGISTER_COUNT: int = 1
    INPUT_BIT_COUNT: int = 16
    CORS_ORIGINS: List[str] = [
        origin.strip()
        for origin in os.environ.get(
            "CORS_ORIGINS",
            "https://plc.askiiot.online,http://localhost:3100",
        ).split(",")
    ]


settings = Settings()
