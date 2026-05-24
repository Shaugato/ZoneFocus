from __future__ import annotations

import asyncio
import io
import json
import logging
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from PIL import Image

from filter import PersistenceFilter
from incidents import IncidentBroadcaster, IncidentService
from models import (
    SampleRunRequest,
    ZoneCreate,
    create_zone,
    delete_zone,
    init_db,
    list_incidents,
    list_zones,
)
from pipeline import CompliancePipeline
from rule_engine import RuleEngine
from vision import VisionEngine, get_openai_api_key

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MAX_FRAME_BYTES = 5 * 1024 * 1024
ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}

app = FastAPI(title="ZoneFocus")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

backend_dir = Path(__file__).parent
load_dotenv(backend_dir / ".env")
rule_engine = RuleEngine(backend_dir / "rules")
broadcaster = IncidentBroadcaster()
incident_service = IncidentService(backend_dir / "data" / "snapshots", broadcaster)
pipeline = CompliancePipeline(
    rule_engine=rule_engine,
    vision_engine=VisionEngine(),
    persistence_filter=PersistenceFilter(persistence_threshold=2),
    incident_service=incident_service,
)
app.mount("/snapshots", StaticFiles(directory=backend_dir / "data" / "snapshots"), name="snapshots")


@app.on_event("startup")
async def startup() -> None:
    init_db()
    rule_engine.start()
    if get_openai_api_key() is None:
        logger.error("[vision] ERROR: OPENAI_API_KEY missing; set backend/.env before running real detection")
    logger.info("Backend started")


@app.on_event("shutdown")
async def shutdown() -> None:
    rule_engine.stop()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/zones")
async def api_create_zone(payload: ZoneCreate) -> dict[str, Any]:
    rule = rule_engine.get_rule(payload.rule_id)
    if rule is None:
        raise HTTPException(status_code=422, detail=f"Unknown rule_id: {payload.rule_id}")
    zone = create_zone(payload)
    return {"zone": asdict(zone)}


@app.get("/api/zones")
async def api_list_zones(camera_id: str | None = None) -> dict[str, Any]:
    return {"zones": [asdict(z) for z in list_zones(camera_id=camera_id)]}


@app.delete("/api/zones/{zone_id}")
async def api_delete_zone(zone_id: str) -> dict[str, Any]:
    deleted = delete_zone(zone_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Zone not found")
    return {"deleted": True}


@app.get("/api/rules")
async def api_list_rules() -> dict[str, Any]:
    return {"rules": rule_engine.list_rules()}


@app.get("/api/incidents")
async def api_list_incidents() -> dict[str, Any]:
    return {"incidents": [x.model_dump() for x in list_incidents()]}


def _validate_upload(file: UploadFile, raw: bytes) -> None:
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported file type")
    if not raw:
        raise HTTPException(status_code=422, detail="Empty image payload")
    if len(raw) > MAX_FRAME_BYTES:
        raise HTTPException(status_code=422, detail="Frame too large")


def _image_dimensions(raw: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(raw)) as img:
        return img.size


async def _handle_frame_upload(raw: bytes, camera_id: str, captured_at: str | None) -> dict[str, Any]:
    try:
        width, height = _image_dimensions(raw)
        logger.info("[capture] frame received, %d bytes, %dx%d", len(raw), width, height)
        stats = await pipeline.process_frame(raw, camera_id=camera_id, captured_at=captured_at)
        logger.info("Frame processed: %s", stats)
        return {"ok": True, "stats": stats}
    except Exception as exc:  # noqa: BLE001
        logger.exception("[capture] ERROR: %s", exc)
        return {"ok": False, "error": "frame_skipped"}


@app.post("/api/frame")
async def api_frame_upload(
    file: UploadFile = File(...),
    camera_id: str = Form(default="default"),
    captured_at: str | None = Form(default=None),
) -> dict[str, Any]:
    raw = await file.read()
    _validate_upload(file, raw)
    return await _handle_frame_upload(raw, camera_id, captured_at)


@app.post("/api/frames")
async def api_frames_upload_alias(
    file: UploadFile = File(...),
    camera_id: str = Form(default="default"),
    captured_at: str | None = Form(default=None),
) -> dict[str, Any]:
    return await api_frame_upload(file=file, camera_id=camera_id, captured_at=captured_at)


@app.post("/api/sample-run")
async def api_sample_run(payload: SampleRunRequest) -> dict[str, Any]:
    path = Path(payload.image_path)
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=422, detail="image_path does not exist")
    raw = path.read_bytes()
    if len(raw) > MAX_FRAME_BYTES:
        raise HTTPException(status_code=422, detail="Image too large")
    return await _handle_frame_upload(raw, payload.camera_id, payload.captured_at)


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await broadcaster.connect(ws)
    try:
        while True:
            # Keep the connection alive while allowing optional client pings.
            message = await ws.receive_text()
            if message == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
            await asyncio.sleep(0)
    except WebSocketDisconnect:
        broadcaster.disconnect(ws)
