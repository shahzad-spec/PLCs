# PLC Monitoring Dashboard - Full Analysis

## PROJECT OVERVIEW

**Stack:** FastAPI (Python) backend + Next.js 14 frontend, communicating with 2 Schneider/Modicon PLCs via Modbus TCP. Deployed via Docker Compose, exposed through Cloudflare tunnels.

**PLCs:**
- PLC 1 - Thermal Boiler (`10.130.40.10:502`)
- PLC 2 - Chiller System (`10.130.40.20:502`)

**Register Architecture:**
- `%MW0` (address 0) = Input register - bits 0-15 map to inputs I0.0-I0.15
- `%MW1` (address 1) = Currently read as input extension (bits 0-7 = I0.16-I0.23), but per requirement, this should be the output register (future)

**Total LOC:** ~1,300 lines across 20 files. No tests, no database, no git repo.

---

## 1. CRITICAL BUGS

### BUG 1: Environment variables completely ignored
`.env.docker` defines `PLC1_HOST`, `PLC2_HOST`, `PLC_PORT`, `LOG_LEVEL` and `docker-compose.yml` passes them via `env_file`. But `plc_service.py:70-71` **hardcodes** the IPs:

```python
PLC1_CONFIG = PLCConfig("PLC 1 - Thermal Boiler", "10.130.40.10", 502)
PLC2_CONFIG = PLCConfig("PLC 2 - Chiller System", "10.130.40.20", 502)
```

`python-dotenv` is in `requirements.txt` but never imported or used. Changing `.env.docker` has **zero effect**.

### BUG 2: Division by zero on disconnected PLC
`frontend/app/page.tsx:156`:
```typescript
{Math.round((data.total_inputs_on / data.total_inputs) * 100)}%
```
When PLC is disconnected, `total_inputs` = 0, producing `NaN%` on screen.

### BUG 3: Synchronous `connect()` blocks async event loop
`plc_service.py:122`:
```python
client.connect()  # SYNCHRONOUS - blocks for up to 5s
```
This is called inside an async method but NOT wrapped in `run_in_executor`. Every frontend request that triggers a reconnect blocks the entire FastAPI event loop.

### BUG 4: `%MW1` treated as input when it should be output register
Per requirement: `%MW0` = input, `%MW1` = output. But the current code reads **both** `%MW0` and `%MW1` as input registers (`plc_service.py:137`):
```python
client.read_holding_registers(address=0, count=2, slave=1)
```
And extracts 24 input bits from both (bits 0-15 from MW0, bits 16-23 from MW1). The data model has no concept of "output register" at all.

### BUG 5: `setInterval` overlap
`frontend/app/page.tsx:66`:
```typescript
const interval = setInterval(fetchPLCData, refreshInterval);
```
If a request takes longer than 5s (PLC timeout is 5s), multiple requests stack up simultaneously. Should chain with `setTimeout` after completion.

---

## 2. SECURITY FLAWS

| Issue | Location | Severity |
|-------|----------|----------|
| CORS `allow_origins=["*"]` | `main.py:9` | High - any website can call API |
| No authentication | All endpoints | High - publicly accessible via Cloudflare |
| PLC IPs exposed in frontend source | `page.tsx:29-30`, `page.tsx:347-348`, `page.tsx:353` | Medium - internal network exposed |
| No rate limiting | All endpoints | Medium - anyone can DoS the PLCs |
| Internal link exposed (`10.130.70.10:80`) | `page.tsx:353` | Low - Loom 3 panel link |

---

## 3. DATA MODEL ANALYSIS

### Current Model

```
PLCConfig          PLCInputStatus         PLCData
├── name           ├── address (0-23)     ├── plc_name
├── host           ├── is_on (bool)       ├── timestamp (epoch)
├── port           ├── description        ├── inputs: List[PLCInputStatus] (24)
└── conn_string    └── label (I{x}.{y})   ├── holding_registers: {0: val, 1: val}
                                          ├── connection_status
                                          ├── error_message
                                          ├── total_inputs_on (computed)
                                          └── total_inputs (computed)
```

### What's Wrong With the Data Model

