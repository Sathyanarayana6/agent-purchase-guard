import { ArrowCounterClockwise, Check } from "@phosphor-icons/react";
import clsx from "clsx";
import { useEffect, useState, type FormEvent } from "react";

import { useHome, useSaveRules } from "../../api/hooks";
import { CATEGORIES, type Rules } from "../../api/types";
import { useToast } from "../../components/Toast";
import { Button, ErrorState, Field, Input, Panel, Skeleton } from "../../components/ui";
import { formatCategory } from "../../lib/format";
import { useSession } from "../../lib/session";

const HIGH_RISK = new Set(["gift_cards", "crypto"]);

type Draft = Record<"max_per_purchase" | "max_per_day" | "confirm_above", string> & { allowed_categories: string[] };

const toDraft = (r: Rules): Draft => ({
  max_per_purchase: String(r.max_per_purchase),
  max_per_day: String(r.max_per_day),
  confirm_above: String(r.confirm_above),
  allowed_categories: [...r.allowed_categories],
});

export function validate(d: Draft): Partial<Record<keyof Draft, string>> {
  const errors: Partial<Record<keyof Draft, string>> = {};
  const n = (s: string) => Number(s);
  for (const k of ["max_per_purchase", "max_per_day", "confirm_above"] as const) {
    if (d[k].trim() === "" || Number.isNaN(n(d[k]))) errors[k] = "Enter an amount in dollars.";
    else if (n(d[k]) < 0) errors[k] = "Amount can't be negative.";
    else if (n(d[k]) > 100000) errors[k] = "Maximum is $100,000.";
  }
  if (!errors.max_per_purchase && n(d.max_per_purchase) <= 0) errors.max_per_purchase = "Must be more than $0.";
  if (!errors.max_per_purchase && !errors.max_per_day && n(d.max_per_purchase) > n(d.max_per_day))
    errors.max_per_purchase = "Can't be more than your daily limit.";
  if (d.allowed_categories.length === 0) errors.allowed_categories = "Allow at least one category, or pause the agent on Home.";
  return errors;
}

export default function Controls() {
  const { persona } = useSession();
  const id = persona!.id;
  const { data, isLoading, error, refetch } = useHome(id);
  const save = useSaveRules(id);
  const toast = useToast();
  const [draft, setDraft] = useState<Draft | null>(null);
  const [touched, setTouched] = useState(false);

  useEffect(() => {
    if (data && !draft) setDraft(toDraft(data.rules));
  }, [data, draft]);

  if (isLoading || !draft) return error ? <Panel><ErrorState error={error} onRetry={() => refetch()} /></Panel> : <Skeleton className="h-96" />;

  const errors = touched ? validate(draft) : {};
  const dirty = data && JSON.stringify(toDraft(data.rules)) !== JSON.stringify(draft);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (Object.keys(validate(draft)).length) return;
    save.mutate(
      {
        max_per_purchase: Number(draft.max_per_purchase),
        max_per_day: Number(draft.max_per_day),
        confirm_above: Number(draft.confirm_above),
        allowed_categories: draft.allowed_categories,
      },
      {
        onSuccess: (view) => {
          setDraft(toDraft(view.rules));
          setTouched(false);
          toast("ok", "Saved. Your agent uses these limits from its next purchase.");
        },
        onError: (err) => toast("error", err.message),
      },
    );
  };

  const set = (k: keyof Draft, v: string) => setDraft({ ...draft, [k]: v });
  const toggleCategory = (c: string) =>
    setDraft({
      ...draft,
      allowed_categories: draft.allowed_categories.includes(c)
        ? draft.allowed_categories.filter((x) => x !== c)
        : [...draft.allowed_categories, c],
    });

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Agent controls</h1>
        <p className="text-muted">Limits for what your agent can buy on your card. The payment guard enforces them on every purchase.</p>
      </header>

      <Panel className="grid gap-5 p-4 sm:grid-cols-2 sm:p-5">
        <Field htmlFor="per" label="Limit per purchase" help="The agent can't spend more than this at once." error={errors.max_per_purchase}>
          <MoneyInput id="per" value={draft.max_per_purchase} onChange={(v) => set("max_per_purchase", v)} invalid={!!errors.max_per_purchase} />
        </Field>
        <Field htmlFor="day" label="Daily limit" help="Total the agent can spend in a day." error={errors.max_per_day}>
          <MoneyInput id="day" value={draft.max_per_day} onChange={(v) => set("max_per_day", v)} invalid={!!errors.max_per_day} />
        </Field>
        <Field
          htmlFor="confirm"
          label="Ask me before purchases over"
          help="Above this, you approve each purchase on Home first."
          error={errors.confirm_above}
        >
          <MoneyInput id="confirm" value={draft.confirm_above} onChange={(v) => set("confirm_above", v)} invalid={!!errors.confirm_above} />
        </Field>
      </Panel>

      <Panel className="p-4 sm:p-5">
        <fieldset className="flex flex-col gap-3" aria-describedby={errors.allowed_categories ? "cat-error" : undefined}>
          <legend className="text-sm font-medium">What your agent can buy</legend>
          <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {CATEGORIES.map((c) => {
              const on = draft.allowed_categories.includes(c);
              return (
                <label
                  key={c}
                  className={clsx(
                    "flex cursor-pointer items-center gap-3 rounded-lg border px-3 py-2.5 text-sm",
                    on ? "border-accent bg-accent-soft/60" : "border-border hover:bg-surface-2",
                  )}
                >
                  <input type="checkbox" checked={on} onChange={() => toggleCategory(c)} className="size-4 accent-[var(--accent)]" />
                  <span className="flex-1">{formatCategory(c)}</span>
                  {HIGH_RISK.has(c) ? <span className="text-xs text-stepup">Higher fraud risk</span> : null}
                </label>
              );
            })}
          </div>
          {errors.allowed_categories ? (
            <p id="cat-error" className="text-sm text-decline">
              {errors.allowed_categories}
            </p>
          ) : null}
        </fieldset>
      </Panel>

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" variant="primary" loading={save.isPending} disabled={!dirty}>
          <Check weight="bold" className="size-4" /> Save changes
        </Button>
        <Button
          type="button"
          variant="ghost"
          onClick={() => {
            setDraft(toDraft(data!.default_rules));
            setTouched(true);
          }}
        >
          <ArrowCounterClockwise className="size-4" /> Bank defaults
        </Button>
        {dirty ? <span className="text-sm text-muted">Unsaved changes</span> : null}
      </div>
    </form>
  );
}

function MoneyInput({ id, value, onChange, invalid }: { id: string; value: string; onChange: (v: string) => void; invalid: boolean }) {
  return (
    <div className="relative">
      <span className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-sm text-muted">$</span>
      <Input
        id={id}
        inputMode="decimal"
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/[^\d.]/g, ""))}
        invalid={invalid}
        aria-describedby={`${id}-${invalid ? "error" : "help"}`}
        className="tabular w-full pl-7"
      />
    </div>
  );
}
