import asyncio
import logging
import traceback
from app.config import settings
from app.services.plc_service import get_plc_service
from app.services.temperature_service import get_temperature_service
from app.services.influxdb_service import get_influxdb_service

logger = logging.getLogger(__name__)

class PollingService:
    def __init__(self):
        self._is_running = False
        self._task = None

    async def start(self):
        if self._is_running:
            return
        
        self._is_running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info("Polling service started.")

    async def stop(self):
        self._is_running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("Polling service stopped.")

    async def _poll_loop(self):
        while self._is_running:
            try:
                await self._poll_once()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in polling loop: %s\n%s", e, traceback.format_exc())
            
            await asyncio.sleep(settings.POLLING_INTERVAL_SECONDS)

    async def _poll_once(self):
        plc_service = get_plc_service()
        temp_service = get_temperature_service()
        influx_service = get_influxdb_service()

        # Fetch PLC Data
        plc_data = await plc_service.get_all_plc_data()
        for plc_name, data in plc_data.items():
            if data and data.get("connection_status") == "connected":
                influx_service.write_plc_data(data)

        # Fetch Temperature Data
        temp_data = await temp_service.get_latest()
        if temp_data and temp_data.error is None:
            influx_service.write_temperature_data(temp_data.to_dict())

_polling_service = None

def get_polling_service() -> PollingService:
    global _polling_service
    if _polling_service is None:
        _polling_service = PollingService()
    return _polling_service
