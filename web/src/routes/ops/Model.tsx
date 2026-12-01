import { CheckCircle, WarningCircle, XCircle } from "@phosphor-icons/react";
import clsx from "clsx";

import { useModel } from "../../api/hooks";
import type { ModelInfo } from "../../api/types";
import { EmptyState, ErrorState, Panel, Pill, Skeleton, Stat } from "../../components/ui";

// Same gate as ml/evaluate.py.
const GATE: Record<string, number> = { roc_auc: 0.85, recall_at_1pct_fpr: 0.2, fraud_caught_at_step_up: 0.35 };
const METRIC_LABEL: Record<string, string> = {
  roc_auc: "ROC-AUC",
  pr_auc: "PR-AUC",
  recall_at_1pct_fpr: "Fraud caught at 1% false alarms",
  fraud_caught_at_step_up: "Fraud stopped (step-up or decline)",
  step_up_or_decline_rate: "Purchases flagged",
  decline_precision: "Declines that were fraud",
};

export default function Model() {
  const { data, isLoading, error, refetch } = useModel();
  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Fraud model</h1>
        <p className="text-sm text-muted">Versions in the MLflow registry, the evaluation gate, and drift in live traffic.</p>
      </header>
      {error ? (
        <Panel>
          <ErrorState error={error} onRetry={() => refetch()} />
        </Panel>
      ) : isLoading || !data ? (
        <Skeleton className="h-96" />
      ) : (
        <>
          <Production data={data} />
          <div className="grid gap-6 xl:grid-cols-2">
            <Versions data={data} />
            <Drift data={data} />
          </div>
        </>
      )}
    </div>
  );
}

function Production({ data }: { data: ModelInfo }) {
  const prod = data.versions.find((v) => v.production);
  const online = data.scorer.status === "ok";
  return (
    <Panel className="grid grid-cols-2 sm:grid-cols-4 sm:divide-x sm:divide-border">
      <Stat label="Production version" value={prod ? `v${prod.version}` : "none"} hint="fraud-scorer@production" />
      <Stat label="Scorer" value={online ? "Online" : "Offline"} hint={online ? `serving v${data.scorer.version}` : "guard is in rules-only mode"} tone={online ? "APPROVE" : "DECLINE"} />
      <Stat label="ROC-AUC" value={prod?.metrics.roc_auc?.toFixed(3) ?? "n/a"} hint="held-out 40,000 purchases" />
      <Stat
        label="Drift"
        value={data.drift ? (data.drift.retrain_recommended ? "Retrain" : "Stable") : "No report"}
        hint={data.drift ? `${data.drift.drifted_features.length} of ${data.drift.features.length} features shifted` : "run ml.drift_report"}
        tone={data.drift?.retrain_recommended ? "STEP_UP" : undefined}
      />
    </Panel>
  );
}

function Versions({ data }: { data: ModelInfo }) {
  if (data.versions.length === 0) return <Panel><EmptyState title="No model versions" body="Train one with python -m ml.train." /></Panel>;
  return (
    <Panel className="overflow-hidden">
      <h2 className="border-b border-border px-4 py-3 text-sm font-medium">Versions and evaluation gate</h2>
      <ul className="divide-y divide-border">
        {data.versions.map((v) => (
          <li key={v.version} className="flex flex-col gap-3 px-4 py-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">Version {v.version}</span>
              {v.production ? <Pill tone="accent">Production</Pill> : null}
              <Pill tone={v.gate === "passed" ? "APPROVE" : v.gate === "failed" ? "DECLINE" : "neutral"}>Gate {v.gate}</Pill>
              <span className="text-xs text-muted">{new Date(v.created).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}</span>
            </div>
            {Object.keys(v.metrics).length ? (
              <dl className="grid grid-cols-1 gap-x-6 gap-y-1.5 text-sm sm:grid-cols-2">
                {Object.entries(v.metrics).map(([k, value]) => {
                  const min = GATE[k];
                  const pass = min === undefined ? null : value >= min;
                  return (
                    <div key={k} className="flex items-center justify-between gap-3">
                      <dt className="text-muted">{METRIC_LABEL[k] ?? k}</dt>
                      <dd className={clsx("tabular flex items-center gap-1", pass === false && "text-decline")}>
                        {value.toFixed(3)}
                        {pass === null ? null : pass ? (
                          <CheckCircle className="size-4 text-approve" aria-label={`passes minimum ${min}`} />
                        ) : (
                          <XCircle className="size-4" aria-label={`below minimum ${min}`} />
                        )}
                      </dd>
                    </div>
                  );
                })}
              </dl>
            ) : (
              <p className="text-sm text-muted">Not evaluated.</p>
            )}
          </li>
        ))}
      </ul>
    </Panel>
  );
}

function Drift({ data }: { data: ModelInfo }) {
  const drift = data.drift;
  if (!drift) return <Panel><EmptyState title="No drift report" body="Run python -m ml.drift_report to compare live traffic with training data." /></Panel>;
  const max = Math.max(0.5, ...drift.features.map((f) => f.psi));
  return (
    <Panel className="overflow-hidden">
      <div className="flex items-center justify-between border-b border-border px-4 py-3">
        <h2 className="text-sm font-medium">Feature drift (PSI)</h2>
        {drift.retrain_recommended ? (
          <span className="flex items-center gap-1 text-xs font-medium text-stepup">
            <WarningCircle weight="fill" className="size-4" aria-hidden /> Retrain recommended
          </span>
        ) : (
          <span className="text-xs text-muted">Stable</span>
        )}
      </div>
      <ul className="flex flex-col gap-2.5 px-4 py-4">
        {drift.features.map((f) => (
          <li key={f.feature} className="grid grid-cols-[9rem_1fr_3.5rem] items-center gap-3 text-sm">
            <span className={clsx("truncate", f.drift ? "font-medium" : "text-muted")}>{f.feature}</span>
            <span className="relative h-2 rounded-full" aria-hidden>
              <span
                className={clsx("absolute inset-y-0 left-0 rounded-full", f.drift ? "bg-stepup" : "bg-accent/60")}
                style={{ width: `${Math.max(2, (f.psi / max) * 100)}%` }}
              />
              <span className="absolute inset-y-[-3px] w-px bg-border-strong" style={{ left: `${(0.25 / max) * 100}%` }} />
            </span>
            <span className={clsx("tabular text-right", f.drift && "text-stepup")}>{f.psi.toFixed(2)}</span>
          </li>
        ))}
      </ul>
      <p className="border-t border-border px-4 py-3 text-xs text-muted">
        Line at 0.25 = significant shift. Two or more shifted features trigger a retrain recommendation.
      </p>
    </Panel>
  );
}
