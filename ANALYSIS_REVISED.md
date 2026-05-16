# PLC Monitoring Dashboard — Revised Master Analysis

**Date:** 2026-05-16
**Revision:** 3 (consolidates ANALYSIS.md by Hermes/qwen3.6-plus and ANALYSIS_v2.md, plus new findings)
**Project:** `/mnt/c/Users/askii/Documents/PLCs/plc-monitoring-dashboard/`

---

## 0. COMPARISON OF PREVIOUS ANALYSES

| Topic | ANALYSIS.md (Hermes) | ANALYSIS_v2.md | This Revision |
|-------|----------------------|-----------------|---------------|
| Tech version assessment | Included | Missing | Included + updated |
| Duplicate page.tsx | Not mentioned | Mentioned | Full analysis |
| %MW0/%MW1 vs %I0.x notation confusion | Excellent explanation | Brief mention | Merged best of both |
| Proposed data model | General discussion | Detailed ASCII diagram | Refined + Pydantic code |
| Workflow diagrams | Text-based flow | ASCII diagrams | Improved diagrams |
| Scorecard | Missing | Included | Included + expanded |
| Roadmap with time estimates | Included | Missing | Included |
| Backend proposed structure | Missing | Included | Refined |
| `import time` inside method | Not mentioned | Not mentioned | **NEW - caught** |
| `python-multipart` unused dep | Not mentioned | Not mentioned | **NEW - caught** |
| `tsconfig.json` ES5 target | Not mentioned | Not mentioned | **NEW - caught** |
| `loading` state never resets to true | Not mentioned | Partially noted | **NEW - full analysis** |
| `PYTHONUNBUFFERED=1` missing | Mentioned | Not mentioned | Included |
| tailwind.config.js scope | Not mentioned | Not mentioned | **NEW - caught** |
| Empty `public/` dir / no favicon | Not mentioned | Not mentioned | **NEW - caught** |
| InfluxDB/Grafana mention | Included | Missing | Included |
| API response shape inconsistency | Noted briefly | Detailed | Merged |
| Specific line references | Some | Extensive | Comprehensive |

---

## 1. CURRENT STATE OVERVIEW

### Architecture
A Dockerized full-stack application with two services on a custom bridge network (`plc-net`):

- **Backend** (`plc-backend`): Python FastAPI on port 8000 (host-mapped: 8100)
  - Framework: FastAPI 0.109.0 + Uvicorn 0.27.0
  - Modbus TCP library: pymodbus 3.6.3
  - Pydantic 2.5.3 for validation
  - python-dotenv 1.0.0 (installed but never used)
  - python-multipart 0.0.6 (installed but never used)
- **Frontend** (`plc-frontend`): Next.js 14 on port 3000 (host-mapped: 3100)
  - React 18, TypeScript 5.3.3, Tailwind CSS 3.3.6
  - Lucide React 0.294.0 for icons
  - `output: 'standalone'` for Docker optimization
  - Build-time `NEXT_PUBLIC_API_URL` hardcoded to `https://plc-api.askiiot.online`

### Technology Stack Assessment
| Component | Version | Status | Notes |
|-----------|---------|--------|-------|
| Python | 3.11-slim | Good | Stable LTS |
| FastAPI | 0.109.0 | Outdated | Latest: 0.115+ |
| pymodbus | 3.6.3 | Outdated | Latest: 3.8+; 3.x API had breaking changes |
| uvicorn | 0.27.0 | Outdated | Latest: 0.34+ |
| Next.js | 14.0.4 | Outdated | Latest: 15.x |
| Node.js | 20-alpine | Good | Active LTS |
| React | 18.2.0 | Acceptable | React 19 is latest but 18 is still standard |
| Tailwind | 3.3.6 | Acceptable | v4 is out but v3 is widely used |
| TypeScript | 5.3.3 | Outdated | Latest: 5.7+ |
| Pydantic | 2.5.3 | Outdated | Latest: 2.10+ |

### Data Flow
```
PLC1 (10.130.40.10:502) ─┐
                          ├→ Modbus TCP FC03 → FastAPI Backend (:8100) → JSON → Next.js Frontend (:3100)
PLC2 (10.130.40.20:502) ─┘                                                              │
                                                                                   Cloudflare Tunnel
                                                                                   plc.askiiot.online (FE)
                                                                                   plc-api.askiiot.online (BE)
```

- Frontend polls `/api/plc/status` every 5 seconds via `setInterval`
- Backend reads holding registers 0-1 (`%MW0`, `%MW1`) from each PLC via pymodbus
- No database, no caching, no persistence — every read is fresh from PLC

