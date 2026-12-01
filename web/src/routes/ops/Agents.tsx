import { Prohibit, Robot } from "@phosphor-icons/react";

import { useAgents, useBlocked, useBlockMerchant, useToggleAgentGlobal } from "../../api/hooks";
import type { AgentRow } from "../../api/types";
import { useToast } from "../../components/Toast";
import { Button, EmptyState, ErrorState, Panel, Pill, Skeleton } from "../../components/ui";
import { timeAgo } from "../../lib/format";

export default function Agents() {
  const { data, isLoading, error, refetch } = useAgents();
  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Agents and merchants</h1>
        <p className="text-sm text-muted">AI agents that send purchases to the guard, and merchants blocked for every agent.</p>
      </header>
      {error ? (
        <Panel>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Panel>
      ) : isLoading || !data ? (
        <Skeleton className="h-48" />
      ) : (
        <div className="flex flex-col gap-3">
          {data.map((a) => (
            <AgentCard key={a.id} agent={a} />
          ))}
        </div>
      )}
      <BlockedMerchants />
    </div>
  );
}

function AgentCard({ agent: a }: { agent: AgentRow }) {
  const toggle = useToggleAgentGlobal();
  const toast = useToast();
  const globalPause = a.pauses.find((p) => p.scope === "*");
  const cardholderPauses = a.pauses.filter((p) => p.scope !== "*");

  return (
    <Panel className="flex flex-col gap-4 p-4 lg:flex-row lg:items-center">
      <div className="flex min-w-0 flex-1 items-center gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent">
          <Robot weight="duotone" className="size-5" aria-hidden />
        </span>
        <div className="flex min-w-0 flex-col gap-1">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{a.name}</span>
            {a.registered ? <Pill>registered</Pill> : <Pill tone="DECLINE">not registered</Pill>}
            {globalPause ? <Pill tone="STEP_UP">paused for everyone</Pill> : null}
          </span>
          <span className="tabular text-xs text-muted">
            {a.id} · {a.last_seen ? `last purchase ${timeAgo(a.last_seen)}` : "no purchases yet"}
            {cardholderPauses.length ? ` · turned off by ${cardholderPauses.length} cardholder${cardholderPauses.length > 1 ? "s" : ""}` : ""}
          </span>
        </div>
      </div>
      <dl className="grid grid-cols-5 gap-4 text-sm">
        {[
          ["Total", a.total, ""],
          ["Approved", a.approve, "text-approve"],
          ["Step-up", a.step_up, "text-stepup"],
          ["Declined", a.decline, "text-decline"],
          ["Bad signature", a.bad_signature, a.bad_signature ? "text-decline" : ""],
        ].map(([label, value, cls]) => (
          <div key={label as string} className="flex flex-col">
            <dt className="text-xs text-muted">{label}</dt>
            <dd className={`tabular ${cls}`}>{value}</dd>
          </div>
        ))}
      </dl>
      {a.registered ? (
        <Button
          variant={globalPause ? "secondary" : "danger"}
          loading={toggle.isPending}
          onClick={() =>
            toggle.mutate(
              { agentId: a.id, paused: !globalPause },
              {
                onSuccess: () => toast("ok", globalPause ? `${a.name} resumed.` : `${a.name} paused for every cardholder.`),
                onError: (e) => toast("error", e.message),
              },
            )
          }
        >
          {globalPause ? "Resume agent" : "Pause for everyone"}
        </Button>
      ) : null}
    </Panel>
  );
}

function BlockedMerchants() {
  const { data, isLoading, error, refetch } = useBlocked();
  const unblock = useBlockMerchant();
  const toast = useToast();
  return (
    <Panel className="overflow-hidden">
      <h2 className="flex items-center gap-2 border-b border-border px-4 py-3 text-sm font-medium">
        <Prohibit className="size-4 text-decline" aria-hidden /> Blocked merchants
      </h2>
      {error ? (
        <ErrorState error={error} onRetry={() => refetch()} />
      ) : isLoading || !data ? (
        <Skeleton className="m-4 h-10" />
      ) : data.length === 0 ? (
        <EmptyState title="No merchants blocked" body="Block a merchant from a decision's detail panel. Every agent purchase there is then declined." />
      ) : (
        <ul className="divide-y divide-border">
          {data.map((m) => (
            <li key={m.merchant_id} className="flex flex-wrap items-center gap-3 px-4 py-3">
              <div className="flex min-w-0 flex-1 flex-col">
                <span className="font-medium">{m.merchant_name}</span>
                <span className="text-xs text-muted">
                  {m.reason} · {timeAgo(m.created_at)}
                </span>
              </div>
              <Button
                size="sm"
                onClick={() =>
                  unblock.mutate(
                    { merchantId: m.merchant_id, merchantName: m.merchant_name, block: false },
                    { onSuccess: () => toast("ok", `${m.merchant_name} unblocked.`), onError: (e) => toast("error", e.message) },
                  )
                }
              >
                Unblock
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}
