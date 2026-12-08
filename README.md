# BlackBox

[![CI](https://github.com/arnavsharmaa/blackbox/actions/workflows/ci.yml/badge.svg)](https://github.com/arnavsharmaa/blackbox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](apps/api/pyproject.toml)
[![Node 20+](https://img.shields.io/badge/node-20%2B-brightgreen.svg)](package.json)

**BlackBox reconstructs robot failures from telemetry, planner decisions, sensor streams, and controller actions—then produces a replayable, evidence-backed incident report.**

BlackBox is a flight recorder and incident-reconstruction platform for
autonomous robots. When a navigation task fails, it answers the questions an
engineer actually asks:

- What was the robot trying to do?
- What happened immediately before the failure?
- Which subsystem likely caused it — and what evidence supports that?
- What should be investigated next?
- Can the incident be replayed deterministically?

Root-cause detection is **deterministic and rules-based**: every diagnosis is
backed by timestamped evidence you can click to jump the replay to. An
optional LLM layer can summarize the analysis, but it never determines the
root cause and the product is fully useful without any API key.

> **Status:** working end-to-end — ingestion (JSON/CSV/ROS 2 MCAP), analysis,
> replay, baseline diffing, reports, analytics, all CI-tested. The current
> focus is validating
> the pipeline against **bags recorded from real robots**; if you run Nav2
> and have a failure bag to share, see the [roadmap](#roadmap).

**Incident overview** — fleet stats, filters, deterministic diagnoses:

![Incident overview dashboard](docs/screenshots/overview.png)

**Incident replay** (paused at the failure moment) — synchronized timeline,
telemetry cursors, 2D path map, evidence panel, per-subsystem health:

![Incident replay at the failure moment](docs/screenshots/incident-replay.png)

**Incident comparison** — the failure diffed against a known-good baseline
run, with the first sustained divergence pinned per channel:

![Incident diff against a baseline run](docs/screenshots/incident-diff.png)

**Fleet analytics** — recurring failure signatures, measured diagnosis
precision from engineer verdicts, blockage hotspots, daily trend, and an
on-demand fleet digest ready to paste into a channel:

![Fleet analytics dashboard](docs/screenshots/analytics.png)

> Reproduce locally: `make demo`, open http://localhost:3000, and open the
> primary incident (`INC-2026-0728-001`) — the demo scenario below.

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        R[rosbag2 MCAP bags] --> ING
        L[ROS 2 live recorder] -.example node.-> ING
        J[Incident JSON] --> ING
        C[Normalized CSV events] --> ING
        S[Seed script] --> ING
    end

    subgraph "apps/api — FastAPI"
        ING[Ingestion adapters<br/>validate → canonical schema] --> DB[(SQLite<br/>incidents · events · telemetry · analyses)]
        ING --> AN[Deterministic analysis engine<br/>4 weighted rules → evidence]
        AN --> DB
        DB --> API[REST API<br/>/api/incidents/*]
        AN -. optional, labeled .-> AI[AI summary<br/>Anthropic API]
    end

    subgraph "apps/web — Next.js"
        API --> OV[Overview dashboard]
        API --> DET[Incident detail<br/>replay · timeline · charts · map]
        API --> REP[Report view]
        API --> GH[GitHub issue preview]
    end

    SCH[packages/schemas<br/>canonical schema: Pydantic ⇄ TypeScript] --- ING
    SCH --- DET
```

**Boundaries:** ingestion (adapters) → analysis (pure rules over derived
features) → storage (SQLAlchemy repository) → API (FastAPI routers). The
frontend consumes the API only. One canonical incident schema is defined in
Pydantic ([apps/api/blackbox_api/schemas/incident.py](apps/api/blackbox_api/schemas/incident.py)),
mirrored in TypeScript ([packages/schemas/src/incident.ts](packages/schemas/src/incident.ts)),
exported as JSON Schema ([packages/schemas/incident.schema.json](packages/schemas/incident.schema.json)),
and guarded against drift by
[a sync test](apps/api/tests/test_schema_sync.py).

## Core features

- **Deterministic root-cause analysis** — four rules (persistent obstacle,
  localization failure, controller oscillation, sensor dropout) score
  weighted conditions over derived features; each diagnosis returns a
  confidence, evidence anchored to timestamps, recommended investigation
  steps, and the alternative causes considered.
- **Deterministic replay** — play/pause, 0.5×–4× speed, scrubbing, jump to
  failure, optional auto-pause at the failure moment. The replay clock drives
  the timeline cursor, five synchronized telemetry charts, the 2D path map,
  the system-health panel, and the event inspector from one store.
- **Evidence you can click** — every evidence item seeks the replay to the
  moment it describes, and any replay moment can be copied as a shareable
  deep link (`/incidents/{id}?t=45`) for tickets and chat.
- **Incident diffing** — compare a failure against a known-good run of the
  same task: telemetry overlaid channel-by-channel, the first sustained
  divergence marked per channel, a headline "the runs first diverge at
  20.0 s in obstacle distance" that deep-links the replay, and an
  event-type comparison that calls out failure-only events.
- **Incident reports** — executive summary, metadata, root cause, evidence,
  key timeline, telemetry extremes, reproduction notes; copy as Markdown,
  download as JSON, print view.
- **GitHub issue generation** — complete issue Markdown (repro steps,
  expected/actual, evidence, investigation list) with copy, download, and a
  prefilled `github.com/.../issues/new` URL. No OAuth needed.
- **Ingestion with useful errors** — JSON, normalized-CSV, and ROS 2 MCAP
  uploads (drag-and-drop on the Upload page, or the API) are validated
  against the canonical schema; malformed input returns field-level errors
  (HTTP 422), never a stack trace.
- **Live streaming ingestion** — robots stream events and telemetry over
  a WebSocket; BlackBox keeps only a rolling pre-failure window and cuts
  it into a fully analyzed incident the moment a task fails, so nothing
  is stored for the runs that succeed.
- **Fleet analytics** — a cross-incident dashboard: failure-category and
  outcome mix, per-robot and per-software-version stats, recurring blockage
  hotspots, and a daily trend with a date-range window.
- **Recurring-failure intelligence** — the same task failing the same way
  twice becomes a *signature*: surfaced in analytics, shown as a "this
  happened before" panel on the incident, cited in reports and GitHub
  issues, and flagged in webhook alerts with its occurrence number.
- **Operations toolkit** — a `blackbox` CLI (list, show, upload, replay,
  watch, backup/restore, prune), CSV export, Slack-compatible webhooks,
  retention pruning, and full/read-only/facility-scoped API tokens.
- **Measured confidence** — engineers confirm or correct each diagnosis in
  one click; analytics reports the resulting precision per category, so
  "95% confidence" is checked against how often humans actually agreed.
- **ROS 2 bag ingestion** — upload a rosbag2 MCAP recording directly
  (`ros2 bag record -s mcap`); decoding is pure Python, so ROS is *not*
  required to run BlackBox. Plus a documented adapter interface, topic
  mapping, and an example live recorder node. `make demo-bag` generates a
  sample bag to try.

## Demo scenario

The primary seeded incident `INC-2026-0728-001` reconstructs warehouse robot
**W-104** failing a delivery to **Loading Bay B**:

1. W-104 receives the navigation goal and drives normally down aisle
   corridor C.
2. A pallet blocks the route; obstacle clearance drops below the 0.60 m
   safety threshold.
3. The local planner can't find a collision-free trajectory; the controller
   holds zero velocity (22 consecutive zero commands).
4. Three recovery behaviors run — rotate_in_place, backup, wait_and_retry —
   and all fail; displacement across them is 0.04 m.
5. A global replan finds no alternate route. Localization stays above 95%
   the whole time.
6. The task times out at t=90 s and fails.

**Deterministic diagnosis:** persistent obstacle blockage (95% confidence,
7 evidence items) — the robot correctly stopped rather than issuing unsafe
motion; localization is explicitly ruled out with exculpatory evidence.

Three more incidents exercise the other rules: a localization-confidence
collapse next to reflective racking (`…-002`), controller oscillation in a
0.78 m doorway (`…-003`), and a 22 s lidar dropout (`…-004`). A fifth
sample (`INC-2026-0721-BASE`) is a *successful* run of the same delivery a
week earlier — the known-good baseline the comparison view diffs against,
which pins the first divergence at t=20 s when the failed run's lidar picks
up the pallet, ten seconds before the robot stops. All sample data is
generated deterministically — fixed timestamps, no randomness — by
[packages/sample-data/generate.py](packages/sample-data/generate.py).

## Quick start

Prerequisites: Python ≥ 3.11, Node ≥ 20, `make`. (Or use
[Docker](#docker-setup) instead.)

```bash
make setup   # venv + backend deps + npm install
make demo    # seed the 4 sample incidents, start API (:8000) + web (:3000)
```

Open **http://localhost:3000**, click into
**“Deliver pallet to Loading Bay B”**, and press **Play**.

## Local development

| Command | What it does |
| --- | --- |
| `make setup` | Create `.venv`, install backend (`apps/api[dev]`) and frontend deps |
| `make seed` | Regenerate deterministic sample incidents and load them |
| `make dev` | Run API (uvicorn, port 8000) and web (Next.js, port 3000) together |
| `make api` / `make web` | Run one side with reload |
| `make test` | Backend pytest + frontend vitest |
| `make lint` | ruff + mypy (strict) + eslint + `tsc --noEmit` |
| `make build` | Production build of the frontend |
| `make smoke` | End-to-end smoke test against a running stack |
| `make e2e` | Playwright browser tests against a running stack |
| `make schema` | Re-export the JSON Schema from the Pydantic models |
| `make openapi` | Re-export `docs/openapi.json` from the FastAPI app |
| `make demo-stream` | Replay the sample incidents through the live WebSocket endpoint |

Copy `.env.example` to `.env` to override defaults — the complete
environment-variable reference (kept in sync by a test) is
[docs/configuration.md](docs/configuration.md). Database initialization
is repeatable: migrations run on startup and `make seed` upserts the
sample incidents.

## Deploying

[docs/deployment.md](docs/deployment.md) covers the path from
`make demo` to production: Postgres, the three API-token tiers,
internet-exposure posture, and day-2 operations (backups, retention,
alerting, upgrades).

## Docker setup

```bash
docker compose up --build
```

- `api` seeds the database on start, serves on `:8000`, with a `/health`
  healthcheck.
- `web` builds the production bundle and serves on `:3000` once the API is
  healthy.

Data persists in the `blackbox-data` volume. The compose setup is exercised
in CI on every push: the docker job builds both images, boots the stack, and
runs the end-to-end smoke test against it.

To run on Postgres instead of SQLite, layer the override:

```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up --build
```

## API

Interactive docs at http://localhost:8000/docs. A committed OpenAPI spec
lives at [docs/openapi.json](docs/openapi.json) for client generation and
contract diffing (`make openapi` regenerates it).

| Endpoint | Description |
| --- | --- |
| `GET /health` | Service, schema, and engine status |
| `GET /api/incidents` | Paginated list; filters: `robot_id`, `facility`, `severity`, `outcome`, `failure_category`, `start_after`, `start_before`, `q` (free-text over id/task/summary/robot), `limit`, `offset` |
| `GET /api/incidents/export.csv` | The filtered list as CSV, for spreadsheets and notebooks (same filters as the list) |
| `GET /api/incidents/{id}` | Full incident + stored analysis |
| `GET /api/incidents/{id}/events` | Events; filters: `event_type`, `severity` |
| `GET /api/incidents/{id}/telemetry` | Telemetry series; filter: `channel` |
| `GET /api/incidents/{id}/analysis` | Deterministic analysis (`?ai=true` attaches a labeled AI summary if a key is configured) |
| `POST /api/incidents/{id}/reanalyze` | Re-run the rules engine |
| `POST /api/incidents/{id}/feedback` | Record an engineer's verdict (confirmed / corrected + actual category); feeds calibration |
| `DELETE /api/incidents/{id}` | Remove an incident and its events, telemetry, and analysis |
| `DELETE /api/incidents?before=…` | Retention pruning: remove incidents that started before the cutoff |
| `GET /api/incidents/{id}/diff/{baseline_id}` | Compare two runs: per-channel deltas, first sustained divergence, event-type comparison |
| `GET /api/incidents/{id}/report` | Structured report + Markdown |
| `GET /api/incidents/{id}/github-issue` | Issue title/body/labels (`?repo=owner/repo` adds a prefilled URL) |
| `GET /api/analytics` | Fleet analytics: category/outcome mix, per-robot and per-software-version stats, blockage hotspots, recurring failure signatures, diagnosis calibration, daily trend; filters: `facility`, `start_after`, `start_before` |
| `GET /api/near-misses` | Successful runs that tripped a rule-level danger signal: clearance under the safety threshold, localization dips, recoveries on tasks that still completed; signals recurring at the same spot across runs come back as clusters |
| `GET /api/digest` | Fleet digest for the last `days` days as JSON + ready-to-paste Markdown; `POST /api/digest/notify` delivers it to the configured webhook |
| `POST /api/incidents/upload` | Multipart upload of `.json` (full incident), `.csv` (events + `metadata` form field), or `.mcap` (ROS 2 bag + `metadata` with at least `id` and `robot_id`) |
| `WS /api/stream/{robot_id}` | Live streaming ingestion: rolling pre-failure buffer, auto-cut on terminal events, explicit `cut` for near-misses (see [stream.py](apps/api/blackbox_api/ingestion/stream.py) for the message contract) |

Invalid uploads return `422` with `{"message", "errors": [{field, error, input_preview}]}`.

### Command line

`pip install -e apps/api` provides a `blackbox` console script that talks
to a running instance (`--api` / `BLACKBOX_API_URL`, `--token` /
`BLACKBOX_API_TOKEN`):

```bash
blackbox list --robot W-104 --triage open
blackbox show INC-2026-0728-001
blackbox triage INC-2026-0728-001 investigating
blackbox notes INC-2026-0728-001 "Pallet moved by forklift" --author arnav
blackbox upload flight.mcap --metadata '{"id": "INC-1", "robot_id": "W-1"}'
blackbox replay incident.json --speed 10   # robot simulator over WebSocket
blackbox watch --interval 5                # print new incidents as they land
blackbox diff INC-2026-0728-001 INC-2026-0721-BASE
blackbox doctor                            # connectivity, versions, auth
blackbox rules --verbose                   # every loaded diagnosis rule
blackbox digest --days 7                   # fleet summary; --notify posts it
blackbox near-misses                       # successful runs that almost failed
blackbox backup ./fleet-dump               # every incident + verdict as JSON
blackbox restore ./fleet-dump              # migrate or recover an instance
blackbox prune --days 90 --yes
```

`replay` streams a canonical incident file through the live streaming
endpoint exactly as a robot would (`pip install websockets`) — useful for
exercising the streaming path without hardware.

### Operations

- **Webhook notifications** — set `BLACKBOX_WEBHOOK_URL` and every
  ingested incident (uploads and stream cuts alike) POSTs a
  Slack-compatible JSON payload there. Delivery is best-effort: a down
  webhook never fails an ingest.
- **Read-only tokens** — `BLACKBOX_READONLY_TOKENS` grants GET-only
  access for wallboards and dashboards; mutating routes return 403.

## Incident schema

An incident is one failed (or notable) task execution:

- **Metadata** — id, robot id/model, facility, task name/goal, start/end
  time, outcome (`success | failed | timed_out | aborted`), severity,
  software & map versions, environment, summary.
- **Events** — timestamped, typed (`task_started`, `nav_goal_issued`,
  `pose_updated`, `velocity_command`, `planner_state_changed`,
  `obstacle_distance_updated`, `recovery_started`, `recovery_completed`,
  `warning_raised`, `error_raised`, `task_timed_out`, `task_failed`) with
  source subsystem, severity, message, structured payload, correlation id,
  and evidence tags.
- **Telemetry** — typed series (`pos_x`, `pos_y`, `heading`,
  `linear_velocity`, `angular_velocity`, `obstacle_distance`,
  `goal_distance`, `localization_confidence`, `planner_state`,
  `recovery_count`, `battery_pct`) sampled as `t` seconds from start.

Validation enforces event ordering within the incident window, per-channel
sample types and ordering, and no duplicate channels. See the
[JSON Schema](packages/schemas/incident.schema.json) for the exact contract.

## Analysis rules

Each rule scores weighted conditions computed from derived features
([features.py](apps/api/blackbox_api/analysis/features.py)); the top rule
above a 0.5 threshold wins, capped at 95% confidence, with the rest reported
as alternatives. No LLM is involved.

| Rule | Key conditions |
| --- | --- |
| `persistent_obstacle_blockage` | clearance < 0.60 m for ≥ 5 s · ≥ 5 consecutive zero-velocity commands · ≥ 2 recovery attempts · displacement < 0.3 m during recoveries · goal still active · timeout. Adds exculpatory evidence when localization stayed ≥ 90%. |
| `localization_failure` | confidence < 0.5 · drop > 0.4 within 5 s · pose jump > 1 m between samples · planner in `waiting_for_localization` · navigation failure |
| `controller_oscillation` | ≥ 8 angular-command sign flips (\|ω\| ≥ 0.3 rad/s) · forward progress < 0.5 m in the window · ≥ 2 replans · mean speed < 0.15 m/s · task not completed |
| `sensor_dropout` | sensor gap > max(5× median interval, 2 s) · stale-timestamp diagnostics · planner degraded after the gap · task not completed |

If nothing clears the threshold the result is `unknown` with manual-review
guidance — the engine does not guess.

Deployments can also add **custom rules without forking**: set
`BLACKBOX_EXTRA_RULES=module:function` (comma-separated) to importable
functions with the built-in rule signature — they compete with the built-in
rules on equal footing (see
[plugins.py](apps/api/blackbox_api/analysis/plugins.py)). Working,
test-covered examples live in [examples/rules](examples/rules), and
[docs/writing-rules.md](docs/writing-rules.md) is the full authoring
guide: the feature catalog, scoring semantics, evidence conventions,
and deployment. Loaded rules are auditable at runtime via
`GET /api/rules`, `blackbox rules`, and the web UI's Rules page.

Every numeric threshold in the table above is configurable per deployment
via `BLACKBOX_RULE_*` environment variables (see
[thresholds.py](apps/api/blackbox_api/analysis/thresholds.py) and
`.env.example`), so facilities can tune detection — e.g. a wider clearance
threshold for fast aisles — without forking the rules. Overridden values
flow through to the evidence text and the replay's threshold guides.

### Optional AI explanation

If `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` is set (and
`pip install -e "apps/api[ai]"`), `GET /api/incidents/{id}/analysis?ai=true`
attaches a short AI-generated summary (Anthropic is preferred when both keys
are present; override models with `BLACKBOX_AI_ANTHROPIC_MODEL` /
`BLACKBOX_AI_OPENAI_MODEL`). The prompt contains only the structured analysis and its evidence,
forbids unsupported conclusions, and the response is validated (length,
on-category) before being stored; it is always labeled as AI-generated in the
UI and report, and everything falls back to the deterministic explanation
without a key.

## ROS 2 integration path

ROS 2 is not required to run BlackBox. The full walkthrough — record a
Nav2 failure in Gazebo and run it through the pipeline — is in
[docs/hardware-validation.md](docs/hardware-validation.md). The pieces:

1. **rosbag2 (MCAP) ingestion — implemented.** Upload a `.mcap` bag to
   `POST /api/incidents/upload` with a small metadata JSON (`id`,
   `robot_id`, optional overrides); the adapter decodes `/odom`, `/cmd_vel`,
   `/scan`, `/amcl_pose`, and `/navigate_to_pose/_action/status` with
   pure-Python `mcap-ros2-support`, derives the outcome from the terminal
   goal status, and runs the normal validate→persist→analyze pipeline.
   `make demo-bag` writes a deterministic sample bag and prints the upload
   command.
2. **Adapter interface** — [robotics/adapters/README.md](robotics/adapters/README.md)
   documents `IncidentAdapter`; new formats plug into the same pipeline.
3. **Topic mapping** — pure, ROS-free conversion helpers live in
   [ros2_mapping.py](apps/api/blackbox_api/ros2_mapping.py) (re-exported for
   ROS environments via `robotics/adapters/ros2_topic_mapping.py`).
4. **Live recorder** — [robotics/ros2/blackbox_recorder.py](robotics/ros2/blackbox_recorder.py)
   is an example `rclpy` node that streams converted topics straight to
   the live WebSocket endpoint; the server keeps the pre-failure buffer
   and cuts an analyzed incident when a Nav2 goal aborts.

## Testing

```bash
make test        # backend (pytest) + frontend (vitest)
make lint        # ruff, mypy --strict, eslint, tsc --noEmit
make build       # next build
make demo        # in one shell…
make smoke       # …then the HTTP smoke test in another
make e2e         # …and/or the Playwright browser suite
```

Backend tests cover schema validation, event ordering, the JSON/CSV/MCAP
ingestion adapters, invalid-upload errors, all four diagnoses (plus
determinism and distinctness), threshold overrides, rule plug-in loading,
fleet analytics aggregation, API response shapes/filters, and
Pydantic⇄TypeScript schema sync. Frontend tests cover the replay store
(tick, pause-at-failure, speed, clamping), overview
rendering/filters/error/empty states, timeline selection and category
filters, evidence timestamp navigation, replay controls, the event
inspector, report rendering, the analytics dashboard, the upload flow
(including 422 field errors), incident deletion, the comparison view, and
replay deep links. The Playwright suite drives the real browser through
the full demo flow — overview, filters, replay to the failure moment,
evidence seeking, timeline inspection, report, the GitHub issue preview,
fleet analytics, the incident diff with its replay deep link, and upload
validation — and runs in CI against the production build.

## Limitations

- SQLite is the zero-config default; Postgres is supported (set
  `BLACKBOX_DATABASE_URL=postgresql+psycopg://…` and install
  `apps/api[postgres]`) and the full backend suite runs against Postgres
  in CI, but no production deployment has exercised it yet.
- rosbag2 ingestion supports the MCAP storage format and all seven core
  Nav2 topics; the sqlite3 (`.db3`) storage plugin is not handled, and it
  has been validated against synthetic bags, not hardware recordings. The
  live recorder node is an example, untested against real hardware.
- Auth is token-based with three tiers — full, read-only, and
  facility-scoped (per-fleet isolation) — but there is no per-user
  identity or token management UI; tokens live in environment
  configuration. Unset, BlackBox assumes a trusted network.

## Roadmap

Where BlackBox is heading, in the order the work should land.

### Now — validate against reality

- [ ] **Hardware bag validation** — ingest MCAP bags recorded from real
  Nav2 robots (TurtleBot, or any fleet willing to share failure bags) and
  fix what the synthetic bags didn't predict. *This is the single
  highest-value contribution an outside user can make:* follow the
  [hardware validation guide](docs/hardware-validation.md) (Gazebo works,
  no hardware needed) and
  [open a bag validation report](https://github.com/arnavsharmaa/blackbox/issues/new?template=bag-validation.md)
  with what the diagnosis got right or wrong.
- [ ] **Confidence calibration data** — the machinery shipped (engineer
  verdicts + measured precision per category in analytics); what's needed
  now is volume: reviewed incidents from real deployments.
- [ ] **`.db3` bag support** — the rosbag2 sqlite3 storage plugin, for
  fleets that don't record MCAP. Blocked on message-definition sourcing
  (sqlite3 bags don't embed types the way MCAP does); likely lands as an
  optional ROS-required extra.

### Next — production deployment

- [x] **Postgres + Alembic migrations** — shipped: `init_db` runs Alembic
  migrations (legacy databases are stamped automatically), and CI runs the
  backend suite against a real Postgres service. SQLite stays the
  zero-config default.
- [x] **Auth & multi-tenancy** — shipped: `BLACKBOX_API_TOKENS` (full),
  `BLACKBOX_READONLY_TOKENS` (GET-only), and `BLACKBOX_FACILITY_TOKENS`
  (a JSON token→facility map giving each fleet an isolated view of one
  shared instance — cross-facility ids 404, uploads and stream cuts are
  pinned to the token's facility, analytics and pruning stay inside it).
  Still open: per-user identity and token management beyond env config.
- [x] **Chunked telemetry storage** — shipped: telemetry is stored as one
  sorted chunk per channel instead of row-per-sample, so hour-long
  incidents at full sample rates stay a handful of rows; migration 0002
  converts existing databases in place.
- [x] **Live streaming ingestion** — shipped: robots stream events and
  telemetry to `ws://…/api/stream/{robot_id}`; a rolling pre-failure
  buffer (`BLACKBOX_STREAM_WINDOW_S`, default 10 min) is cut into a
  normal analyzed incident on `task_failed`/`task_timed_out`, or on an
  explicit `cut` message for operator-flagged near-misses. The example
  ROS 2 recorder
  ([robotics/ros2/blackbox_recorder.py](robotics/ros2/blackbox_recorder.py))
  streams to this endpoint. Still open: validating it against real
  hardware.

### Later — deeper analysis

- [x] **Cross-incident rule mining** — shipped in three cuts: recurring
  failure signatures (the same task failing the same way repeatedly)
  appear in fleet analytics; near-miss mining
  (`GET /api/near-misses`, `blackbox near-misses`, the analytics panel)
  scans successful runs for rule-level danger signals that never became
  incidents; and near misses recurring at the same spot across runs are
  clustered on a 1 m grid — the same shelf edge degrading localization
  dozens of times now shows up as one amber line, not dozens of
  entries.
- [x] **Community rule registry** — shipped:
  [contrib/rules](contrib/rules) is the shared home for contributed
  rules, one directory per rule with a fixture incident it diagnoses; a
  harness test proves every entry fires on its fixture, stays quiet on
  the healthy baseline, and wins end to end through the plug-in
  registry. [examples/rules](examples/rules) remains the teaching
  template. Still open: growing it with rules from real deployments.

Recently shipped (0.2.0): recurring-failure signatures with a "this
happened before" panel, prior-occurrence citations in reports and
GitHub issues, recurrence-aware webhook alerts, a robots roster,
shareable filter URLs, CSV export, `blackbox`
backup/restore/watch/replay, retention pruning, facility-scoped
multi-tenant tokens, Postgres + Alembic migrations with a dedicated CI
job, chunked telemetry storage, live WebSocket streaming ingestion,
diagnosis feedback with measured per-category precision, and incident
diffing with first-divergence detection — all on a 5-job CI (backend
on SQLite and Postgres, frontend, Docker smoke, Playwright).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The short version:

- `make setup && make test && make lint` must pass before a PR.
- The canonical schema changes in three places together: the Pydantic model,
  the TypeScript mirror, and `make schema` for the JSON export —
  `test_schema_sync.py` will catch drift.
- New failure modes should come as a rule (features + weighted conditions +
  evidence) plus a deterministic sample incident that triggers it and tests
  proving the diagnosis.
- Keep adapters pure (bytes → `Incident`); persistence and analysis stay in
  the ingestion service.
- The most valuable contribution of all is a
  [bag validation report](https://github.com/arnavsharmaa/blackbox/issues/new?template=bag-validation.md)
  from a real recording.

## License

[MIT](LICENSE) © Arnav Sharma
