import { Brain, ChartBar, ListMagnifyingGlass, Robot, Tray } from "@phosphor-icons/react";
import clsx from "clsx";
import { Suspense } from "react";
import { Navigate, NavLink, Outlet } from "react-router-dom";

import { useQueue } from "../../api/hooks";
import { TopBar } from "../../components/Shell";
import { PageSkeleton } from "../../components/ui";
import { useSession } from "../../lib/session";

const NAV = [
  { to: "/ops", label: "Overview", icon: ChartBar, end: true },
  { to: "/ops/decisions", label: "Decisions", icon: ListMagnifyingGlass },
  { to: "/ops/queue", label: "Review queue", icon: Tray, badge: true },
  { to: "/ops/model", label: "Model", icon: Brain },
  { to: "/ops/agents", label: "Agents", icon: Robot },
];

/** Risk ops console: desktop-first, dense. Side nav on large screens, scrollable tab row on small ones. */
export default function OpsLayout() {
  const { persona } = useSession();
  if (!persona) return <Navigate to="/" replace />;
  if (persona.role !== "analyst") return <Navigate to="/app" replace />;
  return <OpsFrame />;
}

function OpsFrame() {
  const { data: queue } = useQueue();
  const open = queue ? queue.suspicious_declines.length : 0;

  return (
    <div className="min-h-[100dvh]">
      <TopBar />
      <div className="mx-auto flex max-w-[1400px] flex-col lg:flex-row">
        <nav
          aria-label="Console"
          className="flex gap-1 overflow-x-auto border-b border-border px-4 py-2 lg:sticky lg:top-16 lg:h-[calc(100dvh-4rem)] lg:w-56 lg:shrink-0 lg:flex-col lg:border-r lg:border-b-0 lg:px-3 lg:py-5"
        >
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              className={({ isActive }) =>
                clsx(
                  "flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium",
                  isActive ? "bg-accent-soft text-accent" : "text-muted hover:bg-surface-2 hover:text-fg",
                )
              }
            >
              <n.icon className="size-5" aria-hidden />
              <span className="flex-1">{n.label}</span>
              {n.badge && open > 0 ? (
                <span className="tabular rounded-full bg-decline-soft px-1.5 text-xs text-decline" aria-label={`${open} open cases`}>
                  {open}
                </span>
              ) : null}
            </NavLink>
          ))}
        </nav>
        <main className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Suspense fallback={<PageSkeleton />}>
            <Outlet />
          </Suspense>
        </main>
      </div>
    </div>
  );
}
