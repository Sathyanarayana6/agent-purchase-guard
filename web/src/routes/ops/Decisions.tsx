import { MagnifyingGlass } from "@phosphor-icons/react";
import { useQueryClient } from "@tanstack/react-query";
import { createColumnHelper, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import clsx from "clsx";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { streamEvents } from "../../api/client";
import { keys, useDecisions, type DecisionFilters } from "../../api/hooks";
import { CATEGORIES, type Decision, type Page } from "../../api/types";
import { EmptyState, ErrorState, Input, OutcomeBadge, Panel, Select, Skeleton } from "../../components/ui";
import { formatCategory, formatMoney, formatPct, formatTime } from "../../lib/format";
import { DecisionDrawer } from "./DecisionDrawer";

const col = createColumnHelper<Decision>();
const columns = [
  col.accessor("id", { header: "ID", cell: (c) => <span className="tabular text-muted">#{c.getValue()}</span> }),
  col.accessor("created_at", { header: "Time", cell: (c) => <span className="tabular">{formatTime(c.getValue())}</span> }),
  col.accessor("cardholder_id", { header: "Cardholder", cell: (c) => <span className="tabular">{c.getValue()}</span> }),
  col.accessor("merchant_name", { header: "Merchant", cell: (c) => <span className="font-medium">{c.getValue()}</span> }),
  col.accessor("category", { header: "Category", cell: (c) => formatCategory(c.getValue()) }),
  col.accessor("amount", { header: "Amount", cell: (c) => <span className="tabular">{formatMoney(c.getValue())}</span>, meta: { align: "right" } }),
  col.accessor("risk_score", {
    header: "Risk",
    cell: (c) => {
      const v = c.getValue();
      return v === null ? <span className="text-muted">n/a</span> : <span className={clsx("tabular", v >= 0.5 ? "text-decline" : v >= 0.1 ? "text-stepup" : "")}>{formatPct(v)}</span>;
    },
    meta: { align: "right" },
  }),
  col.accessor("outcome", { header: "Outcome", cell: (c) => <OutcomeBadge outcome={c.getValue()} /> }),
  col.accessor("reasons", {
    header: "Main reason",
    cell: (c) => <span className="line-clamp-1 max-w-[28ch] text-muted">{c.getValue()[0] ?? ""}</span>,
  }),
];

export default function Decisions() {
  const [params, setParams] = useSearchParams();
  const filters: DecisionFilters = {
    outcome: params.get("outcome") ?? "",
    category: params.get("category") ?? "",
    cardholder_id: params.get("cardholder") ?? "",
    q: params.get("q") ?? "",
  };
  const selected = params.get("id") ? Number(params.get("id")) : null;
  const { data, isLoading, error, refetch } = useDecisions(filters);
  const live = useLiveDecisions(filters);

  const setParam = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    setParams(next, { replace: true });
  };

  const rows = useMemo(() => data?.items ?? [], [data]);
  const table = useReactTable({ data: rows, columns, getCoreRowModel: getCoreRowModel() });

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Decisions</h1>
          <p className="text-sm text-muted">Every agent purchase the guard decided. New ones appear automatically.</p>
        </div>
        <span className={clsx("flex items-center gap-1.5 text-xs", live ? "text-approve" : "text-muted")} aria-live="polite">
          <span aria-hidden className={clsx("size-1.5 rounded-full", live ? "bg-approve" : "bg-border-strong")} />
          {live ? "Live" : "Connecting"}
        </span>
      </header>

      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full sm:w-64">
          <MagnifyingGlass className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" aria-hidden />
          <SearchBox initial={filters.q} onSearch={(v) => setParam("q", v)} />
        </div>
        <Select aria-label="Outcome" value={filters.outcome} onChange={(e) => setParam("outcome", e.target.value)}>
          <option value="">All outcomes</option>
          <option value="APPROVE">Approved</option>
          <option value="STEP_UP">Needed approval</option>
          <option value="DECLINE">Declined</option>
        </Select>
        <Select aria-label="Category" value={filters.category} onChange={(e) => setParam("category", e.target.value)}>
          <option value="">All categories</option>
          {CATEGORIES.map((c) => (
            <option key={c} value={c}>
              {formatCategory(c)}
            </option>
          ))}
        </Select>
        <Select aria-label="Cardholder" value={filters.cardholder_id} onChange={(e) => setParam("cardholder", e.target.value)}>
          <option value="">All cardholders</option>
          {["c-100", "c-200", "c-300"].map((c) => (
            <option key={c}>{c}</option>
          ))}
        </Select>
      </div>

      <Panel className="overflow-hidden">
        {error ? (
          <ErrorState error={error} onRetry={() => refetch()} />
        ) : isLoading ? (
          <div className="flex flex-col gap-2 p-4">{Array.from({ length: 8 }, (_, i) => <Skeleton key={i} className="h-8" />)}</div>
        ) : rows.length === 0 ? (
          <EmptyState title="No decisions match" body="Clear a filter, or run the simulator to create traffic." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-border bg-surface-2/60 text-left text-xs text-muted">
                {table.getHeaderGroups().map((hg) => (
                  <tr key={hg.id}>
                    {hg.headers.map((h) => (
                      <th
                        key={h.id}
                        scope="col"
                        className={clsx("px-3 py-2.5 font-medium whitespace-nowrap", (h.column.columnDef.meta as { align?: string })?.align === "right" && "text-right")}
                      >
                        {flexRender(h.column.columnDef.header, h.getContext())}
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody className="divide-y divide-border">
                {table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    tabIndex={0}
                    onClick={() => setParam("id", String(row.original.id))}
                    onKeyDown={(e) => e.key === "Enter" && setParam("id", String(row.original.id))}
                    aria-selected={selected === row.original.id}
                    className={clsx("cursor-pointer hover:bg-surface-2", selected === row.original.id && "bg-accent-soft/60")}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td
                        key={cell.id}
                        className={clsx("px-3 py-2.5 whitespace-nowrap", (cell.column.columnDef.meta as { align?: string })?.align === "right" && "text-right")}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <DecisionDrawer id={selected} onClose={() => setParam("id", "")} />
    </div>
  );
}

/** Search waits until typing pauses (300 ms), so the table isn't re-queried on every key. */
function SearchBox({ initial, onSearch }: { initial: string; onSearch: (v: string) => void }) {
  const [value, setValue] = useState(initial);
  const latest = useRef(onSearch);
  latest.current = onSearch;
  useEffect(() => {
    if (value === initial) return;
    const t = setTimeout(() => latest.current(value.trim()), 300);
    return () => clearTimeout(t);
  }, [value, initial]);
  return (
    <Input
      aria-label="Search merchant, reason or request id"
      placeholder="Search merchant or reason"
      value={value}
      onChange={(e) => setValue(e.target.value)}
      className="h-9 w-full pl-9"
    />
  );
}

/** Subscribe to new decisions and add matching ones to the top of the cached table. */
function useLiveDecisions(filters: DecisionFilters): boolean {
  const qc = useQueryClient();
  const [live, setLive] = useState(false);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;

  useEffect(() => {
    const controller = new AbortController();
    let stopped = false;
    const connect = async () => {
      while (!stopped) {
        try {
          // Start after the newest row we already have, so nothing is shown twice.
          const cached = qc.getQueryData<Page<Decision>>(keys.decisions(filtersRef.current));
          const since = cached?.items[0]?.id ?? 0;
          setLive(true);
          await streamEvents(`/api/ops/stream?since_id=${since}`, { signal: controller.signal }, (event, data) => {
            if (event !== "decision") return;
            const d = data as Decision;
            qc.invalidateQueries({ queryKey: ["ops", "overview"] });
            qc.invalidateQueries({ queryKey: keys.queue });
            qc.setQueryData<Page<Decision>>(keys.decisions(filtersRef.current), (old) => {
              if (!old || old.items.some((x) => x.id === d.id) || !matches(d, filtersRef.current)) return old;
              return { ...old, items: [d, ...old.items].slice(0, 100) };
            });
          });
        } catch {
          /* dropped: retry below */
        }
        // A stream stopped by cleanup must not touch state: a newer subscription may already be live.
        if (stopped) return;
        setLive(false);
        await new Promise((r) => setTimeout(r, 3000));
      }
    };
    connect();
    return () => {
      stopped = true;
      controller.abort();
    };
  }, [qc]);
  return live;
}

function matches(d: Decision, f: DecisionFilters): boolean {
  if (f.outcome && d.outcome !== f.outcome) return false;
  if (f.category && d.category !== f.category) return false;
  if (f.cardholder_id && d.cardholder_id !== f.cardholder_id) return false;
  if (f.q) {
    const q = f.q.toLowerCase();
    if (![d.merchant_name, d.request_id, ...d.reasons].some((s) => s.toLowerCase().includes(q))) return false;
  }
  return true;
}
