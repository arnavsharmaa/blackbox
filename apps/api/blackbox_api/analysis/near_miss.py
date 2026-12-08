"""Near-miss mining: successful runs that tripped a danger signal.

A fleet's incident list only shows the runs that failed. The runs that
*almost* failed — clearance dipping under the safety threshold, a
localization wobble, recovery behaviors firing on a task that still
completed — carry the same operational warning but never surface. This
module scans successful runs with the same deterministic feature
extraction the rules engine uses and reports every rule-level danger
signal it finds. Reuses the rule thresholds verbatim, so "close call"
always means "what a rule would call dangerous": there are no separate
near-miss knobs to tune.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from blackbox_api.analysis.features import (
    IncidentFeatures,
    compute_features,
    numeric_series,
)
from blackbox_api.analysis.thresholds import AnalysisThresholds, get_thresholds
from blackbox_api.schemas import Incident, Outcome, TelemetryChannel
from blackbox_api.storage.repository import IncidentFilters, IncidentRepository

#: Scan at most this many successful runs per request (newest first).
SCAN_LIMIT = 1000

#: Signal positions within this grid size (meters) count as one cluster.
#: Coarser than the 0.5 m blockage-hotspot grid: a robot's own position
#: during a close call is a looser anchor than a measured obstacle point.
CLUSTER_GRID_M = 1.0


class NearMissSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: Stable identifier, e.g. "close_clearance".
    signal: str
    #: Seconds into the run the signal is anchored to, when known.
    t: float | None
    detail: str


class NearMiss(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incident_id: str
    robot_id: str
    task_name: str
    facility: str
    start_time: datetime
    duration_s: float
    software_version: str
    signals: list[NearMissSignal]


class NearMissCluster(BaseModel):
    """The same danger signal recurring at the same place across runs.

    One near miss is noise; the same close call at the same spot in
    different runs is the environment talking — a shelf edge degrading
    localization, an aisle that keeps getting tight.
    """

    model_config = ConfigDict(extra="forbid")

    facility: str
    signal: str
    #: Grid-cell position (meters, map frame) the signals cluster at.
    x: float
    y: float
    #: Distinct runs that tripped this signal here (always >= 2).
    count: int
    incident_ids: list[str]


class NearMissResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    #: Successful runs examined (the denominator for the list below).
    scanned: int
    near_misses: list[NearMiss]
    clusters: list[NearMissCluster]


def detect_signals(
    incident: Incident, thresholds: AnalysisThresholds | None = None
) -> list[NearMissSignal]:
    """Danger signals in one run, in a fixed deterministic order."""
    th = thresholds or get_thresholds()
    f = compute_features(incident, th)
    signals: list[NearMissSignal] = []
    signals.extend(_close_clearance(f, th))
    signals.extend(_localization_dip(f, th))
    signals.extend(_recovery_on_success(f))
    signals.extend(_oscillation_recovered(f, th))
    return signals


def _close_clearance(
    f: IncidentFeatures, th: AnalysisThresholds
) -> list[NearMissSignal]:
    if f.obstacle_min is None or f.obstacle_min >= th.obstacle_safety_threshold_m:
        return []
    interval = f.obstacle_low_interval
    detail = (
        f"clearance dipped to {f.obstacle_min:.2f} m, under the "
        f"{th.obstacle_safety_threshold_m:.2f} m safety threshold"
    )
    if interval is not None and interval.duration > 0:
        detail += f" for {interval.duration:.1f} s"
    return [
        NearMissSignal(
            signal="close_clearance",
            t=interval.t_start if interval is not None else None,
            detail=detail,
        )
    ]


def _localization_dip(
    f: IncidentFeatures, th: AnalysisThresholds
) -> list[NearMissSignal]:
    faulted = f.loc_conf_min is not None and f.loc_conf_min < th.loc_conf_fault
    dropped = f.loc_conf_max_drop >= th.loc_conf_drop
    if not (faulted or dropped):
        return []
    if faulted:
        detail = (
            f"localization confidence fell to {f.loc_conf_min:.2f}, under "
            f"the {th.loc_conf_fault:.2f} fault level"
        )
    else:
        detail = (
            f"localization confidence dropped {f.loc_conf_max_drop:.2f} "
            f"within a 5 s window (drop threshold "
            f"{th.loc_conf_drop:.2f})"
        )
    return [
        NearMissSignal(signal="localization_dip", t=f.loc_conf_drop_t, detail=detail)
    ]


def _recovery_on_success(f: IncidentFeatures) -> list[NearMissSignal]:
    if not f.recoveries:
        return []
    behaviors = sorted({r.behavior for r in f.recoveries})
    count = len(f.recoveries)
    noun = "recovery behavior" if count == 1 else "recovery behaviors"
    return [
        NearMissSignal(
            signal="recovery_on_success",
            t=f.recoveries[0].t_start,
            detail=f"{count} {noun} fired ({', '.join(behaviors)}) "
            "on a run that still completed",
        )
    ]


def _oscillation_recovered(
    f: IncidentFeatures, th: AnalysisThresholds
) -> list[NearMissSignal]:
    if f.angular_flips < th.angular_flips_min:
        return []
    t = f.angular_flip_window[0] if f.angular_flip_window else None
    return [
        NearMissSignal(
            signal="oscillation_recovered",
            t=t,
            detail=f"{f.angular_flips} angular direction flips "
            f"(oscillation rule fires at {th.angular_flips_min}), "
            "but the controller recovered",
        )
    ]


def _position_at(incident: Incident, t: float) -> tuple[float, float] | None:
    """The robot's recorded position at t: the last sample at or before it."""
    xs = numeric_series(incident, TelemetryChannel.POS_X)
    ys = numeric_series(incident, TelemetryChannel.POS_Y)
    if not xs or not ys:
        return None

    def at(points: list[tuple[float, float]]) -> float | None:
        value: float | None = None
        for pt, pv in points:
            if pt > t:
                break
            value = pv
        return value

    x, y = at(xs), at(ys)
    if x is None or y is None:
        return None
    return x, y


