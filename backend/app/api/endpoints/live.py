import logging
import time

from fastapi import APIRouter

from app.services.plc_service import get_plc_service
from app.services.temperature_service import get_temperature_service

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("")
async def get_live_data():
    plc_service = get_plc_service()
    temp_service = get_temperature_service()

    plc_data = await plc_service.get_all_plc_data()

    thermal_temp = None
    try:
        temp_result = await temp_service.get_latest()
        if temp_result and temp_result.error is None:
            thermal_temp = {
                "temp": temp_result.temp,
                "timestamp": temp_result.timestamp,
                "is_alert": temp_result.is_alert,
            }
    except Exception as e:
        logger.warning("Failed to fetch thermal boiler temperature: %s", e)

    response = {
        "timestamp": time.time(),
        "plcs": plc_data,
        "thermal_boiler_temperature": thermal_temp,
    }

    plc1_data = plc_data.get("PLC 1 - Thermal Boiler")
    if plc1_data and plc1_data.get("temp_pv") is not None:
        response["steam_boiler_temperature"] = {
            "temp_pv": plc1_data["temp_pv"],
            "temp_sv": plc1_data["temp_sv"],
        }

    return response
