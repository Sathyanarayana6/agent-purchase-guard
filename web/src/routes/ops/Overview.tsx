import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { useOverview } from "../../api/hooks";
import type { Overview as OverviewData } from "../../api/types";
import { EmptyState, ErrorState, Panel, Select, Skeleton, Stat } from "../../components/ui";
import { formatPct } from "../../lib/format";

const WINDOWS = [
  { minutes: 60, label: "Last hour" },
  { minutes: 360, label: "Last 6 hours" },
  { minutes: 1440, label: "Last 24 hours" },
];

export default function Overview() {
  const [minutes, setMinutes] = useState(60);
  const { data, isLoading, error, refetch } = useOverview(minutes);

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Overview</h1>
          <p className="text-sm text-muted">Agent purchase decisions across all cardholders.</p>
        </div>
        <label className="flex items-center gap-2 text-sm text-muted">
          Window
          <Select value={minutes} onChange={(e) => setMinutes(Number(e.target.value))}>
            {WINDOWS.map((w) => (
              <option key={w.minutes} value={w.minutes}>
                {w.label}
              </option>
            ))}
          </Select>
        </label>
      </header>

      {error ? (
        <Panel>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Panel>
      ) : isLoading || !data ? (
        <OverviewSkeleton />
      ) : (
        <>
          <Kpis data={data} />
          <div className="grid gap-6 xl:grid-cols-[1.6fr_1fr]">
            <Panel className="p-4">
              <h2 className="mb-3 text-sm font-medium">Decisions over time</h2>
              <OutcomeChart data={data} />
            </Panel>
            <Panel className="flex flex-col">
              <h2 className="px-4 pt-4 text-sm font-medium">Top decline reasons</h2>
              {data.top_decline_reasons.length === 0 ? (
                <EmptyState title="No declines yet" />
              ) : (
                <ol className="flex flex-col gap-3 p-4">
                  {data.top_decline_reasons.map((r) => (
                    <li key={r.reason} className="flex items-start justify-between gap-4 text-sm">
                      <span className="first-letter:uppercase">{r.reason}</span>
                      <span className="tabular shrink-0 text-muted">{r.count}</span>
                    </li>
                  ))}
                </ol>
              )}
            </Panel>
          </div>
        </>
      )}
    </div>
  );
}

function Kpis({ data }: { data: OverviewData }) {
  const scorerOk = data.health.scorer?.status === "ok";
  return (
    <Panel className="grid grid-cols-2 divide-border sm:grid-cols-3 lg:grid-cols-6 lg:divide-x">
      <Stat label="Decisions (all time)" value={data.total.toLocaleString()} />
      <Stat label="Approved" value={formatPct(data.rates.APPROVE, 1)} hint={`${data.counts.APPROVE} purchases`} tone="APPROVE" />
      <Stat label="Needed approval" value={formatPct(data.rates.STEP_UP, 1)} hint={`${data.counts.STEP_UP} purchases`} tone="STEP_UP" />
      <Stat label="Declined" value={formatPct(data.rates.DECLINE, 1)} hint={`${data.counts.DECLINE} purchases`} tone="DECLINE" />
      <Stat label="Decision time p95" value={`${data.latency_p95_ms} ms`} hint={`p50 ${data.latency_p50_ms} ms`} />
      <Stat
        label="Decided without ML"
        value={data.ml_unavailable}
        hint={scorerOk ? `Model v${data.health.scorer.version} online` : "Scorer offline: rules only"}
      />
    </Panel>
  );
}

function OutcomeChart({ data }: { data: OverviewData }) {
  const rows = data.timeseries.map((b) => ({
    ...b,
    label: new Date(b.start).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" }),
  }));
  const any = rows.some((r) => r.APPROVE + r.STEP_UP + r.DECLINE > 0);
  if (!any) return <EmptyState title="No decisions in this window" body="Pick a longer window, or run the simulator." />;
  return (
    <div className="h-72" role="img" aria-label="Stacked bar chart of decisions by outcome over time">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis dataKey="label" tick={{ fill: "var(--text-muted)", fontSize: 12 }} tickLine={false} axisLine={false} minTickGap={24} />
          <YAxis allowDecimals={false} tick={{ fill: "var(--text-muted)", fontSize: 12 }} tickLine={false} axisLine={false} />
          <Tooltip
            cursor={{ fill: "var(--surface-2)" }}
            contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8, fontSize: 12 }}
            labelStyle={{ color: "var(--text)" }}
          />
          <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
          <Bar dataKey="APPROVE" name="Approved" stackId="a" fill="var(--approve)" isAnimationActive={false} />
          <Bar dataKey="STEP_UP" name="Needed approval" stackId="a" fill="var(--stepup)" isAnimationActive={false} />
          <Bar dataKey="DECLINE" name="Declined" stackId="a" fill="var(--decline)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function OverviewSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy>
      <Skeleton className="h-24" />
      <div className="grid gap-6 xl:grid-cols-[1.6fr_1fr]">
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
    </div>
  );
}
