from __future__ import annotations

import io
import json
import logging
import uuid
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from models import close_incident, create_incident

logger = logging.getLogger(__name__)


class IncidentBroadcaster:
    def __init__(self) -> None:
        self.connections: set[Any] = set()

    async def connect(self, websocket: Any) -> None:
        await websocket.accept()
        self.connections.add(websocket)

    def disconnect(self, websocket: Any) -> None:
        self.connections.discard(websocket)

    @property
    def client_count(self) -> int:
        return len(self.connections)

    async def broadcast(self, event: dict[str, Any]) -> int:
        dead: list[Any] = []
        payload = json.dumps(event)
        delivered = 0
        for ws in list(self.connections):
            try:
                await ws.send_text(payload)
                delivered += 1
            except Exception:  # noqa: BLE001
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)
        return delivered


class IncidentService:
    def __init__(self, snapshots_dir: Path, broadcaster: IncidentBroadcaster) -> None:
        self.snapshots_dir = snapshots_dir
        self.broadcaster = broadcaster
        self.active_by_filter_key: dict[str, str] = {}
        self.snapshots_dir.mkdir(parents=True, exist_ok=True)

    def _save_snapshot(self, frame_bytes: bytes, pixel_bbox: list[float]) -> str:
        with Image.open(io.BytesIO(frame_bytes)) as img:
            rgb = img.convert("RGB")
            draw = ImageDraw.Draw(rgb)
            x, y, w, h = [float(v) for v in pixel_bbox]
            draw.rectangle((x, y, x + w, y + h), outline=(255, 60, 60), width=4)
            filename = f"{uuid.uuid4()}.jpg"
            path = self.snapshots_dir / filename
            rgb.save(path, format="JPEG", quality=90)
            return filename

    async def raise_incident(self, candidate: dict[str, Any], frame_bytes: bytes) -> dict[str, Any]:
        try:
            snapshot_path = self._save_snapshot(frame_bytes, candidate["bbox_pixels"])
            incident = create_incident(
                zone_id=candidate["zone_id"],
                zone_name=candidate["zone_name"],
                rule_id=candidate["rule_id"],
                object_label=candidate["object"],
                severity=candidate["severity"],
                reason=candidate["reason"],
                bbox=candidate["bbox"],
                snapshot_path=snapshot_path,
            ).model_dump()
            filter_key = candidate.get("filter_key")
            if filter_key:
                self.active_by_filter_key[str(filter_key)] = incident["id"]
            pushed = await self.broadcaster.broadcast({"type": "incident_created", "payload": incident})
            logger.info("[incident] created id=%s, pushed to %d clients", incident["id"], pushed)
            return incident
        except Exception as exc:  # noqa: BLE001
            logger.exception("[incident] ERROR: %s", exc)
            raise

    async def close_resolved(self, filter_key: str) -> None:
        incident_id = self.active_by_filter_key.pop(filter_key, None)
        if incident_id is None:
            return
        if close_incident(incident_id):
            await self.broadcaster.broadcast(
                {"type": "incident_closed", "payload": {"id": incident_id, "status": "closed"}}
            )
