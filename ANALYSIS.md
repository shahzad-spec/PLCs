# PLC Monitoring Dashboard — Comprehensive Project Analysis

**Date:** 2026-05-16
**Analyzer:** Hermes Agent (qwen3.6-plus)
**Project:** `/mnt/c/Users/askii/Documents/PLCs/plc-monitoring-dashboard/`

---

## 1. CURRENT STATE OVERVIEW

### Architecture
A Dockerized full-stack application with two services on a custom bridge network (`plc-net`):

- **Backend** (`plc-backend`): Python FastAPI on port 8000 (host: 8100)
  - Framework: FastAPI 0.109.0 + Uvicorn
  - Modbus TCP library: pymodbus 3.6.3
  - Pydantic 2.5.3 for validation
- **Frontend** (`plc-frontend`): Next.js 14 on port 3000 (host: 3100)
  - React 18, TypeScript, Tailwind CSS 3.3.6
  - Lucide React icons
  - `output: 'standalone'` for Docker optimization
  - Build-time `NEXT_PUBLIC_API_URL` hardcoded to `https://plc-api.askiiot.online`

### Data Flow
```
PLC1 (10.130.40.10:502) ─┐
                          ├→ Modbus TCP → FastAPI Backend (port 8100) → JSON → Next.js Frontend (port 3100) → Cloudflare Tunnel
PLC2 (10.130.40.20:502) ─┘
```

- Frontend polls `/api/plc/status` every 5 seconds via `setInterval`
- Backend reads holding registers 0-1 (MW0, MW1) from each PLC via pymodbus
- Exposed externally via Cloudflare tunnel: `plc.askiiot.online` (frontend) + `plc-api.askiiot.online` (backend)

### Technology Stack Assessment
| Component | Version | Status |
|-----------|---------|--------|
| Python | 3.11-slim | ✅ Good |
| FastAPI | 0.109.0 | ⚠️ Outdated (latest: 0.115+) |
| pymodbus | 3.6.3 | ⚠️ Outdated (latest: 3.8+) |
| Next.js | 14.0.4 | ⚠️ Outdated (latest: 15.x) |
| Node.js | 20-alpine | ✅ Good |
| Tailwind | 3.3.6 | ✅ Good |

---

## 2. PLC INTEGRATION ANALYSIS

### How PLCs Are Connected
- Two PLCs: PLC1 (10.130.40.10) and PLC2 (10.130.40.20) on Modbus TCP port 502
- Each read reads **2 holding registers** (address 0-1, slave=1)
- MW0 = inputs 0-15, MW1 = inputs 16-23 (24 bits total)
- Single persistent `ModbusTcpClient` per PLC (reused across requests)
- Concurrent reading via `asyncio.gather`

### Register Mapping — CRITICAL ISSUE ⚠️

**Current code reads `client.read_holding_registers(address=0, count=2, slave=1)`** — this reads **Holding Registers** (4x registers, function code 03).

**Your requirement:**
- `%MW0` of each PLC must be **INPUT register** (read-only from PLC)
- `%MV1` of each PLC must be **OUTPUT register** (write to PLC) — FUTURE PLAN

**Problem:** The code correctly reads MW0 (which maps to holding register address 0), but the terminology is confusing:

| Siemens/Modbus Notation | What it means | Current code |
|------------------------|---------------|--------------|
| `%MW0` / `%MW1` | Memory Words (internal PLC memory) | ✅ Read via holding registers (FC 03) |
| `%I0.x` | Physical digital inputs | ❌ NOT being read |
| `%Q0.x` | Physical digital outputs | ❌ Not applicable (future) |

**The actual question is: What does the PLC map to MW0 and MW1?** If the PLC program maps physical inputs (%I) to memory words (%MW0, %MW1), then the current approach is correct — you're reading MW0/MW1 as the PLC's representation of input status. But this needs explicit documentation.

**What the code should document clearly:**
- MW0 and MW1 are **read-only memory words** in the PLC (input status)
- These are read via **Holding Register** function code (FC 03) — standard for memory word access
- MW1 output registers (%MW1 for writes) are out of scope for this phase

### Register Parsing
- Bits 0-15 of MW0 → inputs I0.0 through I0.15
- Bits 0-7 of MW1 → inputs I0.16 through I0.23
- Label format: `I{word}.{bit}` (e.g., `I0.0`, `I0.17`)

