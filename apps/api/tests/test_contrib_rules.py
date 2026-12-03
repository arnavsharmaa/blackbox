"""Harness for the community rule registry (contrib/rules).

Every registry rule must prove itself: fire on its own fixture
incident, stay quiet on the healthy baseline, be deterministic, and
load through the real plug-in machinery. A directory that breaks the
contract fails the suite, so registry rules cannot rot.
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from blackbox_api.analysis.engine import DIAGNOSIS_THRESHOLD, analyze_incident
from blackbox_api.analysis.features import compute_features
from blackbox_api.analysis.plugins import reset_rules_cache
from blackbox_api.analysis.rules import RuleResult
from blackbox_api.analysis.thresholds import get_thresholds
from blackbox_api.schemas import FailureCategory, Incident

REGISTRY = Path(__file__).resolve().parents[3] / "contrib" / "rules"

RULE_DIRS = sorted(
    d for d in REGISTRY.iterdir() if d.is_dir() and not d.name.startswith(".")
) if REGISTRY.is_dir() else []

params = [pytest.param(d, id=d.name) for d in RULE_DIRS] or [
    pytest.param(
        None, id="empty", marks=pytest.mark.skip(reason="registry is empty")
    )
]


@pytest.fixture(autouse=True)
def _clean_rules_cache() -> Iterator[None]:
    reset_rules_cache()
    yield
    reset_rules_cache()


def _load(rule_dir: Path):
    """Import <name>.py from the rule's directory and return <name>()."""
    sys.path.insert(0, str(rule_dir))
    try:
        module = importlib.import_module(rule_dir.name)
        module = importlib.reload(module)  # isolate repeated harness runs
    finally:
        sys.path.remove(str(rule_dir))
    return getattr(module, rule_dir.name)


def _fixture_incident(rule_dir: Path) -> Incident:
    return Incident.model_validate_json(
        (rule_dir / "fixture.json").read_text()
    )


@pytest.mark.parametrize("rule_dir", params)
def test_layout_and_fixture_schema(rule_dir: Path) -> None:
    assert (rule_dir / f"{rule_dir.name}.py").is_file(), (
        f"{rule_dir.name}/ must contain {rule_dir.name}.py"
    )
    assert (rule_dir / "fixture.json").is_file(), (
        f"{rule_dir.name}/ must contain fixture.json"
    )
    incident = _fixture_incident(rule_dir)  # schema-validates
    assert incident.events, "fixture must carry events"


@pytest.mark.parametrize("rule_dir", params)
def test_rule_fires_on_its_fixture_and_not_on_the_baseline(
    rule_dir: Path, parsed_incidents: dict[str, Incident]
) -> None:
    rule = _load(rule_dir)
    thresholds = get_thresholds()

    fired = rule(
        compute_features(_fixture_incident(rule_dir)), thresholds
    )
    assert isinstance(fired, RuleResult)
    assert fired.category in FailureCategory
    assert fired.score >= DIAGNOSIS_THRESHOLD, (
        f"{rule_dir.name} scored {fired.score} on its own fixture"
    )
    assert fired.evidence, "a firing rule must leave evidence"

    quiet = rule(
        compute_features(parsed_incidents["baseline"]), thresholds
    )
    assert quiet.score < DIAGNOSIS_THRESHOLD, (
        f"{rule_dir.name} scored {quiet.score} on the healthy baseline"
    )


@pytest.mark.parametrize("rule_dir", params)
def test_rule_is_deterministic(rule_dir: Path) -> None:
    rule = _load(rule_dir)
    features = compute_features(_fixture_incident(rule_dir))
    thresholds = get_thresholds()
    assert rule(features, thresholds) == rule(features, thresholds)


@pytest.mark.parametrize("rule_dir", params)
def test_rule_wins_through_the_plugin_registry(
    rule_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        "BLACKBOX_EXTRA_RULES", f"{rule_dir.name}:{rule_dir.name}"
    )
    monkeypatch.syspath_prepend(str(rule_dir))
    reset_rules_cache()

    rule = _load(rule_dir)
    expected = rule(
        compute_features(_fixture_incident(rule_dir)), get_thresholds()
    )
    analysis = analyze_incident(_fixture_incident(rule_dir))
    assert expected.rule_id in analysis.rules_triggered
    assert analysis.failure_category is expected.category
