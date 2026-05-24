RULE = {
    "id": "keep_clear_zone",
    "name": "Keep-clear safety zone",
    "statement": "This area must remain clear for safety and access. No items should block this zone.",
    "severity": "medium",
    "composer_authored": True,
}


def evaluate(zone: dict, detections: list[dict]) -> list[dict]:
    violations: list[dict] = []
    for obj in detections:
        label = str(obj.get("label", "")).lower()
        if label in {"floor", "ground", "empty"}:
            continue
        violations.append(
            {
                "object": obj.get("label", "unknown"),
                "reason": obj.get("reason", "Safety zone should remain unobstructed"),
                "severity": RULE["severity"],
                "bbox": obj.get("bbox", [0, 0, 0, 0]),
            }
        )
    return violations
