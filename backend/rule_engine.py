from __future__ import annotations

import importlib.util
import logging
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any, Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

logger = logging.getLogger(__name__)
VALID_SEVERITIES = {"low", "medium", "high"}


@dataclass(slots=True)
class RuleModule:
    id: str
    name: str
    statement: str
    severity: str
    evaluate: Callable[[dict[str, Any], list[dict[str, Any]]], list[dict[str, Any]]]
    source_file: str
    composer_authored: bool


class _RuleWatcher(FileSystemEventHandler):
    def __init__(self, engine: "RuleEngine") -> None:
        self.engine = engine

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        if not event.src_path.endswith(".py"):
            return
        logger.info("[rules] file changed: %s. Reloading rules.", event.src_path)
        self.engine.reload()


class RuleEngine:
    def __init__(self, rules_dir: Path) -> None:
        self.rules_dir = rules_dir
        self.rules: dict[str, RuleModule] = {}
        self.observer: Observer | None = None

    def start(self) -> None:
        self.reload()
        self.observer = Observer()
        self.observer.schedule(_RuleWatcher(self), str(self.rules_dir), recursive=False)
        self.observer.daemon = True
        self.observer.start()

    def stop(self) -> None:
        if self.observer is None:
            return
        self.observer.stop()
        self.observer.join(timeout=2)
        self.observer = None

    def reload(self) -> None:
        loaded: dict[str, RuleModule] = {}
        self.rules_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.rules_dir.glob("*.py")):
            if path.name.startswith("_"):
                continue
            module = self._load_module(path)
            if module is None:
                continue
            try:
                rule = self._validate_module(path, module)
            except Exception as exc:  # noqa: BLE001 - bad rule should not crash pipeline
                logger.warning("[rules] WARNING: skipping malformed rule module %s: %s", path.name, exc)
                continue
            loaded[rule.id] = rule
        self.rules = loaded
        logger.info("[rules] loaded %d valid rules", len(self.rules))

    def _load_module(self, path: Path) -> ModuleType | None:
        spec = importlib.util.spec_from_file_location(f"rules_{path.stem}_{path.stat().st_mtime_ns}", path)
        if spec is None or spec.loader is None:
            logger.warning("[rules] WARNING: could not create import spec for %s", path.name)
            return None
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
            return module
        except Exception as exc:  # noqa: BLE001
            logger.warning("[rules] WARNING: could not import rule module %s: %s", path.name, exc)
            return None

    def _validate_module(self, path: Path, module: ModuleType) -> RuleModule:
        if not hasattr(module, "RULE") or not isinstance(module.RULE, dict):
            raise ValueError("Missing RULE dictionary")
        rule = module.RULE
        required = {"id", "name", "statement", "severity"}
        missing = required - set(rule.keys())
        if missing:
            raise ValueError(f"Missing RULE keys: {sorted(missing)}")
        if rule["severity"] not in VALID_SEVERITIES:
            raise ValueError("RULE.severity must be low|medium|high")
        if rule["id"] != path.stem:
            raise ValueError("RULE.id must match filename")
        evaluate = getattr(module, "evaluate", None)
        if not callable(evaluate):
            raise ValueError("Missing callable evaluate(zone, detections)")
        return RuleModule(
            id=rule["id"],
            name=rule["name"],
            statement=rule["statement"],
            severity=rule["severity"],
            evaluate=evaluate,
            source_file=str(path),
            composer_authored=bool(rule.get("composer_authored", True)),
        )

    def list_rules(self) -> list[dict[str, Any]]:
        return [
            {
                "id": r.id,
                "name": r.name,
                "statement": r.statement,
                "severity": r.severity,
                "composer_authored": r.composer_authored,
                "source_file": r.source_file,
            }
            for r in self.rules.values()
        ]

    def get_rule(self, rule_id: str) -> RuleModule | None:
        return self.rules.get(rule_id)

    def evaluate(
        self,
        *,
        rule_id: str,
        zone: dict[str, Any],
        detections: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        rule = self.get_rule(rule_id)
        if not rule:
            logger.warning("[rules] no rule found for rule_id=%s", rule_id)
            return []
        try:
            raw = rule.evaluate(zone, detections)
            if not isinstance(raw, list):
                raise ValueError("evaluate() must return a list")
            validated: list[dict[str, Any]] = []
            for item in raw:
                if not isinstance(item, dict):
                    continue
                if "severity" not in item:
                    item["severity"] = rule.severity
                validated.append(item)
            return validated
        except Exception as exc:  # noqa: BLE001
            logger.exception("[rules] ERROR: rule %s failed to evaluate: %s", rule_id, exc)
            return []