### File Inventory
| # | File | Lines | Purpose |
|---|------|-------|---------|
| 1 | `.env.docker` | 9 | Docker env vars (**UNUSED by code**) |
| 2 | `ANALYSIS.md` | 383 | First analysis (Hermes/qwen3.6-plus) |
| 3 | `ANALYSIS_v2.md` | 388 | Second analysis |
| 4 | `docker-compose.yml` | 44 | Docker Compose orchestration |
| 5 | `backend/.dockerignore` | 7 | Docker build exclusions |
| 6 | `backend/.env.example` | 9 | Environment template |
| 7 | `backend/Dockerfile` | 16 | Python 3.11-slim container |
| 8 | `backend/requirements.txt` | 6 | Python dependencies |
| 9 | `backend/app/__init__.py` | 0 | Package marker |
| 10 | `backend/app/main.py` | 19 | FastAPI app entry |
| 11 | `backend/app/api/__init__.py` | 0 | Package marker |
| 12 | `backend/app/api/endpoints/__init__.py` | 0 | Package marker |
| 13 | `backend/app/api/endpoints/plc.py` | 101 | API endpoints |
| 14 | `backend/app/services/__init__.py` | 0 | Package marker |
| 15 | `backend/app/services/plc_service.py` | 245 | Core PLC Modbus communication |
| 16 | `frontend/.dockerignore` | 5 | Docker build exclusions |
| 17 | `frontend/.npmrc` | 4 | NPM retry config (suggests network issues) |
| 18 | `frontend/Dockerfile` | 29 | Node 20-alpine multi-stage build |
| 19 | `frontend/package.json` | 26 | NPM dependencies |
| 20 | `frontend/package-lock.json` | ~large | Lock file |
| 21 | `frontend/tsconfig.json` | 27 | TypeScript config (target: ES5) |
| 22 | `frontend/next.config.js` | 6 | Next.js standalone output |
| 23 | `frontend/tailwind.config.js` | 10 | Tailwind — only scans `./app/**/*` |
| 24 | `frontend/postcss.config.js` | 6 | PostCSS + Tailwind + Autoprefixer |
| 25 | `frontend/page.tsx` | 372 | **Duplicate — NOT used by Next.js** |
| 26 | `frontend/public/` | 0 | **Empty directory — no favicon, no assets** |
| 27 | `frontend/app/globals.css` | 34 | Global styles + dark mode CSS vars |
| 28 | `frontend/app/layout.tsx` | 19 | Root layout (no favicon, no fonts) |
| 29 | `frontend/app/page.tsx` | 366 | **MAIN dashboard page** |

**Total source code files:** 20 (excluding 6 empty `__init__.py` and lock files)
**Total lines of custom code:** ~1,300 (backend ~365, frontend ~810, config ~100)
**Tests:** None
**Database:** None
**`.gitignore`:** Missing
**Git repo:** Not initialized

---

## 2. CRITICAL BUGS

### BUG 1: Environment variables completely ignored
**Files:** `.env.docker`, `plc_service.py:70-71`

`.env.docker` defines `PLC1_HOST`, `PLC2_HOST`, `PLC_PORT`, `LOG_LEVEL`. `docker-compose.yml` passes them via `env_file`. But the backend **never reads them**:

```python
# plc_service.py:70-71 — HARDCODED
PLC1_CONFIG = PLCConfig("PLC 1 - Thermal Boiler", "10.130.40.10", 502)
PLC2_CONFIG = PLCConfig("PLC 2 - Chiller System", "10.130.40.20", 502)
```

`python-dotenv` is in `requirements.txt` but never imported. `os.environ` is never used. Changing `.env.docker` has **zero effect** on the running application.

### BUG 2: `%MW1` treated as input when it is the OUTPUT register
**File:** `plc_service.py:137`

Per requirement:
- `%MW0` = **input** register (16 bits, I0.0-I0.15) — focus of this phase
- `%MW1` = **output** register — future plan, do NOT read or display

But the code reads **both** registers and extracts 24 bits:
```python
# plc_service.py:137
result = await asyncio.get_event_loop().run_in_executor(
    None,
    lambda: client.read_holding_registers(address=0, count=2, slave=1)
)
```
Then parses bits 16-23 from `%MW1` as if they were inputs (`plc_service.py:155-165`). The frontend displays them in the input grid and binary view with labels like "Inputs 23-16".

**Fix:** Change `count=2` to `count=1`. Remove MW1 parsing. Remove MW1 from frontend display.

### BUG 3: Division by zero on disconnected PLC
**File:** `frontend/app/page.tsx:156` (also `frontend/page.tsx:162` in duplicate)

```typescript
{Math.round((data.total_inputs_on / data.total_inputs) * 100)}%
```
When PLC is disconnected, `total_inputs` = 0, producing `NaN%` rendered on screen.

### BUG 4: Synchronous `connect()` blocks the async event loop
**File:** `plc_service.py:122`

```python
client.connect()  # SYNCHRONOUS — blocks up to 5s (timeout)
```
Called inside an async method but NOT wrapped in `run_in_executor`. The register read IS wrapped, but the connect is not. Every frontend request that triggers a reconnect blocks the entire FastAPI event loop for up to 5 seconds.

### BUG 5: `setInterval` overlap on slow requests
**File:** `frontend/app/page.tsx:66`

