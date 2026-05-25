"""
Temperature API endpoints - proxies to the external temperature service.
"""

from fastapi import APIRouter, Query

from app.services.temperature_service import get_temperature_service

router = APIRouter()


@router.get("/latest")
async def get_temperature_latest():
    """Get the latest boiler temperature reading."""
    service = get_temperature_service()
    data = await service.get_latest()
    return data.to_dict()


@router.get("/history")
async def get_temperature_history(limit: int = Query(50, ge=1, le=200)):
    """Get historical temperature readings."""
    service = get_temperature_service()
    readings = await service.get_history(limit=limit)
    return {"readings": readings, "count": len(readings)}


@router.get("/stats")
async def get_temperature_stats(minutes: int = Query(60, ge=1, le=1440)):
    """Get temperature statistics for the given time window."""
    service = get_temperature_service()
    stats = await service.get_stats(minutes=minutes)
    return stats


@router.get("/dashboard")
async def get_temperature_dashboard():
    """Get combined temperature data for the dashboard."""
    service = get_temperature_service()
    return await service.get_dashboard_data()
