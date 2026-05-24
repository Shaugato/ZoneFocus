from __future__ import annotations

import io
import logging
from dataclasses import dataclass

from PIL import Image

from models import ZoneRow

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class ZoneCrop:
    zone: ZoneRow
    image_bytes: bytes
    image_size: tuple[int, int]
    pixel_bbox: list[float]


def normalized_bbox_to_pixels(bbox: list[float], frame_size: tuple[int, int]) -> list[float]:
    width, height = frame_size
    nx, ny, nw, nh = bbox
    return [nx * width, ny * height, nw * width, nh * height]


def crop_zones(frame_bytes: bytes, zones: list[ZoneRow]) -> list[ZoneCrop]:
    if not zones:
        logger.info("[zones] frame cropped into 0 zone images")
        return []

    with Image.open(io.BytesIO(frame_bytes)) as img:
        rgb = img.convert("RGB")
        width, height = rgb.size
        output: list[ZoneCrop] = []
        for zone in zones:
            px, py, pw, ph = normalized_bbox_to_pixels(zone.bbox, (width, height))
            x1 = max(0, int(round(px)))
            y1 = max(0, int(round(py)))
            x2 = min(width, int(round(px + pw)))
            y2 = min(height, int(round(py + ph)))
            if x2 <= x1 or y2 <= y1:
                logger.warning(
                    "[zones] WARNING: zone '%s' produced a 0-size crop from bbox=%s on %dx%d frame",
                    zone.name,
                    zone.bbox,
                    width,
                    height,
                )
                continue
            crop = rgb.crop((x1, y1, x2, y2))
            buf = io.BytesIO()
            crop.save(buf, format="JPEG", quality=88)
            output.append(
                ZoneCrop(
                    zone=zone,
                    image_bytes=buf.getvalue(),
                    image_size=crop.size,
                    pixel_bbox=[float(x1), float(y1), float(x2 - x1), float(y2 - y1)],
                )
            )
        logger.info("[zones] frame cropped into %d zone images", len(output))
        return output