```typescript
const interval = setInterval(fetchPLCData, refreshInterval);
```
If a request takes longer than 5s (PLC timeout is 5s × 3 retries = 15s worst case), multiple requests stack up simultaneously. Should chain with `setTimeout` after response completion.

### BUG 6: `loading` state never resets to `true` on auto-refresh
**File:** `frontend/app/page.tsx:43-65`

`setLoading(true)` is never called in the `fetchPLCData` function. It's only set to `false` in the `finally` block. After the initial load, the manual refresh button's loading spinner never shows again because `loading` stays `false` forever. The auto-refresh spinner (`animate-spin` on auto-refresh button) runs continuously whenever auto-refresh is enabled regardless of actual loading state.

### BUG 7: `import time` inside method body
**File:** `plc_service.py:112`

```python
async def read_plc_data(self, config, input_descriptions):
    import time  # Should be at module level
```
This is a code smell — the import happens on every call. While Python caches imports, it's still a convention violation and suggests the import was added as an afterthought.

---

## 3. PLC REGISTER ARCHITECTURE — DETAILED

### Register Semantics

| Notation | Meaning | Current Code | Should Be |
|----------|---------|-------------|-----------|
| `%MW0` | Memory Word 0 (internal PLC memory) | Read via FC03 as "inputs 0-15" | **Input register** — read via FC03, address 0 |
| `%MW1` | Memory Word 1 (internal PLC memory) | Read via FC03 as "inputs 16-23" | **Output register** — future, do NOT read |
| `%I0.x` | Physical digital inputs | NOT directly read | PLC program maps these to %MW0 internally |
| `%Q0.x` | Physical digital outputs | NOT applicable | Future — PLC program maps %MW1 writes to these |

**Critical clarification:** The PLC program presumably maps physical digital inputs (`%I0.x`) into memory word `%MW0`. The dashboard reads `%MW0` via Modbus Holding Register (FC03) at address 0. This is a valid approach but must be documented.

### Current Register Read (INCORRECT)
```
Modbus TCP Read: Function Code 03 (Read Holding Registers)
  Address: 0, Count: 2, Slave ID: 1

  Register 0 (%MW0): 16 bits → inputs I0.0 through I0.15
  Register 1 (%MW1): 8 bits → inputs I0.16 through I0.23 (WRONG — this is output register)

  Total: 24 bits parsed as inputs
```

### Target Register Read (Input-Only Focus)
```
Modbus TCP Read: Function Code 03 (Read Holding Registers)
  Address: 0, Count: 1, Slave ID: 1

  Register 0 (%MW0): 16 bits → inputs I0.0 through I0.15 ONLY

  Total: 16 input bits
  (%MW1 output register: NOT read, NOT displayed — future phase)
```

### Input Descriptions (for %MW0 only)

**PLC1 — Thermal Boiler (`plc_service.py:74-83`):**
| Bit | Label | Current Description | Populated |
|-----|-------|-------------------|-----------|
| 0 | I0.0 | Thermal boiler pumps running | Yes |
| 1 | I0.1 | Thermal boiler blower fan running | Yes |
| 2 | I0.2 | Thermal boiler burner running | Yes |
| 3 | I0.3 | No fault/lockout/fluid error/gas leak | Yes |
| 4 | I0.4 | Spinner cleaning oven cycle started | Yes |
| 5 | I0.5 | Spinner cleaning oven no post burner fault | Yes |
| 6-15 | I0.6-I0.15 | *(empty)* | **No** |

Coverage: **6/16 inputs described** (37.5%)

**PLC2 — Chiller System (`plc_service.py:86-92`):**
| Bit | Label | Current Description | Populated |
|-----|-------|-------------------|-----------|
| 0 | I0.0 | Chiller supply water pump is on | Yes |
| 1 | I0.1 | Chiller main distribution water pump is on | Yes |
| 2 | I0.2 | Chiller side distribution water pump is on | Yes |
| 3-15 | I0.3-I0.15 | *(empty)* | **No** |

Coverage: **3/16 inputs described** (18.75%)

### Bit Extraction Logic (`plc_service.py:155-165`)
```python
for bit in range(24):                          # Should be range(16) for MW0 only
    if bit < 16:
        register_value = registers[0]           # MW0
        is_on = bool((register_value >> bit) & 1)
    else:
        register_value = registers[1]           # MW1 — should be removed
        is_on = bool((register_value >> (bit - 16)) & 1)
```

Label format: `I{word}.{bit}` computed in `PLCInputStatus.to_dict()` (`plc_service.py:38`):
```python
"label": f"I{self.address // 16}.{self.address % 16}"
```
- address 0 → `I0.0`, address 15 → `I0.15` (correct for MW0)
- address 16 → `I1.0`, address 23 → `I1.7` (MW1 — should be removed)

---

## 4. DATA MODEL ANALYSIS

