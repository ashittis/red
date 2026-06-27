import { Link, useLocation } from "react-router-dom";
import { ChevronsUpDown, LogOut, Settings, UserCircle } from "lucide-react";
import { clearToken } from "../../api/client";
import { useApi } from "../../hooks/useApi";
import type { Brief } from "../../types";
import { cn } from "../ui/utils";
import RedLogo from "../RedLogo";
import { ScrollArea } from "../ui/scroll-area";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "../ui/dropdown-menu";
import { buildNavModel, type NavItem } from "./navModel";

function isActive(item: NavItem, pathname: string) {
  return item.end ? pathname === item.to : pathname.startsWith(item.to);
}

function signOut() {
  clearToken();
  window.dispatchEvent(new Event("red-unauthorized"));
}

function SidebarLink({ item, pathname }: { item: NavItem; pathname: string }) {
  const active = isActive(item, pathname);
  const hasBadge = item.badge !== undefined && item.badge > 0;
  return (
    <Link
      to={item.to}
      title={item.label}
      className={cn(
        "flex h-8 w-full items-center rounded-md px-2 text-[13px] transition-colors",
        active
          ? "bg-sidebar-accent text-foreground font-medium"
          : "text-sidebar-foreground hover:bg-sidebar-accent hover:text-foreground",
      )}
    >
      <item.icon size={16} strokeWidth={1.5} className="flex-shrink-0 text-primary" />
      <span className="ml-2 flex min-w-0 flex-1 items-center gap-2">
        <span className="truncate">{item.label}</span>
        {hasBadge && (
          <span className="ml-auto inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-primary px-1.5 text-[10px] font-medium tabular-nums text-primary-foreground">
            {item.badge! > 99 ? "99+" : item.badge}
          </span>
        )}
      </span>
    </Link>
  );
}

export default function Sidebar({ open = false }: { open?: boolean }) {
  const { pathname } = useLocation();
  const { data: briefs } = useApi<Brief[]>("/api/briefs");
  const needsReview = (briefs ?? []).filter((b) => b.status === "flagged").length;
  const groups = buildNavModel(needsReview);

  return (
    <aside
      className={cn(
        "w-[220px] flex-shrink-0 flex-col h-full border-r border-sidebar-border bg-sidebar",
        "fixed inset-y-0 left-0 z-40 md:relative md:z-auto",
        open ? "flex" : "hidden md:flex",
      )}
    >
      {/* brand header — aligns with the h-12 topbar */}
      <Link
        to="/dashboard"
        className="flex h-12 shrink-0 items-center gap-2.5 border-b border-sidebar-border px-4 transition-colors hover:bg-sidebar-accent/60"
      >
        <RedLogo className="h-6 w-6 shrink-0" />
        <span className="text-[15px] font-semibold tracking-[-0.02em] text-foreground">RED</span>
      </Link>

      {/* nav */}
      <ScrollArea className="flex-1">
        <nav className="px-2 py-2">
          {groups.map((group, gi) => (
            <div key={group.label} className={gi === 0 ? "" : "mt-3"}>
              <p className="mb-1 select-none px-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-success">
                {group.label}
              </p>
              <div className="space-y-px">
                {group.items.map((item) => (
                  <SidebarLink key={item.to} item={item} pathname={pathname} />
                ))}
              </div>
            </div>
          ))}
        </nav>
      </ScrollArea>

      {/* footer — account menu */}
      <div className="border-t border-sidebar-border p-2">
        <DropdownMenu modal={false}>
          <DropdownMenuTrigger asChild>
            <button className="flex h-8 w-full items-center rounded-md px-2 text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-foreground">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded bg-foreground text-[10px] font-semibold text-background">
                ST
              </span>
              <span className="ml-2 flex min-w-0 flex-1 items-center">
                <span className="truncate text-[13px] font-medium">Strategist</span>
                <ChevronsUpDown size={14} className="ml-auto text-muted-foreground/60" />
              </span>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" side="right" className="w-56 bg-popover">
            <div className="px-2 py-2">
              <p className="truncate text-[12px] font-medium text-foreground">Strategist</p>
              <p className="truncate text-[11px] text-muted-foreground">token session</p>
            </div>
            <DropdownMenuSeparator />
            <DropdownMenuItem asChild className="text-[12px]">
              <Link to="/settings">
                <UserCircle size={13} strokeWidth={1.5} /> Profile
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem asChild className="text-[12px]">
              <Link to="/settings">
                <Settings size={13} strokeWidth={1.5} /> Settings
              </Link>
            </DropdownMenuItem>
            <DropdownMenuItem onSelect={signOut} className="text-[12px]">
              <LogOut size={13} strokeWidth={1.5} /> Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </aside>
  );
}
