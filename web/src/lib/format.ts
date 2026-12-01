const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const money0 = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

export const formatMoney = (n: number, whole = false) => (whole ? money0 : money).format(n);
export const formatPct = (n: number, digits = 0) => `${(n * 100).toFixed(digits)}%`;

export function formatCategory(c: string): string {
  const label = c.replace(/_/g, " ");
  return label.charAt(0).toUpperCase() + label.slice(1);
}

export function timeAgo(iso: string, now = Date.now()): string {
  const s = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (s < 45) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} h ago`;
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

export const formatTime = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit", second: "2-digit" });

/** "Priya (frequent diner)" -> "Priya" */
export const firstName = (name: string) => name.split(" ")[0];

export const OUTCOME_LABEL = { APPROVE: "Approved", STEP_UP: "Needs approval", DECLINE: "Declined" } as const;
