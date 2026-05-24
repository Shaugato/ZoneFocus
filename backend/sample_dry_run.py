from __future__ import annotations

import argparse
from pathlib import Path

import httpx
from PIL import Image, ImageDraw


def ensure_sample_image(path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (960, 540), (28, 28, 32))
    draw = ImageDraw.Draw(img)
    draw.rectangle((120, 120, 430, 360), outline=(124, 92, 255), width=4)
    draw.text((130, 95), "Food shelf zone", fill=(220, 220, 240))
    img.save(path, format="JPEG", quality=90)


def run(api_base: str, image_path: Path) -> None:
    ensure_sample_image(image_path)
    response = httpx.post(f"{api_base}/api/sample-run", json={"image_path": str(image_path)})
    response.raise_for_status()
    print(response.text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run phase-8 sample-image dry run.")
    parser.add_argument("--api-base", default="http://127.0.0.1:8000")
    parser.add_argument("--image-path", default=str(Path(__file__).parent / "data" / "sample_dry_run.jpg"))
    args = parser.parse_args()
    run(args.api_base, Path(args.image_path))
