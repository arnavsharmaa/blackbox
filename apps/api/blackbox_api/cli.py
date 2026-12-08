"""blackbox — command-line client for a BlackBox API instance.

Talks HTTP to a running server (it is not an offline tool):

    blackbox list --robot W-104
    blackbox show INC-2026-0728-001
    blackbox upload flight.mcap --metadata '{"id": "INC-1", "robot_id": "W-1"}'
    blackbox replay incident.json --speed 10   # robot simulator over WS
    blackbox watch --interval 5                # print new incidents live
    blackbox notes INC-1 "pallet moved" --author arnav
    blackbox backup ./dump && blackbox restore ./dump
    blackbox prune --days 90 --yes

Configuration: --api / BLACKBOX_API_URL (default http://localhost:8000)
and --token / BLACKBOX_API_TOKEN when the server has auth enabled.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


class CliError(Exception):
    """A user-facing failure; printed without a traceback."""


def _request(
    method: str,
    url: str,
    *,
    token: str | None = None,
    body: bytes | None = None,
    content_type: str | None = None,
) -> dict[str, Any]:
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if content_type:
        headers["Content-Type"] = content_type
    request = urllib.request.Request(
        url, method=method, data=body, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise CliError(f"{method} {url} failed ({exc.code}): {detail}") from exc
    except urllib.error.URLError as exc:
        raise CliError(f"cannot reach {url}: {exc.reason}") from exc
    result = json.loads(payload or b"{}")
    if not isinstance(result, dict):
        return {"items": result}
    return result


def _multipart(
    filename: str, data: bytes, metadata: str | None
) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; '
            f'filename="{filename}"\r\n'
            "Content-Type: application/octet-stream\r\n\r\n"
        ).encode()
        + data
        + b"\r\n"
    ]
    if metadata:
        parts.append((
            f"--{boundary}\r\n"
            'Content-Disposition: form-data; name="metadata"\r\n\r\n'
            f"{metadata}\r\n"
        ).encode())
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _cmd_list(args: argparse.Namespace) -> None:
    query: dict[str, str] = {"limit": str(args.limit)}
    if args.robot:
        query["robot_id"] = args.robot
    if args.triage:
        query["triage"] = args.triage
    body = _request(
        "GET",
        f"{args.api}/api/incidents?{urllib.parse.urlencode(query)}",
        token=args.token,
    )
    rows = body.get("items", [])
    if not rows:
        print("no incidents")
        return
    print(
        f"{'ID':28} {'ROBOT':8} {'OUTCOME':10} {'TRIAGE':13} "
        f"{'CAUSE':24} CONF  TASK"
    )
    for item in rows:
        category = item.get("failure_category") or "-"
        confidence = item.get("confidence")
        conf = f"{confidence:.0%}" if confidence is not None else "-"
        print(
            f"{item['id']:28} {item['robot_id']:8} {item['outcome']:10} "
            f"{item.get('triage_state', 'open'):13} "
            f"{category:24} {conf:5} {item['task_name'][:40]}"
        )
    print(f"({len(rows)} of {body.get('total', len(rows))} incidents)")


def _cmd_show(args: argparse.Namespace) -> None:
    body = _request(
        "GET",
        f"{args.api}/api/incidents/{urllib.parse.quote(args.id)}",
        token=args.token,
    )
    incident = body["incident"]
    analysis = body.get("analysis")
    print(f"{incident['id']} — {incident['task_name']}")
    print(
        f"  robot    {incident['robot_id']} ({incident['robot_model']}) "
        f"at {incident['facility']}"
    )
    print(
        f"  window   {incident['start_time']} → {incident['end_time']} "
        f"({incident['outcome']}, {incident['severity']})"
    )
    if body.get("triage_state"):
        since = body.get("triage_updated_at")
        suffix = f" (since {since})" if since else ""
        print(f"  triage   {body['triage_state']}{suffix}")
    print(f"  summary  {incident['summary']}")
    if analysis:
        print(
            f"  cause    {analysis['failure_category']} "
            f"({analysis['confidence']:.0%} confidence)"
        )
        print(f"  because  {analysis['explanation']}")
        for item in analysis.get("evidence", []):
            print(f"    - t={item['t']:.1f}s {item['summary']}")
    feedback = body.get("feedback")
    if feedback:
        verdict = feedback["verdict"]
        actual = feedback.get("actual_category")
        suffix = f" (actually {actual})" if actual else ""
        print(f"  verdict  {verdict}{suffix}")
    for note in body.get("notes") or []:
        author = f" — {note['author']}" if note.get("author") else ""
        print(f"  note     {note['text']}{author}")


def _cmd_upload(args: argparse.Namespace) -> None:
    path = Path(args.file)
    if not path.is_file():
        raise CliError(f"no such file: {path}")
    body, content_type = _multipart(
        path.name, path.read_bytes(), args.metadata
    )
    result = _request(
        "POST",
        f"{args.api}/api/incidents/upload",
        token=args.token,
        body=body,
        content_type=content_type,
    )
    print(
        f"{result['incident_id']}: {result['failure_category']} "
        f"({result['confidence']:.0%} confidence, "
        f"{result['event_count']} events)"
    )


def _cmd_prune(args: argparse.Namespace) -> None:
    cutoff = args.before or (
        datetime.now(UTC) - timedelta(days=args.days)
    ).isoformat()
    if not args.yes:
        raise CliError(
            f"refusing to prune incidents before {cutoff} without --yes"
        )
    result = _request(
        "DELETE",
        f"{args.api}/api/incidents?"
        + urllib.parse.urlencode({"before": cutoff}),
        token=args.token,
    )
    print(f"deleted {result['deleted']} incident(s)")
    for incident_id in result.get("incident_ids", []):
        print(f"  - {incident_id}")


def _cmd_notes(args: argparse.Namespace) -> None:
    base = (
        f"{args.api}/api/incidents/"
        + urllib.parse.quote(args.id)
        + "/notes"
    )
    if args.text:
        note = _request(
            "POST",
            base,
            token=args.token,
            body=json.dumps({
                "text": args.text,
                "author": args.author or "",
            }).encode(),
            content_type="application/json",
        )
        print(f"added note {note['id']} to {args.id}")
        return
    body = _request("GET", base, token=args.token)
    notes = body.get("items", body) if isinstance(body, dict) else body
    if not notes:
        print("no notes")
        return
    for note in notes:
        author = f" — {note['author']}" if note.get("author") else ""
        print(f"[{note['created_at']}] {note['text']}{author}")


def _cmd_digest(args: argparse.Namespace) -> None:
    query = urllib.parse.urlencode({"days": str(args.days)})
    if args.notify:
        body = _request(
            "POST",
            f"{args.api}/api/digest/notify?{query}",
            token=args.token,
        )
        print(
            f"digest delivered to the webhook "
            f"({body['total_incidents']} incidents in the last "
            f"{body['window_days']} days)"
        )
        return
    body = _request("GET", f"{args.api}/api/digest?{query}", token=args.token)
    print(body["markdown"], end="")


def _cmd_near_misses(args: argparse.Namespace) -> None:
    body = _request("GET", f"{args.api}/api/near-misses", token=args.token)
    scanned = body["scanned"]
    misses = body["near_misses"]
    runs = "run" if scanned == 1 else "runs"
    if not misses:
        print(
            f"no close calls — {scanned} successful {runs} stayed clear "
            "of every rule threshold"
        )
        return
    noun = "near miss" if len(misses) == 1 else "near misses"
    print(f"{len(misses)} {noun} in {scanned} successful {runs}")
    clusters = body.get("clusters", [])
    if clusters:
        print("\nrecurring close calls:")
        for cluster in clusters:
            ids = ", ".join(cluster["incident_ids"])
            print(
                f"  {cluster['signal']} ×{cluster['count']} at "
                f"({cluster['x']:.1f}, {cluster['y']:.1f}) m — "
                f"{cluster['facility']}: {ids}"
            )
    for miss in misses:
        print(
            f"\n{miss['incident_id']}  {miss['robot_id']}  "
            f"{miss['task_name']}  ({miss['start_time']})"
        )
        for signal in miss["signals"]:
            at = f" at t={signal['t']:.1f}s" if signal["t"] is not None else ""
            print(f"  - {signal['signal']}{at}: {signal['detail']}")


def _cmd_rules(args: argparse.Namespace) -> None:
    body = _request("GET", f"{args.api}/api/rules", token=args.token)
    print(
        f"engine {body['engine_version']} — diagnosis threshold "
        f"{body['diagnosis_threshold']:.0%}, confidence ceiling "
        f"{body['confidence_ceiling']:.0%}"
    )
    for rule in body.get("rules", []):
        origin = (
            "builtin" if rule["builtin"] else f"plugin {rule['source']}"
        )
        print(
            f"{rule['rule_id']:30} {rule.get('category') or '-':24} {origin}"
        )
        if args.verbose:
            description = " ".join((rule.get("description") or "").split())
            if description:
                print(f"    {description}")
            for action in rule.get("recommended_actions", []):
                print(f"    - {action}")


def _cmd_triage(args: argparse.Namespace) -> None:
    result = _request(
        "PUT",
        f"{args.api}/api/incidents/{urllib.parse.quote(args.id)}/triage",
        token=args.token,
        body=json.dumps({"state": args.state}).encode(),
        content_type="application/json",
    )
    print(f"{result['incident_id']} → {result['triage_state']}")


def _cmd_diff(args: argparse.Namespace) -> None:
    body = _request(
        "GET",
        f"{args.api}/api/incidents/"
        + urllib.parse.quote(args.id)
        + "/diff/"
        + urllib.parse.quote(args.baseline),
        token=args.token,
    )
    incident, baseline = body["incident"], body["baseline"]
    print(
        f"{incident['id']} ({incident['outcome']}) vs baseline "
        f"{baseline['id']} ({baseline['outcome']})"
    )
    first_t = body.get("first_divergence_t")
    if first_t is None:
        print("no divergence — the runs match for the whole overlap window")
    else:
        print(
            f"first divergence: {first_t:.1f} s in "
            f"{body['first_divergence_channel']}"
        )
    print(f"{'CHANNEL':26} {'DIVERGES':>10}  MAX DELTA")
    for channel in body.get("channels", []):
        diverges = (
            f"{channel['first_divergence_t']:.1f} s"
            if channel["first_divergence_t"] is not None
            else "-"
        )
        max_delta = (
            f"{channel['max_abs_delta']:.3f}"
            if channel.get("max_abs_delta") is not None
            else "-"
        )
        print(f"{channel['channel']:26} {diverges:>10}  {max_delta}")
    only = body.get("event_types_only_in_incident", [])
    if only:
        print("events only in the incident: " + ", ".join(only))


def _local_version() -> str | None:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("blackbox-api")
    except PackageNotFoundError:
        return None


def _cmd_doctor(args: argparse.Namespace) -> None:
    print(f"checking {args.api} …")
    try:
        health = _request("GET", f"{args.api}/health", token=args.token)
    except CliError as exc:
        raise CliError(f"health check failed — {exc}") from exc
    for key in (
        "status", "version", "schema_version", "engine_version",
        "db_revision", "incidents", "ai_explanations",
    ):
        print(f"  {key:16} {health.get(key)}")

    problems: list[str] = []
    if health.get("status") != "ok":
        problems.append("server reports a non-ok status")
    local = _local_version()
    server = health.get("version")
    if local and server not in (local, "unknown", None):
        problems.append(
            f"version skew: CLI {local} talking to server {server}"
        )

    try:
        _request(
            "GET", f"{args.api}/api/incidents?limit=1", token=args.token
        )
        mode = "token accepted" if args.token else "open instance"
        print(f"  api access       ok ({mode})")
    except CliError as exc:
        if "(401)" in str(exc):
            problems.append(
                "the API requires a token"
                + (
                    " — the provided token was rejected"
                    if args.token
                    else "; pass --token or set BLACKBOX_API_TOKEN"
                )
            )
        else:
            problems.append(f"incident list failed: {exc}")

    if problems:
        for problem in problems:
            print(f"  ✗ {problem}", file=sys.stderr)
        raise CliError(f"doctor found {len(problems)} problem(s)")
    print("all good")


def _cmd_backup(args: argparse.Namespace) -> None:
    out = Path(args.dir)
    out.mkdir(parents=True, exist_ok=True)
    offset, saved = 0, 0
    while True:
        body = _request(
            "GET",
            f"{args.api}/api/incidents?limit=200&offset={offset}",
            token=args.token,
        )
        items = body.get("items", [])
        if not items:
            break
        for item in items:
            detail = _request(
                "GET",
                f"{args.api}/api/incidents/"
                + urllib.parse.quote(item["id"]),
                token=args.token,
            )
            (out / f"{item['id']}.json").write_text(
                json.dumps(detail, indent=2) + "\n"
            )
            saved += 1
        offset += len(items)
        if offset >= int(body.get("total", offset)):
            break
    print(f"backed up {saved} incident(s) to {out}")


def _cmd_restore(args: argparse.Namespace) -> None:
    src_dir = Path(args.dir)
    if not src_dir.is_dir():
        raise CliError(f"no such directory: {src_dir}")
    restored = 0
    for path in sorted(src_dir.glob("*.json")):
        bundle = json.loads(path.read_text())
        incident = bundle.get("incident")
        if not isinstance(incident, dict) or "id" not in incident:
            print(
                f"skipping {path.name}: not an incident bundle",
                file=sys.stderr,
            )
            continue
        body, content_type = _multipart(
            f"{incident['id']}.json", json.dumps(incident).encode(), None
        )
        _request(
            "POST",
            f"{args.api}/api/incidents/upload",
            token=args.token,
            body=body,
            content_type=content_type,
        )
        feedback = bundle.get("feedback")
        if isinstance(feedback, dict) and feedback.get("verdict"):
            payload: dict[str, Any] = {"verdict": feedback["verdict"]}
            if feedback.get("actual_category"):
                payload["actual_category"] = feedback["actual_category"]
            if feedback.get("note"):
                payload["note"] = feedback["note"]
            _request(
                "POST",
                f"{args.api}/api/incidents/"
                + urllib.parse.quote(incident["id"])
                + "/feedback",
                token=args.token,
                body=json.dumps(payload).encode(),
                content_type="application/json",
            )
        for note in bundle.get("notes") or []:
            if not isinstance(note, dict) or not note.get("text"):
                continue
            _request(
                "POST",
                f"{args.api}/api/incidents/"
                + urllib.parse.quote(incident["id"])
                + "/notes",
                token=args.token,
                body=json.dumps({
                    "text": note["text"],
                    "author": note.get("author", ""),
                }).encode(),
                content_type="application/json",
            )
        restored += 1
    print(f"restored {restored} incident(s)")


def watch_once(
    known: set[str], items: list[dict[str, Any]], announce: bool
) -> list[str]:
    """Display lines for unseen incidents, oldest first; updates known.

    The first pass (announce=False) just records what already exists so
    only incidents arriving after the watch started get printed.
    """
    lines: list[str] = []
    for item in reversed(items):  # the list endpoint is newest-first
        if item["id"] in known:
            continue
        known.add(item["id"])
        if not announce:
            continue
        category = item.get("failure_category") or "unanalyzed"
        confidence = item.get("confidence")
        confidence_s = (
            f" ({confidence:.0%})"
            if isinstance(confidence, (int, float))
            else ""
        )
        lines.append(
            f"{item['start_time']}  {item['id']}  {item['robot_id']}  "
            f"{category}{confidence_s}  {item['task_name']}"
        )
    return lines


def _cmd_watch(args: argparse.Namespace) -> None:
    import time

    query = f"?limit=50&robot_id={args.robot}" if args.robot else "?limit=50"
    print(
        f"watching {args.api} every {args.interval:.0f}s — Ctrl-C to stop",
        flush=True,
    )
    known: set[str] = set()
    announce = False
    try:
        while True:
            body = _request(
                "GET", f"{args.api}/api/incidents{query}", token=args.token
            )
            for line in watch_once(known, body.get("items", []), announce):
                print(line, flush=True)
            announce = True
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return


def incident_to_frames(incident: dict[str, Any]) -> list[dict[str, Any]]:
    """Convert a canonical incident into streaming frames, time-ordered.

    Events keep their absolute timestamps; telemetry sample times are
    re-based from seconds-since-start to absolute unix time. If the
    incident has no terminal event (e.g. a successful baseline run), an
    explicit cut frame carrying the original id/outcome is appended so
    the server stores it under the same identity.
    """
    start_epoch = datetime.fromisoformat(
        incident["start_time"].replace("Z", "+00:00")
    ).timestamp()

    timed: list[tuple[float, int, dict[str, Any]]] = []
    terminal_seen = False
    for event in incident.get("events", []):
        t = datetime.fromisoformat(
            event["timestamp"].replace("Z", "+00:00")
        ).timestamp()
        if event["event_type"] in ("task_failed", "task_timed_out"):
            terminal_seen = True
        timed.append((t, 1, {
            "type": "event",
            "t": t,
            "event_type": event["event_type"],
            "subsystem": event["subsystem"],
            "severity": event.get("severity", "info"),
            "message": event["message"],
            "payload": event.get("payload", {}),
        }))
    for series in incident.get("telemetry", []):
        for sample in series["samples"]:
            t = start_epoch + sample["t"]
            timed.append((t, 0, {
                "type": "sample",
                "t": t,
                "channel": series["channel"],
                "value": sample["value"],
                "unit": series.get("unit", ""),
            }))
    timed.sort(key=lambda item: (item[0], item[1]))

    # The server cuts at the first terminal event; frames after it would
    # start a spurious second incident, so stop the replay there.
    if terminal_seen:
        for index, (_, _, frame) in enumerate(timed):
            if frame["type"] == "event" and frame["event_type"] in (
                "task_failed",
                "task_timed_out",
            ):
                timed = timed[: index + 1]
                break

    frames: list[dict[str, Any]] = [{
        "type": "hello",
        "meta": {
            key: incident[key]
            for key in (
                "robot_model", "facility", "task_name", "task_goal",
                "software_version", "map_version", "environment",
            )
            if incident.get(key)
        },
    }]
    frames.extend(frame for _, _, frame in timed)
    if not terminal_seen:
        frames.append({
            "type": "cut",
            "id": incident["id"],
            "outcome": incident.get("outcome", "failed"),
            "severity": incident.get("severity", "error"),
            "summary": incident.get("summary"),
        })
    return frames


def _cmd_replay(args: argparse.Namespace) -> None:
    try:
        from websockets.sync.client import connect as ws_connect
    except ImportError as exc:
        raise CliError(
            "replay needs the websockets package: pip install websockets"
        ) from exc

    incident = json.loads(Path(args.file).read_text())
    frames = incident_to_frames(incident)
    robot_id = args.robot_id or incident["robot_id"]

    ws_base = args.api.replace("http://", "ws://").replace(
        "https://", "wss://"
    )
    url = f"{ws_base}/api/stream/{urllib.parse.quote(robot_id)}"
    if args.token:
        url += f"?token={urllib.parse.quote(args.token)}"

    import time

    with ws_connect(url) as ws:
        ws.recv()  # ready frame
        previous_t: float | None = None
        for frame in frames:
            t = frame.get("t")
            if (
                args.speed > 0
                and isinstance(t, float)
                and previous_t is not None
            ):
                time.sleep(max(0.0, (t - previous_t) / args.speed))
            if isinstance(t, float):
                previous_t = t
            ws.send(json.dumps(frame))
        while True:
            reply = json.loads(ws.recv())
            if reply.get("type") == "incident":
                print(
                    f"stored {reply['incident_id']}: "
                    f"{reply['failure_category']} "
                    f"({reply['confidence']:.0%} confidence, "
                    f"{reply['event_count']} events)"
                )
                break
            if reply.get("type") == "error":
                raise CliError(f"server rejected the stream: {reply['detail']}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="blackbox", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--api",
        default=os.environ.get("BLACKBOX_API_URL", "http://localhost:8000"),
    )
    parser.add_argument(
        "--token", default=os.environ.get("BLACKBOX_API_TOKEN")
    )
    sub = parser.add_subparsers(dest="command", required=True)

    list_cmd = sub.add_parser("list", help="list incidents")
    list_cmd.add_argument("--robot", default=None)
    list_cmd.add_argument(
        "--triage",
        default=None,
        choices=["open", "investigating", "resolved"],
        help="only incidents in this triage state",
    )
    list_cmd.add_argument("--limit", type=int, default=20)
    list_cmd.set_defaults(func=_cmd_list)

    show = sub.add_parser("show", help="show one incident and its diagnosis")
    show.add_argument("id")
    show.set_defaults(func=_cmd_show)

    upload = sub.add_parser(
        "upload", help="upload a .json/.csv/.mcap incident"
    )
    upload.add_argument("file")
    upload.add_argument("--metadata", default=None, help="metadata JSON")
    upload.set_defaults(func=_cmd_upload)

    prune = sub.add_parser("prune", help="delete incidents older than a cutoff")
    group = prune.add_mutually_exclusive_group(required=True)
    group.add_argument("--before", default=None, help="ISO cutoff time")
    group.add_argument("--days", type=int, help="cutoff = now - N days")
    prune.add_argument(
        "--yes", action="store_true", help="actually delete (required)"
    )
    prune.set_defaults(func=_cmd_prune)

    replay = sub.add_parser(
        "replay",
        help="stream a canonical incident JSON through the live "
        "WebSocket endpoint (a robot simulator for testing streaming)",
    )
    replay.add_argument("file")
    replay.add_argument(
        "--speed", type=float, default=0.0,
        help="replay pacing multiplier; 0 (default) sends immediately, "
        "10 replays at 10x real time",
    )
    replay.add_argument(
        "--robot-id", default=None, help="override the incident's robot id"
    )
    replay.set_defaults(func=_cmd_replay)

    watch = sub.add_parser(
        "watch", help="print new incidents as they arrive (poll loop)"
    )
    watch.add_argument("--interval", type=float, default=5.0)
    watch.add_argument("--robot", default=None)
    watch.set_defaults(func=_cmd_watch)

    notes = sub.add_parser(
        "notes", help="list an incident's notes, or add one with TEXT"
    )
    notes.add_argument("id")
    notes.add_argument("text", nargs="?", default=None)
    notes.add_argument("--author", default=None)
    notes.set_defaults(func=_cmd_notes)

    digest = sub.add_parser(
        "digest",
        help="fleet summary for the last N days, as Markdown",
    )
    digest.add_argument("--days", type=int, default=7)
    digest.add_argument(
        "--notify", action="store_true",
        help="deliver to the configured webhook instead of printing",
    )
    digest.set_defaults(func=_cmd_digest)

    near_misses = sub.add_parser(
        "near-misses",
        help="successful runs that tripped a rule-level danger signal",
    )
    near_misses.set_defaults(func=_cmd_near_misses)

    rules = sub.add_parser(
        "rules", help="list the analysis rules the server runs"
    )
    rules.add_argument(
        "-v", "--verbose", action="store_true",
        help="include each rule's description and runbook",
    )
    rules.set_defaults(func=_cmd_rules)

    triage = sub.add_parser(
        "triage", help="move an incident through its triage lifecycle"
    )
    triage.add_argument("id")
    triage.add_argument(
        "state", choices=["open", "investigating", "resolved"]
    )
    triage.set_defaults(func=_cmd_triage)

    diff = sub.add_parser(
        "diff", help="compare an incident against a baseline run"
    )
    diff.add_argument("id")
    diff.add_argument("baseline")
    diff.set_defaults(func=_cmd_diff)

    doctor = sub.add_parser(
        "doctor", help="check connectivity, versions, and auth in one go"
    )
    doctor.set_defaults(func=_cmd_doctor)

    backup = sub.add_parser(
        "backup",
        help="download every incident (with analysis and feedback) to a "
        "directory of JSON bundles",
    )
    backup.add_argument("dir")
    backup.set_defaults(func=_cmd_backup)

    restore = sub.add_parser(
        "restore",
        help="re-upload a directory of backup bundles (analyses are "
        "recomputed deterministically; verdicts are re-applied)",
    )
    restore.add_argument("dir")
    restore.set_defaults(func=_cmd_restore)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except CliError as exc:
        print(f"blackbox: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
