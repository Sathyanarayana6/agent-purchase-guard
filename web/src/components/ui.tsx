// Small owned UI kit. Tokens come from index.css; radius scale: 8px controls, 12px panels, full for pills.
import { CheckCircle, Prohibit, ShieldWarning, WarningCircle } from "@phosphor-icons/react";
import clsx from "clsx";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";

import { ApiError } from "../api/client";
import type { Outcome } from "../api/types";
import { OUTCOME_LABEL } from "../lib/format";

type Variant = "primary" | "secondary" | "ghost" | "danger";

export function Button({
  variant = "secondary",
  size = "md",
  loading,
  className,
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: "sm" | "md"; loading?: boolean }) {
  return (
    <button
      {...props}
      disabled={props.disabled || loading}
      aria-busy={loading || undefined}
      className={clsx(
        "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium transition-[background,transform,color] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-8 px-3 text-sm" : "h-10 px-4 text-sm",
        variant === "primary" && "bg-accent text-accent-fg hover:bg-accent-hover",
        variant === "secondary" && "border border-border-strong bg-surface text-fg hover:bg-surface-2",
        variant === "ghost" && "text-muted hover:bg-surface-2 hover:text-fg",
        variant === "danger" && "border border-decline/40 bg-surface text-decline hover:bg-decline-soft",
        className,
      )}
    >
      {loading ? <span className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent" /> : null}
      {children}
    </button>
  );
}

export function Panel({ className, children, as: As = "section" }: { className?: string; children: ReactNode; as?: "section" | "div" | "article" }) {
  return <As className={clsx("rounded-xl border border-border bg-surface shadow-panel", className)}>{children}</As>;
}

const OUTCOME_STYLE: Record<Outcome, string> = {
  APPROVE: "bg-approve-soft text-approve",
  STEP_UP: "bg-stepup-soft text-stepup",
  DECLINE: "bg-decline-soft text-decline",
};
const OUTCOME_ICON = { APPROVE: CheckCircle, STEP_UP: ShieldWarning, DECLINE: Prohibit };

/** Outcome shown with text and icon, never colour alone. */
export function OutcomeBadge({ outcome, label }: { outcome: Outcome; label?: string }) {
  const Icon = OUTCOME_ICON[outcome];
  return (
    <span className={clsx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium", OUTCOME_STYLE[outcome])}>
      <Icon weight="bold" className="size-3.5" aria-hidden />
      {label ?? OUTCOME_LABEL[outcome]}
    </span>
  );
}

export function Pill({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "accent" | Outcome }) {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium",
        tone === "neutral" && "bg-surface-2 text-muted",
        tone === "accent" && "bg-accent-soft text-accent",
        tone !== "neutral" && tone !== "accent" && OUTCOME_STYLE[tone],
      )}
    >
      {children}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={clsx("animate-pulse rounded-lg bg-surface-2", className)} aria-hidden />;
}

export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-2 px-5 py-8">
      <p className="font-medium">{title}</p>
      {body ? <p className="max-w-[52ch] text-sm text-muted">{body}</p> : null}
      {action}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const message = error instanceof ApiError ? error.message : "Something went wrong loading this.";
  return (
    <div role="alert" className="flex items-start gap-3 px-5 py-6">
      <WarningCircle className="mt-0.5 size-5 shrink-0 text-decline" aria-hidden />
      <div className="flex flex-col items-start gap-2">
        <p className="text-sm">{message}</p>
        {onRetry ? (
          <Button size="sm" onClick={onRetry}>
            Try again
          </Button>
        ) : null}
      </div>
    </div>
  );
}

export function Switch({
  checked,
  onChange,
  label,
  disabled,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={clsx(
        "relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors disabled:opacity-50",
        checked ? "bg-accent" : "bg-border-strong",
      )}
    >
      <span
        className={clsx(
          "inline-block size-5 rounded-full bg-white shadow transition-transform",
          checked ? "translate-x-[22px]" : "translate-x-0.5",
        )}
      />
    </button>
  );
}

export function Field({ label, help, error, children, htmlFor }: { label: string; help?: string; error?: string; children: ReactNode; htmlFor: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="text-sm font-medium">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${htmlFor}-error`} className="text-sm text-decline">
          {error}
        </p>
      ) : help ? (
        <p id={`${htmlFor}-help`} className="text-sm text-muted">
          {help}
        </p>
      ) : null}
    </div>
  );
}

export function Input({ className, invalid, ...props }: InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }) {
  return (
    <input
      {...props}
      aria-invalid={invalid || undefined}
      className={clsx(
        "h-10 rounded-lg border bg-surface px-3 text-sm text-fg placeholder:text-muted",
        invalid ? "border-decline" : "border-border-strong",
        className,
      )}
    />
  );
}

export function Select({ className, ...props }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...props}
      className={clsx("h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-fg", className)}
    />
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: Outcome }) {
  return (
    <div className="flex flex-col gap-1 px-4 py-3">
      <span className="text-xs text-muted">{label}</span>
      <span
        className={clsx(
          "tabular text-2xl font-medium tracking-tight",
          tone === "APPROVE" && "text-approve",
          tone === "STEP_UP" && "text-stepup",
          tone === "DECLINE" && "text-decline",
        )}
      >
        {value}
      </span>
      {hint ? <span className="text-xs text-muted">{hint}</span> : null}
    </div>
  );
}

export function PageSkeleton() {
  return (
    <div className="flex flex-col gap-4" aria-busy aria-label="Loading">
      <Skeleton className="h-8 w-56" />
      <Skeleton className="h-24" />
      <Skeleton className="h-64" />
    </div>
  );
}
