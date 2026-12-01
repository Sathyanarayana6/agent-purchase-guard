import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { parseBlock } from "../api/client";
import { parse } from "../components/Explanation";
import { OutcomeBadge } from "../components/ui";
import { formatCategory, formatMoney, timeAgo } from "../lib/format";
import { validate } from "../routes/app/Controls";

describe("SSE parsing", () => {
  it("reads event name and JSON data", () => {
    const seen: [string, unknown][] = [];
    parseBlock('event: step\ndata: {"type":"tool_call","name":"purchase"}', (e, d) => seen.push([e, d]));
    expect(seen).toEqual([["step", { type: "tool_call", name: "purchase" }]]);
  });

  it("ignores keep-alive comments", () => {
    const seen: unknown[] = [];
    parseBlock(": keep-alive", (e, d) => seen.push([e, d]));
    expect(seen).toEqual([]);
  });
});

describe("investigator explanation", () => {
  it("splits why, action and sources and drops markdown bold", () => {
    const p = parse("**Why:** Over your limit.\n\n**Recommended action:** Confirm it.\n\nSources: step-up-policy.md");
    expect(p).toEqual({ why: "Over your limit.", action: "Confirm it.", sources: "step-up-policy.md" });
  });

  it("falls back to the whole text when there are no labels", () => {
    expect(parse("Automatic explanation unavailable.").why).toBe("Automatic explanation unavailable.");
  });
});

describe("agent controls validation", () => {
  const ok = { max_per_purchase: "100", max_per_day: "500", confirm_above: "80", allowed_categories: ["dining"] };

  it("accepts valid limits", () => {
    expect(validate(ok)).toEqual({});
  });

  it("rejects a per-purchase limit above the daily limit", () => {
    expect(validate({ ...ok, max_per_purchase: "600" }).max_per_purchase).toMatch(/daily limit/);
  });

  it("rejects empty amounts and no categories", () => {
    const e = validate({ ...ok, max_per_day: "", allowed_categories: [] });
    expect(e.max_per_day).toBeTruthy();
    expect(e.allowed_categories).toBeTruthy();
  });
});

describe("formatting", () => {
  it("formats money and categories", () => {
    expect(formatMoney(1234.5)).toBe("$1,234.50");
    expect(formatCategory("gift_cards")).toBe("Gift cards");
  });

  it("shows relative times", () => {
    const now = Date.parse("2026-12-01T12:00:00Z");
    expect(timeAgo("2026-12-01T11:59:50Z", now)).toBe("just now");
    expect(timeAgo("2026-12-01T11:30:00Z", now)).toBe("30 min ago");
  });
});

describe("OutcomeBadge", () => {
  it("shows the outcome as text, not colour alone", () => {
    render(<OutcomeBadge outcome="STEP_UP" />);
    expect(screen.getByText("Needs approval")).toBeInTheDocument();
  });
});

describe("agent reply formatting", () => {
  it("renders a heading line followed by bullets as a paragraph and a list", async () => {
    const { AgentText } = await import("../routes/app/Ask");
    const { container } = render(<AgentText text={"Why it needs confirmation:\n- Over **$150**\n- New merchant"} />);
    expect(container.querySelector("p")?.textContent).toBe("Why it needs confirmation:");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("strong")?.textContent).toBe("$150");
  });
});
