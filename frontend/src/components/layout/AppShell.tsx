import { useState, type ReactNode } from "react";
import { Menu } from "lucide-react";
import Sidebar from "./Sidebar";
import Topbar from "./Topbar";
import { CopilotProvider } from "../../copilot/context";
import CopilotPanel from "../../copilot/CopilotPanel";

// Overall screen layout — ported from Ledger's AppShell: full-viewport flex row,
// fixed sidebar + (topbar over scrollable main) + the persistent copilot panel on the
// right (PRD R-CP-1). The CopilotProvider wraps everything so any screen can publish its
// Context Object and the panel reads it.
export default function AppShell({ children }: { children: ReactNode }) {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <CopilotProvider>
      <div className="flex h-dvh overflow-hidden bg-background">
        <Sidebar open={mobileOpen} />
        {/* mobile scrim */}
        {mobileOpen && (
          <div className="fixed inset-0 z-30 bg-foreground/30 md:hidden" onClick={() => setMobileOpen(false)} />
        )}

        <div className="flex flex-col flex-1 min-w-0 overflow-hidden">
          <div className="relative">
            {/* mobile menu toggle, overlaid on the topbar's left */}
            <button
              onClick={() => setMobileOpen((o) => !o)}
              className="md:hidden absolute left-2 top-1/2 -translate-y-1/2 z-10 h-8 w-8 rounded-md flex items-center justify-center text-muted-foreground hover:bg-secondary"
              aria-label="Menu"
            >
              <Menu size={18} strokeWidth={1.5} />
            </button>
            <Topbar />
          </div>
          <main className="flex-1 overflow-y-auto">{children}</main>
        </div>

        <CopilotPanel />
      </div>
    </CopilotProvider>
  );
}
