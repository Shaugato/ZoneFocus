from __future__ import annotations

import base64
import io
import json
import logging
import os
from typing import Any

from openai import OpenAI
from PIL import Image
from pydantic import BaseModel, ValidationError, field_validator

logger = logging.getLogger(__name__)


def get_openai_api_key() -> str | None:
    api_key = os.getenv("OPENAI_API_KEY", "").strip().strip('"').strip("'")
    if not api_key or api_key == "your_real_key_here":
        return None
    if not api_key.startswith("sk-") or len(api_key) < 40:
        return None
    return api_key


class Detection(BaseModel):
    label: str
    belongs: bool
    reason: str
    confidence: float

    @field_validator("confidence")
    @classmethod
    def confidence_range(cls, value: float) -> float:
        return min(1.0, max(0.0, value))


class VisionEngine:
    def __init__(self, model: str = "gpt-4o") -> None:
        self.model = model
        api_key = get_openai_api_key()
        self.client = OpenAI(api_key=api_key) if api_key else None
        if self.client is None:
            logger.error("[vision] ERROR: OPENAI_API_KEY missing; GPT-4o detection is disabled")

    def _build_prompt(self, zone_name: str, rule_statement: str) -> str:
        return (
            "You are a visual compliance assistant. Return strict json only.\n"
            f"Zone name: {zone_name}\n"
            f"Zone rule statement: {rule_statement}\n\n"
            "List every distinct object visible in this zone image. For each object, say whether it "
            "belongs in this zone given the rule, give a one-line reason, and confidence.\n"
            "Return exactly this JSON shape:\n"
            '{"objects":[{"label":"string","belongs":true,"reason":"string","confidence":0.0}]}'
        )

    def _resize_for_model(self, image_bytes: bytes) -> bytes:
        with Image.open(io.BytesIO(image_bytes)) as img:
            rgb = img.convert("RGB")
            longest = max(rgb.size)
            if longest > 1024:
                scale = 1024 / longest
                new_size = (max(1, int(rgb.width * scale)), max(1, int(rgb.height * scale)))
                rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=86)
            return buf.getvalue()

    def parse_detection_payload(self, payload_text: str) -> list[dict[str, Any]]:
        if not payload_text.strip():
            return []
        raw = self._safe_json(payload_text)
        if not raw:
            logger.error("[vision] ERROR: malformed JSON response could not be repaired")
            return []
        maybe_items: Any
        if isinstance(raw, dict):
            maybe_items = raw.get("objects", raw.get("detections", []))
        else:
            maybe_items = raw
        if not isinstance(maybe_items, list):
            logger.error("[vision] ERROR: JSON response missing objects list")
            return []
        out: list[dict[str, Any]] = []
        for item in maybe_items:
            if not isinstance(item, dict):
                continue
            try:
                parsed = Detection(**item)
            except ValidationError as exc:
                logger.error("[vision] ERROR: invalid object skipped: %s", exc)
                continue
            out.append(parsed.model_dump())
        return out

    def _safe_json(self, text: str) -> dict[str, Any] | list[Any] | None:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            cleaned = text.strip()
            if cleaned.startswith("```"):
                lines = [line for line in cleaned.splitlines() if not line.strip().startswith("```")]
                cleaned = "\n".join(lines)
            start_candidates = [idx for idx in (cleaned.find("{"), cleaned.find("[")) if idx >= 0]
            if not start_candidates:
                return None
            start = min(start_candidates)
            end = max(cleaned.rfind("}"), cleaned.rfind("]"))
            if end <= start:
                return None
            try:
                return json.loads(cleaned[start : end + 1])
            except json.JSONDecodeError:
                return None

    def analyze_zone(self, *, image_bytes: bytes, zone_name: str, rule_statement: str) -> list[dict[str, Any]]:
        if self.client is None:
            logger.error("[vision] ERROR: OPENAI_API_KEY missing; zone '%s' skipped", zone_name)
            return []

        logger.info("[vision] zone '%s': calling GPT-4o", zone_name)
        try:
            prepared = self._resize_for_model(image_bytes)
            b64 = base64.b64encode(prepared).decode("ascii")
            response = self.client.chat.completions.create(
                model=self.model,
                response_format={"type": "json_object"},
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": self._build_prompt(zone_name, rule_statement)},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}},
                        ],
                    },
                ],
                temperature=0,
            )
            text = response.choices[0].message.content or ""
            detections = self.parse_detection_payload(text)
            logger.info("[vision] zone '%s': %d objects returned", zone_name, len(detections))
            return detections
        except Exception as exc:  # noqa: BLE001
            logger.exception("[vision] ERROR: %s", exc)
            return []
