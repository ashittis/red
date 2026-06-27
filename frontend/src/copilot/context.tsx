import {
  createContext, useCallback, useContext, useEffect, useMemo, useState,
  type ReactNode,
} from "react";
import type { CopilotContext } from "../types";

// The Context Object (PRD II.5) made concrete: one provider holds "where the user is",
// every screen writes into it, and the copilot panel reads it untouched and passes it to
// the Orchestrator. New screens add new context — no panel/orchestrator changes.

interface CopilotCtxValue {
  ctx: CopilotContext;
  setContext: (next: CopilotContext) => void;
  patch: (partial: Partial<CopilotContext>) => void;
}

const Ctx = createContext<CopilotCtxValue | null>(null);

export function CopilotProvider({ children }: { children: ReactNode }) {
  const [ctx, setContext] = useState<CopilotContext>({ screen: "dashboard" });
  const patch = useCallback(
    (partial: Partial<CopilotContext>) => setContext((c) => ({ ...c, ...partial })),
    [],
  );
  const value = useMemo(() => ({ ctx, setContext, patch }), [ctx, patch]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useCopilot(): CopilotCtxValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useCopilot must be used within <CopilotProvider>");
  return v;
}

// Screens call this to publish their focus to the copilot. The context is replaced on
// each change and reset to a bare screen marker on unmount, so the panel never shows
// stale actions for a screen the user has left.
export function useCopilotFocus(next: CopilotContext, deps: unknown[]) {
  const { setContext } = useCopilot();
  useEffect(() => {
    setContext(next);
    return () => setContext({ screen: next.screen });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);
}
