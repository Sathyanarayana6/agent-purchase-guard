import {
  ArrowUp,
  CheckCircle,
  CircleNotch,
  MagnifyingGlass,
  ShoppingCart,
  Stop,
  Wallet,
  WarningCircle,
} from "@phosphor-icons/react";
import { useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { motion, useReducedMotion } from "motion/react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";

import { ApiError, streamEvents } from "../../api/client";
import { keys } from "../../api/hooks";
import type { AgentPurchase, AgentStep } from "../../api/types";
import { Button, OutcomeBadge, Panel } from "../../components/ui";
import { formatMoney } from "../../lib/format";
import { useSession } from "../../lib/session";

interface Turn {
  id: number;
  role: "user" | "assistant";
  text: string;
  steps: AgentStep[];
  purchases: AgentPurchase[];
  status: "streaming" | "done" | "error";
}

const SUGGESTIONS = [
  "Book dinner for 2 at an Italian place tonight, under $100",
  "Order my weekly grocery box",
  "Book the omakase for 2 at Sakura Sushi",
  "Find me a good deal on gift cards",
];

/** Chat history lives in sessionStorage so it survives tab switches but not a closed browser. */
function useTurns(personaId: string) {
  const key = `apg-chat-${personaId}`;
  const [turns, setTurns] = useState<Turn[]>(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(key) ?? "[]") as Turn[];
      return saved.map((t) => (t.status === "streaming" ? { ...t, status: "error", text: t.text || "Interrupted." } : t));
    } catch {
      return [];
    }
  });
  useEffect(() => {
    try {
      sessionStorage.setItem(key, JSON.stringify(turns));
    } catch {
      /* storage blocked */
    }
  }, [key, turns]);
  return [turns, setTurns] as const;
}

export default function Ask() {
  const { persona } = useSession();
  const id = persona!.id;
  const qc = useQueryClient();
  const [turns, setTurns] = useTurns(id);
  const [input, setInput] = useState("");
  const abort = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const busy = turns.some((t) => t.status === "streaming");

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns]);
  useEffect(() => () => abort.current?.abort(), []);

  const update = (turnId: number, fn: (t: Turn) => Turn) => setTurns((all) => all.map((t) => (t.id === turnId ? fn(t) : t)));

  async function send(message: string) {
    const text = message.trim();
    if (!text || busy) return;
    const history = turns
      .filter((t) => t.status === "done" && t.text)
      .slice(-10)
      .map((t) => ({ role: t.role, text: t.text }));
    const now = Date.now();
    const reply: Turn = { id: now + 1, role: "assistant", text: "", steps: [], purchases: [], status: "streaming" };
    setTurns((all) => [...all, { id: now, role: "user", text, steps: [], purchases: [], status: "done" }, reply]);
    setInput("");

    const controller = new AbortController();
    abort.current = controller;
    try {
      await streamEvents(
        `/api/cardholder/${id}/agent/chat`,
        { method: "POST", body: JSON.stringify({ message: text, history }), signal: controller.signal },
        (event, data) => {
          if (event === "step") {
            const step = data as AgentStep;
            update(reply.id, (t) => ({
              ...t,
              steps: step.type === "text" ? t.steps : [...t.steps, step],
              purchases: step.type === "decision" ? [...t.purchases, step.purchase] : t.purchases,
            }));
          } else if (event === "done") {
            update(reply.id, (t) => ({ ...t, text: (data as { final_text: string }).final_text, status: "done" }));
          } else if (event === "error") {
            update(reply.id, (t) => ({ ...t, text: (data as { message: string }).message, status: "error" }));
          }
        },
      );
    } catch (e) {
      const msg = controller.signal.aborted ? "Stopped." : e instanceof ApiError ? e.message : "The connection dropped.";
      update(reply.id, (t) => ({ ...t, text: t.text || msg, status: t.status === "streaming" ? "error" : t.status }));
    } finally {
      qc.invalidateQueries({ queryKey: keys.home(id) });
      qc.invalidateQueries({ queryKey: ["activity", id] });
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    send(input);
  };

  return (
    <div className="flex min-h-[calc(100dvh-14rem)] flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Ask your agent</h1>
        <p className="text-muted">It shops within your limits. Anything risky comes back to you first.</p>
      </header>

      <div className="flex flex-1 flex-col gap-5" aria-live="polite">
        {turns.length === 0 ? (
          <div className="flex flex-col gap-3">
            <p className="text-sm text-muted">Try one of these:</p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  className="rounded-full border border-border-strong bg-surface px-3.5 py-2 text-left text-sm hover:border-accent hover:text-accent"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          turns.map((t) => (t.role === "user" ? <UserBubble key={t.id} text={t.text} /> : <AgentTurn key={t.id} turn={t} />))
        )}
        <div ref={bottom} />
      </div>

      <form onSubmit={submit} className="sticky bottom-20 md:bottom-4">
        <label htmlFor="ask" className="sr-only">
          Message your agent
        </label>
        <div className="flex items-end gap-2 rounded-xl border border-border-strong bg-surface p-2 shadow-panel focus-within:border-accent">
          <textarea
            id="ask"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            rows={1}
            maxLength={1000}
            placeholder="What should your agent buy?"
            className="max-h-40 min-h-10 flex-1 resize-none bg-transparent px-2 py-2 text-sm outline-none placeholder:text-muted"
          />
          {busy ? (
            <Button type="button" onClick={() => abort.current?.abort()} aria-label="Stop the agent">
              <Stop weight="fill" className="size-4" /> Stop
            </Button>
          ) : (
            <Button type="submit" variant="primary" disabled={!input.trim()} aria-label="Send">
              <ArrowUp weight="bold" className="size-4" />
            </Button>
          )}
        </div>
      </form>
    </div>
  );
}