1. **No separation between input/output registers** - `%MW0` (input) and `%MW1` (output) are treated identically
2. **`PLCInputStatus` used for outputs** - The same class is used for bits 16-23 which are from `%MW1` (output register)
3. **No register type enum** - No way to distinguish input vs output
4. **No historical data** - Everything is ephemeral, read fresh every 5s
5. **`PLCData` mixes concerns** - Holds both register raw values AND parsed bit states

### Proposed Data Model (Input-Only Focus)

```
PLCConfig
├── name: str
├── host: str
├── port: int
└── connection_string: str

RegisterConfig
├── address: int              # Modbus address (0 for MW0)
├── register_type: "input"    # "input" for MW0, "output" for MW1 (future)
├── bit_count: int            # 16 for MW0
└── descriptions: List[str]   # Per-bit labels

InputBit
├── bit_position: int         # 0-15
├── label: str                # "I0.0", "I0.1", etc.
├── description: str          # Human-readable
├── is_on: bool               # Current state
└── register_address: int     # Which register this comes from

PLCData
├── plc_name: str
├── timestamp: float
├── connection_status: str
├── error_message: Optional[str]
├── input_register_value: int           # Raw MW0 value
├── input_bits: List[InputBit]          # 16 parsed bits from MW0 ONLY
├── total_inputs_on: int
├── total_inputs: int
└── # (future: output_register_value, output_bits for MW1)
```

---

## 4. BACKEND ARCHITECTURE ANALYSIS

### Current: `plc_service.py` (245 lines)

**Flow:**
```
Request -> plc.py endpoint -> get_plc_service() -> PLCService.read_plc_data()
   -> _get_client() (creates/reuses ModbusTcpClient)
   -> client.connect() (sync, blocking!)
   -> run_in_executor(read_holding_registers, address=0, count=2)
   -> Parse 24 bits from 2 registers
   -> Return PLCData dict
```

**Flaws:**

| # | Flaw | Impact |
|---|------|--------|
| 1 | No reconnect logic | Stale connections never recovered |
| 2 | No circuit breaker | Dead PLC retried on every request (5s timeout x 3 retries) |
| 3 | Singleton not thread-safe | Race condition on first concurrent call (`plc_service.py:243`) |
| 4 | `close_all()` never called | Connections leak on shutdown |
| 5 | No startup/shutdown lifecycle | FastAPI has no `lifespan` handler |
| 6 | Hardcoded PLC configs | Can't add/remove PLCs without code change |
| 7 | 4 overlapping API endpoints | `/status`, `/all`, `/plc1`, `/plc2` return different shapes |
| 8 | No caching/stale-while-revalidate | Every poll hits the PLC directly |
| 9 | String matching for PLC lookup | `"PLC 1" in plc` is fragile (`plc.py:27-31`) |

### Proposed Backend Structure

```
app/
├── main.py                    # FastAPI app with lifespan, CORS config from env
├── config.py                  # Pydantic Settings - reads env vars
├── models/
│   ├── __init__.py
│   └── plc.py                 # PLCConfig, InputBit, PLCData (Pydantic models)
├── services/
│   ├── __init__.py
│   └── plc_service.py         # Async-safe, reconnect, circuit breaker, caching
├── api/
│   ├── __init__.py
│   └── endpoints/
│       ├── __init__.py
│       ├── plc.py             # Clean RESTful endpoints
│       └── health.py          # Lightweight health (no PLC reads)
└── middleware/
    ├── __init__.py
    └── rate_limit.py          # Basic rate limiting
```

---

## 5. FRONTEND ANALYSIS

### Current State
- Single `page.tsx` file (366 lines) containing ALL logic, types, and UI
- No component separation
- Polling via `setInterval` (overlap bug)
- Duplicate `page.tsx` at root level (unused by Next.js)
- PLC IPs hardcoded in frontend source
- No error boundaries
- No loading skeletons

### UI/UX Flaws

| # | Flaw | Detail |
|---|------|--------|
| 1 | 24 input cells, most blank | 18/24 PLC1 and 21/24 PLC2 inputs have no description - shows empty cells |
| 2 | No meaningful empty states | "Loading..." spinner only; no "disconnected" visual distinction |
| 3 | Binary view shows MW1 as input | Label says "Inputs 23-16" for output register |
| 4 | No mobile optimization | Header buttons wrap poorly on small screens |
| 5 | No data history | Can't see what changed between polls |
| 6 | Auto-refresh spinner always animates | Confusing - unclear if it's loading or just enabled |
| 7 | `animate-spin` on RefreshCw during loading | But `loading` state never resets to false after first load completes |
| 8 | No dark mode toggle | Only follows system preference |
| 9 | Footer exposes internal IPs and links | Security concern |

