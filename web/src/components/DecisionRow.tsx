import { useState } from "react";

import type { Decision } from "../api/types";
import { formatCategory, formatMoney, timeAgo } from "../lib/format";
import { Explanation } from "./Explanation";
import { OutcomeBadge } from "./ui";

/** One agent purchase in the cardholder app. Expands to show why it was stopped. */
export function DecisionRow({ decision: d }: { decision: Decision }) {
  const [open, setOpen] = useState(false);
  const canExpand = d.outcome !== "APPROVE";
  const status =
    d.outcome === "STEP_UP" && d.cardholder_response === "CONFIRMED"
      ? "You approved"
      : d.outcome === "STEP_UP" && d.cardholder_response === "REJECTED"
        ? "You declined"
        : undefined;

  return (
    <div>
      <button
        onClick={() => canExpand && setOpen((o) => !o)}
        aria-expanded={canExpand ? open : undefined}
        disabled={!canExpand}
        className="flex w-full items-center gap-3 px-4 py-3.5 text-left enabled:hover:bg-surface-2 sm:px-5"
      >
        <div className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="truncate font-medium">{d.merchant_name}</span>
          <span className="text-sm text-muted">
            {formatCategory(d.category)} · {timeAgo(d.created_at)}
          </span>
        </div>
        <div className="flex flex-col items-end gap-1">
          <span className="tabular">{formatMoney(d.amount)}</span>
          <OutcomeBadge outcome={d.outcome} label={status} />
        </div>
      </button>
      {open ? (
        <div className="border-t border-border bg-surface-2/60 px-4 py-3 sm:px-5">
          <Explanation decision={d} />
        </div>
      ) : null}
    </div>
  );
}
