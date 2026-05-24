RULE = {
    "id": "food_shelf",
    "name": "Food shelf - no foreign objects",
    "statement": "Only packaged food stock belongs here. No drink containers, personal items, rubbish, or cleaning products.",
    "severity": "high",
    "composer_authored": True,
}


def evaluate(zone: dict, detections: list[dict]) -> list[dict]:
    violations: list[dict] = []
    for obj in detections:
        if not obj.get("belongs", True):
            violations.append(
                {
                    "object": obj.get("label", "unknown"),
                    "reason": obj.get("reason", "Object does not belong on food shelf"),
                    "severity": RULE["severity"],
                    "bbox": obj.get("bbox", [0, 0, 0, 0]),
                }
            )
    return violations
