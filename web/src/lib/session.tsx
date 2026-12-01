import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { setApiPersona } from "../api/client";
import type { Persona } from "../api/types";

/**
 * Demo sign-in: the chosen persona is sent as X-Persona on every request.
 * In production this would be an OIDC session, and the BFF would read the user and role from the token.
 */
interface Session {
  persona: Persona | null;
  signIn: (p: Persona) => void;
  signOut: () => void;
}

const SessionContext = createContext<Session | null>(null);
const KEY = "apg-persona";

function load(): Persona | null {
  try {
    const raw = localStorage.getItem(KEY);
    return raw ? (JSON.parse(raw) as Persona) : null;
  } catch {
    return null;
  }
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [persona, setPersona] = useState<Persona | null>(() => {
    const p = load();
    setApiPersona(p?.id ?? "");
    return p;
  });

  const signIn = useCallback(
    (p: Persona) => {
      setApiPersona(p.id);
      qc.clear(); // never show one persona's cached data to another
      setPersona(p);
      try {
        localStorage.setItem(KEY, JSON.stringify(p));
      } catch {
        /* storage blocked: session lasts for this tab only */
      }
    },
    [qc],
  );

  const signOut = useCallback(() => {
    setApiPersona("");
    qc.clear();
    setPersona(null);
    try {
      localStorage.removeItem(KEY);
    } catch {
      /* ignore */
    }
  }, [qc]);

  const value = useMemo(() => ({ persona, signIn, signOut }), [persona, signIn, signOut]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): Session {
  const s = useContext(SessionContext);
  if (!s) throw new Error("useSession outside SessionProvider");
  return s;
}

export function useTheme() {
  const [dark, setDark] = useState(() => document.documentElement.classList.contains("dark"));
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      localStorage.setItem("apg-theme", dark ? "dark" : "light");
    } catch {
      /* ignore */
    }
  }, [dark]);
  return { dark, toggle: () => setDark((d) => !d) };
}