### Current Data Model
```
PLCConfig                          PLCInputStatus
├── name: str                      ├── address: int (0-23, should be 0-15)
├── host: str                      ├── is_on: bool
├── port: int (default: 502)       ├── description: str
└── connection_string: str         └── label: str (computed: "I{x}.{y}")

PLCData
├── plc_name: str
├── timestamp: float (unix epoch)
├── inputs: List[PLCInputStatus]         # 24 items (should be 16)
├── holding_registers: Dict[int, int]    # {0: MW0, 1: MW1} (should only have 0)
├── connection_status: str               # "connected" | "disconnected" | "error"
├── error_message: Optional[str]
├── total_inputs_on: int (computed)
└── total_inputs: int (computed)
```

### Issues with Current Data Model

1. **No input/output register separation** — `%MW0` and `%MW1` are treated identically
2. **`PLCInputStatus` used for output register bits** — bits 16-23 come from `%MW1` (output)
3. **No register type field** — no way to distinguish input vs output bits
4. **No historical data** — all data is ephemeral, lost between polls
5. **`PLCData` mixes raw and parsed data** — holds both register values AND parsed bits
6. **No metadata** — PLC location, subsystem grouping, alarm thresholds
7. **Not using Pydantic** — despite Pydantic being in requirements, models are plain classes with manual `to_dict()`

### Proposed Data Model (Input-Only Focus)

```python
from pydantic import BaseModel
from typing import List, Optional

class PLCConfig(BaseModel):
    name: str
    host: str
    port: int = 502

    @property
    def connection_string(self) -> str:
        return f"{self.host}:{self.port}"

class InputBit(BaseModel):
    bit_position: int              # 0-15
    label: str                     # "I0.0", "I0.1", etc.
    description: str               # Human-readable
    is_on: bool                    # Current state

class PLCReadResult(BaseModel):
    plc_name: str
    timestamp: float
    connection_status: str         # "connected" | "disconnected" | "error"
    error_message: Optional[str] = None
    input_register_value: int      # Raw %MW0 value (0-65535)
    input_bits: List[InputBit]     # 16 parsed bits from %MW0 ONLY
    total_inputs_on: int
    total_inputs: int = 16
    # Future: output_register_value, output_bits for %MW1
```

### Frontend TypeScript Model (Revised)
```typescript
interface InputBit {
  bit_position: number;
  label: string;
  description: string;
  is_on: boolean;
}

interface PLCReadResult {
  plc_name: string;
  timestamp: number;
  connection_status: "connected" | "disconnected" | "error";
  error_message: string | null;
  input_register_value: number;
  input_bits: InputBit[];
  total_inputs_on: number;
  total_inputs: number;
}

interface PLCStatusResponse {
  plcs: Record<string, PLCReadResult>;
}
```

---

## 5. BACKEND ANALYSIS

### 5.1 FastAPI App (`backend/app/main.py` — 19 lines)

**Issues:**
- CORS `allow_origins=["*"]` — wide open, any website can call the API
- No logging configuration — `LOG_LEVEL` env var is ignored
- No startup/shutdown lifecycle — FastAPI has no `lifespan` handler
- `PLCService.close_all()` is never called on shutdown — connections leak
- `/health` endpoint returns hardcoded `{"status": "ok"}` — useless for real health monitoring; Docker healthcheck uses this but it checks nothing

**Missing:**
- No `PYTHONUNBUFFERED=1` in Dockerfile — logs may be delayed in Docker
- No request ID / correlation ID for debugging
- No rate limiting middleware

### 5.2 API Endpoints (`backend/app/api/endpoints/plc.py` — 101 lines)

| Endpoint | Purpose | Response Shape | Issues |
|----------|---------|---------------|--------|
| `GET /api/plc/status` | All or filtered PLC data | `{"plcs": {...}}` or `{"plc": {...}}` | Inconsistent shapes |
| `GET /api/plc/plc1` | PLC1 data | `{plc_data_dict}` (flat) | **Different shape** from /status |
| `GET /api/plc/plc2` | PLC2 data | `{plc_data_dict}` (flat) | **Different shape** from /status |
| `GET /api/plc/all` | All PLCs + timestamp | `{"plcs": {...}, "timestamp": ...}` | Redundant with /status |
| `GET /api/plc/health` | PLC connection health | `{"status": "...", "plcs": {...}}` | **Reads from PLCs** — slow, can fail |

**Issues:**
1. **4 overlapping endpoints** returning 3 different response shapes
2. `/status?plc=X` uses fragile string matching: `"PLC 1" in plc` or `"Thermal" in plc`
3. `/health` triggers actual PLC reads — if PLC is down, the health check itself is slow or fails, creating a feedback loop
4. All exception handlers catch **everything** with generic 500 errors — masks real issues
5. No input sanitization on the `plc` query parameter

### 5.3 PLC Service (`backend/app/services/plc_service.py` — 245 lines)

**Strengths:**
- Clean class-based design with `PLCConfig`, `PLCInputStatus`, `PLCData`
- `run_in_executor` for blocking Modbus register reads
- Concurrent reads via `asyncio.gather`
- Exception handling for Modbus errors
- Connection reuse pattern with client dict
- `get_last_data()` for cached data access

**Critical Issues:**

