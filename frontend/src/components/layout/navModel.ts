import {
  Activity,
  BarChart3,
  FileText,
  LayoutDashboard,
  Newspaper,
  Radio,
  Settings,
  Users,
  Workflow,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  to: string;
  label: string;
  icon: LucideIcon;
  end?: boolean;
  badge?: number;
}

export interface NavGroup {
  label: string;
  items: NavItem[];
}

// RED's sidebar model — grouped like Ledger's (uppercase green section labels).
export function buildNavModel(needsReview: number): NavGroup[] {
  return [
    {
      label: "Overview",
      items: [{ to: "/dashboard", label: "Dashboard", icon: LayoutDashboard }],
    },
    {
      label: "Intelligence",
      items: [
        { to: "/briefs", label: "Briefs", icon: Newspaper, badge: needsReview },
        { to: "/leaders", label: "Leaders", icon: Users },
        { to: "/news", label: "News & Issues", icon: Newspaper },
        { to: "/drafts", label: "Drafts", icon: FileText },
        { to: "/live", label: "Live Feed", icon: Radio },
      ],
    },
    {
      label: "Pipeline",
      items: [
        { to: "/runs", label: "Pipeline Runs", icon: Workflow },
        { to: "/social", label: "Social Pulse", icon: Activity },
        { to: "/analytics", label: "Analytics", icon: BarChart3 },
      ],
    },
    {
      label: "System",
      items: [{ to: "/settings", label: "Settings", icon: Settings }],
    },
  ];
}