### Input Descriptions
**PLC1 (Thermal Boiler):** 6 of 24 inputs described, 18 blank
**PLC2 (Chiller System):** 3 of 24 inputs described, 21 blank

**Gap:** Most input bits have no descriptions — critical for a monitoring dashboard where operators need to know what each indicator means.

---

## 3. BACKEND ANALYSIS

### FastAPI Structure (`backend/app/main.py`)
- Clean but minimal
- Single router: `plc.py` mounted at `/api/plc`
- CORS set to `allow_origins=["*"]` — **SECURITY ISSUE** (see below)
- `/health` endpoint exists — used by Docker healthcheck

### API Endpoints (`backend/app/api/endpoints/plc.py`)
| Endpoint | Purpose | Issues |
|----------|---------|--------|
| `GET /api/plc/status` | Get all or filtered PLC data | String-matching filter is fragile |
| `GET /api/plc/plc1` | Get PLC1 data only | Redundant with `/status` |
| `GET /api/plc/plc2` | Get PLC2 data only | Redundant with `/status` |
| `GET /api/plc/all` | Get all PLCs | Redundant with `/status` |
| `GET /api/plc/health` | Check PLC connections | Blocks on read (calls PLC) |

**Issues:**
1. **Too many overlapping endpoints** — `/status`, `/all`, `/plc1`, `/plc2` do similar things
2. **PLC filter by string** (`"PLC 1" in plc`) is fragile and not RESTful
3. **Health endpoint reads from PLCs** — if a PLC is down, the health check itself fails, creating a feedback loop

### PLC Service (`backend/app/services/plc_service.py`)

**Strengths:**
- Clean class-based design with `PLCConfig`, `PLCInputStatus`, `PLCData`
- Async executor for blocking Modbus calls (`run_in_executor`)
- Concurrent reads via `asyncio.gather`
- Exception handling for Modbus errors
- Connection reuse pattern

**Critical Issues:**

1. **No connection timeout on initial connect:**
   ```python
   if not client.connected:
       client.connect()  # Can block for 5s (timeout) without async
   ```
   The `client.connect()` call is synchronous inside an async context. Even though it's inside `run_in_executor` for the register read, the connect itself is NOT in the executor.

2. **No connection health check / reconnect logic:**
   - If a PLC drops connection, the service keeps trying to use the stale client
   - No `client.close()` before reconnect
   - No circuit breaker pattern

3. **Hardcoded PLC configs in code:**
   ```python
   PLC1_CONFIG = PLCConfig("PLC 1 - Thermal Boiler", "10.130.40.10", 502)
   ```
   Environment variables (`PLC1_HOST`, `PLC2_HOST`) are in `.env.docker` but **never read by the code**. The service ignores them entirely and uses hardcoded IPs.

4. **No input validation on register reads:**
   - If `registers` has fewer than 2 elements, it handles it but logs nothing useful
   - No validation that register values are within expected ranges

5. **Singleton pattern without thread safety:**
   ```python
   def get_plc_service():
       global _plc_service
       if _plc_service is None:
           _plc_service = PLCService()
       return _plc_service
   ```
   Race condition possible on first call.

6. **No logging configuration:**
   - Logger is created but no handler is configured in `main.py`
   - `LOG_LEVEL` env var is never used

7. **pymodbus version 3.6.3 API changes:**
   - In pymodbus 3.x, `client.connected` property behavior changed
   - `read_holding_registers` returns `ModbusResponse` — `.isError()` works but may behave differently in newer versions

### Dockerfile (Backend)
- Uses `python:3.11-slim` — good
- Installs `curl` for healthcheck — good
- No `.dockerignore` issues (it exists)
- ⚠️ Missing: `ENV` for `LOG_LEVEL`, `PYTHONUNBUFFERED=1`

---

## 4. FRONTEND ANALYSIS

### Next.js Structure
- All code in a single `app/page.tsx` file (366 lines)
- No component separation
- No API route layer (correct — calls external backend)

### Data Fetching
- Polls every 5 seconds via `setInterval` in `useEffect`
- Single endpoint: `${API_BASE_URL}/api/plc/status`
- No WebSocket/SSE — acceptable for 5s polling

