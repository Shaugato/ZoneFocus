from __future__ import annotations

import asyncio
import logging
from typing import Any

from filter import PersistenceFilter
from incidents import IncidentService
from models import list_zones
from rule_engine import RuleEngine
from vision import VisionEngine
from zones import crop_zones

logger = logging.getLogger(__name__)


class CompliancePipeline:
    def __init__(
        self,
        *,
        rule_engine: RuleEngine,
        vision_engine: VisionEngine,
        persistence_filter: PersistenceFilter,
        incident_service: IncidentService,
    ) -> None:
        self.rule_engine = rule_engine
        self.vision_engine = vision_engine
        self.persistence_filter = persistence_filter
        self.incident_service = incident_service

    async def process_frame(
        self,
        frame_bytes: bytes,
        *,
        camera_id: str = "default",
        captured_at: str | None = None,
    ) -> dict[str, Any]:
        zones = list_zones(camera_id=camera_id)
        if not zones:
            logger.info("[zones] frame cropped into 0 zone images")
            confirmed = self.persistence_filter.process([])
            for filter_key in self.persistence_filter.pop_resolved_keys():
                await self.incident_service.close_resolved(filter_key)
            return {
                "camera_id": camera_id,
                "captured_at": captured_at,
                "zones": 0,
                "candidates": 0,
                "incidents": len(confirmed),
            }

        zone_crops = crop_zones(frame_bytes, zones)
        candidates: list[dict[str, Any]] = []

        for zone_crop in zone_crops:
            zone = zone_crop.zone
            rule = self.rule_engine.get_rule(zone.rule_id)
            if rule is None:
                logger.warning("[rules] zone '%s': unknown rule_id '%s'", zone.name, zone.rule_id)
                continue

            detections = await asyncio.to_thread(
                self.vision_engine.analyze_zone,
                image_bytes=zone_crop.image_bytes,
                zone_name=zone.name,
                rule_statement=rule.statement,
            )
            violations = self.rule_engine.evaluate(
                rule_id=zone.rule_id,
                zone={"id": zone.id, "name": zone.name, "bbox": zone.bbox},
                detections=detections,
            )
            logger.info("[rules] zone '%s': %d violations", zone.name, len(violations))
            for violation in violations:
                candidates.append(
                    {
                        "zone_id": zone.id,
                        "zone_name": zone.name,
                        "rule_id": zone.rule_id,
                        "object": violation.get("object", "unknown"),
                        "severity": violation.get("severity", rule.severity),
                        "reason": violation.get("reason", "rule violation"),
                        "bbox": zone.bbox,
                        "bbox_pixels": zone_crop.pixel_bbox,
                    }
                )

        confirmed = self.persistence_filter.process(candidates)
        incidents: list[dict[str, Any]] = []
        for item in confirmed:
            incident = await self.incident_service.raise_incident(item, frame_bytes)
            incidents.append(incident)

        for filter_key in self.persistence_filter.pop_resolved_keys():
            await self.incident_service.close_resolved(filter_key)

        return {
            "camera_id": camera_id,
            "captured_at": captured_at,
            "zones": len(zone_crops),
            "candidates": len(candidates),
            "incidents": len(incidents),
        }
