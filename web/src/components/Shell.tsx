import { Moon, ShieldCheck, SignOut, Sun } from "@phosphor-icons/react";
import clsx from "clsx";
import type { ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useHealth } from "../api/hooks";
import { useSession, useTheme } from "../lib/session";

export function Brand({ compact }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2 rounded-md">
      <span className="grid size-8 place-items-center rounded-lg bg-accent text-accent-fg">
        <ShieldCheck weight="fill" className="size-5" aria-hidden />
      </span>
      <span className="flex flex-col leading-tight">
        <span className="text-sm font-semibold">Agent Purchase Guard</span>
        {compact ? null : <span className="text-xs text-muted">Demo Bank</span>}
      </span>
    </Link>
  );
}

export function ThemeToggle() {
  const { dark, toggle } = useTheme();
  return (
    <button
      onClick={toggle}
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}
      className="grid size-9 place-items-center rounded-lg text-muted hover:bg-surface-2 hover:text-fg"
    >
      {dark ? <Sun className="size-5" /> : <Moon className="size-5" />}
    </button>
  );
}

export function SystemStatus() {
  const { data, isError } = useHealth();
  const scorerOk = data?.scorer?.status === "ok";
  const guardOk = data && data.status !== "guard_unavailable";
  const label = isError || !guardOk ? "Guard offline" : scorerOk ? `Model v${data.scorer.version}` : "Rules-only mode";
  return (
    <span
      className={clsx(
        "hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium sm:inline-flex",
        isError || !guardOk ? "bg-decline-soft text-decline" : scorerOk ? "bg-surface-2 text-muted" : "bg-stepup-soft text-stepup",
      )}
      title="Payment guard and fraud model status"
    >
      <span
        aria-hidden
        className={clsx("size-1.5 rounded-full", isError || !guardOk ? "bg-decline" : scorerOk ? "bg-approve" : "bg-stepup")}
      />
      {label}
    </span>
  );
}

export function TopBar({ children }: { children?: ReactNode }) {
  const { persona, signOut } = useSession();
  const navigate = useNavigate();
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-surface/90 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1400px] items-center gap-4 px-4 sm:px-6">
        <Brand />
        <div className="flex-1">{children}</div>
        <SystemStatus />
        <ThemeToggle />
        {persona ? (
          <button
            onClick={() => {
              signOut();
              navigate("/");
            }}
            className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-muted hover:bg-surface-2 hover:text-fg"
            title="Switch persona"
          >
            <span className="grid size-7 place-items-center rounded-full bg-accent-soft text-xs font-semibold text-accent">
              {persona.name.charAt(0)}
            </span>
            <span className="hidden md:inline">{persona.name.split(" (")[0]}</span>
            <SignOut className="size-4" aria-hidden />
            <span className="sr-only">Sign out</span>
          </button>
        ) : null}
      </div>
    </header>
  );
}
