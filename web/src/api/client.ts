// Fetch wrapper for the BFF. Adds the persona header and turns errors into ApiError.

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

let currentPersona = "";
export function setApiPersona(id: string) {
  currentPersona = id;
}

function headers(extra?: HeadersInit): HeadersInit {
  return { "Content-Type": "application/json", "X-Persona": currentPersona, ...extra };
}

async function errorFrom(r: Response): Promise<ApiError> {
  let message = r.statusText || "Request failed";
  try {
    const body = await r.json();
    if (typeof body.detail === "string") message = body.detail;
    else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg).join("; ");
  } catch {
    /* not JSON */
  }
  if (r.status === 503) message = "The payment guard is not reachable right now. Try again in a moment.";
  return new ApiError(r.status, message);
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, { ...init, headers: headers(init?.headers) });
  } catch {
    throw new ApiError(0, "Can't reach the server. Check your connection.");
  }
  if (!r.ok) throw await errorFrom(r);
  return r.json() as Promise<T>;
}

export const get = <T>(path: string) => api<T>(path);
export const send = <T>(method: "POST" | "PUT" | "DELETE", path: string, body?: unknown) =>
  api<T>(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });

export function query(params: Record<string, string | number | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== null && v !== undefined && v !== "") q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

/**
 * Read a Server-Sent Events stream over fetch (EventSource can't send headers or a POST body).
 * Calls onEvent for each `event:` block until the stream ends or the signal aborts.
 */
export async function streamEvents(
  path: string,
  init: RequestInit & { signal?: AbortSignal },
  onEvent: (event: string, data: unknown) => void,
): Promise<void> {
  const r = await fetch(path, { ...init, headers: headers(init.headers) });
  if (!r.ok || !r.body) throw await errorFrom(r);
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += value;
    let split: number;
    while ((split = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, split);
      buffer = buffer.slice(split + 2);
      parseBlock(block, onEvent);
    }
  }
}

export function parseBlock(block: string, onEvent: (event: string, data: unknown) => void) {
  let event = "message";
  const data: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) data.push(line.slice(5).trim());
  }
  if (data.length) onEvent(event, JSON.parse(data.join("\n")));
}
