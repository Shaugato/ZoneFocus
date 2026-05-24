from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


def _candidate_key(candidate: dict[str, Any]) -> str:
    object_label = str(candidate.get("object", "unknown")).strip().lower()
    return f"{candidate.get('zone_id')}|{object_label}"


@dataclass(slots=True)
class CandidateState:
    count: int
    last_seen_frame: int


class PersistenceFilter:
    def __init__(
        self,
        persistence_threshold: int = 2,
        resolve_miss_threshold: int = 4,
        promotion_gap_tolerance: int = 2,
    ) -> None:
        self.persistence_threshold = persistence_threshold
        self.resolve_miss_threshold = resolve_miss_threshold
        self.promotion_gap_tolerance = promotion_gap_tolerance
        self.frame_index = 0
        self.states: dict[str, CandidateState] = {}
        self.active_incidents: set[str] = set()
        self.active_misses: dict[str, int] = {}
        self._resolved_keys: list[str] = []

    def process(self, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
        self.frame_index += 1
        self._resolved_keys = []
        seen_keys: set[str] = set()
        confirmed: list[dict[str, Any]] = []

        for candidate in candidates:
            key = _candidate_key(candidate)
            seen_keys.add(key)
            self.active_misses.pop(key, None)
            state = self.states.get(key)
            if state is None:
                state = CandidateState(count=1, last_seen_frame=self.frame_index)
                self.states[key] = state
            else:
                if state.last_seen_frame >= self.frame_index - self.promotion_gap_tolerance:
                    state.count += 1
                else:
                    state.count = 1
                state.last_seen_frame = self.frame_index

            logger.info(
                "[filter] candidate '%s' sample %d/%d",
                candidate.get("object", "unknown"),
                min(state.count, self.persistence_threshold),
                self.persistence_threshold,
            )
            if state.count >= self.persistence_threshold and key not in self.active_incidents:
                promoted = dict(candidate)
                promoted["filter_key"] = key
                promoted["consecutive_samples"] = state.count
                confirmed.append(promoted)
                self.active_incidents.add(key)
                self.active_misses.pop(key, None)
                logger.info("[filter] PROMOTED to incident")

        missing = [k for k in self.active_incidents if k not in seen_keys]
        for k in missing:
            self.active_misses[k] = self.active_misses.get(k, 0) + 1
            if self.active_misses[k] >= self.resolve_miss_threshold:
                self.active_incidents.remove(k)
                self.active_misses.pop(k, None)
                self._resolved_keys.append(k)

        stale = [k for k, state in self.states.items() if state.last_seen_frame < self.frame_index - 1]
        for k in stale:
            self.states.pop(k, None)

        severity_rank = {"high": 3, "medium": 2, "low": 1}
        confirmed.sort(key=lambda item: severity_rank.get(str(item.get("severity")), 0), reverse=True)
        return confirmed

    def pop_resolved_keys(self) -> list[str]:
        resolved = self._resolved_keys
        self._resolved_keys = []
        return resolved