### UI/UX Assessment

**Good:**
- Clean card-based layout with dark mode support
- Connection status indicators (green/red/orange dots)
- Input status grid with visual ON/OFF indicators
- Binary view for register values
- System overview with summary stats
- Auto-refresh toggle
- Loom 3 Operating Panel quick link
- Responsive grid (1 col mobile, 2 col desktop)

**Issues:**

1. **PLC host IPs hardcoded in frontend:**
   ```typescript
   const PLC1_HOST = '10.130.40.10';
   const PLC2_HOST = '10.130.40.20';
   ```
   These are displayed in the UI but should come from the backend API response.

2. **Division by zero risk:**
   ```typescript
   {Math.round((data.total_inputs_on / data.total_inputs) * 100)}%
   ```
   If `total_inputs` is 0 (PLC disconnected), this produces `NaN%`.

3. **No loading skeleton** — just a spinner that says "Loading..."

4. **No historical data / trends** — only current state

5. **Input grid shows all 24 inputs** including 18+ blank ones — visual noise

6. **No alarm/notification system** — if an input goes OFF/ON unexpectedly, no alert

7. **No filter for blank inputs** — operator has to scan through empty cells

8. **Error state doesn't distinguish** between backend down vs PLC down

### TypeScript
- Interfaces defined but not strictly enforced everywhere
- `plc1Data` and `plc2Data` can be `null` but some code doesn't check (optional chaining helps)

---

## 5. DATA MODEL ANALYSIS

### Current Data Structure
```
PLCData {
  plc_name: string
  timestamp: float (unix epoch)
  inputs: [{ address, is_on, description, label }]
  holding_registers: { 0: int, 1: int }
  connection_status: "connected" | "disconnected" | "error"
  error_message: string | null
  total_inputs_on: int
  total_inputs: int
}
```

### Missing Data Points
- **No historical storage** — data is lost on each read
- **No input descriptions from backend** — frontend displays whatever the backend sends (blank strings for undocumented inputs)
- **No alarm thresholds** — no way to define "normal" vs "abnormal" states
- **No metadata** — PLC location, maintenance schedule, last calibration
- **No input grouping** — inputs should be grouped by subsystem (e.g., "Pumps", "Burners", "Fans")

### Scalability
- Adding a 3rd PLC requires code changes in TWO places (service config + frontend)
- Input descriptions are hardcoded arrays — not data-driven
- No plugin/discovery mechanism for new PLCs

---

## 6. FLAWS, GAPS & ERRORS

### Security Issues
1. **CORS allows all origins** (`allow_origins=["*"]`) — anyone can call your API
2. **No authentication** — dashboard is publicly accessible (even via Cloudflare tunnel)
3. **PLC IPs exposed in frontend** — `10.130.40.10:502` visible in page source
4. **No rate limiting** — anyone can hammer the API
5. **No input sanitization** on the `plc` query parameter

### Error Handling Gaps
1. **Health endpoint can crash** if PLC is completely unreachable (timeout chain)
2. **No graceful degradation** — if one PLC fails, the `/status` endpoint still works but `/health` doesn't
3. **Errors swallowed** — `asyncio.gather(..., return_exceptions=True)` converts errors to dicts but no logging
4. **No retry with backoff** — 3 retries at 5s each means a single failed request takes 15s

### Reliability Concerns
1. **Persistent connections never validated** — if PLC network drops, stale client keeps failing
2. **No connection pooling** — each request doesn't create a new connection, but the single client can get into bad state
3. **No circuit breaker** — if PLC is down, every request still tries to connect (wasting 15s each)
4. **`setInterval` doesn't account for slow responses** — if a request takes 8s, the next starts at 5s creating overlap

### Code Quality
1. **No tests** — zero unit/integration tests
2. **No CI/CD** — no GitHub Actions, no automated builds
3. **No type hints** on several functions
4. **Duplicate endpoints** — `/status?plc=X` and `/plc1`, `/plc2`, `/all` are redundant
5. **Magic numbers** — `502`, `2`, `1`, `24`, `16` scattered throughout
6. **No `.gitignore`** — `node_modules/`, `.next/`, `__pycache__/` could be committed

---

## 7. MUST-HAVES (Critical for Production)

