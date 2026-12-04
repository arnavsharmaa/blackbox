from __future__ import annotations

from fastapi.testclient import TestClient


def test_digest_empty_window(seeded_client: TestClient) -> None:
    # The seeded incidents are from July 2026 — a 7-day window is empty.
    body = seeded_client.get("/api/digest").json()
    assert body["window_days"] == 7
    assert body["total_incidents"] == 0
    assert "No incidents recorded in the window." in body["markdown"]


def test_digest_summarizes_the_window(seeded_client: TestClient) -> None:
    first = seeded_client.get("/api/incidents").json()["items"][0]["id"]
    seeded_client.put(
        f"/api/incidents/{first}/triage", json={"state": "resolved"}
    )

    body = seeded_client.get("/api/digest", params={"days": 365}).json()
    assert body["total_incidents"] == 5
    assert body["critical_incidents"] == 1
    triage = {t["state"]: t["count"] for t in body["triage"]}
    assert triage == {"open": 4, "investigating": 0, "resolved": 1}
    assert body["resolution"]["resolved"] == 1
    # Signatures: the failed delivery and its baseline share a task but
    # not a diagnosed category, so the seeded fleet has no repeats.
    assert body["failure_signatures"] == []
    assert body["top_robots"][0]["robot_id"] == "W-104"

    md = body["markdown"]
    assert "# BlackBox fleet digest — last 365 days" in md
    assert "**5 incidents** (1 critical)" in md
    assert "4 open · 0 investigating · 1 resolved" in md
    assert "Time to resolve: mean" in md
    assert "persistent_obstacle ×1" in md
    assert "## Busiest robots" in md
    assert "W-104 — 2 incidents (1 critical)" in md


def test_digest_validates_days(seeded_client: TestClient) -> None:
    assert (
        seeded_client.get("/api/digest", params={"days": 0}).status_code
        == 422
    )
    assert (
        seeded_client.get("/api/digest", params={"days": 9999}).status_code
        == 422
    )


def test_digest_notify_requires_a_webhook(seeded_client: TestClient) -> None:
    response = seeded_client.post("/api/digest/notify")
    assert response.status_code == 400
    assert "BLACKBOX_WEBHOOK_URL" in response.json()["detail"]


def test_digest_notify_delivers_to_the_webhook(
    seeded_client: TestClient, monkeypatch
) -> None:
    import json
    from typing import Any

    from blackbox_api.config import get_settings

    monkeypatch.setenv("BLACKBOX_WEBHOOK_URL", "http://hooks.test/digest")
    get_settings.cache_clear()
    calls: list[Any] = []

    class _Response:
        def __enter__(self) -> _Response:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda request, timeout=0: calls.append(request) or _Response(),
    )

    response = seeded_client.post(
        "/api/digest/notify", params={"days": 365}
    )
    assert response.status_code == 200
    assert response.json()["total_incidents"] == 5

    assert len(calls) == 1
    payload = json.loads(calls[0].data.decode())
    assert payload["event"] == "fleet_digest"
    assert payload["window_days"] == 365
    assert payload["total_incidents"] == 5
    assert "# BlackBox fleet digest" in payload["text"]

    get_settings.cache_clear()
