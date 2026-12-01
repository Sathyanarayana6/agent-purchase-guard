import clsx from "clsx";
import { useState } from "react";

import { useActivity } from "../../api/hooks";
import type { Decision } from "../../api/types";
import { DecisionRow } from "../../components/DecisionRow";
import { Button, EmptyState, ErrorState, Panel, Skeleton } from "../../components/ui";
import { useSession } from "../../lib/session";

const FILTERS = [
  { value: "", label: "All" },
  { value: "APPROVE", label: "Approved" },
  { value: "STEP_UP", label: "Needed approval" },
  { value: "DECLINE", label: "Declined" },
];

export default function Activity() {
  const { persona } = useSession();
  const [outcome, setOutcome] = useState("");
  const [pages, setPages] = useState<(number | null)[]>([null]);

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Activity</h1>
        <p className="text-muted">Every purchase your agent tried, and what happened.</p>
      </header>

      <div role="radiogroup" aria-label="Filter by outcome" className="flex gap-2 overflow-x-auto pb-1">
        {FILTERS.map((f) => (
          <button
            key={f.value}
            role="radio"
            aria-checked={outcome === f.value}
            onClick={() => {
              setOutcome(f.value);
              setPages([null]);
            }}
            className={clsx(
              "shrink-0 rounded-full border px-3.5 py-1.5 text-sm font-medium",
              outcome === f.value ? "border-accent bg-accent-soft text-accent" : "border-border-strong text-muted hover:text-fg",
            )}
          >
            {f.label}
          </button>
        ))}
      </div>

      <Panel className="divide-y divide-border overflow-hidden">
        {pages.map((before, i) => (
          <ActivityPage
            key={`${outcome}-${before}`}
            id={persona!.id}
            outcome={outcome}
            beforeId={before}
            isLast={i === pages.length - 1}
            onMore={(next) => setPages((p) => [...p, next])}
          />
        ))}
      </Panel>
    </div>
  );
}

function ActivityPage({
  id,
  outcome,
  beforeId,
  isLast,
  onMore,
}: {
  id: string;
  outcome: string;
  beforeId: number | null;
  isLast: boolean;
  onMore: (next: number) => void;
}) {
  const { data, isLoading, error, refetch } = useActivity(id, outcome, beforeId);
  if (isLoading) return <div className="flex flex-col gap-3 p-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-12" />)}</div>;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  if (data.items.length === 0 && beforeId === null) {
    return <EmptyState title="No purchases here" body={outcome ? "Try a different filter." : "Ask your agent to buy something to get started."} />;
  }
  return (
    <>
      {data.items.map((d: Decision) => (
        <DecisionRow key={d.id} decision={d} />
      ))}
      {isLast && data.next_before_id ? (
        <div className="p-3 text-center">
          <Button size="sm" onClick={() => onMore(data.next_before_id!)}>
            Show more
          </Button>
        </div>
      ) : null}
    </>
  );
}
