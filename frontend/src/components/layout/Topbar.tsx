import { Link, useLocation } from "react-router-dom";
import { Bell, ChevronRight, KeyRound, LogOut, Moon, Search, Settings, Sun } from "lucide-react";
import { clearToken } from "../../api/client";
import { useTheme } from "../../theme/ThemeProvider";
import RefreshIndicator from "../RefreshIndicator";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "../ui/dropdown-menu";

const LABELS: Record<string, string> = {
  dashboard: "Dashboard",
  briefs: "Briefs",
  leaders: "Leaders",
  live: "Live Feed",
  runs: "Pipeline Runs",
  social: "Social Pulse",
  settings: "Settings",
};

function labelFor(seg: string) {
  return LABELS[seg] ?? seg.replace(/-/g, " ");
}

function signOut() {
  clearToken();
  window.dispatchEvent(new Event("red-unauthorized"));
}

export default function Topbar() {
  const { pathname } = useLocation();
  const { theme, toggle } = useTheme();
  const segs = pathname.split("/").filter(Boolean);
  const crumbs = ["RED", ...segs.map(labelFor)];

  return (
    <header className="px-3 sm:px-5 h-12 border-b border-border bg-background flex items-center gap-2 flex-shrink-0">
      {/* mobile brand */}
      <Link to="/dashboard" className="md:hidden font-bold tracking-tight text-foreground text-[14px]">
        RED
      </Link>

      {/* breadcrumb */}
      <nav className="hidden md:flex items-center gap-1.5 min-w-0 flex-1" aria-label="Breadcrumb">
        {crumbs.map((c, i) => {
          const last = i === crumbs.length - 1;
          return (
            <div key={i} className="flex items-center gap-1.5 min-w-0">
              {i > 0 && <ChevronRight size={12} strokeWidth={1.5} className="text-muted-foreground/60 flex-shrink-0" />}
              {i === 0 ? (
                <Link to="/dashboard" className="text-[12px] text-muted-foreground hover:text-foreground transition-colors">
                  {c}
                </Link>
              ) : (
                <span className={last ? "text-[12px] text-foreground font-medium truncate" : "text-[12px] text-muted-foreground truncate"}>
                  {c}
                </span>
              )}
            </div>
          );
        })}
      </nav>

      <div className="flex items-center gap-1.5 ml-auto">
        {/* live auto-refresh status (click to refresh now) */}
        <RefreshIndicator />

        {/* search (visual) */}
        <button
          type="button"
          className="hidden md:flex h-7 px-2 rounded-md border border-border bg-card items-center gap-2 text-[12px] text-muted-foreground hover:border-border-strong transition-colors"
          aria-label="Search"
        >
          <Search size={13} strokeWidth={1.5} />
          <span>Search…</span>
        </button>

        {/* theme toggle */}
        <button
          type="button"
          onClick={toggle}
          className="h-9 w-9 rounded-md hover:bg-secondary text-muted-foreground hover:text-foreground transition-colors flex items-center justify-center"
          aria-label="Toggle theme"
        >
          {theme === "dark" ? <Sun size={19} strokeWidth={1.5} /> : <Moon size={19} strokeWidth={1.5} />}
        </button>

        {/* notifications (visual) */}
        <button
          type="button"
          className="relative h-9 w-9 rounded-md hover:bg-secondary text-muted-foreground hover:text-foreground transition-colors flex items-center justify-center"
          aria-label="Notifications"
        >
          <Bell size={19} strokeWidth={1.5} />
          <span aria-hidden className="absolute top-1.5 right-1.5 w-2 h-2 rounded-full bg-primary" />
        </button>

        {/* user menu */}
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button
              className="ml-1 h-8 w-8 rounded-md text-[12px] font-semibold flex items-center justify-center hover:opacity-90 transition-opacity bg-foreground text-background"
              aria-label="User menu"
            >
              ST
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56 bg-popover border-border">
            <div className="px-2 py-2">
              <p className="text-[12px] font-medium text-foreground truncate">Strategist</p>
              <p className="text-[11px] text-muted-foreground truncate">token session</p>
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild className="text-[12px]">
              <Link to="/settings">
                <Settings size={13} strokeWidth={1.5} />
                Settings
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild className="text-[12px]">
              <Link to="/settings">
                <KeyRound size={13} strokeWidth={1.5} />
                Change token
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={signOut} className="text-[12px]">
              <LogOut size={13} strokeWidth={1.5} />
              Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
