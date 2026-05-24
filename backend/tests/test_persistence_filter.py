from filter import PersistenceFilter


def _candidate(label: str = "open liquid container") -> dict:
    return {
        "zone_id": "zone-1",
        "object": label,
        "severity": "high",
    }


def test_promotes_after_two_consecutive_samples() -> None:
    filter_ = PersistenceFilter(persistence_threshold=2)
    assert filter_.process([_candidate()]) == []
    promoted = filter_.process([_candidate()])
    assert len(promoted) == 1
    assert promoted[0]["filter_key"] == "zone-1|open liquid container"


def test_active_incident_tolerates_one_missed_frame_before_resolving() -> None:
    filter_ = PersistenceFilter(persistence_threshold=2, resolve_miss_threshold=2)
    filter_.process([_candidate()])
    filter_.process([_candidate()])

    assert filter_.process([]) == []
    assert filter_.pop_resolved_keys() == []

    filter_.process([])
    assert filter_.pop_resolved_keys() == ["zone-1|open liquid container"]
