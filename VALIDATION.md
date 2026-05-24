# Validation Checklist

## Phase 0 - Scaffold
- ✅ Repository scaffolded to target layout (`backend`, `frontend`, rules/data/tests)
- ✅ `requirements.txt`, `.env.example`, `README.md` created
- ✅ Backend starts with Uvicorn
- ✅ `GET /health` returns 200 (`{"status":"ok"}`)

## Phase 1 - Webcam Capture + Upload
- ✅ Frontend captures webcam with `getUserMedia`
- ✅ Frame upload loop configured every ~2.5 seconds in dashboard
- ✅ Backend accepts image frame uploads (`/api/frame`; `/api/frames` remains as a compatibility alias)

## Phase 2 - Zone Setup + Cropping
- ✅ Setup view supports captured reference frame, draw rectangle, name zone, choose rule
- ✅ Zones persisted in SQLite via `/api/zones`
- ✅ Zones use normalized `[x, y, w, h]` coordinates
- ✅ Pipeline crops frame by zones (`zones.py`) and reports zone count in processing stats

## Phase 3 - Vision Reasoning Engine
- ✅ GPT-4o vision integration implemented in `vision.py`
- ✅ `response_format={"type":"json_object"}` used
- ✅ JSON schema validation + malformed-response resilience implemented
- ✅ Offline tests validate good/malformed JSON behavior

## Phase 4 - Rule Engine + Seed Rules
- ✅ Rule discovery and contract validation implemented
- ✅ Malformed rule module is skipped with warning, no crash
- ✅ Seed modules present:
  - `food_shelf.py`
  - `electronics_desk.py`
  - `keep_clear_zone.py`

## Phase 5 - Persistence & Severity Filter
- ✅ Candidates require persistence threshold before promotion
- ✅ Debounce prevents duplicate incident while object persists
- ✅ Filter behavior covered by tests

## Phase 6 - Incident Service + WebSocket + Dashboard
- ✅ Confirmed incidents persisted in SQLite
- ✅ Snapshot images written to `backend/data/snapshots/`
- ✅ Live websocket event push on new incident
- ✅ Dashboard includes live banner, active alerts panel, and incidents view

## Phase 7 - Hot Reload Rules
- ✅ `watchdog` observer active
- ✅ New rule file added at runtime (`demo_hot_reload.py`) and appears live without restart
- ✅ Malformed file skip behavior verified

## Phase 8 - Polish + Sample-Image Backup Path
- ✅ Polished dark dashboard UI with sidebar + 3 views
- ✅ Sample-image dry run utility added: `backend/sample_dry_run.py`
- ✅ Dry-run endpoint `/api/sample-run` implemented with Pydantic request validation

## Automated Test Results
- ✅ `py -3.12 -m pytest -q`
- ✅ Result: `19 passed`

## Notes
- ✅ Input validation:
  - Pydantic payload validation for JSON endpoints
  - frame endpoint rejects unsupported media type and oversized payload
  - frame uploads carry camera id and capture timestamp metadata
- ✅ Fail-safe behavior:
  - pipeline and stage-level failures are handled by warnings/skip paths, avoiding crash
  - blocked browser camera permissions are shown in the dashboard instead of surfacing as runtime errors