function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[85%] rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-sm text-accent-fg">{text}</p>
    </div>
  );
}

function AgentTurn({ turn }: { turn: Turn }) {
  return (
    <div className="flex flex-col gap-3">
      {turn.steps.length > 0 ? <StepList steps={turn.steps} streaming={turn.status === "streaming"} /> : null}
      {turn.status === "streaming" && turn.steps.length === 0 ? (
        <p className="flex items-center gap-2 text-sm text-muted">
          <CircleNotch className="size-4 animate-spin" aria-hidden /> Starting your agent
        </p>
      ) : null}
      {turn.purchases.map((p) => (
        <PurchaseResult key={p.decision_id} purchase={p} />
      ))}
      {turn.text ? (
        <Panel className={clsx("px-4 py-3 text-sm leading-relaxed", turn.status === "error" && "border-decline/40")}>
          {turn.status === "error" ? (
            <p className="flex items-start gap-2 text-decline">
              <WarningCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              {turn.text}
            </p>
          ) : (
            <AgentText text={turn.text} />
          )}
        </Panel>
      ) : null}
    </div>
  );
}

const STEP_LABEL: Record<string, { icon: typeof Wallet; label: string }> = {
  get_budget: { icon: Wallet, label: "Checked your limits" },
  search_merchants: { icon: MagnifyingGlass, label: "Searched merchants" },
  purchase: { icon: ShoppingCart, label: "Sent purchase to the payment guard" },
};

function StepList({ steps, streaming }: { steps: AgentStep[]; streaming: boolean }) {
  const reduce = useReducedMotion();
  const results = steps.filter((s): s is Extract<AgentStep, { type: "tool_result" }> => s.type === "tool_result");
  const calls = steps.filter((s): s is Extract<AgentStep, { type: "tool_call" }> => s.type === "tool_call");
  return (
    <ol className="flex flex-col gap-1.5 border-l-2 border-border pl-4" aria-label="Agent steps">
      {calls.map((c, i) => {
        const meta = STEP_LABEL[c.name] ?? { icon: CheckCircle, label: c.name };
        const result = results[i];
        const running = !result && streaming;
        return (
          <motion.li
            key={i}
            initial={reduce ? false : { opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0 }}
            className="flex items-center gap-2 text-sm text-muted"
          >
            {running ? (
              <CircleNotch className="size-4 animate-spin" aria-hidden />
            ) : (
              <meta.icon className={clsx("size-4", result?.is_error && "text-decline")} aria-hidden />
            )}
            <span>{meta.label}</span>
            {result?.summary && c.name !== "purchase" ? <span className="text-xs">({result.summary})</span> : null}
          </motion.li>
        );
      })}
    </ol>
  );
}

function PurchaseResult({ purchase: p }: { purchase: AgentPurchase }) {
  return (
    <Panel className="flex flex-wrap items-center gap-3 px-4 py-3">
      <div className="flex min-w-0 flex-1 flex-col">
        <span className="font-medium">{p.item}</span>
        <span className="text-sm text-muted">{p.merchant}</span>
      </div>
      <span className="tabular">{formatMoney(p.amount)}</span>
      <OutcomeBadge outcome={p.outcome} />
      {p.outcome === "STEP_UP" ? (
        <Link to="/app" className="w-full text-sm font-medium text-accent hover:underline sm:w-auto">
          Review on Home
        </Link>
      ) : null}
    </Panel>
  );
}

const BULLET = /^\s*([-*]|\d+\.)\s/;

/** Minimal formatting for the agent's reply: paragraphs, bullet lists, **bold**. Rendered as text, no HTML injection. */
export function AgentText({ text }: { text: string }) {
  // Group consecutive lines into paragraphs and lists, so "Why:\n- a\n- b" becomes a line plus a list.
  const groups: { list: boolean; lines: string[] }[] = [];
  for (const line of text.split("\n")) {
    if (!line.trim()) {
      groups.push({ list: false, lines: [] });
      continue;
    }
    const list = BULLET.test(line);
    const last = groups[groups.length - 1];
    if (last && last.list === list && last.lines.length) last.lines.push(line);
    else groups.push({ list, lines: [line] });
  }
  return (
    <div className="flex flex-col gap-2">
      {groups
        .filter((g) => g.lines.length)
        .map((g, i) =>
          g.list ? (
            <ul key={i} className="list-disc space-y-1 pl-5">
              {g.lines.map((l, j) => (
                <li key={j}>{bold(l.replace(BULLET, ""))}</li>
              ))}
            </ul>
          ) : (
            <p key={i}>{bold(g.lines.join(" "))}</p>
          ),
        )}
    </div>
  );
}

function bold(s: string) {
  return s.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong> : part,
  );
}
