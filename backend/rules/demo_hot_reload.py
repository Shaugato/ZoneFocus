RULE = {
    "id": "demo_hot_reload",
    "name": "Demo hot reload rule",
    "statement": "Demo rule loaded at runtime.",
    "severity": "low",
    "composer_authored": True,
}


def evaluate(zone: dict, detections: list[dict]) -> list[dict]:
    violations: list[dict] = []
    for item in detections:
        if item.get("label") == "demo-object":
            violations.append(
                {
                    "object": "demo-object",
                    "reason": "Demonstrates hot reload path",
                    "severity": "low",
                    "bbox": item.get("bbox", [0, 0, 0, 0]),
                }
            )
    return violations
