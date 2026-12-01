import { ArrowRight, ChartLineUp, CreditCard } from "@phosphor-icons/react";
import { useNavigate } from "react-router-dom";

import { usePersonas } from "../api/hooks";
import type { Persona } from "../api/types";
import { TopBar } from "../components/Shell";
import { ErrorState, Panel, Skeleton } from "../components/ui";
import { useSession } from "../lib/session";

const DESCRIPTION: Record<string, string> = {
  "c-100": "Frequent diner. $250 per purchase, confirms above $150.",
  "c-200": "Business traveller. Higher limits for flights and tech.",
  "c-300": "Strict budget. Groceries and subscriptions only.",
  analyst: "Monitors agent decisions, reviews cases, manages the model.",
};

export default function SignIn() {
  const { data, isLoading, error, refetch } = usePersonas();
  const { signIn } = useSession();
  const navigate = useNavigate();

  const choose = (p: Persona) => {
    signIn(p);
    navigate(p.role === "analyst" ? "/ops" : "/app");
  };

  const cardholders = data?.filter((p) => p.role === "cardholder") ?? [];
  const analyst = data?.find((p) => p.role === "analyst");

  return (
    <div className="min-h-[100dvh]">
      <TopBar />
      <main className="mx-auto grid max-w-5xl grid-cols-[minmax(0,1fr)] gap-10 px-4 py-12 sm:px-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)] md:py-20">
        <div className="flex flex-col gap-4">
          <h1 className="text-3xl font-semibold tracking-tight md:text-4xl">Let AI agents shop, without losing control.</h1>
          <p className="max-w-[46ch] text-muted">
            Every purchase an AI agent makes on a card is checked against the cardholder's rules and a fraud model before it goes
            through.
          </p>
          <p className="max-w-[46ch] text-sm text-muted">
            This is a demo. Choose who to sign in as. In production, sign-in would use the bank's identity provider.
          </p>
        </div>

        <div className="flex flex-col gap-6">
          {error ? (
            <Panel>
              <ErrorState error={error} onRetry={() => refetch()} />
            </Panel>
          ) : null}

          <div className="flex flex-col gap-2">
            <h2 className="flex items-center gap-2 text-sm font-medium text-muted">
              <CreditCard className="size-4" aria-hidden /> Cardholder app
            </h2>
            <Panel className="divide-y divide-border overflow-hidden">
              {isLoading
                ? [0, 1, 2].map((i) => <Skeleton key={i} className="m-4 h-10" />)
                : cardholders.map((p) => <PersonaRow key={p.id} persona={p} onChoose={choose} />)}
            </Panel>
          </div>

          <div className="flex flex-col gap-2">
            <h2 className="flex items-center gap-2 text-sm font-medium text-muted">
              <ChartLineUp className="size-4" aria-hidden /> Risk operations
            </h2>
            <Panel className="overflow-hidden">
              {isLoading ? <Skeleton className="m-4 h-10" /> : analyst ? <PersonaRow persona={analyst} onChoose={choose} /> : null}
            </Panel>
          </div>
        </div>
      </main>
    </div>
  );
}

function PersonaRow({ persona, onChoose }: { persona: Persona; onChoose: (p: Persona) => void }) {
  return (
    <button onClick={() => onChoose(persona)} className="group flex w-full items-center gap-4 px-4 py-3.5 text-left hover:bg-surface-2">
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-accent-soft font-semibold text-accent">
        {persona.name.charAt(0)}
      </span>
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="font-medium">{persona.name}</span>
        <span className="truncate text-sm text-muted">{DESCRIPTION[persona.id] ?? persona.role}</span>
      </span>
      <ArrowRight className="size-4 text-muted transition-transform group-hover:translate-x-0.5" aria-hidden />
    </button>
  );
}
