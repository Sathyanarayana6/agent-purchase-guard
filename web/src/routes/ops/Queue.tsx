import { useNavigate } from "react-router-dom";

import { useQueue } from "../../api/hooks";
import type { Decision } from "../../api/types";
import { EmptyState, ErrorState, OutcomeBadge, Panel, Skeleton } from "../../components/ui";
import { formatCategory, formatMoney, formatPct, timeAgo } from "../../lib/format";

export default function Queue() {
  const { data, isLoading, error, refetch } = useQueue();

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Review queue</h1>
        <p className="text-sm text-muted">Declines that may be fraud or a compromised agent, and purchases waiting on the cardholder.</p>
      </header>
      {error ? (
        <Panel>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Panel>
      ) : isLoading || !data ? (
        <Skeleton className="h-96" />
      ) : (
        <div className="grid gap-6 xl:grid-cols-2">
          <CaseList
            title="Suspicious declines"
            subtitle="Gift cards, crypto, high fraud scores, signature failures, blocked merchants. Not yet reviewed."
            empty="No open cases. Every suspicious decline has been reviewed."
            items={data.suspicious_declines}
          />
          <CaseList
            title="Waiting on the cardholder"
            subtitle="Nothing is charged until the cardholder approves in their app."
            empty="No purchases are waiting for a cardholder."
            items={data.waiting_on_cardholder}
          />
        </div>
      )}
    </div>
  );
}

function CaseList({ title, subtitle, empty, items }: { title: string; subtitle: string; empty: string; items: Decision[] }) {
  const navigate = useNavigate();
  return (
    <Panel className="flex flex-col overflow-hidden">
      <div className="border-b border-border px-4 py-3">
        <h2 className="text-sm font-medium">
          {title} <span className="tabular text-muted">({items.length})</span>
        </h2>
        <p className="text-xs text-muted">{subtitle}</p>
      </div>
      {items.length === 0 ? (
        <EmptyState title={empty} />
      ) : (
        <ul className="divide-y divide-border">
          {items.map((d) => (
            <li key={d.id}>
              <button
                onClick={() => navigate(`/ops/decisions?id=${d.id}`)}
                className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-surface-2"
              >
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="flex items-center gap-2">
                    <span className="font-medium">{d.merchant_name}</span>
                    <span className="tabular text-xs text-muted">#{d.id}</span>
                  </span>
                  <span className="line-clamp-1 text-sm text-muted">{d.reasons[0]}</span>
                  <span className="text-xs text-muted">
                    {d.cardholder_id} · {formatCategory(d.category)} · {timeAgo(d.created_at)}
                  </span>
                </div>
                <div className="flex flex-col items-end gap-1">
                  <span className="tabular text-sm">{formatMoney(d.amount)}</span>
                  {d.risk_score !== null ? <span className="tabular text-xs text-muted">risk {formatPct(d.risk_score)}</span> : null}
                  <OutcomeBadge outcome={d.outcome} />
                </div>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
