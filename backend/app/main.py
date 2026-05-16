from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.endpoints import plc

app = FastAPI(title="PLC Monitoring Dashboard", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(plc.router, prefix="/api/plc", tags=["PLC Monitoring"])

@app.get("/health")
async def health():
    return {"status": "ok"}
