import type { Decision } from "../api/types";
import { Skeleton } from "./ui";

/**
 * The investigator's explanation ("Why:" / "Recommended action:" / "Sources:").
 * It is written in the background after the decision, so it may not exist yet.
 */
export function Explanation({ decision, showSources = false }: { decision: Pick<Decision, "explanation" | "reasons" | "outcome">; showSources?: boolean }) {
  if (decision.outcome === "APPROVE") return null;
  if (!decision.explanation) {
    return (
      <div className="flex flex-col gap-2" aria-live="polite">
        <ul className="list-disc space-y-0.5 pl-4 text-sm text-muted">
          {decision.reasons.slice(0, 3).map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
        <div className="flex items-center gap-2 text-xs text-muted">
          <Skeleton className="h-2 w-16" />
          Writing an explanation
        </div>
      </div>
    );
  }
  const { why, action, sources } = parse(decision.explanation);
  return (
    <div className="flex flex-col gap-2 text-sm">
      {why ? <p>{why}</p> : null}
      {action ? (
        <p>
          <span className="font-medium">What to do: </span>
          {action}
        </p>
      ) : null}
      {showSources && sources ? <p className="text-xs text-muted">Based on: {sources}</p> : null}
    </div>
  );
}

export function parse(text: string): { why: string; action: string; sources: string } {
  const clean = text.replace(/\*\*/g, "");
  const grab = (label: string, next: string[]) => {
    const start = clean.indexOf(label);
    if (start < 0) return "";
    const rest = clean.slice(start + label.length);
    const ends = next.map((n) => rest.indexOf(n)).filter((i) => i >= 0);
    return rest.slice(0, ends.length ? Math.min(...ends) : undefined).trim();
  };
  const why = grab("Why:", ["Recommended action:", "Sources:"]);
  return {
    why: why || clean.split("Sources:")[0].trim(),
    action: grab("Recommended action:", ["Sources:"]),
    sources: grab("Sources:", []),
  };
}
