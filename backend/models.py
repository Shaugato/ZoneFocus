from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

DATA_DIR = Path(__file__).parent / "data"
DB_PATH = DATA_DIR / "app.db"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_bbox(value: list[float]) -> list[float]:
    if len(value) != 4:
        raise ValueError("bbox must contain [x, y, w, h]")
    x, y, w, h = [float(v) for v in value]
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise ValueError("bbox values must be positive")
    if x > 1 or y > 1 or w > 1 or h > 1 or x + w > 1.0001 or y + h > 1.0001:
        raise ValueError("bbox must be normalized to 0..1 and fit inside the frame")
    return [x, y, w, h]


class ZoneCreate(BaseModel):
    camera_id: str = Field(default="default", min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=120)
    rule_id: str = Field(min_length=1, max_length=120)
    bbox: list[float]

    @field_validator("bbox")
    @classmethod
    def bbox_is_normalized(cls, value: list[float]) -> list[float]:
        return _validate_bbox(value)


class IncidentRead(BaseModel):
    id: str
    zone_id: str
    zone_name: str
    rule_id: str
    object_label: str
    severity: str
    reason: str
    bbox_json: list[float]
    snapshot_path: str
    status: str
    created_at: str


class SampleRunRequest(BaseModel):
    image_path: str = Field(min_length=1)
    camera_id: str = Field(default="default", min_length=1, max_length=120)
    captured_at: str | None = None


@dataclass(slots=True)
class ZoneRow:
    id: str
    camera_id: str
    name: str
    rule_id: str
    bbox: list[float]
    created_at: str


def _connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _connect()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS zones (
                id TEXT PRIMARY KEY,
                camera_id TEXT NOT NULL DEFAULT 'default',
                name TEXT NOT NULL,
                rule_id TEXT NOT NULL,
                x INTEGER NOT NULL DEFAULT 0,
                y INTEGER NOT NULL DEFAULT 0,
                w INTEGER NOT NULL DEFAULT 0,
                h INTEGER NOT NULL DEFAULT 0,
                bbox_json TEXT NOT NULL DEFAULT '[0, 0, 0, 0]',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS incidents (
                id TEXT PRIMARY KEY,
                zone_id TEXT NOT NULL,
                zone_name TEXT NOT NULL,
                rule_id TEXT NOT NULL,
                object_label TEXT NOT NULL,
                severity TEXT NOT NULL,
                reason TEXT NOT NULL,
                bbox_json TEXT NOT NULL,
                snapshot_path TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL
            );
            """
        )
        zone_columns = {row["name"] for row in conn.execute("PRAGMA table_info(zones)").fetchall()}
        if "camera_id" not in zone_columns:
            conn.execute("ALTER TABLE zones ADD COLUMN camera_id TEXT NOT NULL DEFAULT 'default'")
        if "bbox_json" not in zone_columns:
            conn.execute("ALTER TABLE zones ADD COLUMN bbox_json TEXT NOT NULL DEFAULT '[0, 0, 0, 0]'")
        conn.commit()
    finally:
        conn.close()


def create_zone(payload: ZoneCreate) -> ZoneRow:
    zone_id = str(uuid.uuid4())
    created_at = utc_now_iso()
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO zones (id, camera_id, name, rule_id, x, y, w, h, bbox_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                zone_id,
                payload.camera_id,
                payload.name,
                payload.rule_id,
                0,
                0,
                1,
                1,
                json.dumps(payload.bbox),
                created_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return ZoneRow(
        id=zone_id,
        camera_id=payload.camera_id,
        name=payload.name,
        rule_id=payload.rule_id,
        bbox=payload.bbox,
        created_at=created_at,
    )


def delete_zone(zone_id: str) -> bool:
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM zones WHERE id = ?", (zone_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def _zone_from_row(row: sqlite3.Row) -> ZoneRow | None:
    item: dict[str, Any] = dict(row)
    try:
        bbox = _validate_bbox(json.loads(item["bbox_json"]))
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
    return ZoneRow(
        id=item["id"],
        camera_id=item["camera_id"],
        name=item["name"],
        rule_id=item["rule_id"],
        bbox=bbox,
        created_at=item["created_at"],
    )


def list_zones(camera_id: str | None = None) -> list[ZoneRow]:
    conn = _connect()
    try:
        if camera_id is None:
            rows = conn.execute(
                """
                SELECT id, camera_id, name, rule_id, bbox_json, created_at
                FROM zones
                ORDER BY created_at ASC
                """
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, camera_id, name, rule_id, bbox_json, created_at
                FROM zones
                WHERE camera_id = ?
                ORDER BY created_at ASC
                """,
                (camera_id,),
            ).fetchall()
    finally:
        conn.close()

    output: list[ZoneRow] = []
    for row in rows:
        zone = _zone_from_row(row)
        if zone is not None:
            output.append(zone)
    return output


def create_incident(
    *,
    zone_id: str,
    zone_name: str,
    rule_id: str,
    object_label: str,
    severity: str,
    reason: str,
    bbox: list[float],
    snapshot_path: str,
) -> IncidentRead:
    incident_id = str(uuid.uuid4())
    created_at = utc_now_iso()
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO incidents (
                id, zone_id, zone_name, rule_id, object_label, severity,
                reason, bbox_json, snapshot_path, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?)
            """,
            (
                incident_id,
                zone_id,
                zone_name,
                rule_id,
                object_label,
                severity,
                reason,
                json.dumps(bbox),
                snapshot_path,
                created_at,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return IncidentRead(
        id=incident_id,
        zone_id=zone_id,
        zone_name=zone_name,
        rule_id=rule_id,
        object_label=object_label,
        severity=severity,
        reason=reason,
        bbox_json=bbox,
        snapshot_path=snapshot_path,
        status="open",
        created_at=created_at,
    )


def list_incidents(limit: int = 200) -> list[IncidentRead]:
    conn = _connect()
    try:
        rows = conn.execute(
            """
            SELECT id, zone_id, zone_name, rule_id, object_label, severity,
                   reason, bbox_json, snapshot_path, status, created_at
            FROM incidents
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    finally:
        conn.close()

    output: list[IncidentRead] = []
    for row in rows:
        item: dict[str, Any] = dict(row)
        item["bbox_json"] = json.loads(item["bbox_json"])
        output.append(IncidentRead(**item))
    return output


def close_incident(incident_id: str) -> bool:
    conn = _connect()
    try:
        cur = conn.execute(
            "UPDATE incidents SET status = 'closed' WHERE id = ? AND status = 'open'",
            (incident_id,),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()
