import { ArrowRight, Robot } from "@phosphor-icons/react";
import { AnimatePresence } from "motion/react";
import { Link } from "react-router-dom";

import { useHome, useToggleAgent } from "../../api/hooks";
import type { Home as HomeData } from "../../api/types";
import { ApprovalCard } from "../../components/ApprovalCard";
import { DecisionRow } from "../../components/DecisionRow";
import { useToast } from "../../components/Toast";
import { EmptyState, ErrorState, Panel, Skeleton, Switch } from "../../components/ui";
import { firstName, formatMoney } from "../../lib/format";
import { useSession } from "../../lib/session";

export default function Home() {
  const { persona } = useSession();
  const id = persona!.id;
  const { data, isLoading, error, refetch } = useHome(id);

  if (isLoading) return <HomeSkeleton />;
  if (error || !data) return <Panel><ErrorState error={error} onRetry={() => refetch()} /></Panel>;

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Hi {firstName(data.name)}</h1>
        <p className="text-muted">Here's what your shopping agent has been doing.</p>
      </header>

      <AgentCard data={data} />

      <section aria-labelledby="approvals" className="flex flex-col gap-3">
        <h2 id="approvals" className="font-medium">
          Waiting for you{data.pending_approvals.length ? ` (${data.pending_approvals.length})` : ""}
        </h2>
        {data.pending_approvals.length === 0 ? (
          <Panel>
            <EmptyState title="Nothing to approve" body="When your agent tries a purchase that needs your OK, it shows up here. Nothing is charged until you approve." />
          </Panel>
        ) : (
          <div className="flex flex-col gap-3">
            <AnimatePresence initial={false}>
              {data.pending_approvals.map((d) => (
                <ApprovalCard key={d.id} decision={d} cardholderId={id} />
              ))}
            </AnimatePresence>
          </div>
        )}
      </section>

      <section aria-labelledby="recent" className="flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 id="recent" className="font-medium">
            Recent agent purchases
          </h2>
          <Link to="/app/activity" className="flex items-center gap-1 text-sm font-medium text-accent hover:underline">
            See all <ArrowRight className="size-4" aria-hidden />
          </Link>
        </div>
        <Panel className="divide-y divide-border overflow-hidden">
          {data.recent.length === 0 ? (
            <EmptyState
              title="No purchases yet"
              body="Ask your agent to buy something and it will appear here."
              action={
                <Link to="/app/ask" className="text-sm font-medium text-accent hover:underline">
                  Ask your agent
                </Link>
              }
            />
          ) : (
            data.recent.map((d) => <DecisionRow key={d.id} decision={d} />)
          )}
        </Panel>
      </section>
    </div>
  );
}

function AgentCard({ data }: { data: HomeData }) {
  const toggle = useToggleAgent(data.id);
  const toast = useToast();
  const agent = data.agents[0];
  const spent = data.spent_today;
  const limit = data.rules.max_per_day;
  const share = Math.min(1, spent / limit);
  const pausedByRisk = agent?.pause?.scope === "*";
  const active = agent && !agent.pause;

  return (
    <Panel className="overflow-hidden">
      <div className="flex items-center gap-4 p-4 sm:p-5">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent">
          <Robot weight="duotone" className="size-6" aria-hidden />
        </span>
        <div className="flex min-w-0 flex-1 flex-col">
          <span className="font-medium">{agent?.name ?? "No agent connected"}</span>
          <span className="text-sm text-muted">
            {!agent ? "Connect an agent to start." : pausedByRisk ? "Paused by Demo Bank for your safety" : active ? "Can shop within your limits" : "Paused. It can't buy anything."}
          </span>
        </div>
        {agent ? (
          <Switch
            label="Allow agent purchases"
            checked={!!active}
            disabled={toggle.isPending || pausedByRisk}
            onChange={(on) =>
              toggle.mutate(
                { agentId: agent.id, paused: !on },
                {
                  onSuccess: () => toast("ok", on ? "Agent turned back on." : "Agent paused. It can't make purchases."),
                  onError: (e) => toast("error", e.message),
                },
              )
            }
          />
        ) : null}
      </div>
      <div className="border-t border-border px-4 py-4 sm:px-5">
        <div className="flex items-baseline justify-between text-sm">
          <span className="text-muted">Agent spending today</span>
          <span>
            <span className="tabular font-medium">{formatMoney(spent)}</span>
            <span className="text-muted"> of {formatMoney(limit, true)}</span>
          </span>
        </div>
        <div
          className="mt-2 h-2 overflow-hidden rounded-full bg-surface-2"
          role="progressbar"
          aria-valuemin={0}
          aria-valuemax={limit}
          aria-valuenow={spent}
          aria-label="Agent spending today against your daily limit"
        >
          <div className={share >= 0.9 ? "h-full bg-stepup" : "h-full bg-accent"} style={{ width: `${share * 100}%` }} />
        </div>
      </div>
    </Panel>
  );
}

function HomeSkeleton() {
  return (
    <div className="flex flex-col gap-8" aria-busy>
      <Skeleton className="h-14 w-64" />
      <Skeleton className="h-36" />
      <Skeleton className="h-28" />
      <Skeleton className="h-48" />
    </div>
  );
}
