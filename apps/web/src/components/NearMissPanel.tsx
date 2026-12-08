"use client";

import Link from "next/link";
import { fetchNearMisses } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { formatClock, formatDateTime } from "@/lib/format";
import { Badge, Panel } from "@/components/ui";

const SIGNAL_LABELS: Record<string, string> = {
  close_clearance: "Close clearance",
  localization_dip: "Localization dip",
  recovery_on_success: "Recovery fired",
  oscillation_recovered: "Oscillation recovered",
};

/**
 * Successful runs that tripped a rule-level danger signal: the close
 * calls that never became incidents. Each signal deep-links the replay
 * at the moment it happened.
 */
export function NearMissPanel() {
  const result = useApi(fetchNearMisses, []);

  return (
    <Panel title="Near misses">
      {result.loading && (
        <p className="text-sm text-ink-faint">Scanning successful runs…</p>
      )}
      {result.error && (
        <p role="alert" className="text-sm text-red-300">
          {result.error.message}
        </p>
      )}
      {result.data &&
        (result.data.near_misses.length === 0 ? (
          <p className="text-sm text-ink-faint">
            No close calls — {result.data.scanned} successful run
            {result.data.scanned === 1 ? "" : "s"} stayed clear of every
            rule threshold. Runs that trip one (clearance under the safety
            threshold, a localization dip, a recovery on a completed task)
            appear here.
          </p>
        ) : (
          <div className="space-y-4">
            {result.data.clusters.length > 0 && (
              <div className="rounded border border-amber-500/30 bg-amber-500/5 px-3 py-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-amber-300">
                  Recurring close calls
                </p>
                <ul className="mt-1.5 space-y-1">
                  {result.data.clusters.map((cluster) => (
                    <li
                      key={`${cluster.facility}-${cluster.signal}-${cluster.x}-${cluster.y}`}
                      className="flex flex-wrap items-baseline gap-2 text-xs"
                    >
                      <Badge className="border-amber-500/30 bg-amber-500/10 text-amber-300">
                        {SIGNAL_LABELS[cluster.signal] ?? cluster.signal} ×
                        {cluster.count}
                      </Badge>
                      <span className="text-ink-dim">
                        {cluster.facility}{" "}
                        <span className="font-mono">
                          ({cluster.x.toFixed(1)}, {cluster.y.toFixed(1)}) m
                        </span>{" "}
                        across {cluster.count} runs:
                      </span>
                      <span className="font-mono">
                        {cluster.incident_ids.map((id, index) => (
                          <span key={id}>
                            {index > 0 && ", "}
                            <Link
                              href={`/incidents/${encodeURIComponent(id)}`}
                              className="hover:text-accent"
                            >
                              {id}
                            </Link>
                          </span>
                        ))}
                      </span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <ul className="space-y-3">
            {result.data.near_misses.map((miss) => (
              <li
                key={miss.incident_id}
                className="rounded border border-edge bg-surface-2/50 px-3 py-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <Link
                      href={`/incidents/${encodeURIComponent(miss.incident_id)}`}
                      className="text-sm font-medium hover:text-accent"
                    >
                      {miss.task_name}
                    </Link>
                    <span className="ml-2 font-mono text-xs text-ink-dim">
                      {miss.robot_id}
                    </span>
                  </div>
                  <span className="text-xs text-ink-faint">
                    {formatDateTime(miss.start_time)}
                  </span>
                </div>
                <ul className="mt-2 space-y-1">
                  {miss.signals.map((signal) => (
                    <li
                      key={signal.signal}
                      className="flex flex-wrap items-baseline gap-2 text-xs"
                    >
                      <Badge className="border-amber-500/30 bg-amber-500/10 text-amber-300">
                        {SIGNAL_LABELS[signal.signal] ?? signal.signal}
                      </Badge>
                      <span className="text-ink-dim">{signal.detail}</span>
                      {signal.t !== null && (
                        <Link
                          href={`/incidents/${encodeURIComponent(miss.incident_id)}?t=${signal.t}`}
                          className="font-mono text-accent hover:underline"
                        >
                          watch at {formatClock(signal.t)} →
                        </Link>
                      )}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
            </ul>
          </div>
        ))}
    </Panel>
  );
}
