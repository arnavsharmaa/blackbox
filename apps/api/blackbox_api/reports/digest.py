"""Periodic fleet digest: the week's incidents as one readable summary.

Collapses the analytics window into the numbers an ops standup actually
reads — incident volume, the triage backlog, how fast resolutions
land, recurring failure signatures, and the busiest robots — with a
Markdown rendering ready to paste into a channel or deliver via the
webhook. Deterministic, like everything else in reporting: same data
in, same digest out.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict

from blackbox_api.analytics import (
    CategoryCount,
    FailureSignature,
    ResolutionStats,
    RobotStats,
    TriageCount,
    compute_analytics,
)
from blackbox_api.storage.repository import IncidentRepository

#: The digest shows at most this many signatures and robots.
TOP_N = 5


class FleetDigest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated_at: datetime
    window_days: int
    facility: str | None
    total_incidents: int
    critical_incidents: int
    categories: list[CategoryCount]
    triage: list[TriageCount]
    resolution: ResolutionStats
    failure_signatures: list[FailureSignature]
    top_robots: list[RobotStats]
    markdown: str


def build_digest(
    repo: IncidentRepository, days: int, facility: str | None = None
) -> FleetDigest:
    now = datetime.now(UTC)
    analytics = compute_analytics(
        repo, facility=facility, start_after=now - timedelta(days=days)
    )
    top_robots = sorted(
        analytics.by_robot, key=lambda r: (-r.incidents, r.robot_id)
    )[:TOP_N]
    digest = FleetDigest(
        generated_at=now,
        window_days=days,
        facility=facility,
        total_incidents=analytics.total_incidents,
        critical_incidents=analytics.critical_incidents,
        categories=analytics.categories,
        triage=analytics.triage,
        resolution=analytics.resolution,
        failure_signatures=analytics.failure_signatures[:TOP_N],
        top_robots=top_robots,
        markdown="",
    )
    digest.markdown = digest_markdown(digest)
    return digest


def digest_markdown(d: FleetDigest) -> str:
    scope = d.facility or "all facilities"
    lines = [
        f"# BlackBox fleet digest — last {d.window_days} days",
        "",
        f"Generated {d.generated_at.strftime('%Y-%m-%d %H:%M UTC')} · "
        f"{scope}",
        "",
    ]
    if d.total_incidents == 0:
        lines.append("No incidents recorded in the window.")
        return "\n".join(lines) + "\n"

    triage = {t.state.value: t.count for t in d.triage}
    lines += [
        f"- **{d.total_incidents} {_plural(d.total_incidents)}** "
        f"({d.critical_incidents} critical)",
        f"- Triage: {triage.get('open', 0)} open · "
        f"{triage.get('investigating', 0)} investigating · "
        f"{triage.get('resolved', 0)} resolved",
    ]
    if d.resolution.resolved and d.resolution.mean_hours is not None:
        lines.append(
            f"- Time to resolve: mean {d.resolution.mean_hours:.1f} h, "
            f"median {d.resolution.median_hours:.1f} h "
            f"({d.resolution.resolved} resolved)"
        )
    else:
        lines.append("- No timed resolutions in the window")

    lines += ["", "## Failure categories", ""]
    lines += [
        f"- {c.category.value} ×{c.count}" for c in d.categories
    ] or ["- none diagnosed"]

    if d.failure_signatures:
        lines += ["", "## Recurring failure signatures", ""]
        for s in d.failure_signatures:
            robots = ", ".join(s.robot_ids)
            lines.append(
                f"- “{s.task_name}” — {s.category.value} ×{s.count} "
                f"(robots {robots}; last seen {s.last_seen})"
            )

    if d.top_robots:
        lines += ["", "## Busiest robots", ""]
        for r in d.top_robots:
            cause = r.top_category.value if r.top_category else "unknown"
            lines.append(
                f"- {r.robot_id} — {r.incidents} {_plural(r.incidents)} "
                f"({r.critical} critical), top cause {cause}, "
                f"last on {r.last_incident}"
            )
    return "\n".join(lines) + "\n"


def _plural(count: int) -> str:
    return "incident" if count == 1 else "incidents"