| # | Issue | Location | Impact |
|---|-------|----------|--------|
| 1 | Hardcoded PLC IPs | `:70-71` | Env vars ignored; can't reconfigure without code change |
| 2 | Sync `connect()` in async context | `:122` | Blocks event loop up to 5s |
| 3 | No reconnect logic | `:120-128` | Stale connections never recovered |
| 4 | No circuit breaker | throughout | Dead PLC retried on every request (15s worst case) |
| 5 | Singleton not thread-safe | `:240-245` | Race condition on first concurrent call |
| 6 | `close_all()` never called | `:226-233` | Connections leak on shutdown |
| 7 | No FastAPI lifespan handler | N/A | No cleanup on app shutdown |
| 8 | `import time` inside method | `:112` | Code smell; should be at module level |
| 9 | No logging configuration | `:12` | Logger has no handler; `LOG_LEVEL` unused |
| 10 | No caching/stale data | throughout | Every poll hits PLC directly |
| 11 | Magic numbers | `:104,137,155` | `502`, `5.0`, `3`, `2`, `1`, `24`, `16` scattered |
| 12 | Input descriptions as class attributes | `:74-92` | Can't be configured externally |

### 5.4 Backend Dockerfile Issues

```dockerfile
# Missing: PYTHONUNBUFFERED=1 for real-time logs in Docker
# Missing: Non-root user (runs as root)
# Has: curl for healthcheck (good)
# Has: --no-cache-dir for pip (good)
# Has: apt cleanup (good)
```

### 5.5 Unused Dependencies

| Package | In requirements.txt | Actually Used |
|---------|-------------------|---------------|
| `fastapi` | Yes | Yes |
| `uvicorn[standard]` | Yes | Yes |
| `python-multipart` | Yes | **No** — for file uploads, not needed |
| `pymodbus` | Yes | Yes |
| `python-dotenv` | Yes | **No** — never imported |
| `pydantic` | Yes | **No** — models are plain Python classes |

---

## 6. FRONTEND ANALYSIS

### 6.1 Structure Issues

**Duplicate `page.tsx`:**
- `frontend/page.tsx` (372 lines) — at root level, **NOT used by Next.js** (outside `app/` directory)
- `frontend/app/page.tsx` (366 lines) — the **actual** page used by Next.js
- Nearly identical content with one key difference:

| Aspect | `frontend/page.tsx` (root) | `frontend/app/page.tsx` |
|--------|---------------------------|------------------------|
| API URL | `getApiBaseUrl()` returns `''` on client-side (relative paths) | Uses `process.env.NEXT_PUBLIC_API_URL \|\| 'http://localhost:8100'` |
| Tailwind scanning | **NOT scanned** by tailwind.config.js | Scanned (`./app/**/*`) |

The root-level file is dead code that creates maintenance confusion.

**Empty `public/` directory:**
- No favicon
- No static assets
- `layout.tsx` has no icon metadata — browser shows default/generic icon

### 6.2 Configuration Issues

**`tsconfig.json` — target: ES5:**
```json
"target": "es5"
```
Very conservative for a modern Next.js 14 app. Next.js 14 supports ES2017+ out of the box. ES5 target produces larger bundles and can't use modern JS features natively.

