from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from blackbox_api.analysis.near_miss import detect_signals
from blackbox_api.schemas import Incident


def make_near_miss(baseline: dict) -> dict:
    """A successful run that came close: clearance dip + a recovery."""
    raw = copy.deepcopy(baseline)
    raw["id"] = "INC-TEST-NEARMISS"
    raw["robot_id"] = "W-777"
    raw["summary"] = "Completed, but clearance dipped and a recovery fired."
    for series in raw["telemetry"]:
        if series["channel"] == "obstacle_distance":
            for sample in series["samples"]:
                if 20 <= sample["t"] <= 24:
                    sample["value"] = 0.42
    start = datetime.fromisoformat(raw["start_time"])
    for offset, event_type, message, payload in [
        (30.0, "recovery_started", "spin recovery started", {"behavior": "spin"}),
        (
            33.0,
            "recovery_completed",
            "spin recovery completed",
            {"behavior": "spin", "success": True},
        ),
    ]:
        raw["events"].append(
            {
                "timestamp": (start + timedelta(seconds=offset)).isoformat(),
                "event_type": event_type,
                "subsystem": "navigation",
                "severity": "warning",
                "message": message,
                "payload": payload,
            }
        )
    raw["events"].sort(key=lambda ev: ev["timestamp"])
    return raw


def test_clean_baseline_has_no_signals(
    parsed_incidents: dict[str, Incident],
) -> None:
    assert detect_signals(parsed_incidents["baseline"]) == []


def test_detects_clearance_dip_and_recovery(
    sample_incidents: dict[str, dict],
) -> None:
    incident = Incident.model_validate(make_near_miss(sample_incidents["baseline"]))
    signals = detect_signals(incident)
    assert [s.signal for s in signals] == ["close_clearance", "recovery_on_success"]

    clearance, recovery = signals
    assert "0.42 m" in clearance.detail
    assert clearance.t == 20.0
    assert recovery.t == 30.0
    assert "spin" in recovery.detail
    assert "1 recovery behavior fired" in recovery.detail

    # Deterministic: a second pass yields the identical signals.
    assert detect_signals(incident) == signals


def test_detects_localization_dip(sample_incidents: dict[str, dict]) -> None:
    raw = copy.deepcopy(sample_incidents["baseline"])
    raw["id"] = "INC-TEST-LOCDIP"
    for series in raw["telemetry"]:
        if series["channel"] == "localization_confidence":
            for sample in series["samples"]:
                if 40 <= sample["t"] <= 44:
                    sample["value"] = 0.35
    signals = detect_signals(Incident.model_validate(raw))
    assert [s.signal for s in signals] == ["localization_dip"]
    assert "fell to 0.35" in signals[0].detail


def test_scan_reports_only_successful_runs(seeded_client: TestClient) -> None:
    # The seeded fleet has one success (the clean baseline): no near misses.
    body = seeded_client.get("/api/near-misses").json()
    assert body == {"scanned": 1, "near_misses": [], "clusters": []}


def test_scan_surfaces_an_uploaded_near_miss(
    seeded_client: TestClient, sample_incidents: dict[str, dict]
) -> None:
    raw = make_near_miss(sample_incidents["baseline"])
    upload = seeded_client.post(
        "/api/incidents/upload",
        files={"file": ("nm.json", json.dumps(raw).encode(), "application/json")},
    )
    assert upload.status_code == 201

    body = seeded_client.get("/api/near-misses").json()
    assert body["scanned"] == 2
    assert len(body["near_misses"]) == 1
    miss = body["near_misses"][0]
    assert miss["incident_id"] == "INC-TEST-NEARMISS"
    assert miss["robot_id"] == "W-777"
    assert [s["signal"] for s in miss["signals"]] == [
        "close_clearance",
        "recovery_on_success",
    ]


def test_one_near_miss_does_not_cluster(
    seeded_client: TestClient, sample_incidents: dict[str, dict]
) -> None:
    raw = make_near_miss(sample_incidents["baseline"])
    seeded_client.post(
        "/api/incidents/upload",
        files={"file": ("nm.json", json.dumps(raw).encode(), "application/json")},
    )
    body = seeded_client.get("/api/near-misses").json()
    assert len(body["near_misses"]) == 1
    assert body["clusters"] == []


def test_repeats_at_the_same_spot_cluster(
    seeded_client: TestClient, sample_incidents: dict[str, dict]
) -> None:
    # Two different runs tripping the same signals at the same place:
    # identical telemetry, so the positions land in the same grid cell.
    for n in (1, 2):
        raw = make_near_miss(sample_incidents["baseline"])
        raw["id"] = f"INC-TEST-NEARMISS-{n}"
        raw["robot_id"] = f"W-77{n}"
        upload = seeded_client.post(
            "/api/incidents/upload",
            files={
                "file": ("nm.json", json.dumps(raw).encode(), "application/json")
            },
        )
        assert upload.status_code == 201

    body = seeded_client.get("/api/near-misses").json()
    assert body["scanned"] == 3
    assert len(body["near_misses"]) == 2

    clusters = body["clusters"]
    # Both anchored signals (clearance dip, recovery) recur at one spot each.
    assert [c["signal"] for c in clusters] == [
        "close_clearance",
        "recovery_on_success",
    ]
    for cluster in clusters:
        assert cluster["count"] == 2
        assert sorted(cluster["incident_ids"]) == [
            "INC-TEST-NEARMISS-1",
            "INC-TEST-NEARMISS-2",
        ]
        assert cluster["facility"] == raw["facility"]
        # Grid-snapped to the 1 m cluster cell.
        assert cluster["x"] == round(cluster["x"])
        assert cluster["y"] == round(cluster["y"])


def test_scan_respects_facility_scope(
    seeded_client: TestClient, sample_incidents: dict[str, dict]
) -> None:
    raw = make_near_miss(sample_incidents["baseline"])
    raw["facility"] = "Warehouse 9 — Reno"
    seeded_client.post(
        "/api/incidents/upload",
        files={"file": ("nm.json", json.dumps(raw).encode(), "application/json")},
    )
    body = seeded_client.get(
        "/api/near-misses", params={"facility": "Warehouse 9 — Reno"}
    ).json()
    assert body["scanned"] == 1
    assert body["near_misses"][0]["incident_id"] == "INC-TEST-NEARMISS"
