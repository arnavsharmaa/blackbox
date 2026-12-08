/**
 * Canonical BlackBox incident schema — TypeScript mirror.
 *
 * Source of truth: apps/api/blackbox_api/schemas/incident.py (Pydantic).
 * apps/api/tests/test_schema_sync.py verifies the enum values and field names
 * here stay in sync with the backend. Update both together.
 */

export const SCHEMA_VERSION = "1.0";

export type Severity = "info" | "warning" | "error" | "critical";

export type Outcome = "success" | "failed" | "timed_out" | "aborted";

export type FailureCategory =
  | "persistent_obstacle"
  | "localization_failure"
  | "controller_oscillation"
  | "sensor_dropout"
  | "unknown";

export type Subsystem =
  | "task_manager"
  | "navigation"
  | "planner"
  | "controller"
  | "localization"
  | "perception"
  | "system";

export type EventType =
  | "task_started"
  | "nav_goal_issued"
  | "pose_updated"
  | "velocity_command"
  | "planner_state_changed"
  | "obstacle_distance_updated"
  | "recovery_started"
  | "recovery_completed"
  | "warning_raised"
  | "error_raised"
  | "task_timed_out"
  | "task_failed";

export type TelemetryChannel =
  | "pos_x"
  | "pos_y"
  | "heading"
  | "linear_velocity"
  | "angular_velocity"
  | "obstacle_distance"
  | "goal_distance"
  | "localization_confidence"
  | "planner_state"
  | "recovery_count"
  | "battery_pct";

export interface IncidentEvent {
  timestamp: string;
  event_type: EventType;
  subsystem: Subsystem;
  severity: Severity;
  message: string;
  payload: Record<string, unknown>;
  correlation_id: string | null;
  evidence_tags: string[];
}

export interface TelemetrySample {
  t: number;
  value: number | string;
}

export interface TelemetrySeries {
  channel: TelemetryChannel;
  unit: string;
  samples: TelemetrySample[];
}

export interface Incident {
  schema_version: string;
  id: string;
  robot_id: string;
  robot_model: string;
  facility: string;
  task_name: string;
  task_goal: string;
  start_time: string;
  end_time: string;
  outcome: Outcome;
  severity: Severity;
  software_version: string;
  map_version: string;
  environment: string;
  summary: string;
  events: IncidentEvent[];
  telemetry: TelemetrySeries[];
}

export interface EvidenceItem {
  id: string;
  summary: string;
  detail: string;
  t: number;
  t_end: number | null;
  channel: TelemetryChannel | null;
  tags: string[];
}

export interface AlternativeCause {
  category: FailureCategory;
  score: number;
  reason: string;
}

export interface AnalysisResult {
  incident_id: string;
  engine_version: string;
  failure_category: FailureCategory;
  confidence: number;
  explanation: string;
  recommended_actions: string[];
  evidence: EvidenceItem[];
  alternative_causes: AlternativeCause[];
  rules_triggered: string[];
  analyzed_at: string;
  ai_explanation: string | null;
}

export interface IncidentSummary {
  id: string;
  robot_id: string;
  robot_model: string;
  facility: string;
  task_name: string;
  start_time: string;
  end_time: string;
  duration_s: number;
  outcome: Outcome;
  severity: Severity;
  software_version: string;
  summary: string;
  event_count: number;
  recovery_attempts: number;
  failure_category: FailureCategory | null;
  confidence: number | null;
  triage_state: TriageState;
}

export type TriageState = "open" | "investigating" | "resolved";

export type FeedbackVerdict = "confirmed" | "corrected";

/** An engineer's verdict on a stored diagnosis (one per incident). */
export interface DiagnosisFeedback {
  incident_id: string;
  verdict: FeedbackVerdict;
  diagnosed_category: FailureCategory;
  actual_category: FailureCategory | null;
  note: string;
  created_at: string;
}

/** A free-text investigation note attached to an incident. */
export interface IncidentNote {
  id: number;
  incident_id: string;
  text: string;
  author: string;
  created_at: string;
}

export interface IncidentDetail {
  incident: Incident;
  analysis: AnalysisResult | null;
  feedback: DiagnosisFeedback | null;
  notes: IncidentNote[];
  triage_state: TriageState;
  /** When triage last changed (ISO); null until someone touches it. */
  triage_updated_at: string | null;
}

export interface IncidentListResponse {
  items: IncidentSummary[];
  total: number;
  limit: number;
  offset: number;
}

/** Body of POST /api/incidents/upload success responses. */
export interface UploadResponse {
  incident_id: string;
  event_count: number;
  telemetry_channels: number;
  failure_category: FailureCategory;
  confidence: number;
}

/** Body of GET /api/incidents/{id}/github-issue. */
export interface GithubIssue {
  title: string;
  body: string;
  labels: string[];
  markdown: string;
  issue_url: string | null;
}

/** Shape of GET /api/incidents/{id}/report (subset used by the UI). */
export interface IncidentReport {
  report_version: string;
  incident: Record<string, string | number>;
  root_cause: {
    category: FailureCategory;
    category_label: string;
    confidence: number;
    explanation: string;
    rules_triggered: string[];
    engine_version: string;
  } | null;
  evidence: EvidenceItem[];
  recommended_actions: string[];
  alternative_causes: AlternativeCause[];
  timeline: {
    t: number;
    timestamp: string;
    event_type: EventType;
    subsystem: Subsystem;
    severity: Severity;
    message: string;
  }[];
  telemetry_summary: {
    channel: string;
    unit: string;
    min: number;
    max: number;
    last: number;
    samples: number;
  }[];
  investigation_notes: { text: string; author: string; created_at: string }[];
  reproduction: { notes: string; replay_url: string };
  ai_explanation: string | null;
  markdown: string;
}