**`tailwind.config.js` — only scans `./app/**/*`:**
```javascript
content: ['./app/**/*.{js,ts,jsx,tsx,mdx}']
```
This correctly only scans the `app/` directory (where the real `page.tsx` lives) but would miss any components added outside `app/`. The root `page.tsx` is not scanned (but it's unused anyway).

**`next.config.js` — minimal:**
```javascript
const nextConfig = { output: 'standalone' }
```
No security headers, no image optimization config, no redirects. Minimal.

### 6.3 UI/UX Assessment

**Good:**
- Clean card-based layout with dark mode support (via `prefers-color-scheme`)
- Connection status indicators with animated pulse (green/red/orange)
- Input status grid with ON/OFF visual distinction
- Binary view panel with monospace register display
- System overview summary cards with gradients
- Auto-refresh toggle
- Loom 3 Operating Panel quick link
- Responsive grid (1 col mobile, 2 col desktop)
- Smooth transitions (`transition-all duration-200`)

**Flaws:**

| # | Flaw | Location | Detail |
|---|------|----------|--------|
| 1 | Division by zero | `:156` | `NaN%` when `total_inputs` is 0 |
| 2 | `loading` never resets to `true` | `:43-65` | Manual refresh spinner stops working after first load |
| 3 | Auto-refresh button always spins | `:275` | `animate-spin` runs whenever auto-refresh is ON, not during fetch |
| 4 | 24 input cells, most blank | `:184-212` | 18/24 PLC1 and 21/24 PLC2 are empty — visual noise |
| 5 | MW1 displayed as input | `:179,229-239` | Labels say "Inputs 16-23" for output register |
| 6 | Binary view renders on every frame | `:216-241` | `Array(16).fill(0).map(...)` recreated each render |
| 7 | No loading skeleton | `:113-122` | Just a spinner with "Loading..." text |
| 8 | No disconnected state distinction | `:108-117` | Null data = spinner, not a "disconnected" visual |
| 9 | No dark mode toggle | `globals.css` | Only follows OS preference |
| 10 | Footer exposes IPs | `:347-367` | `10.130.40.10`, `10.130.40.20`, `10.130.70.10` in page source |
| 11 | PLC hosts hardcoded | `:29-30` | `PLC1_HOST = '10.130.40.10'` — should come from API |
| 12 | No error boundary | N/A | React error boundary missing — unhandled crashes |
| 13 | `useEffect` deps | `:68-75` | Missing `refreshInterval` in dependency array (minor — it never changes) |
| 14 | No mobile header optimization | `:247-307` | Buttons wrap poorly on small screens |

### 6.4 Frontend Dockerfile

```dockerfile
# Good: Multi-stage build (builder + runner)
# Good: npm retry config via .npmrc
# Issue: Copies /app/public which is empty
# Issue: No HEALTHCHECK instruction
# Good: Standalone output for smaller image
```

---

## 7. SECURITY ASSESSMENT

| # | Issue | Location | Severity | Status |
|---|-------|----------|----------|--------|
| 1 | CORS `allow_origins=["*"]` | `main.py:9` | **High** | Any website can call the API |
| 2 | No authentication | All endpoints | **High** | Publicly accessible via Cloudflare tunnel |
| 3 | PLC IPs in frontend source | `page.tsx:29-30,347-348` | **Medium** | Internal network topology exposed |
| 4 | Internal link exposed | `page.tsx:353-366` | **Medium** | `http://10.130.70.10:80` in page source |
| 5 | No rate limiting | All endpoints | **Medium** | Anyone can DoS the PLCs via API |
| 6 | No input sanitization | `plc.py:27-31` | **Low** | `plc` query param used in string matching |
| 7 | No security headers | `next.config.js` | **Low** | Missing X-Frame-Options, CSP, etc. |
| 8 | Runs as root | `Dockerfile` (both) | **Low** | No non-root user configured |

---

## 8. RELIABILITY ASSESSMENT

| # | Issue | Impact |
|---|-------|--------|
| 1 | No reconnect logic | Stale Modbus connections never recovered |
| 2 | No circuit breaker | Dead PLC retried every 5s (15s blocking per request) |
| 3 | Sync connect blocks event loop | All requests delayed during reconnect |
| 4 | `setInterval` overlap | Multiple concurrent requests to slow PLCs |
| 5 | No caching | Every poll hits PLC; no fallback if PLC is slow |
| 6 | `close_all()` never called | Connection leak on shutdown/restart |
| 7 | Singleton race condition | Potential double-instantiation on first concurrent calls |
| 8 | Health endpoint reads PLCs | Health check itself can fail/slow |

---

## 9. MUST-HAVES (Before Production)

### Priority 1 — Fix Now

| # | Task | File(s) | Effort |
|---|------|---------|--------|
| M1 | **Fix %MW0/%MW1 separation** — read only MW0 (`count=1`), remove MW1 parsing and display | `plc_service.py`, `page.tsx` | 1 hr |
| M2 | **Use environment variables** — read PLC IPs from `os.environ`, use pydantic Settings | `plc_service.py`, new `config.py` | 30 min |
| M3 | **Fix division by zero** — guard `total_inputs > 0` before percentage calc | `page.tsx:156` | 5 min |
| M4 | **Fix sync `connect()`** — wrap in `run_in_executor` | `plc_service.py:122` | 15 min |
| M5 | **Fix `loading` state** — set `loading=true` at start of `fetchPLCData` | `page.tsx` | 5 min |
| M6 | **Delete duplicate `page.tsx`** — remove `frontend/page.tsx` (root level) | `frontend/page.tsx` | 1 min |
| M7 | **Add `.gitignore`** — node_modules, .next, __pycache__, .env, etc. | Root | 5 min |

### Priority 2 — Security

| # | Task | File(s) | Effort |
|---|------|---------|--------|
| M8 | **Restrict CORS** — replace `*` with specific Cloudflare tunnel domain | `main.py:9` | 5 min |
| M9 | **Add basic auth** — API key or HTTP Basic Auth middleware | `main.py` | 2 hrs |
| M10 | **Remove PLC IPs from frontend** — get host info from API response | `page.tsx` | 30 min |
| M11 | **Fix `import time`** — move to module level | `plc_service.py:112` | 1 min |

### Priority 3 — Reliability

| # | Task | File(s) | Effort |
|---|------|---------|--------|
| M12 | **Add reconnect logic** — close stale connections, reconnect with backoff | `plc_service.py` | 1 hr |
| M13 | **Fix `setInterval` overlap** — chain `setTimeout` after response | `page.tsx` | 15 min |
| M14 | **Add FastAPI lifespan** — cleanup connections on shutdown | `main.py` | 30 min |
| M15 | **Add circuit breaker** — stop retrying dead PLCs temporarily | `plc_service.py` | 2 hrs |
| M16 | **Document all 16 input bits** — fill descriptions for MW0 | `plc_service.py:74-92` | 1 hr |

---

## 10. NICE-TO-HAVES

### Short-Term Improvements

| # | Task | Effort |
|---|------|--------|
| N1 | Remove unused deps (`python-multipart`, `python-dotenv`) | 2 min |
| N2 | Use Pydantic models instead of plain classes | 1 hr |
| N3 | Clean up API endpoints — single `/status` endpoint with consistent response shape | 1 hr |
| N4 | Separate lightweight `/health` from PLC-reading endpoint | 30 min |
| N5 | Add favicon and metadata to `layout.tsx` | 15 min |
| N6 | Change `tsconfig.json` target from ES5 to ES2017 | 1 min |
| N7 | Add `PYTHONUNBUFFERED=1` to backend Dockerfile | 1 min |
| N8 | Add non-root user to Dockerfiles | 15 min |
| N9 | Filter/hide blank input descriptions in UI | 15 min |
| N10 | Group inputs by subsystem (Pumps, Burners, Fans) | 2 hrs |
| N11 | Color-code fault inputs (red) vs normal (green) — I0.3 on PLC1 is a fault bit | 30 min |

### Medium-Term Improvements

| # | Task | Effort |
|---|------|--------|
| N12 | WebSocket/SSE for real-time push instead of polling | 4 hrs |
| N13 | Caching with TTL — serve stale data if PLC is slow | 2 hrs |
| N14 | Historical data logging (SQLite or InfluxDB) | 4 hrs |
| N15 | Alarm/notification system (email/Telegram) | 3 hrs |
| N16 | Input description management (JSON config file or DB) | 2 hrs |
| N17 | Dynamic PLC add/remove (config-driven, not code-driven) | 4 hrs |
| N18 | Dark/light theme toggle (not just OS preference) | 1 hr |
| N19 | Component decomposition — separate `PLCPanel`, `InputGrid`, `BinaryView`, `StatsCard` | 2 hrs |
| N20 | Rate limiting middleware | 1 hr |
| N21 | Unit tests for PLC service | 4 hrs |
| N22 | CI/CD pipeline (GitHub Actions) | 2 hrs |

### Long-Term / Future Phase

| # | Task | Effort |
|---|------|--------|
| N23 | **%MW1 Output Register Support** — write endpoint (Modbus FC06/FC16) | 4 hrs |
| N24 | Output register UI — toggle controls with confirmation dialogs | 4 hrs |
| N25 | Audit log for all output changes | 2 hrs |
| N26 | Grafana dashboard integration (via InfluxDB) | 2 hrs |
| N27 | Mobile-optimized operator view | 4 hrs |
| N28 | Export to CSV/PDF for shift reports | 3 hrs |
| N29 | Historical trend sparklines | 3 hrs |

---

## 11. WORKFLOW DIAGRAMS

### Current Data Flow (INCORRECT — reads both MW0 and MW1 as inputs)

```
┌──────────────┐     ┌──────────────┐     ┌──────────────────┐     ┌──────────────┐
│   Browser    │     │   Next.js    │     │    FastAPI       │     │    PLCs      │
│              │     │   (:3100)    │     │    (:8100)       │     │    (:502)    │
└──────┬───────┘     └──────┬───────┘     └────────┬─────────┘     └──────┬───────┘
       │                    │                      │                      │
       │  Render dashboard  │                      │                      │
       │◄───────────────────│                      │                      │
       │                    │                      │                      │
       │  [5s setInterval]  │                      │                      │
       │───────────────────>│  fetch /api/plc/status                    │
       │                    │─────────────────────>│                      │
       │                    │                      │  Modbus FC03         │
       │                    │                      │  addr=0, count=2 ──>│
       │                    │                      │                      │
       │                    │                      │  registers[0:1] ────│
       │                    │                      │◄─────────────────────│
       │                    │                      │                      │
       │                    │   Parse 24 bits      │                      │
       │                    │   MW0: I0.0-I0.15    │                      │
       │                    │   MW1: I0.16-I0.23   │  ← WRONG (output)   │
       │                    │                      │                      │
       │                    │  JSON {plcs:{...}}   │                      │
       │                    │◄─────────────────────│                      │
       │  Re-render         │                      │                      │
       │◄───────────────────│                      │                      │
```

### Target Data Flow (Input-Only — MW0 only)

```
┌──────────────┐     ┌──────────────┐     ┌──────────────────┐     ┌──────────────┐
│   Browser    │     │   Next.js    │     │    FastAPI       │     │    PLCs      │
│              │     │   (:3100)    │     │    (:8100)       │     │    (:502)    │
└──────┬───────┘     └──────┬───────┘     └────────┬─────────┘     └──────┬───────┘
       │                    │                      │                      │
       │  [5s setTimeout]   │                      │                      │
       │───────────────────>│  fetch /api/plc/status                    │
       │                    │─────────────────────>│                      │
       │                    │                      │  Modbus FC03         │
       │                    │                      │  addr=0, count=1 ──>│  ← ONLY MW0
       │                    │                      │                      │
       │                    │                      │  registers[0] ──────│
       │                    │                      │◄─────────────────────│
       │                    │                      │                      │
       │                    │   Parse 16 bits      │                      │
       │                    │   MW0: I0.0-I0.15    │                      │
       │                    │                      │                      │
       │                    │  JSON {plcs:{...}}   │                      │
       │                    │◄─────────────────────│                      │
       │  Re-render 16      │                      │                      │
       │◄───────────────────│                      │                      │
```

---

## 12. PROPOSED BACKEND STRUCTURE

```
backend/
├── .dockerignore
├── .env.example
├── Dockerfile
├── requirements.txt
└── app/
    ├── __init__.py
    ├── main.py                 # FastAPI app with lifespan, CORS from config
    ├── config.py               # Pydantic BaseSettings — reads env vars
    ├── models/
    │   ├── __init__.py
    │   └── plc.py              # PLCConfig, InputBit, PLCReadResult (Pydantic)
    ├── services/
    │   ├── __init__.py
    │   └── plc_service.py      # Async-safe, reconnect, circuit breaker, cache
    └── api/
        ├── __init__.py
        └── endpoints/
            ├── __init__.py
            ├── plc.py          # Single /status endpoint, clean response
            └── health.py       # Lightweight health (no PLC reads)
```

---

## 13. PROPOSED FRONTEND STRUCTURE

```
frontend/
├── .dockerignore
├── .npmrc
├── Dockerfile
├── package.json
├── tsconfig.json               # Target: ES2017
├── next.config.js              # + security headers
├── tailwind.config.js
├── postcss.config.js
├── public/
│   └── favicon.ico             # Add favicon
└── app/
    ├── globals.css
    ├── layout.tsx              # + favicon metadata
    ├── page.tsx                # Main page (orchestrator only)
    └── components/
        ├── PLCPanel.tsx        # Individual PLC panel
        ├── InputGrid.tsx       # 16-input status grid
        ├── BinaryView.tsx      # Register binary display (MW0 only)
        ├── StatsCard.tsx       # Summary stat cards
        ├── SystemOverview.tsx  # System-wide stats
        ├── Header.tsx          # App header with controls
        └── Footer.tsx          # App footer
```

---

## 14. SUMMARY SCORECARD

| Category | Rating | Key Issue |
|----------|--------|-----------|
| Data Model | 3/10 | No input/output separation, MW1 misuse, plain classes not Pydantic |
| Backend | 5/10 | Works but hardcoded, blocking connect, no reconnect, no lifespan |
| Frontend | 5/10 | Clean UI but monolithic, bugs (NaN%, loading state), MW1 displayed |
| Security | 2/10 | No auth, open CORS, IPs exposed, no rate limiting |
| Reliability | 3/10 | No reconnect, no circuit breaker, no caching, sync connect |
| DevOps | 5/10 | Docker works, but env vars ignored, no .gitignore, no git repo |
| Testing | 0/10 | Zero tests |
| Code Quality | 4/10 | Duplicate file, unused deps, import inside method, magic numbers |
| Documentation | 6/10 | ANALYSIS.md exists, code has comments, but PLC register mapping undocumented |

**Overall: 3.7/10** — Functional MVP with critical gaps that must be addressed before production.

---

## 15. KEY CONCLUSIONS

### What Both Previous Analyses Agreed On
1. Environment variables are defined but ignored (hardcoded IPs)
2. No authentication or security
3. Blank input descriptions make the dashboard less useful
4. No reconnect/circuit breaker logic
5. `setInterval` overlap risk
6. Division by zero bug
7. No tests, no `.gitignore`

### What This Revision Adds
1. **BUG 6: `loading` state never resets** — both previous analyses missed this
2. **BUG 7: `import time` inside method** — code smell
3. **Unused dependencies identified** (`python-multipart`, `python-dotenv`, `pydantic` not actually used)
4. **`tsconfig.json` ES5 target** — overly conservative
5. **Empty `public/` directory** — no favicon
6. **`tailwind.config.js` scope analysis** — root page.tsx not scanned
7. **`PYTHONUNBUFFERED=1` missing** from Dockerfile
8. **Proposed Pydantic data model** with actual code
9. **Proposed frontend component structure**
10. **Frontend Dockerfile copies empty `public/`**
11. **Detailed input description tables** with bit-by-bit breakdown
12. **Color-coded fault input suggestion** (N11)

### Bottom Line
The dashboard is a functional MVP that reads PLC data and displays it. The core Modbus communication works. However, it has a fundamental register architecture error (reading `%MW1` as input when it's the output register), critical environment variable handling failures, multiple runtime bugs, and zero security. The most urgent actions are:

1. **Fix `%MW0`/`%MW1` separation** — read only MW0, remove all MW1 display
2. **Use environment variables** — make PLC IPs configurable
3. **Fix runtime bugs** — division by zero, loading state, sync connect
4. **Add basic security** — restrict CORS, add authentication
5. **Document all 16 input descriptions** — operators need to know what each indicator means
