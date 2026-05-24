# ZoneFocus

Hackathon implementation of a location-aware monitoring system with:
- browser webcam capture (`getUserMedia`) sampled every ~2.5s
- FastAPI pipeline with zone crops, GPT-4o vision reasoning, rules, persistence filter, and incident alerts
- hot-reloadable rule modules in `backend/rules/`
- React dashboard for Live Monitor, Incidents, and Setup

## Project Structure

```text
/backend
  main.py
  pipeline.py
  zones.py
  vision.py
  rule_engine.py
  filter.py
  incidents.py
  models.py
  sample_dry_run.py
  rules/
  data/
  tests/
  requirements.txt
  .env.example
/frontend
README.md
VALIDATION.md
```

## Prerequisites

- Python 3.11+ (tested with Python 3.12)
- Node.js 20+

## Backend Setup

```bash
cd backend
py -3.12 -m pip install -r requirements.txt
copy .env.example .env
```

Edit `.env` and set:

```env
OPENAI_API_KEY=your_real_key_here
```

## Run Backend

```bash
cd backend
py -3.12 -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

## Frontend Setup + Run

```bash
cd frontend
npm install
npm run dev
```

Open: `http://127.0.0.1:5173`

## How To Use

1. Open **Setup**:
   - click `Capture reference frame`
   - draw a rectangle
   - enter zone name
   - pick rule
   - click `Save Zone`
2. Open **Live Monitor**:
   - webcam displays live
   - frame uploads happen every ~2.5s
   - alerts appear in banner and side panel
3. Open **Incidents**:
   - inspect incident list with snapshot thumbnails

## Rule Module Contract

Each `backend/rules/*.py` module must expose:

```python
RULE = {
    "id": "food_shelf",
    "name": "Food shelf - no foreign objects",
    "statement": "Only packaged food stock belongs here...",
    "severity": "high",  # low | medium | high
}

def evaluate(zone: dict, detections: list[dict]) -> list[dict]:
    ...
```

Malformed modules are skipped (warning logged), never crash the backend.

## Run Tests

```bash
cd backend
py -3.12 -m pytest -q
```

## Phase-8 Sample-Image Dry Run (No Webcam)

Start backend first, then:

```bash
cd backend
py -3.12 sample_dry_run.py
```

This auto-creates `backend/data/sample_dry_run.jpg` if missing and calls `/api/sample-run`.