/** Body of GET /api/analytics. */
export interface CategoryCount {
  category: FailureCategory;
  count: number;
}

export interface OutcomeCount {
  outcome: Outcome;
  count: number;
}

export interface RobotStats {
  robot_id: string;
  robot_model: string;
  incidents: number;
  critical: number;
  recovery_attempts: number;
  top_category: FailureCategory | null;
  /** ISO date of the robot's most recent incident. */
  last_incident: string;
}

export interface VersionStats {
  software_version: string;
  incidents: number;
  categories: CategoryCount[];
}

export interface BlockageHotspot {
  facility: string;
  x: number;
  y: number;
  count: number;
  incident_ids: string[];
}

export interface DailyCount {
  date: string;
  category: FailureCategory;
  count: number;
}

/** Measured precision of one diagnosed category, from engineer verdicts. */
export interface CategoryCalibration {
  category: FailureCategory;
  reviewed: number;
  confirmed: number;
  precision: number;
  corrected_to: CategoryCount[];
}

export interface FailureSignature {
  task_name: string;
  category: FailureCategory;
  count: number;
  robot_ids: string[];
  facilities: string[];
  /** ISO date of the most recent occurrence. */
  last_seen: string;
}

export interface TriageCount {
  state: TriageState;
  count: number;
}

/** How fast resolved incidents get closed out (ingest → resolved). */
export interface ResolutionStats {
  resolved: number;
  mean_hours: number | null;
  median_hours: number | null;
}

export interface AnalyticsResponse {
  total_incidents: number;
  critical_incidents: number;
  total_recovery_attempts: number;
  categories: CategoryCount[];
  outcomes: OutcomeCount[];
  /** Backlog by lifecycle state, always all three states in order. */
  triage: TriageCount[];
  resolution: ResolutionStats;
  by_robot: RobotStats[];
  by_software_version: VersionStats[];
  blockage_hotspots: BlockageHotspot[];
  daily: DailyCount[];
  calibration: CategoryCalibration[];
  failure_signatures: FailureSignature[];
}

/** One rule-level danger signal found in a successful run. */
export interface NearMissSignal {
  /** Stable identifier, e.g. "close_clearance". */
  signal: string;
  /** Seconds into the run the signal is anchored to, when known. */
  t: number | null;
  detail: string;
}

/** A successful run that tripped at least one danger signal. */
export interface NearMiss {
  incident_id: string;
  robot_id: string;
  task_name: string;
  facility: string;
  start_time: string;
  duration_s: number;
  software_version: string;
  signals: NearMissSignal[];
}

/** The same danger signal recurring at the same place across runs. */
export interface NearMissCluster {
  facility: string;
  signal: string;
  /** Grid-cell position (meters, map frame) the signals cluster at. */
  x: number;
  y: number;
  /** Distinct runs that tripped this signal here (always >= 2). */
  count: number;
  incident_ids: string[];
}

/** Body of GET /api/near-misses. */
export interface NearMissResponse {
  /** Successful runs examined (the denominator for the list below). */
  scanned: number;
  near_misses: NearMiss[];
  clusters: NearMissCluster[];
}

/** Body of GET /api/digest: the window's incidents as one summary. */
export interface FleetDigest {
  generated_at: string;
  window_days: number;
  facility: string | null;
  total_incidents: number;
  critical_incidents: number;
  categories: CategoryCount[];
  triage: TriageCount[];
  resolution: ResolutionStats;
  failure_signatures: FailureSignature[];
  top_robots: RobotStats[];
  /** Ready-to-paste Markdown rendering of the same numbers. */
  markdown: string;
}

/** One loaded analysis rule, from GET /api/rules. */
export interface RuleInfo {
  rule_id: string;
  /** null only for a plug-in that failed the metadata probe. */
  category: FailureCategory | null;
  builtin: boolean;
  /** Importable location, e.g. "blackbox_api.analysis.rules:rule_sensor_dropout". */
  source: string;
  description: string;
  explanation: string;
  recommended_actions: string[];
}

/** Body of GET /api/rules. */
export interface RulesResponse {
  engine_version: string;
  /** A rule must reach this score to be claimed as the root cause. */
  diagnosis_threshold: number;
  /** Reported confidence never exceeds this: rules are heuristics. */
  confidence_ceiling: number;
  rules: RuleInfo[];
}

/** Body of GET /api/incidents/{id}/diff/{baseline_id}. */
export interface RunRef {
  id: string;
  robot_id: string;
  task_name: string;
  outcome: Outcome;
  duration_s: number;
}

export interface ChannelDiff {
  channel: TelemetryChannel;
  /** Null for string channels, which diverge on any value mismatch. */
  delta_threshold: number | null;
  max_abs_delta: number | null;
  max_abs_delta_t: number | null;
  first_divergence_t: number | null;
}

export interface EventTypeDelta {
  event_type: EventType;
  incident_count: number;
  baseline_count: number;
}

export interface DiffResponse {
  incident: RunRef;
  baseline: RunRef;
  channels: ChannelDiff[];
  first_divergence_t: number | null;
  first_divergence_channel: TelemetryChannel | null;
  events: EventTypeDelta[];
  event_types_only_in_incident: EventType[];
}