### Register Display Labels (Current vs Correct)

| Register | Current Label | Should Be |
|----------|--------------|-----------|
| %MW0 | "Inputs 0-15" | "Input Register (%MW0)" |
| %MW1 | "Inputs 16-23" | "Output Register (%MW1) - Future" or hide entirely |

---

## 6. MUST-HAVES (Before Production)

### M1: Fix `%MW0`/`%MW1` distinction
- `%MW0` = input register (16 bits, I0.0-I0.15) -- **this is what we focus on**
- `%MW1` = output register -- **future, do not read or display for now**
- Change `read_holding_registers(address=0, count=2, ...)` to `count=1` (only MW0)
- Remove bits 16-23 from the input grid
- Hide `%MW1` from register display and binary view

### M2: Use environment variables
- Read `PLC1_HOST`, `PLC2_HOST`, `PLC_PORT` from `os.environ`
- Use `pydantic.Settings` or `python-dotenv`

### M3: Fix division by zero
- Guard: `data.total_inputs > 0 ? Math.round(...) : 0`

### M4: Async connection handling
- Wrap `client.connect()` in `run_in_executor`
- Add reconnect logic with exponential backoff

### M5: Add `.gitignore`
- Node modules, `.next`, `__pycache__`, `.env`, etc.

### M6: Remove duplicate `frontend/page.tsx`
- Delete the root-level duplicate

### M7: Fix polling overlap
- Replace `setInterval` with chained `setTimeout`

### M8: Restrict CORS
- Replace `allow_origins=["*"]` with specific frontend URL

### M9: Input descriptions
- Fill in all 16 input descriptions for each PLC (currently only 6/16 for PLC1, 3/16 for PLC2 have descriptions for MW0)

### M10: Clean up API endpoints
- Remove overlapping `/plc1`, `/plc2`, `/all`
- Keep `/status` (with optional filter) as single endpoint
- Separate lightweight `/health` from PLC-reading endpoint

---

## 7. NICE-TO-HAVES (Future Improvements)

### Backend
- **WebSocket/SSE** for real-time push instead of polling
- **Caching with TTL** - serve stale data if PLC is slow
- **Circuit breaker** per PLC - stop hammering dead PLCs
- **Configurable PLCs** - add/remove from config or API, not code
- **Time-series storage** (SQLite/InfluxDB) for historical data
- **Logging with levels** - actually use `LOG_LEVEL` env var
- **Rate limiting middleware**
- **Basic auth or API key**

### Frontend
- **Component decomposition** - separate `PLCPanel`, `InputGrid`, `RegisterView`, `StatsCard`
- **Historical trend sparklines** - show input changes over time
- **Alarm/notification system** - alert on fault states (I0.3 on PLC1)
- **Dark mode toggle** (not just system preference)
- **Responsive header** for mobile
- **Color-coded fault inputs** - red instead of green for fault bits like I0.3
- **Connection status history** - log of connect/disconnect events
- **Remove internal IP exposure** from frontend

### Output Register Support (Future)
- New `OutputBit` model for `%MW1` bits
- Write endpoint: `POST /api/plc/{id}/outputs` using Modbus FC06/FC16
- UI toggle controls for output bits
- Confirmation dialogs before writes
- Audit log for all output changes

---

## 8. WORKFLOW DIAGRAM

### Current (incorrect - reads both MW0 and MW1 as inputs)

```
Browser                Next.js (3100)          FastAPI (8100)         PLCs (502)
  |                        |                        |                     |
  |--GET /status---------->|                        |                     |
  |                        |--fetch /api/plc/status>|                     |
  |                        |                        |--Modbus FC03-------->|
  |                        |                        |  addr=0, count=2    |
  |                        |                        |<--registers[0:1]----|
  |                        |                        |                     |
  |                        |   Parse 24 bits from   |                     |
  |                        |   MW0 (bits 0-15)      |                     |
  |                        |   MW1 (bits 16-23)     |                     |
  |                        |                        |                     |
  |                        |<--JSON {plcs:{...}}----|                     |
  |<--Render dashboard-----|                        |                     |
  |                        |                        |                     |
  |   [5s setInterval]     |                        |                     |
  |--repeat--------------->|                        |                     |
```

