import importlib

import pytest


@pytest.mark.parametrize(
    ("module_name", "label", "belongs", "expected_count", "expected_severity"),
    [
        ("food_shelf", "packaged food", True, 0, "high"),
        ("food_shelf", "drink cup", False, 1, "high"),
        ("electronics_desk", "laptop", True, 0, "high"),
        ("electronics_desk", "open cup", False, 1, "high"),
        ("keep_clear_zone", "floor", True, 0, "medium"),
        ("keep_clear_zone", "box", False, 1, "medium"),
        ("keep_clear_zone", "box", True, 1, "medium"),
    ],
)
def test_seed_rule_contract(module_name: str, label: str, belongs: bool, expected_count: int, expected_severity: str) -> None:
    module = importlib.import_module(f"rules.{module_name}")
    detections = [
        {
            "label": label,
            "belongs": belongs,
            "reason": "test",
            "confidence": 0.8,
            "bbox": [1, 2, 3, 4],
        }
    ]
    output = module.evaluate({"id": "zone-1", "name": "Test"}, detections)
    assert len(output) == expected_count
    if output:
        assert output[0]["severity"] == expected_severity


def test_electronics_liquid_violation_uses_stable_object_label() -> None:
    module = importlib.import_module("rules.electronics_desk")
    detections = [
        {
            "label": "jar with spoon",
            "belongs": False,
            "reason": "Open liquid container near electronics.",
            "confidence": 0.9,
        }
    ]
    output = module.evaluate({"id": "zone-1", "name": "Work Table"}, detections)
    assert output[0]["object"] == "open liquid container"
