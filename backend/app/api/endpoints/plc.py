"""
PLC API endpoints for monitoring industrial PLCs via Modbus TCP.
"""

from fastapi import APIRouter, HTTPException
from typing import Optional

from app.services.plc_service import get_plc_service

router = APIRouter()


@router.get("/status")
async def get_plc_status(plc: Optional[int] = None):
    """
    Get current status from PLC(s).

    Query params:
        plc: Optional PLC number (1 or 2). Omit for all PLCs.

    Returns input register (%MW0) status for each PLC.
    """
    service = get_plc_service()

    try:
        if plc == 1:
            data = await service.get_plc1_data()
            return {"plcs": {data.plc_name: data.to_dict()}}
        elif plc == 2:
            data = await service.get_plc2_data()
            return {"plcs": {data.plc_name: data.to_dict()}}
        elif plc is not None:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid PLC number: {plc}. Use 1 or 2.",
            )
        else:
            all_data = await service.get_all_plc_data()
            return {"plcs": all_data}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error reading PLC data: {str(e)}"
        )
