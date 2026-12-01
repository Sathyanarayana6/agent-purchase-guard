import { ShieldWarning } from "@phosphor-icons/react";
import { motion, useReducedMotion } from "motion/react";

import { useApprove } from "../api/hooks";
import type { Decision } from "../api/types";
import { formatCategory, formatMoney, timeAgo } from "../lib/format";
import { useToast } from "./Toast";
import { Button, Panel } from "./ui";
import { Explanation } from "./Explanation";

/** A purchase the agent made that is waiting for the cardholder. Nothing is charged until they approve. */
export function ApprovalCard({ decision, cardholderId }: { decision: Decision; cardholderId: string }) {
  const approve = useApprove(cardholderId);
  const toast = useToast();
  const reduce = useReducedMotion();

  const answer = (yes: boolean) =>
    approve.mutate(
      { id: decision.id, approve: yes },
      {
        onSuccess: () =>
          toast("ok", yes ? `Approved ${decision.merchant_name}, ${formatMoney(decision.amount)}.` : `Declined ${decision.merchant_name}.`),
        onError: (e) => toast("error", e.message),
      },
    );

  return (
    <motion.div
      layout={!reduce}
      initial={reduce ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      exit={reduce ? { opacity: 0 } : { opacity: 0, x: -24 }}
      transition={{ type: "spring", stiffness: 260, damping: 28 }}
    >
      <Panel as="article" className="overflow-hidden border-stepup/30">
        <div className="flex items-start gap-3 p-4 sm:p-5">
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-stepup-soft text-stepup">
            <ShieldWarning weight="fill" className="size-5" aria-hidden />
          </span>
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3">
              <h3 className="font-medium">{decision.merchant_name}</h3>
              <span className="tabular text-lg font-medium">{formatMoney(decision.amount)}</span>
            </div>
            <p className="text-sm text-muted">
              {formatCategory(decision.category)} · your agent asked {timeAgo(decision.created_at)}
            </p>
          </div>
        </div>
        <div className="border-t border-border bg-surface-2/60 px-4 py-3 sm:px-5">
          <Explanation decision={decision} />
        </div>
        <div className="flex gap-2 border-t border-border p-3 sm:px-5">
          <Button variant="primary" className="flex-1 sm:flex-none" loading={approve.isPending && approve.variables?.approve} onClick={() => answer(true)}>
            Approve
          </Button>
          <Button className="flex-1 sm:flex-none" disabled={approve.isPending} onClick={() => answer(false)}>
            Decline
          </Button>
        </div>
      </Panel>
    </motion.div>
  );
}
