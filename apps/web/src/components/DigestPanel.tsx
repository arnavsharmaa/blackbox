"use client";

import { useState } from "react";
import type { FleetDigest } from "@blackbox/schemas";
import { fetchDigest } from "@/lib/api";
import { CopyButton } from "@/components/CopyButton";
import { Panel } from "@/components/ui";

const WINDOWS = [7, 30, 90, 365];

/**
 * On-demand fleet digest: the same summary `blackbox digest` prints
 * and the webhook delivers, generated here for pasting into a channel
 * or a report. Fetches only when asked, so the analytics page stays a
 * single request.
 */
export function DigestPanel() {
  const [days, setDays] = useState(7);
  const [digest, setDigest] = useState<FleetDigest | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const generate = async (windowDays: number) => {
    setLoading(true);
    setError(null);
    try {
      setDigest(await fetchDigest(windowDays));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <Panel
      title="Fleet digest"
      actions={
        <div className="flex items-center gap-2">
          <select
            aria-label="Digest window"
            className="rounded border border-edge bg-surface-2 px-2 py-1 text-sm text-ink focus:border-accent"
            value={days}
            onChange={(e) => {
              const next = Number(e.target.value);
              setDays(next);
              if (digest) void generate(next);
            }}
          >
            {WINDOWS.map((w) => (
              <option key={w} value={w}>
                Last {w} days
              </option>
            ))}
          </select>
          {digest && (
            <CopyButton text={digest.markdown} label="Copy Markdown" />
          )}
          <button
            type="button"
            onClick={() => void generate(days)}
            disabled={loading}
            className="rounded border border-edge-strong bg-surface-2 px-3 py-1 text-sm hover:border-accent disabled:opacity-40"
          >
            {loading ? "Generating…" : digest ? "Refresh" : "Generate"}
          </button>
        </div>
      }
    >
      {error && (
        <p role="alert" className="text-sm text-red-300">
          {error}
        </p>
      )}
      {!digest && !error && (
        <p className="text-sm text-ink-faint">
          The window&apos;s incidents as one pasteable summary — volume,
          triage backlog, time to resolve, recurring signatures, busiest
          robots. The same digest `blackbox digest` prints and
          `--notify` posts to the webhook.
        </p>
      )}
      {digest && (
        <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded border border-edge bg-surface-2/50 p-3 font-mono text-xs leading-relaxed">
          {digest.markdown}
        </pre>
      )}
    </Panel>
  );
}
