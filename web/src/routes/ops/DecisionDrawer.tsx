import { Prohibit, X } from "@phosphor-icons/react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState } from "react";

import { useBlockMerchant, useDecision, useReview } from "../../api/hooks";
import type { DecisionDetail } from "../../api/types";
import { Explanation } from "../../components/Explanation";
import { useToast } from "../../components/Toast";
import { Button, ErrorState, OutcomeBadge, Pill, Skeleton } from "../../components/ui";
import { formatCategory, formatMoney, formatPct, formatTime } from "../../lib/format";

export function DecisionDrawer({ id, onClose }: { id: number | null; onClose: () => void }) {
  const reduce = useReducedMotion();
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (id === null) return;
    const opener = document.activeElement as HTMLElement | null;
    panel.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      opener?.focus();
    };
  }, [id, onClose]);

  return (
    <AnimatePresence>
      {id !== null ? (
        <>
          <motion.div
            key="scrim"
            className="fixed inset-0 z-40 bg-black/30"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            aria-hidden
          />
          <motion.aside
            key="drawer"
            ref={panel}
            tabIndex={-1}
            role="dialog"
            aria-modal="true"
            aria-label={`Decision ${id}`}
            initial={reduce ? { opacity: 0 } : { x: "100%" }}
            animate={reduce ? { opacity: 1 } : { x: 0 }}
            exit={reduce ? { opacity: 0 } : { x: "100%" }}
            transition={{ type: "spring", stiffness: 320, damping: 34 }}
            className="fixed inset-y-0 right-0 z-50 flex w-full max-w-lg flex-col border-l border-border bg-surface shadow-2xl outline-none"
          >
            <div className="flex items-center justify-between border-b border-border px-5 py-4">
              <h2 className="font-semibold">
                Decision <span className="tabular">#{id}</span>
              </h2>
              <button onClick={onClose} aria-label="Close" className="grid size-8 place-items-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg">
                <X className="size-5" />
              </button>
            </div>
            <DrawerBody id={id} />
          </motion.aside>
        </>
      ) : null}
    </AnimatePresence>
  );
}

function DrawerBody({ id }: { id: number }) {
  const { data, isLoading, error, refetch } = useDecision(id);
  if (isLoading) return <div className="flex flex-col gap-3 p-5">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-16" />)}</div>;
  if (error || !data) return <ErrorState error={error} onRetry={() => refetch()} />;
  return <Detail d={data} />;
}

function Detail({ d }: { d: DecisionDetail }) {
  const review = useReview();
  const block = useBlockMerchant();
  const toast = useToast();
  const [note, setNote] = useState("");

  return (
    <div className="flex-1 overflow-y-auto">
      <section className="flex flex-col gap-3 border-b border-border px-5 py-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-lg font-medium">{d.merchant_name}</p>
            <p className="text-sm text-muted">
              {formatCategory(d.category)} · {d.cardholder_id} · {formatTime(d.created_at)}
            </p>
          </div>
          <p className="tabular text-lg">{formatMoney(d.amount)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <OutcomeBadge outcome={d.outcome} />
          {d.cardholder_response ? <Pill tone={d.cardholder_response === "CONFIRMED" ? "APPROVE" : "DECLINE"}>Cardholder {d.cardholder_response.toLowerCase()}</Pill> : null}
          {d.merchant_blocked ? <Pill tone="DECLINE">Merchant blocked</Pill> : null}
          {d.reviewed_at ? <Pill tone="accent">Reviewed</Pill> : null}
        </div>
      </section>

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 border-b border-border px-5 py-4 text-sm">
        <Def label="Risk score" value={d.risk_score === null ? "not scored" : formatPct(d.risk_score)} />
        <Def label="Model version" value={d.model_version ?? (d.ml_available ? "rules only" : "scorer unavailable")} />
        <Def label="Decision time" value={`${d.latency_ms} ms`} />
        <Def label="Agent" value={d.agent_id} />
        <Def label="Request id" value={d.request_id} wide />
      </dl>

      <section className="border-b border-border px-5 py-4">
        <h3 className="mb-2 text-sm font-medium">Reasons</h3>
        {d.reasons.length ? (
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {d.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">No concerns. Approved within the cardholder's rules.</p>
        )}
      </section>

      {d.outcome !== "APPROVE" ? (
        <section className="border-b border-border px-5 py-4">
          <h3 className="mb-2 text-sm font-medium">Investigator</h3>
          <Explanation decision={d} showSources />
        </section>
      ) : null}

      <section className="border-b border-border px-5 py-4">
        <h3 className="mb-2 text-sm font-medium">Earlier purchases by this cardholder</h3>
        {d.cardholder_history.length === 0 ? (
          <p className="text-sm text-muted">None before this one.</p>
        ) : (
          <ul className="flex flex-col gap-2 text-sm">
            {d.cardholder_history.map((h) => (
              <li key={h.id} className="flex items-center justify-between gap-3">
                <span className="truncate">{h.merchant_name}</span>
                <span className="flex items-center gap-2">
                  <span className="tabular text-muted">{formatMoney(h.amount)}</span>
                  <OutcomeBadge outcome={h.outcome} />
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="flex flex-col gap-3 px-5 py-4">
        <h3 className="text-sm font-medium">Actions</h3>
        {d.reviewed_at ? (
          <p className="text-sm text-muted">Reviewed{d.review_note ? `: ${d.review_note}` : "."}</p>
        ) : (
          <div className="flex flex-col gap-2">
            <label htmlFor="note" className="text-sm text-muted">
              Review note
            </label>
            <textarea
              id="note"
              value={note}
              onChange={(e) => setNote(e.target.value)}
              rows={2}
              maxLength={500}
              className="rounded-lg border border-border-strong bg-surface px-3 py-2 text-sm"
            />
            <Button
              variant="primary"
              className="self-start"
              loading={review.isPending}
              onClick={() =>
                review.mutate(
                  { id: d.id, note },
                  { onSuccess: () => toast("ok", `Decision #${d.id} marked reviewed.`), onError: (e) => toast("error", e.message) },
                )
              }
            >
              Mark reviewed
            </Button>
          </div>
        )}
        <Button
          variant={d.merchant_blocked ? "secondary" : "danger"}
          className="self-start"
          loading={block.isPending}
          onClick={() =>
            block.mutate(
              { merchantId: d.merchant_id, merchantName: d.merchant_name, block: !d.merchant_blocked },
              {
                onSuccess: () =>
                  toast("ok", d.merchant_blocked ? `${d.merchant_name} unblocked.` : `${d.merchant_name} blocked for every agent.`),
                onError: (e) => toast("error", e.message),
              },
            )
          }
        >
          <Prohibit className="size-4" /> {d.merchant_blocked ? "Unblock merchant" : "Block merchant for all agents"}
        </Button>
      </section>

      <details className="px-5 pb-6 text-sm">
        <summary className="cursor-pointer text-muted">Raw audit record</summary>
        <pre className="tabular mt-2 overflow-x-auto rounded-lg bg-surface-2 p-3 text-xs">
          {JSON.stringify({ ...d, cardholder_history: undefined }, null, 2)}
        </pre>
      </details>
    </div>
  );
}

function Def({ label, value, wide }: { label: string; value: string; wide?: boolean }) {
  return (
    <div className={wide ? "col-span-2" : undefined}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="tabular truncate">{value}</dd>
    </div>
  );
}
