from io import BytesIO

from PIL import Image

from models import ZoneRow
from zones import crop_zones, normalized_bbox_to_pixels


def _frame() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (1000, 500), (20, 20, 20)).save(buf, format="JPEG")
    return buf.getvalue()


def test_normalized_bbox_converts_to_frame_pixels() -> None:
    assert normalized_bbox_to_pixels([0.1, 0.2, 0.3, 0.4], (1000, 500)) == [
        100.0,
        100.0,
        300.0,
        200.0,
    ]


def test_crop_zones_uses_normalized_bbox() -> None:
    zone = ZoneRow(
        id="zone-1",
        camera_id="default",
        name="Food shelf",
        rule_id="food_shelf",
        bbox=[0.1, 0.2, 0.3, 0.4],
        created_at="2026-05-24T00:00:00+00:00",
    )

    crops = crop_zones(_frame(), [zone])

    assert len(crops) == 1
    assert crops[0].image_size == (300, 200)
    assert crops[0].pixel_bbox == [100.0, 100.0, 300.0, 200.0]