### Target (input-only focus - MW0 only)

```
Browser                Next.js (3100)          FastAPI (8100)         PLCs (502)
  |                        |                        |                     |
  |                        |--fetch /api/plc/status>|                     |
  |                        |                        |--Modbus FC03-------->|
  |                        |                        |  addr=0, count=1    |  <-- ONLY MW0
  |                        |                        |<--registers[0]------|
  |                        |                        |                     |
  |                        |   Parse 16 bits from   |                     |
  |                        |   MW0 (inputs 0-15)    |                     |
  |                        |                        |                     |
  |                        |<--JSON {plcs:{...}}----|                     |
  |<--Render 16 inputs-----|                        |                     |
```

---

## 9. FILE INVENTORY

| # | File | Lines | Purpose |
|---|------|-------|---------|
| 1 | `.env.docker` | 9 | Docker env vars (UNUSED by code) |
| 2 | `ANALYSIS.md` | 383 | Pre-existing analysis document |
| 3 | `docker-compose.yml` | 44 | Docker Compose orchestration |
| 4 | `backend/.dockerignore` | 7 | Docker build exclusions |
| 5 | `backend/.env.example` | 9 | Environment template |
| 6 | `backend/Dockerfile` | 16 | Python 3.11-slim container |
| 7 | `backend/requirements.txt` | 6 | Python dependencies |
| 8 | `backend/app/__init__.py` | 0 | Package marker |
| 9 | `backend/app/main.py` | 19 | FastAPI app entry |
| 10 | `backend/app/api/__init__.py` | 0 | Package marker |
| 11 | `backend/app/api/endpoints/__init__.py` | 0 | Package marker |
| 12 | `backend/app/api/endpoints/plc.py` | 101 | API endpoints |
| 13 | `backend/app/services/__init__.py` | 0 | Package marker |
| 14 | `backend/app/services/plc_service.py` | 245 | PLC Modbus communication |
| 15 | `frontend/.dockerignore` | 5 | Docker build exclusions |
| 16 | `frontend/.npmrc` | 4 | NPM registry config |
| 17 | `frontend/Dockerfile` | 29 | Node 20-alpine multi-stage |
| 18 | `frontend/package.json` | 26 | NPM dependencies |
| 19 | `frontend/tsconfig.json` | 27 | TypeScript config |
| 20 | `frontend/next.config.js` | 6 | Next.js config |
| 21 | `frontend/tailwind.config.js` | 10 | Tailwind config |
| 22 | `frontend/postcss.config.js` | 6 | PostCSS config |
| 23 | `frontend/app/globals.css` | 34 | Global styles + dark mode |
| 24 | `frontend/app/layout.tsx` | 19 | Root layout |
| 25 | `frontend/app/page.tsx` | 366 | **MAIN dashboard page** |
| 26 | `frontend/page.tsx` | 372 | Duplicate (unused by Next.js) |

**Total source code files:** 20 (excluding 6 empty `__init__.py` files)
**Total lines of custom code:** ~1,300 lines (backend ~365, frontend ~810, config ~100, docs ~383)
**No test files found.**
**No database files found.**
**No `.gitignore` file found.**

---

## 10. SUMMARY SCORECARD

| Category | Rating | Key Issue |
|----------|--------|-----------|
| Data Model | 4/10 | No input/output distinction, MW1 misuse |
| Backend | 5/10 | Works but hardcoded, no reconnect, blocking connect |
| Frontend | 6/10 | Clean UI but monolithic, blank descriptions, overlap bug |
| Security | 2/10 | No auth, open CORS, IPs exposed |
| Reliability | 4/10 | No reconnect, no circuit breaker, no caching |
| DevOps | 6/10 | Docker works, but env vars ignored, no .gitignore |
| Testing | 0/10 | Zero tests |
| Documentation | 7/10 | ANALYSIS.md exists, code is commented |

**Bottom line:** The dashboard functions for basic monitoring but has critical issues around register handling (MW0/MW1 confusion), environment variable usage, and reliability. The most urgent fix is properly separating `%MW0` (input, focus) from `%MW1` (output, future) and making the system configurable via environment variables rather than hardcoded values.
