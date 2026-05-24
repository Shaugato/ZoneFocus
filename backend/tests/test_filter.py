from filter import PersistenceFilter


def _candidate() -> dict:
    return {
        "zone_id": "z1",
        "zone_name": "Zone 1",
        "rule_id": "food_shelf",
        "object": "cup",
        "severity": "high",
        "reason": "not allowed",
        "bbox": [0.1, 0.1, 0.2, 0.2],
    }


def test_one_sample_no_incident() -> None:
    filt = PersistenceFilter(persistence_threshold=2)
    confirmed = filt.process([_candidate()])
    assert confirmed == []


def test_consecutive_samples_promote_incident() -> None:
    filt = PersistenceFilter(persistence_threshold=2)
    assert filt.process([_candidate()]) == []
    confirmed = filt.process([_candidate()])
    assert len(confirmed) == 1


def test_debounce_avoids_duplicate_while_persisting() -> None:
    filt = PersistenceFilter(persistence_threshold=2)
    filt.process([_candidate()])
    assert len(filt.process([_candidate()])) == 1
    assert filt.process([_candidate()]) == []


def test_candidate_tolerates_one_missed_frame_before_promotion() -> None:
    filt = PersistenceFilter(persistence_threshold=2, promotion_gap_tolerance=2)
    filt.process([_candidate()])
    assert filt.process([]) == []
    confirmed = filt.process([_candidate()])
    assert len(confirmed) == 1


def test_candidate_resets_after_gap_exceeds_tolerance() -> None:
    filt = PersistenceFilter(persistence_threshold=2, promotion_gap_tolerance=2)
    filt.process([_candidate()])
    filt.process([])
    filt.process([])
    assert filt.process([_candidate()]) == []


def test_resolved_key_is_reported_when_active_candidate_disappears() -> None:
    filt = PersistenceFilter(persistence_threshold=2, resolve_miss_threshold=2)
    filt.process([_candidate()])
    confirmed = filt.process([_candidate()])
    assert len(confirmed) == 1
    filter_key = confirmed[0]["filter_key"]

    assert filt.process([]) == []
    assert filt.pop_resolved_keys() == []
    assert filt.process([]) == []
    assert filt.pop_resolved_keys() == [filter_key]
    assert filt.pop_resolved_keys() == []


def test_confirmed_candidates_are_ranked_by_severity() -> None:
    filt = PersistenceFilter(persistence_threshold=1)
    low = {**_candidate(), "object": "paper", "severity": "low"}
    high = {**_candidate(), "object": "raw chicken", "severity": "high"}

    confirmed = filt.process([low, high])

    assert [item["severity"] for item in confirmed] == ["high", "low"]
