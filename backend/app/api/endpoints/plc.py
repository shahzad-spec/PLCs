"""
PLC API endpoints for monitoring industrial PLCs via Modbus TCP.
"""

from fastapi import APIRouter, HTTPException
from typing import Dict, Optional
import asyncio

from app.services.plc_service import get_plc_service, PLCService

router = APIRouter()


@router.get("/status")
async def get_plc_status(plc: Optional[str] = None):
    """
    Get current status from PLC(s).

    - `plc`: Optional filter for specific PLC ("PLC 1 - Thermal Boiler" or "PLC 2 - Chiller System")

    Returns real-time input status from holding registers.
    """
    service = get_plc_service()

    try:
        if plc:
            if "PLC 1" in plc or "Thermal" in plc:
                data = await service.get_plc1_data()
                return {"plc": data.to_dict()}
            elif "PLC 2" in plc or "Chiller" in plc:
                data = await service.get_plc2_data()
                return {"plc": data.to_dict()}
            else:
                raise HTTPException(status_code=400, detail=f"Unknown PLC: {plc}")
        else:
            all_data = await service.get_all_plc_data()
            return {"plcs": all_data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading PLC data: {str(e)}")


@router.get("/plc1")
async def get_plc1_data():
    """Get data from PLC 1 (Thermal Boiler System)."""
    service = get_plc_service()
    try:
        data = await service.get_plc1_data()
        return data.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading PLC 1: {str(e)}")


@router.get("/plc2")
async def get_plc2_data():
    """Get data from PLC 2 (Chiller System)."""
    service = get_plc_service()
    try:
        data = await service.get_plc2_data()
        return data.to_dict()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading PLC 2: {str(e)}")


@router.get("/all")
async def get_all_plcs_data():
    """Get data from all PLCs concurrently."""
    service = get_plc_service()
    try:
        all_data = await service.get_all_plc_data()
        return {"plcs": all_data, "timestamp": all_data.get("PLC 1 - Thermal Boiler", {}).get("timestamp", 0)}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading PLCs: {str(e)}")


@router.get("/health")
async def plc_health_check():
    """Check PLC service health and connection status."""
    service = get_plc_service()
    all_data = await service.get_all_plc_data()

    health_status = {
        "status": "healthy",
        "plcs": {}
    }

    for plc_name, data in all_data.items():
        health_status["plcs"][plc_name] = {
            "connection": data.get("connection_status", "unknown"),
            "inputs_on": data.get("total_inputs_on", 0),
            "total_inputs": data.get("total_inputs", 0),
            "error": data.get("error_message")
        }

    # Overall status
    all_connected = all(
        plc["connection"] == "connected"
        for plc in health_status["plcs"].values()
    )
    health_status["status"] = "healthy" if all_connected else "degraded"

    return health_status