def _cluster(
    located: list[tuple[str, str, str, float, float]],
) -> list[NearMissCluster]:
    """Group (incident_id, facility, signal, x, y) onto the grid."""
    cells: dict[tuple[str, str, float, float], list[str]] = defaultdict(list)
    for incident_id, facility, signal, x, y in located:
        key = (
            facility,
            signal,
            round(x / CLUSTER_GRID_M) * CLUSTER_GRID_M,
            round(y / CLUSTER_GRID_M) * CLUSTER_GRID_M,
        )
        if incident_id not in cells[key]:
            cells[key].append(incident_id)
    clusters = [
        NearMissCluster(
            facility=facility, signal=signal, x=x, y=y, count=len(ids),
            incident_ids=ids,
        )
        for (facility, signal, x, y), ids in cells.items()
        if len(ids) >= 2
    ]
    clusters.sort(key=lambda c: (-c.count, c.facility, c.signal, c.x, c.y))
    return clusters


def scan_near_misses(
    repo: IncidentRepository,
    facility: str | None = None,
    start_after: datetime | None = None,
) -> NearMissResponse:
    """Every successful run in scope that tripped at least one signal.

    Ordered most signals first, then newest first, so the closest calls
    lead the list.
    """
    summaries, _total = repo.list_incidents(
        IncidentFilters(
            outcome=Outcome.SUCCESS,
            facility=facility,
            start_after=start_after,
        ),
        limit=SCAN_LIMIT,
    )
    th = get_thresholds()
    near_misses: list[NearMiss] = []
    located: list[tuple[str, str, str, float, float]] = []
    for summary in summaries:
        incident = repo.get_incident(summary.id)
        if incident is None:
            continue
        signals = detect_signals(incident, th)
        if not signals:
            continue
        for signal in signals:
            if signal.t is None:
                continue
            position = _position_at(incident, signal.t)
            if position is not None:
                located.append(
                    (summary.id, summary.facility, signal.signal, *position)
                )
        near_misses.append(
            NearMiss(
                incident_id=summary.id,
                robot_id=summary.robot_id,
                task_name=summary.task_name,
                facility=summary.facility,
                start_time=summary.start_time,
                duration_s=summary.duration_s,
                software_version=summary.software_version,
                signals=signals,
            )
        )
    near_misses.sort(key=lambda n: n.start_time, reverse=True)
    near_misses.sort(key=lambda n: len(n.signals), reverse=True)
    return NearMissResponse(
        scanned=len(summaries),
        near_misses=near_misses,
        clusters=_cluster(located),
    )
