from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from blackbox_api import cli


class FakeApi:
    """Records requests and returns canned responses per (method, path)."""

    def __init__(self, responses: dict[tuple[str, str], dict[str, Any]]):
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self,
        method: str,
        url: str,
        *,
        token: str | None = None,
        body: bytes | None = None,
        content_type: str | None = None,
    ) -> dict[str, Any]:
        path = url.split("localhost:8000", 1)[1].split("?", 1)[0]
        self.calls.append({
            "method": method, "url": url, "token": token,
            "body": body, "content_type": content_type,
        })
        return self.responses[(method, path)]


def test_list_renders_a_table(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/incidents"): {
        "items": [{
            "id": "INC-1", "robot_id": "W-104", "outcome": "timed_out",
            "failure_category": "persistent_obstacle", "confidence": 0.95,
            "task_name": "Deliver pallet to Loading Bay B",
        }],
        "total": 5,
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["list", "--robot", "W-104"]) == 0
    out = capsys.readouterr().out
    assert "INC-1" in out
    assert "persistent_obstacle" in out
    assert "95%" in out
    assert "(1 of 5 incidents)" in out
    assert "robot_id=W-104" in fake.calls[0]["url"]


def test_list_filters_by_triage(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/incidents"): {
        "items": [{
            "id": "INC-1", "robot_id": "W-104", "outcome": "timed_out",
            "failure_category": "persistent_obstacle", "confidence": 0.95,
            "task_name": "Deliver pallet to Loading Bay B",
            "triage_state": "investigating",
        }],
        "total": 1,
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["list", "--triage", "investigating"]) == 0
    out = capsys.readouterr().out
    assert "TRIAGE" in out
    assert "investigating" in out
    assert "triage=investigating" in fake.calls[0]["url"]


