from vision import VisionEngine


def test_good_json_parses() -> None:
    engine = VisionEngine()
    payload = """
    {"objects":[
      {"label":"cup","belongs":false,"reason":"not allowed","confidence":0.9}
    ]}
    """
    detections = engine.parse_detection_payload(payload)
    assert len(detections) == 1
    assert detections[0]["label"] == "cup"


def test_malformed_json_is_skipped_without_raising() -> None:
    engine = VisionEngine()
    bad_payload = "not-json"
    detections = engine.parse_detection_payload(bad_payload)
    assert detections == []


def test_partially_bad_items_are_skipped() -> None:
    engine = VisionEngine()
    payload = """
    {"objects":[
      {"label":"cup","belongs":false,"reason":"x","confidence":0.9},
      {"label":"bad","belongs":"nope","reason":"x","confidence":"bad"}
    ]}
    """
    detections = engine.parse_detection_payload(payload)
    assert len(detections) == 1
