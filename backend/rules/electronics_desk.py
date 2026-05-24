RULE = {
    "id": "electronics_desk",
    "name": "Electronics desk - no open liquids",
    "statement": "Electronics are allowed. No open liquid containers should be near electronics due to spill risk.",
    "severity": "high",
    "composer_authored": True,
}


def evaluate(zone: dict, detections: list[dict]) -> list[dict]:
    violations: list[dict] = []
    for obj in detections:
        label = str(obj.get("label", "")).lower()
        belongs = obj.get("belongs", True)
        is_liquid = any(token in label for token in ("cup", "drink", "bottle", "mug", "liquid", "jar"))
        if is_liquid or not belongs:
            violations.append(
                {
                    "object": "open liquid container",
                    "reason": obj.get("reason", "Open liquid near electronics is not allowed"),
                    "severity": RULE["severity"],
                    "bbox": obj.get("bbox", [0, 0, 0, 0]),
                }
            )
    return violations