def test_triage_moves_an_incident(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import json as jsonlib

    fake = FakeApi({("PUT", "/api/incidents/INC-1/triage"): {
        "incident_id": "INC-1", "triage_state": "resolved",
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["triage", "INC-1", "resolved"]) == 0
    assert "INC-1 → resolved" in capsys.readouterr().out
    call = fake.calls[0]
    assert call["method"] == "PUT"
    assert call["content_type"] == "application/json"
    assert jsonlib.loads(call["body"].decode()) == {"state": "resolved"}


def test_show_prints_diagnosis_and_feedback(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/incidents/INC-1"): {
        "incident": {
            "id": "INC-1", "task_name": "Deliver",
            "robot_id": "W-104", "robot_model": "AMR", "facility": "W3",
            "start_time": "s", "end_time": "e",
            "outcome": "timed_out", "severity": "critical",
            "summary": "Blocked by a pallet.",
        },
        "analysis": {
            "failure_category": "persistent_obstacle", "confidence": 0.95,
            "explanation": "Blocked.",
            "evidence": [{"t": 31.0, "summary": "zero-velocity streak"}],
        },
        "feedback": {
            "verdict": "corrected", "actual_category": "sensor_dropout",
        },
        "notes": [{"text": "Checked the dock camera.", "author": "ops"}],
        "triage_state": "investigating",
        "triage_updated_at": "2026-11-23T10:00:00+00:00",
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["show", "INC-1"]) == 0
    out = capsys.readouterr().out
    assert "persistent_obstacle (95% confidence)" in out
    assert "t=31.0s zero-velocity streak" in out
    assert "corrected (actually sensor_dropout)" in out
    assert "note     Checked the dock camera. — ops" in out
    assert "triage   investigating (since 2026-11-23T10:00:00+00:00)" in out


def test_upload_sends_multipart(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    incident_file = tmp_path / "incident.json"
    incident_file.write_text("{}")
    fake = FakeApi({("POST", "/api/incidents/upload"): {
        "incident_id": "INC-9", "failure_category": "sensor_dropout",
        "confidence": 0.9, "event_count": 12,
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main([
        "--token", "sekret", "upload", str(incident_file),
        "--metadata", '{"id": "INC-9"}',
    ]) == 0
    assert "INC-9: sensor_dropout (90% confidence, 12 events)" in (
        capsys.readouterr().out
    )
    call = fake.calls[0]
    assert call["token"] == "sekret"
    assert call["content_type"].startswith("multipart/form-data; boundary=")
    assert b'name="metadata"' in call["body"]
    assert b'filename="incident.json"' in call["body"]


def test_prune_refuses_without_yes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({})
    monkeypatch.setattr(cli, "_request", fake)
    assert cli.main(["prune", "--days", "90"]) == 1
    assert "without --yes" in capsys.readouterr().err
    assert fake.calls == []


def test_prune_deletes_with_yes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("DELETE", "/api/incidents"): {
        "deleted": 2, "incident_ids": ["INC-A", "INC-B"],
    }})
    monkeypatch.setattr(cli, "_request", fake)
    assert cli.main([
        "prune", "--before", "2026-01-01T00:00:00Z", "--yes"
    ]) == 0
    out = capsys.readouterr().out
    assert "deleted 2 incident(s)" in out
    assert "INC-B" in out
    assert "before=2026-01-01" in fake.calls[0]["url"]


def test_missing_file_is_a_clean_error(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "_request", FakeApi({}))
    assert cli.main(["upload", "/nope/missing.json"]) == 1
    assert "no such file" in capsys.readouterr().err


def test_incident_to_frames_orders_and_rebases(
    sample_incidents: dict[str, dict[str, Any]],
) -> None:
    incident = sample_incidents["obstacle"]
    frames = cli.incident_to_frames(incident)

    assert frames[0]["type"] == "hello"
    assert frames[0]["meta"]["task_name"] == "Deliver pallet to Loading Bay B"

    body = frames[1:]
    events = [f for f in body if f["type"] == "event"]
    samples = [f for f in body if f["type"] == "sample"]
    assert len(samples) > 100
    # Time-ordered absolute timestamps throughout.
    times = [f["t"] for f in body]
    assert times == sorted(times)
    # The replay stops at the FIRST terminal event (the server cuts
    # there; later frames would start a spurious second incident).
    assert body[-1]["type"] == "event"
    assert body[-1]["event_type"] == "task_timed_out"
    assert len(events) == len(incident["events"]) - 1
    assert all(f["type"] != "cut" for f in body)


def test_incident_to_frames_appends_cut_for_success_runs(
    sample_incidents: dict[str, dict[str, Any]],
) -> None:
    frames = cli.incident_to_frames(sample_incidents["baseline"])
    cut = frames[-1]
    assert cut["type"] == "cut"
    assert cut["id"] == "INC-2026-0721-BASE"
    assert cut["outcome"] == "success"


def test_watch_once_announces_only_new_incidents() -> None:
    known: set[str] = set()
    existing = [
        {
            "id": "INC-1", "robot_id": "W-1", "start_time": "T1",
            "task_name": "Task A", "failure_category": "sensor_dropout",
            "confidence": 0.9,
        },
    ]
    # Baseline pass records without printing.
    assert cli.watch_once(known, existing, announce=False) == []

    arrived = [
        {
            "id": "INC-2", "robot_id": "W-2", "start_time": "T2",
            "task_name": "Task B", "failure_category": None,
            "confidence": None,
        },
        *existing,
    ]
    lines = cli.watch_once(known, arrived, announce=True)
    assert len(lines) == 1
    assert "INC-2" in lines[0]
    assert "unanalyzed" in lines[0]
    # Nothing new on the next poll.
    assert cli.watch_once(known, arrived, announce=True) == []


def test_backup_writes_bundles(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    fake = FakeApi({
        ("GET", "/api/incidents"): {
            "items": [{"id": "INC-A"}, {"id": "INC-B"}], "total": 2,
        },
        ("GET", "/api/incidents/INC-A"): {
            "incident": {"id": "INC-A"}, "analysis": None, "feedback": None,
        },
        ("GET", "/api/incidents/INC-B"): {
            "incident": {"id": "INC-B"}, "analysis": None, "feedback": None,
        },
    })
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["backup", str(tmp_path / "dump")]) == 0
    assert "backed up 2 incident(s)" in capsys.readouterr().out
    import json as jsonlib

    bundle = jsonlib.loads((tmp_path / "dump" / "INC-A.json").read_text())
    assert bundle["incident"]["id"] == "INC-A"


def test_restore_uploads_and_reapplies_feedback(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    import json as jsonlib

    dump = tmp_path / "dump"
    dump.mkdir()
    (dump / "INC-A.json").write_text(jsonlib.dumps({
        "incident": {"id": "INC-A"},
        "analysis": {"failure_category": "sensor_dropout"},
        "feedback": {
            "verdict": "corrected", "actual_category": "persistent_obstacle",
            "note": "operator note",
        },
        "notes": [
            {"text": "Found shrink-wrap on the floor.", "author": "arnav"},
        ],
    }))
    (dump / "junk.json").write_text("{}")
    fake = FakeApi({
        ("POST", "/api/incidents/upload"): {"incident_id": "INC-A"},
        ("POST", "/api/incidents/INC-A/feedback"): {"verdict": "corrected"},
        ("POST", "/api/incidents/INC-A/notes"): {"id": 1},
    })
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["restore", str(dump)]) == 0
    captured = capsys.readouterr()
    assert "restored 1 incident(s)" in captured.out
    assert "skipping junk.json" in captured.err
    upload, feedback, note = fake.calls
    assert b'"id": "INC-A"' in upload["body"]
    payload = jsonlib.loads(feedback["body"].decode())
    assert payload == {
        "verdict": "corrected", "actual_category": "persistent_obstacle",
        "note": "operator note",
    }
    assert jsonlib.loads(note["body"].decode()) == {
        "text": "Found shrink-wrap on the floor.", "author": "arnav",
    }


def test_doctor_reports_healthy(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({
        ("GET", "/health"): {
            "status": "ok", "version": "0.2.0", "schema_version": "1.0",
            "engine_version": "1.0.0", "db_revision": "0002",
            "incidents": 5, "ai_explanations": "disabled",
        },
        ("GET", "/api/incidents"): {"items": [], "total": 0},
    })
    monkeypatch.setattr(cli, "_request", fake)
    monkeypatch.setattr(cli, "_local_version", lambda: "0.2.0")

    assert cli.main(["doctor"]) == 0
    out = capsys.readouterr().out
    assert "db_revision      0002" in out
    assert "api access       ok (open instance)" in out
    assert "all good" in out


def test_doctor_flags_auth_and_version_skew(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fake(method: str, url: str, **kwargs: Any) -> dict[str, Any]:
        if "/health" in url:
            return {"status": "ok", "version": "0.3.0"}
        raise cli.CliError(f"GET {url} failed (401): missing API token")

    monkeypatch.setattr(cli, "_request", fake)
    monkeypatch.setattr(cli, "_local_version", lambda: "0.2.0")

    assert cli.main(["doctor"]) == 1
    err = capsys.readouterr().err
    assert "version skew" in err
    assert "requires a token" in err


def test_diff_prints_the_divergence_table(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/incidents/INC-A/diff/INC-BASE"): {
        "incident": {"id": "INC-A", "outcome": "timed_out"},
        "baseline": {"id": "INC-BASE", "outcome": "success"},
        "first_divergence_t": 20.0,
        "first_divergence_channel": "obstacle_distance",
        "channels": [
            {
                "channel": "obstacle_distance",
                "first_divergence_t": 20.0, "max_abs_delta": 4.57,
            },
            {
                "channel": "planner_state",
                "first_divergence_t": 30.0, "max_abs_delta": None,
            },
            {
                "channel": "battery_pct",
                "first_divergence_t": None, "max_abs_delta": 0.0,
            },
        ],
        "event_types_only_in_incident": ["recovery_started", "task_failed"],
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["diff", "INC-A", "INC-BASE"]) == 0
    out = capsys.readouterr().out
    assert "first divergence: 20.0 s in obstacle_distance" in out
    assert "planner_state" in out and "30.0 s" in out
    assert "battery_pct" in out
    assert "events only in the incident: recovery_started, task_failed" in out


def test_notes_add_and_list(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import json as jsonlib

    fake = FakeApi({
        ("POST", "/api/incidents/INC-1/notes"): {"id": 7},
        ("GET", "/api/incidents/INC-1/notes"): {"items": [
            {
                "text": "Pallet moved.", "author": "arnav",
                "created_at": "2026-11-19T10:00:00+00:00",
            },
        ]},
    })
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main([
        "notes", "INC-1", "Pallet moved.", "--author", "arnav"
    ]) == 0
    assert "added note 7 to INC-1" in capsys.readouterr().out
    payload = jsonlib.loads(fake.calls[0]["body"].decode())
    assert payload == {"text": "Pallet moved.", "author": "arnav"}

    assert cli.main(["notes", "INC-1"]) == 0
    out = capsys.readouterr().out
    assert "[2026-11-19T10:00:00+00:00] Pallet moved. — arnav" in out


def test_rules_lists_builtins_and_plugins(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/rules"): {
        "engine_version": "1.0.0",
        "diagnosis_threshold": 0.5,
        "confidence_ceiling": 0.95,
        "rules": [
            {
                "rule_id": "sensor_dropout", "category": "sensor_dropout",
                "builtin": True,
                "source": "blackbox_api.analysis.rules:rule_sensor_dropout",
                "description": "The obstacle sensor went quiet.",
                "explanation": "…",
                "recommended_actions": ["Check lidar power"],
            },
            {
                "rule_id": "acme_battery_sag", "category": "unknown",
                "builtin": False,
                "source": "acme_rules:battery_sag",
                "description": "",
                "explanation": "",
                "recommended_actions": [],
            },
        ],
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["rules", "--verbose"]) == 0
    out = capsys.readouterr().out
    assert "engine 1.0.0 — diagnosis threshold 50%" in out
    assert "sensor_dropout" in out
    assert "builtin" in out
    assert "plugin acme_rules:battery_sag" in out
    assert "The obstacle sensor went quiet." in out
    assert "- Check lidar power" in out


def test_digest_prints_markdown(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/digest"): {
        "markdown": "# BlackBox fleet digest — last 7 days\n\n- 2 incidents\n",
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["digest"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("# BlackBox fleet digest")
    assert "days=7" in fake.calls[0]["url"]


def test_digest_notify_posts_to_the_server(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("POST", "/api/digest/notify"): {
        "total_incidents": 4, "window_days": 30,
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["digest", "--days", "30", "--notify"]) == 0
    out = capsys.readouterr().out
    assert "digest delivered to the webhook (4 incidents in the last 30 days)" in out
    assert fake.calls[0]["method"] == "POST"
    assert "days=30" in fake.calls[0]["url"]


def test_near_misses_prints_signals(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/near-misses"): {
        "scanned": 3,
        "near_misses": [{
            "incident_id": "INC-NM-1",
            "robot_id": "W-777",
            "task_name": "Deliver pallet to Loading Bay B",
            "facility": "Warehouse 3 — Fremont",
            "start_time": "2026-12-01T08:00:00+00:00",
            "duration_s": 118.0,
            "software_version": "nav-stack 2.14.1",
            "signals": [
                {"signal": "close_clearance", "t": 20.0,
                 "detail": "clearance dipped to 0.42 m"},
                {"signal": "recovery_on_success", "t": None,
                 "detail": "1 recovery behavior fired (spin)"},
            ],
        }],
        "clusters": [{
            "facility": "Warehouse 3 — Fremont",
            "signal": "close_clearance",
            "x": 12.0, "y": 5.0, "count": 2,
            "incident_ids": ["INC-NM-1", "INC-NM-0"],
        }],
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["near-misses"]) == 0
    out = capsys.readouterr().out
    assert "1 near miss in 3 successful runs" in out
    assert "recurring close calls:" in out
    assert (
        "close_clearance ×2 at (12.0, 5.0) m — Warehouse 3 — Fremont: "
        "INC-NM-1, INC-NM-0"
    ) in out
    assert "INC-NM-1  W-777" in out
    assert "close_clearance at t=20.0s: clearance dipped to 0.42 m" in out
    assert "recovery_on_success: 1 recovery behavior fired (spin)" in out


def test_near_misses_empty_scan(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = FakeApi({("GET", "/api/near-misses"): {
        "scanned": 1, "near_misses": [], "clusters": [],
    }})
    monkeypatch.setattr(cli, "_request", fake)

    assert cli.main(["near-misses"]) == 0
    assert "no close calls — 1 successful run stayed clear" in (
        capsys.readouterr().out
    )
