"""Registry rule: replan storm.

Catches a planner thrashing on an unreachable or flickering goal: the
global planner re-plans over and over while the robot goes nowhere and
the task never completes. The built-in oscillation rule needs angular
velocity flips to fire; a replan storm can happen with the base barely
moving at all — a goal inside newly mapped clutter, a costmap that
flickers between passable and blocked, or a dispatcher re-sending a
doomed goal.

Maps to controller_oscillation: the storm is planner/controller churn,
and that category's runbook (critic weights, costmap inflation,
reproduce in simulation) is the right starting point. When clearance
telemetry shows a physical blockage, the built-in obstacle rule scores
higher and wins — this rule covers the storms with no obstacle in the
data.

Run it from a checkout:

    PYTHONPATH=contrib/rules/replan_storm \\
    BLACKBOX_EXTRA_RULES=replan_storm:replan_storm make api
"""

from __future__ import annotations

from blackbox_api.analysis.features import IncidentFeatures
from blackbox_api.analysis.rules import RuleResult
from blackbox_api.analysis.thresholds import AnalysisThresholds
from blackbox_api.schemas import EvidenceItem, FailureCategory, TelemetryChannel

#: Re-plans at or above this count are a storm, not normal avoidance.
MIN_REPLANS = 6
#: Total displacement below this across the run is "going nowhere".
MAX_STORM_DISPLACEMENT_M = 1.0


def replan_storm(
    features: IncidentFeatures, thresholds: AnalysisThresholds
) -> RuleResult:
    conditions: list[str] = []
    evidence: list[EvidenceItem] = []
    score = 0.0

    anchor = features.failure_t or features.timeout_t or 0.0
    storming = features.replan_count >= MIN_REPLANS
    if storming:
        score += 0.40
        conditions.append(f"replans>={MIN_REPLANS}")
        evidence.append(EvidenceItem(
            id="storm-replans",
            summary=(
                f"Planner re-planned {features.replan_count} times in a "
                f"{features.duration_s:.0f} s run"
            ),
            detail="Re-planning this often means every produced plan "
            "immediately became invalid — the goal is unreachable or "
            "the costmap is flickering.",
            t=anchor,
            channel=TelemetryChannel.PLANNER_STATE,
            tags=["planner", "replanning"],
        ))

    if storming and features.total_displacement < MAX_STORM_DISPLACEMENT_M:
        score += 0.25
        conditions.append("no_net_progress")
        evidence.append(EvidenceItem(
            id="storm-displacement",
            summary=(
                f"Net displacement across the whole run was only "
                f"{features.total_displacement:.2f} m"
            ),
            t=0.0,
            t_end=features.duration_s,
            channel=TelemetryChannel.POS_X,
            tags=["motion"],
        ))

    if storming and (features.task_failed or features.timed_out):
        score += 0.20
        conditions.append("task_not_completed")
        evidence.append(EvidenceItem(
            id="storm-outcome",
            summary=f"Task ended unsuccessfully at t={anchor:.1f} s",
            t=anchor,
            tags=["outcome"],
        ))

    if storming and features.goal_active_at_end:
        score += 0.15
        conditions.append("goal_still_active")

    return RuleResult(
        rule_id="contrib_replan_storm",
        category=FailureCategory.CONTROLLER_OSCILLATION,
        score=round(score, 3),
        evidence=evidence,
        conditions_met=conditions,
        explanation=(
            "The planner stormed: it re-planned continuously while the "
            "robot made no net progress and the task never completed — "
            "planner/controller churn on a goal the system could not "
            "actually reach."
        ),
        recommended_actions=[
            "Check whether the goal pose was reachable on the deployed "
            "map version at dispatch time",
            "Inspect the costmap around the robot for cells flickering "
            "between free and occupied",
            "Rate-limit goal re-dispatch so a doomed goal fails fast "
            "instead of storming",
            "Reproduce in simulation with the recorded map and goal to "
            "see what invalidates each plan",
        ],
    )
