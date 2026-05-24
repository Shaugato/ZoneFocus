from pathlib import Path

from rule_engine import RuleEngine


def test_rule_engine_discovers_valid_modules(tmp_path: Path) -> None:
    (tmp_path / "food_shelf.py").write_text(
        """
RULE = {
    "id": "food_shelf",
    "name": "Food shelf",
    "statement": "Only food.",
    "severity": "high",
}

def evaluate(zone, detections):
    return []
""".strip(),
        encoding="utf-8",
    )
    engine = RuleEngine(tmp_path)
    engine.reload()
    assert engine.get_rule("food_shelf") is not None


def test_rule_engine_rejects_malformed_module(tmp_path: Path) -> None:
    (tmp_path / "bad_rule.py").write_text("RULE = {'id': 'bad_rule'}", encoding="utf-8")
    engine = RuleEngine(tmp_path)
    engine.reload()
    assert engine.get_rule("bad_rule") is None
