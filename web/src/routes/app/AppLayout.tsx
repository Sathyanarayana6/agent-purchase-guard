import { ChatCircleDots, House, ListBullets, SlidersHorizontal } from "@phosphor-icons/react";
import clsx from "clsx";
import { Suspense } from "react";
import { Navigate, NavLink, Outlet } from "react-router-dom";

import { TopBar } from "../../components/Shell";
import { PageSkeleton } from "../../components/ui";
import { useSession } from "../../lib/session";

const TABS = [
  { to: "/app", label: "Home", icon: House, end: true },
  { to: "/app/ask", label: "Ask agent", icon: ChatCircleDots },
  { to: "/app/activity", label: "Activity", icon: ListBullets },
  { to: "/app/controls", label: "Controls", icon: SlidersHorizontal },
];

/** Cardholder app: mobile-first. Bottom tab bar on phones, top tabs from md up. */
export default function AppLayout() {
  const { persona } = useSession();
  if (!persona) return <Navigate to="/" replace />;
  if (persona.role !== "cardholder") return <Navigate to="/ops" replace />;

  return (
    <div className="min-h-[100dvh] pb-20 md:pb-0">
      <TopBar>
        <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
          {TABS.map((t) => (
            <NavLink
              key={t.to}
              to={t.to}
              end={t.end}
              className={({ isActive }) =>
                clsx(
                  "rounded-lg px-3 py-2 text-sm font-medium",
                  isActive ? "bg-accent-soft text-accent" : "text-muted hover:bg-surface-2 hover:text-fg",
                )
              }
            >
              {t.label}
            </NavLink>
          ))}
        </nav>
      </TopBar>
      <main className="mx-auto max-w-3xl px-4 py-6 sm:px-6 md:py-10">
        <Suspense fallback={<PageSkeleton />}>
          <Outlet />
        </Suspense>
      </main>
      <nav
        aria-label="Main"
        className="fixed inset-x-0 bottom-0 z-30 grid grid-cols-4 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden"
      >
        {TABS.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            end={t.end}
            className={({ isActive }) =>
              clsx("flex flex-col items-center gap-1 py-2.5 text-xs font-medium", isActive ? "text-accent" : "text-muted")
            }
          >
            {({ isActive }) => (
              <>
                <t.icon weight={isActive ? "fill" : "regular"} className="size-6" aria-hidden />
                {t.label}
              </>
            )}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