### Priority 1 — Fix Immediately
1. **Fix environment variable usage** — PLC IPs from `.env.docker` are never read by the backend. Service uses hardcoded IPs.
2. **Add connection health check / reconnect logic** — detect stale connections and reconnect
3. **Fix division by zero** in frontend percentage calculation
4. **Document all 24 input bits** for both PLCs — blank descriptions make the dashboard useless
5. **Filter blank inputs** from the UI — show only documented/configured inputs

### Priority 2 — Security
6. **Restrict CORS** to known origins (Cloudflare tunnel domain)
7. **Add basic authentication** — even simple API key or HTTP Basic Auth
8. **Remove PLC IPs from frontend** — don't expose internal network addresses

### Priority 3 — Reliability
9. **Add circuit breaker pattern** — stop hammering unreachable PLCs
10. **Implement proper retry with exponential backoff**
11. **Add request timeout handling** — prevent 15s blocking on slow PLCs
12. **Fix `setInterval` overlap** — use `setTimeout` after response completes

---

## 8. NICE-TO-HAVES (Improvements)

### Short-term
1. **Group inputs by subsystem** (Pumps, Burners, Fans, etc.) with collapsible sections
2. **Add WebSocket or SSE** for real-time updates instead of polling
3. **Historical data logging** — store readings in InfluxDB (you already have it!)
4. **Alarm system** — email/Telegram notification when inputs change state unexpectedly
5. **Input description management** — make descriptions configurable (JSON file or DB)
6. **PLC add/remove** — make PLC discovery dynamic

### Polish
7. **Input value history sparklines** — show recent ON/OFF pattern
8. **Dashboard bookmarks / favorites** — pin important inputs
9. **Dark/light theme toggle** — currently only follows OS preference
10. **Export to CSV/PDF** — for shift reports
11. **Mobile-optimized view** — large touch-friendly buttons for operators

---

## 9. RECOMMENDATIONS ROADMAP

### Phase 1: Immediate Fixes (This Week)
| Task | File(s) | Effort |
|------|---------|--------|
| Read PLC IPs from env vars | `plc_service.py` | 30 min |
| Fix connection reconnect logic | `plc_service.py` | 1 hr |
| Fix division by zero | `page.tsx` | 5 min |
| Add input descriptions for all 24 bits | `plc_service.py` | 1 hr |
| Filter blank inputs in UI | `page.tsx` | 15 min |
| Restrict CORS | `main.py` | 5 min |
| Add logging config | `main.py` | 15 min |

### Phase 2: Short-term Improvements (Next 2 Weeks)
| Task | Effort |
|------|--------|
| Add basic authentication (API key) | 2 hrs |
| Implement circuit breaker pattern | 3 hrs |
| Add request timeout handling | 1 hr |
| Fix frontend polling overlap | 30 min |
| Group inputs by subsystem in UI | 2 hrs |
| Add historical logging to InfluxDB | 4 hrs |
| Add Telegram/Email alarm notifications | 3 hrs |
| Remove redundant API endpoints | 1 hr |
| Add `.gitignore` | 5 min |
| Add unit tests for PLC service | 4 hrs |

### Phase 3: Future Enhancements
| Task | Effort |
|------|--------|
| WebSocket/SSE real-time updates | 4 hrs |
| Input description management UI | 6 hrs |
| Dynamic PLC add/remove | 6 hrs |
| Dashboard export (CSV/PDF) | 3 hrs |
| Mobile-optimized view | 4 hrs |
| **%MV1 Output Register Support** — add write endpoint for future PLC control | 4 hrs |
| Grafana dashboard integration (via InfluxDB) | 2 hrs |
| CI/CD pipeline (GitHub Actions) | 2 hrs |

---

## Summary

This is a solid MVP — the architecture is clean, the UI is functional, and the Modbus reading works. But it has several production-readiness gaps, most critically:

1. **Environment variables are defined but never used** — the backend ignores its own config
2. **No connection resilience** — stale connections aren't detected or recovered
3. **Blank input descriptions** — operators can't identify what most indicators mean
4. **No security** — public API with no auth, open CORS
5. **%MW0 vs %MW1 register semantics need explicit documentation** — the code reads both MW0 and MW1 as input data, but MW1 output registers (for writes) should be tracked separately for the future plan

The good news: most fixes are small and can be done incrementally.
