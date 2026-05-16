# PLC Monitoring Dashboard — Implementation Plan (Revised)

**Based on:** ANALYSIS_REVISED.md
**Date:** 2026-05-16
**Revision:** 2 — fixes 13 issues found during code-level review of Revision 1
**Scope:** Input register (%MW0) only. Output register (%MW1) is future phase.

---

## Table of Contents

- [Phase 0: Project Setup](#phase-0-project-setup)
- [Phase 1: Backend Core Fixes](#phase-1-backend-core-fixes)
- [Phase 2: Frontend Core Fixes](#phase-2-frontend-core-fixes)
- [Phase 3: Backend API & Lifecycle Cleanup](#phase-3-backend-api--lifecycle-cleanup)
- [Phase 4: Security Hardening](#phase-4-security-hardening)
- [Phase 5: Reliability Improvements](#phase-5-reliability-improvements)
- [Phase 6: Code Quality & DevOps](#phase-6-code-quality--devops)
- [Phase 7: Nice-to-Haves (Future)](#phase-7-nice-to-haves-future)
- [Deployment Strategy](#deployment-strategy)
- [Execution Order Summary](#execution-order-summary)
- [Verification Checklist](#verification-checklist)
- [Revision 1 Issues Fixed](#revision-1-issues-fixed)

---

## Phase 0: Project Setup

### 0.1 Initialize Git Repository

```bash
cd /mnt/c/Users/askii/Documents/PLCs/plc-monitoring-dashboard
git init
```

### 0.2 Create `.gitignore`

**File:** `.gitignore` (NEW)

```gitignore
# Python
__pycache__/
*.py[cod]
*$py.class
*.egg-info/
.venv/
venv/
*.egg

# Node
node_modules/
.next/
out/

# Environment
.env
.env.local
.env.*.local

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# OS
.DS_Store
Thumbs.db

# Logs
*.log
```

### 0.3 Delete Duplicate `frontend/page.tsx`

`frontend/page.tsx` (root level, 372 lines) is NOT used by Next.js. Only `frontend/app/page.tsx` is served.

```bash
rm frontend/page.tsx
```

### 0.4 Initial Commit

```bash
git add .
git commit -m "Initial commit: project baseline before implementation"
```

---

## Phase 1: Backend Core Fixes

### 1.1 Create Configuration Module

**File:** `backend/app/config.py` (NEW)

```python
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
```

> **REV2 FIX #1:** `CORS_ORIGINS` now strips whitespace from each origin to handle env vars with spaces after commas.

**Estimated time:** 15 min

---

### 1.2 Rewrite `plc_service.py` — Input-Only, Config-Driven, Async-Safe

**File:** `backend/app/services/plc_service.py` (REWRITE)

```python
"""
PLC Service for Modbus TCP communication with industrial PLCs.
Reads input status from PLC memory word %MW0 only.
%MW1 (output register) is reserved for future use.
"""

import asyncio
import time
import logging
import threading
from typing import Dict, List, Optional

from pymodbus.client import ModbusTcpClient
from pymodbus.exceptions import ModbusException

from app.config import settings

logger = logging.getLogger(__name__)

INPUT_BITS_PER_REGISTER = 16


class PLCConfig:
    def __init__(self, name: str, host: str, port: int = 502):
        self.name = name
        self.host = host
        self.port = port
        self.connection_string = f"{host}:{port}"


class PLCInputStatus:
    def __init__(self, bit_position: int, is_on: bool, description: str = ""):
        self.bit_position = bit_position
        self.is_on = is_on
        self.description = description

    def to_dict(self) -> dict:
        return {
            "bit_position": self.bit_position,
            "is_on": self.is_on,
            "description": self.description,
            "label": f"I0.{self.bit_position}",
        }


class PLCData:
    def __init__(self, plc_name: str, timestamp: float):
        self.plc_name = plc_name
        self.timestamp = timestamp
        self.inputs: List[PLCInputStatus] = []
        self.input_register_value: int = 0
        self.connection_status = "connected"
        self.error_message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "plc_name": self.plc_name,
            "timestamp": self.timestamp,
            "inputs": [inp.to_dict() for inp in self.inputs],
            "input_register_value": self.input_register_value,
            "connection_status": self.connection_status,
            "error_message": self.error_message,
            "total_inputs_on": sum(1 for inp in self.inputs if inp.is_on),
            "total_inputs": max(len(self.inputs), INPUT_BITS_PER_REGISTER),
        }


class PLCService:

    PLC1_CONFIG = PLCConfig(
        "PLC 1 - Thermal Boiler",
        settings.PLC1_HOST,
        settings.PLC_PORT,
    )
    PLC2_CONFIG = PLCConfig(
        "PLC 2 - Chiller System",
        settings.PLC2_HOST,
        settings.PLC_PORT,
    )

    PLC1_INPUT_DESCRIPTIONS = [
        "Thermal boiler pumps running",
        "Thermal boiler blower fan running",
        "Thermal boiler burner running",
        "No fault/lockout/fluid error/gas leak",
        "Spinner cleaning oven cycle started",
        "Spinner cleaning oven no post burner fault",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
    ]

    PLC2_INPUT_DESCRIPTIONS = [
        "Chiller supply water pump is on",
        "Chiller main distribution water pump is on",
        "Chiller side distribution water pump is on",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
        "",
    ]

    def __init__(self):
        self._clients: Dict[str, ModbusTcpClient] = {}
        self._last_data: Dict[str, PLCData] = {}
        self._lock = threading.Lock()

    def _get_client(self, config: PLCConfig) -> ModbusTcpClient:
        if config.name not in self._clients:
            client = ModbusTcpClient(
                host=config.host,
                port=config.port,
                timeout=settings.MODBUS_TIMEOUT,
                retries=settings.MODBUS_RETRIES,
            )
            self._clients[config.name] = client
        return self._clients[config.name]

    async def _async_connect(self, client: ModbusTcpClient) -> bool:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, client.connect)

    async def read_plc_data(
        self, config: PLCConfig, input_descriptions: List[str]
    ) -> PLCData:
        timestamp = time.time()
        data = PLCData(config.name, timestamp)
        client = self._get_client(config)

        try:
            if not client.connected:
                connected = await self._async_connect(client)
                if not connected:
                    data.connection_status = "disconnected"
                    data.error_message = (
                        f"Failed to connect to {config.connection_string}"
                    )
                    data.input_register_value = 0
                    logger.warning(
                        "Failed to connect to %s at %s",
                        config.name,
                        config.connection_string,
                    )
                    self._populate_disconnected_inputs(data, input_descriptions)
                    self._last_data[config.name] = data
                    return data

            data.connection_status = "connected"
            logger.info(
                "Connected to %s at %s", config.name, config.connection_string
            )

            loop = asyncio.get_running_loop()
            result = await loop.run_in_executor(
                None,
                lambda: client.read_holding_registers(
                    address=settings.INPUT_REGISTER_ADDRESS,
                    count=settings.INPUT_REGISTER_COUNT,
                    slave=settings.MODBUS_SLAVE_ID,
                ),
            )

            if result.isError():
                data.connection_status = "error"
                data.error_message = f"Error reading registers: {result}"
                data.input_register_value = 0
                logger.error("Error reading from %s: %s", config.name, result)
                self._populate_disconnected_inputs(data, input_descriptions)
                self._last_data[config.name] = data
                return data

            register_value = result.registers[0]
            data.input_register_value = register_value

            logger.info(
                "%s - MW0: 0x%04X = %d",
                config.name,
                register_value,
                register_value,
            )

            for bit in range(INPUT_BITS_PER_REGISTER):
                is_on = bool((register_value >> bit) & 1)
                description = (
                    input_descriptions[bit]
                    if bit < len(input_descriptions)
                    else ""
                )
                data.inputs.append(PLCInputStatus(bit, is_on, description))

            logger.info(
                "%s - Total inputs ON: %d/%d",
                config.name,
                data.to_dict()["total_inputs_on"],
                INPUT_BITS_PER_REGISTER,
            )

        except ModbusException as e:
            data.connection_status = "error"
            data.error_message = f"Modbus error: {str(e)}"
            data.input_register_value = 0
            self._populate_disconnected_inputs(data, input_descriptions)
            logger.error("Modbus error for %s: %s", config.name, e)
        except Exception as e:
            data.connection_status = "error"
            data.error_message = f"Unexpected error: {str(e)}"
            data.input_register_value = 0
            self._populate_disconnected_inputs(data, input_descriptions)
            logger.error("Unexpected error for %s: %s", config.name, e)

        self._last_data[config.name] = data
        return data

    def _populate_disconnected_inputs(
        self, data: PLCData, descriptions: List[str]
    ) -> None:
        for bit in range(INPUT_BITS_PER_REGISTER):
            description = descriptions[bit] if bit < len(descriptions) else ""
            data.inputs.append(PLCInputStatus(bit, False, description))

    async def get_plc1_data(self) -> PLCData:
        return await self.read_plc_data(
            self.PLC1_CONFIG, self.PLC1_INPUT_DESCRIPTIONS
        )

    async def get_plc2_data(self) -> PLCData:
        return await self.read_plc_data(
            self.PLC2_CONFIG, self.PLC2_INPUT_DESCRIPTIONS
        )

    async def get_all_plc_data(self) -> Dict[str, dict]:
        tasks = [self.get_plc1_data(), self.get_plc2_data()]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        plc_data = {}
        for i, result in enumerate(results):
            config = [self.PLC1_CONFIG, self.PLC2_CONFIG][i]
            if isinstance(result, Exception):
                plc_data[config.name] = {
                    "plc_name": config.name,
                    "timestamp": 0,
                    "connection_status": "error",
                    "error_message": str(result),
                    "inputs": [],
                    "input_register_value": 0,
                    "total_inputs_on": 0,
                    "total_inputs": settings.INPUT_BIT_COUNT,
                }
            else:
                plc_data[config.name] = result.to_dict()

        return plc_data

    def get_last_data(self, plc_name: str) -> Optional[dict]:
        if plc_name in self._last_data:
            return self._last_data[plc_name].to_dict()
        return None

    def close_all(self):
        for name, client in self._clients.items():
            try:
                if client.connected:
                    client.close()
                    logger.info("Closed connection to %s", name)
            except Exception as e:
                logger.error("Error closing connection to %s: %s", name, e)
        self._clients.clear()


_plc_service: Optional[PLCService] = None
_service_lock = threading.Lock()


def get_plc_service() -> PLCService:
    global _plc_service
    if _plc_service is None:
        with _service_lock:
            if _plc_service is None:
                _plc_service = PLCService()
    return _plc_service
```

**Changes from original plan (Revision 1):**

| # | Issue | Fix |
|---|-------|-----|
| 2 | `asyncio.get_event_loop()` deprecated in Python 3.10+ | Changed to `asyncio.get_running_loop()` |
| 3 | Disconnected PLC returns `total_inputs: 0` (empty inputs list) | Added `_populate_disconnected_inputs()` — always returns 16 inputs with `is_on: false` |
| 4 | `PLCData.to_dict()` computes `total_inputs` as `len(self.inputs)` which could be 0 | Changed to `max(len(self.inputs), INPUT_BITS_PER_REGISTER)` — guarantees 16 |
| 5 | Singleton not thread-safe | Added `threading.Lock()` with double-checked locking in `get_plc_service()` |

**Estimated time:** 1 hr

---

### 1.3 Clean Up API Endpoints

**File:** `backend/app/api/endpoints/plc.py` (REWRITE)

```python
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
```

**Estimated time:** 30 min

---

### 1.4 Rewrite `main.py` — Lifespan, Logging, CORS from Config

**File:** `backend/app/main.py` (REWRITE)

```python
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.endpoints import plc
from app.config import settings
from app.services.plc_service import get_plc_service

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
    yield
    logger.info("Shutting down - closing PLC connections")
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


@app.get("/health")
async def health():
    return {"status": "ok"}
```

**Estimated time:** 20 min

---

### 1.5 Update `requirements.txt`

**File:** `backend/requirements.txt` (UPDATE)

```text
fastapi==0.109.0
uvicorn[standard]==0.27.0
pymodbus==3.6.3
pydantic==2.5.3
```

**Removed:** `python-multipart==0.0.6` (unused), `python-dotenv==1.0.0` (unused)

> **Note:** `pydantic` is kept because FastAPI depends on it. Even though we use plain classes in our service layer, it's explicitly pinned for version control.

**Estimated time:** 2 min

---

### 1.6 Update `backend/Dockerfile`

**File:** `backend/Dockerfile` (UPDATE)

```dockerfile
FROM python:3.11-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Estimated time:** 2 min

---

### 1.7 Update `.env.docker` and `.env.example`

**File:** `.env.docker` (UPDATE)

```env
# PLC Configuration
PLC1_HOST=10.130.40.10
PLC2_HOST=10.130.40.20
PLC_PORT=502

# Server Configuration
HOST=0.0.0.0
PORT=8000
LOG_LEVEL=info

# CORS (comma-separated, no spaces)
CORS_ORIGINS=https://plc.askiiot.online,http://localhost:3100

# Modbus Tuning
MODBUS_TIMEOUT=5.0
MODBUS_RETRIES=3
MODBUS_SLAVE_ID=1
INPUT_REGISTER_ADDRESS=0
```

**File:** `backend/.env.example` (UPDATE — same content)

**Estimated time:** 5 min

---

## Phase 2: Frontend Core Fixes

### 2.1 Rewrite `frontend/app/page.tsx` — Input-Only, Bug Fixes

**File:** `frontend/app/page.tsx` (REWRITE)

```tsx
'use client';

import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Activity,
  Zap,
  RefreshCw,
  AlertCircle,
  CheckCircle,
  XCircle,
  ExternalLink,
} from 'lucide-react';

interface PLCInput {
  bit_position: number;
  is_on: boolean;
  description: string;
  label: string;
}

interface PLCData {
  plc_name: string;
  timestamp: number;
  inputs: PLCInput[];
  input_register_value: number;
  connection_status: string;
  error_message: string | null;
  total_inputs_on: number;
  total_inputs: number;
}

interface PLCStatusResponse {
  plcs: Record<string, PLCData>;
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8100';
const REFRESH_INTERVAL_MS = 5000;
const LOOM_PANEL_URL = process.env.NEXT_PUBLIC_LOOM_PANEL_URL || '';
const LOOM_PANEL_LABEL = process.env.NEXT_PUBLIC_LOOM_PANEL_LABEL || '';

export default function PLCMonitorPage() {
  const [plc1Data, setPlc1Data] = useState<PLCData | null>(null);
  const [plc2Data, setPlc2Data] = useState<PLCData | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const isFetchingRef = useRef(false);
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const fetchPLCData = useCallback(async (isManualRefresh = false) => {
    if (isFetchingRef.current) return;
    isFetchingRef.current = true;

    if (isManualRefresh) {
      setRefreshing(true);
    }

    try {
      const response = await fetch(`${API_BASE_URL}/api/plc/status`);
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      const data: PLCStatusResponse = await response.json();

      setPlc1Data(data.plcs['PLC 1 - Thermal Boiler'] || null);
      setPlc2Data(data.plcs['PLC 2 - Chiller System'] || null);
      setLastUpdated(new Date());
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to fetch PLC data'
      );
    } finally {
      setInitialLoading(false);
      setRefreshing(false);
      isFetchingRef.current = false;
    }
  }, []);

  useEffect(() => {
    fetchPLCData();

    if (autoRefresh) {
      const scheduleNext = () => {
        timeoutRef.current = setTimeout(async () => {
          await fetchPLCData();
          scheduleNext();
        }, REFRESH_INTERVAL_MS);
      };
      scheduleNext();
    }

    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
      }
    };
  }, [autoRefresh, fetchPLCData]);

  const formatTime = (date: Date | null) => {
    if (!date) return 'Never';
    return date.toLocaleTimeString('en-US', {
      hour12: true,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'connected':
        return <CheckCircle className="w-5 h-5 text-green-500" />;
      case 'disconnected':
        return <XCircle className="w-5 h-5 text-red-500" />;
      case 'error':
        return <AlertCircle className="w-5 h-5 text-orange-500" />;
      default:
        return <RefreshCw className="w-5 h-5 text-gray-400" />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'connected':
        return 'bg-green-500';
      case 'disconnected':
        return 'bg-red-500';
      case 'error':
        return 'bg-orange-500';
      default:
        return 'bg-gray-400';
    }
  };

  const PLCPanel = ({ data }: { data: PLCData | null }) => {
    if (!data) {
      return (
        <div className="card flex items-center justify-center h-64">
          <div className="text-center">
            <RefreshCw className="w-8 h-8 animate-spin mx-auto mb-2 text-gray-400" />
            <p className="text-gray-500">
              {initialLoading ? 'Connecting...' : 'No data available'}
            </p>
          </div>
        </div>
      );
    }

    const activePercent =
      data.total_inputs > 0
        ? Math.round((data.total_inputs_on / data.total_inputs) * 100)
        : 0;

    const binaryString = Array.from({ length: 16 }, (_, i) => {
      const bit = 15 - i;
      return (data.input_register_value >> bit) & 1 ? '1' : '0';
    }).join('');

    return (
      <div className="card">
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center space-x-3">
            <div
              className={`w-3 h-3 rounded-full ${getStatusColor(data.connection_status)} ${data.connection_status === 'connected' ? 'animate-pulse' : ''}`}
            />
            <h3 className="text-lg font-bold">{data.plc_name}</h3>
          </div>
          <div className="flex items-center space-x-2">
            {getStatusIcon(data.connection_status)}
          </div>
        </div>

        {/* Error Message */}
        {data.error_message && (
          <div className="mb-4 p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg">
            <div className="flex items-center space-x-2 text-red-700 dark:text-red-300">
              <AlertCircle className="w-4 h-4" />
              <span className="text-sm">{data.error_message}</span>
            </div>
          </div>
        )}

        {/* Stats */}
        <div className="grid grid-cols-3 gap-4 mb-4">
          <div className="p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
            <div className="text-2xl font-bold text-blue-600">
              {data.total_inputs_on}
            </div>
            <div className="text-xs text-gray-600 dark:text-gray-400">
              Inputs ON
            </div>
          </div>
          <div className="p-3 bg-gray-50 dark:bg-gray-700 rounded-lg">
            <div className="text-2xl font-bold">{data.total_inputs}</div>
            <div className="text-xs text-gray-600 dark:text-gray-400">
              Total Inputs
            </div>
          </div>
          <div className="p-3 bg-purple-50 dark:bg-purple-900/20 rounded-lg">
            <div className="text-2xl font-bold text-purple-600">
              {activePercent}%
            </div>
            <div className="text-xs text-gray-600 dark:text-gray-400">
              Active
            </div>
          </div>
        </div>

        {/* Input Register Value */}
        <div className="mb-4 p-3 bg-gray-50 dark:bg-gray-700 rounded-lg">
          <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2">
            INPUT REGISTER
          </div>
          <div>
            <div className="text-xs text-gray-500">
              %MW0 (Inputs I0.0 - I0.15)
            </div>
            <div className="font-mono text-sm">
              0x
              {data.input_register_value
                .toString(16)
                .toUpperCase()
                .padStart(4, '0')}
            </div>
          </div>
        </div>

        {/* Input Status Grid */}
        <div>
          <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2">
            INPUT STATUS
          </div>
          <div className="grid grid-cols-4 gap-2">
            {data.inputs.map((input) => (
              <div
                key={input.bit_position}
                className={`
                  p-2 rounded-lg text-xs transition-all duration-200
                  ${
                    input.is_on
                      ? 'bg-green-100 dark:bg-green-900/30 border-2 border-green-500'
                      : 'bg-gray-100 dark:bg-gray-700 border-2 border-gray-300 dark:border-gray-600'
                  }
                `}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold">{input.label}</span>
                  <div
                    className={`w-2 h-2 rounded-full ${input.is_on ? 'bg-green-500 animate-pulse' : 'bg-gray-400'}`}
                  />
                </div>
                {input.description && (
                  <div
                    className={`text-xs ${input.is_on ? 'text-green-700 dark:text-green-300' : 'text-gray-500'}`}
                  >
                    {input.description}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Binary View */}
        <div className="mt-4 p-3 bg-gray-900 dark:bg-black rounded-lg">
          <div className="text-xs font-semibold text-gray-400 mb-2">
            BINARY VIEW
          </div>
          <div className="space-y-1 font-mono text-xs">
            <div className="flex items-center space-x-2">
              <span className="text-gray-500">%MW0:</span>
              <span className="text-green-400">{binaryString}</span>
              <span className="text-gray-500 text-xs">(I0.15 - I0.0)</span>
            </div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="min-h-screen p-6">
      {/* Header */}
      <header className="mb-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="p-2 bg-blue-100 dark:bg-blue-900 rounded-lg">
              <Zap className="w-8 h-8 text-blue-600" />
            </div>
            <div>
              <h1 className="text-3xl font-bold">
                PLC Monitoring Dashboard
              </h1>
              <p className="text-gray-600 dark:text-gray-400">
                Real-time Modbus TCP monitoring &bull; Thermal Boiler &amp;
                Chiller Systems
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-4">
            {/* Auto Refresh Toggle */}
            <button
              onClick={() => setAutoRefresh(!autoRefresh)}
              className={`
                px-4 py-2 rounded-lg flex items-center space-x-2 transition-all
                ${
                  autoRefresh
                    ? 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-300'
                    : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-400'
                }
              `}
            >
              <RefreshCw className="w-4 h-4" />
              <span className="text-sm font-medium">
                {autoRefresh ? 'Auto-Refresh: ON' : 'Auto-Refresh: OFF'}
              </span>
            </button>

            {/* Manual Refresh */}
            <button
              onClick={() => fetchPLCData(true)}
              disabled={refreshing}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 flex items-center space-x-2"
            >
              <RefreshCw
                className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`}
              />
              <span className="text-sm font-medium">Refresh</span>
            </button>

            {/* Last Updated */}
            <div className="text-sm text-gray-500">
              <div className="text-xs">Last Updated</div>
              <div className="font-medium">{formatTime(lastUpdated)}</div>
            </div>
          </div>
        </div>

        {/* Error Banner */}
        {error && (
          <div className="mt-4 p-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg">
            <div className="flex items-center space-x-2 text-red-700 dark:text-red-300">
              <AlertCircle className="w-5 h-5" />
              <span>{error}</span>
            </div>
          </div>
        )}
      </header>

      {/* Main Content */}
      <main className="space-y-6">
        {/* PLC Panels */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <PLCPanel data={plc1Data} />
          <PLCPanel data={plc2Data} />
        </div>

        {/* System Overview */}
        <div className="card">
          <h3 className="text-lg font-bold mb-4 flex items-center">
            <Activity className="w-5 h-5 mr-2" />
            System Overview
          </h3>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 bg-gradient-to-br from-blue-500 to-blue-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {(plc1Data?.total_inputs_on || 0) +
                  (plc2Data?.total_inputs_on || 0)}
              </div>
              <div className="text-sm opacity-80">Total Active Inputs</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-green-500 to-green-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {plc1Data?.connection_status === 'connected' &&
                plc2Data?.connection_status === 'connected'
                  ? '2/2'
                  : plc1Data?.connection_status === 'connected' ||
                      plc2Data?.connection_status === 'connected'
                    ? '1/2'
                    : '0/2'}
              </div>
              <div className="text-sm opacity-80">PLCs Connected</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-purple-500 to-purple-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {plc1Data?.total_inputs_on || 0}
              </div>
              <div className="text-sm opacity-80">Thermal Boiler Active</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-orange-500 to-orange-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {plc2Data?.total_inputs_on || 0}
              </div>
              <div className="text-sm opacity-80">
                Chiller System Active
              </div>
            </div>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="mt-8 text-center text-sm text-gray-500 dark:text-gray-400">
        <p>PLC Monitoring Dashboard &bull; Modbus TCP Protocol</p>
        {LOOM_PANEL_URL && (
          <div className="mt-4 p-4 bg-gradient-to-r from-indigo-500 to-purple-600 rounded-lg inline-block">
            <a
              href={LOOM_PANEL_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center space-x-2 text-white hover:text-indigo-100 transition-colors"
            >
              <ExternalLink className="w-4 h-4" />
              <span className="font-semibold">
                {LOOM_PANEL_LABEL || 'Operating Panel'}
              </span>
            </a>
          </div>
        )}
      </footer>
    </div>
  );
}
```

**Changes from original plan (Revision 1):**

| # | Issue | Fix |
|---|-------|-----|
| 6 | `isFetching` as `useState` causes stale closure in `useCallback([])` — double-fetch guard never works | Changed to `useRef` — ref is not captured in closure, always reads current value |
| 7 | `loading` state flashes true/false on every 5s auto-refresh, causing all panels to show spinners | Split into `initialLoading` (only first load) and `refreshing` (only manual refresh button). Auto-refresh is silent. |
| 8 | `Server` icon imported but never used after removing host display | Removed `Server` from imports |
| 9 | Connection status dot `animate-pulse` on disconnected/error PLCs looks misleading | Pulse animation only applied when `connected` |
| 10 | Empty PLC panel shows "Loading..." even when disconnected | Shows "Connecting..." during initial load, "No data available" after first failed load |

**Estimated time:** 1 hr

---

### 2.2 Update `docker-compose.yml`

**File:** `docker-compose.yml` (UPDATE)

```yaml
services:
  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile
    container_name: plc-backend
    ports:
      - "8100:8000"
    env_file:
      - .env.docker
    environment:
      - HOST=0.0.0.0
      - PORT=8000
    restart: unless-stopped
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 10s
    networks:
      - plc-net

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile
      args:
        NEXT_PUBLIC_API_URL: https://plc-api.askiiot.online
        NEXT_PUBLIC_LOOM_PANEL_URL: http://10.130.70.10:80
        NEXT_PUBLIC_LOOM_PANEL_LABEL: "Loom 3 Operating Panel"
    container_name: plc-frontend
    ports:
      - "3100:3000"
    environment:
      - NEXT_PUBLIC_API_URL=https://plc-api.askiiot.online
    depends_on:
      backend:
        condition: service_healthy
    restart: unless-stopped
    networks:
      - plc-net

networks:
  plc-net:
    driver: bridge
```

**Estimated time:** 5 min

---

## Phase 3: Backend API & Lifecycle Cleanup

Already handled by Phase 1 (1.3 removes redundant endpoints, 1.4 adds lifespan and logging).

---

## Phase 4: Security Hardening

### 4.1 CORS Restricted to Known Origins

Already done in Phase 1.4 — `settings.CORS_ORIGINS` from env var.

### 4.2 Add API Key Authentication (Optional)

**File:** `backend/app/config.py` — add to Settings class:
```python
API_KEY: str = os.environ.get("API_KEY", "")
```

**File:** `backend/app/main.py` — add AFTER the CORS middleware:

```python
from starlette.requests import Request
from starlette.responses import JSONResponse


@app.middleware("http")
async def api_key_auth(request: Request, call_next):
    if request.url.path == "/health":
        return await call_next(request)

    if settings.API_KEY:
        api_key = request.headers.get("X-API-Key")
        if api_key != settings.API_KEY:
            return JSONResponse(
                status_code=401,
                content={"detail": "Invalid or missing API key"},
            )

    return await call_next(request)
```

> **REV2 FIX #11:** Removed `query_params.get("api_key")` — API keys in URLs are logged in server access logs and browser history, which is a security risk.

**Frontend** `page.tsx` — update fetch:
```typescript
const headers: HeadersInit = {};
const apiKey = process.env.NEXT_PUBLIC_API_KEY;
if (apiKey) {
  headers['X-API-Key'] = apiKey;
}
const response = await fetch(`${API_BASE_URL}/api/plc/status`, { headers });
```

**`docker-compose.yml`** — add build arg:
```yaml
NEXT_PUBLIC_API_KEY: ${API_KEY:-}
```

**`.env.docker`:**
```env
API_KEY=
```

> When `API_KEY` is empty (default), authentication is disabled. Set a value to enable.

**Estimated time:** 1.5 hrs

### 4.3 Remove Internal IP Exposure

Already done in Phase 2.1.

---

## Phase 5: Reliability Improvements

### 5.1 Add Reconnect Logic to PLC Service

**File:** `backend/app/services/plc_service.py` — modifications to existing code from Phase 1.2.

Add to `__init__`:
```python
self._connection_failures: Dict[str, int] = {}
self._max_failures_before_reset = 3
```

Replace `_get_client` method:
```python
def _get_client(self, config: PLCConfig) -> ModbusTcpClient:
    failures = self._connection_failures.get(config.name, 0)
    if failures >= self._max_failures_before_reset:
        old_client = self._clients.pop(config.name, None)
        if old_client:
            try:
                if old_client.connected:
                    old_client.close()
            except Exception:
                pass
        self._connection_failures[config.name] = 0
        logger.info(
            "Reset client for %s after %d failures",
            config.name,
            failures,
        )

    if config.name not in self._clients:
        client = ModbusTcpClient(
            host=config.host,
            port=config.port,
            timeout=settings.MODBUS_TIMEOUT,
            retries=settings.MODBUS_RETRIES,
        )
        self._clients[config.name] = client
    return self._clients[config.name]
```

In `read_plc_data`, add after the disconnected return (line where `return data` for failed connect):
```python
self._connection_failures[config.name] = (
    self._connection_failures.get(config.name, 0) + 1
)
```

Add after the isError return:
```python
self._connection_failures[config.name] = (
    self._connection_failures.get(config.name, 0) + 1
)
```

Add after successful register read (after the `for bit in range(...)` loop):
```python
self._connection_failures[config.name] = 0
```

Add in both except blocks:
```python
self._connection_failures[config.name] = (
    self._connection_failures.get(config.name, 0) + 1
)
```

**Estimated time:** 45 min

### 5.2 Add Stale Data Caching

**File:** `backend/app/services/plc_service.py` — modifications to existing code.

Add to `__init__`:
```python
self._cache_ttl: float = 2.0
```

Replace `get_plc1_data`:
```python
async def get_plc1_data(self) -> PLCData:
    cached = self._last_data.get(self.PLC1_CONFIG.name)
    if (
        cached
        and cached.connection_status == "connected"
        and (time.time() - cached.timestamp) < self._cache_ttl
    ):
        return cached
    return await self.read_plc_data(
        self.PLC1_CONFIG, self.PLC1_INPUT_DESCRIPTIONS
    )
```

Replace `get_plc2_data`:
```python
async def get_plc2_data(self) -> PLCData:
    cached = self._last_data.get(self.PLC2_CONFIG.name)
    if (
        cached
        and cached.connection_status == "connected"
        and (time.time() - cached.timestamp) < self._cache_ttl
    ):
        return cached
    return await self.read_plc_data(
        self.PLC2_CONFIG, self.PLC2_INPUT_DESCRIPTIONS
    )
```

> **REV2 FIX #12:** Removed `_cache_timestamps` dict (was declared but never used — timestamps come from `PLCData.timestamp`). Added `connection_status == "connected"` check — don't serve cached error data.

**Estimated time:** 30 min

---

## Phase 6: Code Quality & DevOps

### 6.1 Fix `tsconfig.json` Target

**File:** `frontend/tsconfig.json` — change line 3:

```json
"target": "es2017",
```

Rest of file stays the same.

**Estimated time:** 1 min

### 6.2 Add Favicon

**File:** `frontend/app/layout.tsx` — add `icons` to metadata:

```tsx
export const metadata: Metadata = {
  title: 'PLC Monitoring Dashboard',
  description: 'Real-time Modbus TCP monitoring for Thermal Boiler and Chiller Systems',
  icons: {
    icon: '/favicon.ico',
  },
}
```

Place a `favicon.ico` in `frontend/public/`.

**Estimated time:** 10 min

### 6.3 Commits After Each Phase

```bash
git add . && git commit -m "Phase 0: project setup - git init, .gitignore, remove duplicate"
git add . && git commit -m "Phase 1: backend core - config module, MW0-only reads, async connect, lifespan"
git add . && git commit -m "Phase 2: frontend core - MW0-only display, bug fixes, no IP exposure"
git add . && git commit -m "Phase 4: security - CORS restriction, API key auth support"
git add . && git commit -m "Phase 5: reliability - reconnect logic, stale data caching"
git add . && git commit -m "Phase 6: code quality - tsconfig target, favicon"
```

---

## Phase 7: Nice-to-Haves (Future)

| # | Task | Effort | Prerequisite |
|---|------|--------|-------------|
| N1 | Component decomposition (PLCPanel, InputGrid, BinaryView, StatsCard) | 2 hrs | Phase 2 |
| N2 | Historical data logging (SQLite) | 4 hrs | Phase 5 |
| N3 | Alarm/notification system (email/Telegram) | 3 hrs | N2 |
| N4 | WebSocket/SSE for real-time push | 4 hrs | Phase 5 |
| N5 | Input description config file (JSON) | 2 hrs | Phase 1 |
| N6 | Dynamic PLC add/remove | 4 hrs | N5 |
| N7 | Dark/light theme toggle | 1 hr | Phase 2 |
| N8 | Color-coded fault inputs (red for I0.3) | 30 min | Phase 2 |
| N9 | Unit tests for PLC service | 4 hrs | Phase 1 |
| N10 | CI/CD pipeline (GitHub Actions) | 2 hrs | Phase 0 |
| N11 | %MW1 Output Register support (write) | 4 hrs | Phase 2 |
| N12 | Output register UI (toggle controls) | 4 hrs | N11 |
| N13 | Grafana integration via InfluxDB | 2 hrs | N2 |
| N14 | Mobile-optimized operator view | 4 hrs | N1 |
| N15 | Export to CSV/PDF for shift reports | 3 hrs | N2 |
| N16 | Mock mode for local development without PLCs | 2 hrs | Phase 1 |

---

## Deployment Strategy

> **REV2 FIX #13:** Original plan had no deployment strategy. Backend and frontend must deploy simultaneously because the API response shape changes completely.

### Problem
Phase 1 changes the backend response from:
```json
{
  "holding_registers": {0: 1234, 1: 5678},
  "inputs": [{"address": 0, "label": "I0.0"}, ...]
}
```
to:
```json
{
  "input_register_value": 1234,
  "inputs": [{"bit_position": 0, "label": "I0.0"}, ...]
}
```

If only the backend deploys, the old frontend breaks. If only the frontend deploys, the old backend breaks.

### Strategy: Simultaneous Deploy

```bash
# Build both images first (no downtime during build)
docker compose build

# Stop and restart both together
docker compose down
docker compose up -d

# Verify
docker compose logs -f --tail=50
```

### Rollback

If something breaks after deploy:
```bash
# Rollback to previous version
git log --oneline -5          # Find the commit before the phase
git checkout <commit-hash>    # Checkout old code
docker compose build           # Rebuild
docker compose down            # Stop broken version
docker compose up -d           # Start old version
git checkout main              # Return to latest
```

---

## Execution Order Summary

```
Phase 0 (15 min) ─── git init, .gitignore, delete duplicate, initial commit
    │
Phase 1 (2.5 hrs) ── backend core fixes
    ├── 1.1 config.py (new)
    ├── 1.2 plc_service.py (rewrite) ─────────── depends on 1.1
    ├── 1.3 plc.py endpoints (rewrite) ───────── depends on 1.2
    ├── 1.4 main.py (rewrite) ────────────────── depends on 1.1, 1.2
    ├── 1.5 requirements.txt (update)
    ├── 1.6 Dockerfile (update) ──────────────── depends on 1.5
    └── 1.7 .env.docker / .env.example (update) ── depends on 1.1
    │
    └── SIMULTANEOUS DEPLOY with Phase 2 ──────── both must go live together
    │
Phase 2 (1.5 hrs) ── frontend core fixes
    ├── 2.1 app/page.tsx (rewrite) ───────────── depends on 1.2 (new data shape)
    └── 2.2 docker-compose.yml (update) ──────── depends on 2.1
    │
Phase 3 (0 min) ─── already handled by 1.3 and 1.4
    │
Phase 4 (1.5 hrs) ── security
    ├── 4.1 CORS ─────────────────────────────── already done in 1.4
    ├── 4.2 API key auth (optional) ──────────── depends on 1.1
    └── 4.3 Remove IP exposure ───────────────── already done in 2.1
    │
Phase 5 (1.5 hrs) ── reliability
    ├── 5.1 Reconnect logic ──────────────────── depends on 1.2
    └── 5.2 Stale data caching ───────────────── depends on 1.2
    │
Phase 6 (15 min) ─── code quality
    ├── 6.1 tsconfig.json target
    ├── 6.2 Favicon + layout metadata
    └── 6.3 Commits after each phase
```

**Total estimated time for Phases 0-6: ~7.5 hours**

---

## Verification Checklist

### After Phase 1
- [ ] Backend starts without errors: `docker compose up backend`
- [ ] Logs show env vars loaded: `docker compose logs backend | grep "Starting PLC"`
- [ ] `/health` returns `{"status": "ok"}`: `curl http://localhost:8100/health`
- [ ] `/api/plc/status` returns new shape:
  ```bash
  curl -s http://localhost:8100/api/plc/status | python3 -m json.tool
  ```
- [ ] Response contains `input_register_value` (not `holding_registers`)
- [ ] Response contains `bit_position` (not `address`)
- [ ] Each PLC has exactly 16 inputs with labels `I0.0` through `I0.15`
- [ ] Disconnected PLC still returns `total_inputs: 16` (not 0)
- [ ] Disconnected PLC inputs all show `is_on: false`
- [ ] Only `/api/plc/status` endpoint exists (`/plc1`, `/plc2`, `/all`, `/health` under `/api/plc/` return 404)
- [ ] `docker compose down` logs "Shutting down - closing PLC connections"

### After Phase 2
- [ ] Dashboard shows 16 input cells per PLC (not 24)
- [ ] Only `%MW0` shown in register display (no `%MW1`)
- [ ] Binary view shows 1 row (not 2)
- [ ] Disconnected PLC shows `0%` (not `NaN%`)
- [ ] Manual refresh spinner spins only during fetch, stops after
- [ ] Auto-refresh button does NOT spin — static icon
- [ ] Auto-refresh does NOT cause panel flash/spinner every 5s
- [ ] No PLC IP addresses visible in browser page source (Ctrl+U)
- [ ] `frontend/page.tsx` (root duplicate) is deleted
- [ ] Loom 3 link shows (env var set in docker-compose)
- [ ] Connection status dot pulses only for connected PLCs, not disconnected/error

### After Phase 4
- [ ] CORS rejects requests from unknown origins
- [ ] With `API_KEY` set, requests without `X-API-Key` header return 401
- [ ] With `API_KEY` empty (default), all requests pass through

### After Phase 5
- [ ] Backend recovers after PLC disconnect/reconnect (check logs for "Reset client")
- [ ] Rapid page refreshes within 2s serve cached data (check logs — fewer PLC reads)
- [ ] Failed reads don't serve cached error data (cache only stores connected state)

### Final
- [ ] `docker compose up -d` starts everything cleanly
- [ ] `docker compose logs -f` shows startup with config info and no errors
- [ ] All verification items pass
- [ ] Git log shows clean commits per phase

---

## Revision 1 Issues Fixed

| # | Issue | Where | What Was Wrong | Fix in Rev 2 |
|---|-------|-------|----------------|--------------|
| 1 | CORS_ORIGINS whitespace | `config.py` | `split(",")` includes spaces after commas | Added `.strip()` per origin |
| 2 | `asyncio.get_event_loop()` deprecated | `plc_service.py` | Deprecated in Python 3.10+ | Changed to `asyncio.get_running_loop()` |
| 3 | Disconnected PLC `total_inputs: 0` | `plc_service.py` | Empty inputs list → `total_inputs: 0` → frontend shows "0" total | Added `_populate_disconnected_inputs()` + `max(len, 16)` in `to_dict()` |
| 4 | `PLCData.to_dict()` total_inputs unreliable | `plc_service.py` | `len(self.inputs)` can be 0 on error | Changed to `max(len(self.inputs), INPUT_BITS_PER_REGISTER)` |
| 5 | Singleton not thread-safe | `plc_service.py` | Race condition on first concurrent call | Added `threading.Lock()` with double-checked locking |
| 6 | `isFetching` stale closure | `page.tsx` | `useState` in `useCallback([])` closure always sees `false` | Changed to `useRef` — not captured in closure |
| 7 | Loading flash every 5s | `page.tsx` | `setLoading(true)` on every auto-refresh causes panel spinners | Split into `initialLoading` (first load) + `refreshing` (manual only) |
| 8 | Unused `Server` import | `page.tsx` | Imported but removed from JSX when host display was removed | Removed from imports |
| 9 | Status dot pulses on disconnected PLCs | `page.tsx` | `animate-pulse` applied unconditionally to all states | Conditional: only pulses when `connected` |
| 10 | Empty panel says "Loading..." when disconnected | `page.tsx` | No distinction between initial load and no-data | Shows "Connecting..." during initial load, "No data available" after |
| 11 | API key in query params | `main.py` | Security risk — logged in access logs | Removed `query_params.get("api_key")`, header only |
| 12 | `_cache_timestamps` declared but unused | `plc_service.py` | Dead code in Phase 5.2 | Removed; use `PLCData.timestamp` directly. Added `connected` check. |
| 13 | No deployment strategy | Plan level | Backend+frontend API shape change requires simultaneous deploy | Added deployment strategy section |
