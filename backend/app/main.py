import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.endpoints import plc, temperature, live
from app.config import settings
from app.services.plc_service import get_plc_service
from app.services.polling_service import get_polling_service
from app.services.influxdb_service import get_influxdb_service

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger = logging.getLogger(__name__)
    logger.info(
        "Starting PLC Monitoring Backend - PLC1: %s:%d, PLC2: %s:%d",
        settings.PLC1_HOST,
        settings.PLC_PORT,
        settings.PLC2_HOST,
        settings.PLC_PORT,
    )
    
    polling_service = get_polling_service()
    await polling_service.start()
    
    yield
    
    logger.info("Shutting down - stopping background services and connections")
    
    await polling_service.stop()
    
    influx_service = get_influxdb_service()
    influx_service.close()
    
    service = get_plc_service()
    service.close_all()


app = FastAPI(
    title="PLC Monitoring Dashboard",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(plc.router, prefix="/api/plc", tags=["PLC Monitoring"])
app.include_router(temperature.router, prefix="/api/temperature", tags=["Temperature"])
app.include_router(live.router, prefix="/api/live", tags=["Live Data"])


@app.get("/health")
async def health():
    return {"status": "ok"}
