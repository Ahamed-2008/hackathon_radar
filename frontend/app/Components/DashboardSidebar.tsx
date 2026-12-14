"use client";

import { Activity, List, LogOut, PanelLeftClose, PanelLeftOpen, Radar } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToggleSidebar } from "@/utils/states";

const links = [
  { label: "Find events", href: "#search", icon: Radar },
  { label: "Results", href: "#results", icon: List },
  { label: "Source activity", href: "#activity", icon: Activity },
];

export default function DashboardSidebar() {
  const collapsed = useToggleSidebar((state) => state.isOpen);
  const toggle = useToggleSidebar((state) => state.toggleSidebar);
  const ToggleIcon = collapsed ? PanelLeftOpen : PanelLeftClose;

  return (
    <aside className="border-b bg-background p-3 md:sticky md:top-0 md:h-screen md:border-b-0 md:border-r">
      <div className="flex min-h-10 items-center justify-between gap-1 border-b pb-2">
        <a className={collapsed ? "font-semibold md:sr-only" : "font-semibold"} href="#search">
          Hackathon Radar
        </a>
        <Button
          type="button"
          size="icon"
          variant="ghost"
          className="hidden shrink-0 md:inline-flex"
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          aria-expanded={!collapsed}
          onClick={toggle}
        >
          <ToggleIcon className="h-4 w-4" aria-hidden />
        </Button>
      </div>
      <nav aria-label="Dashboard" className="mt-2 flex flex-wrap gap-1 md:flex-col">
        {links.map(({ label, href, icon: Icon }) => (
          <Button key={href} asChild variant="ghost" className="justify-start gap-2 px-2">
            <a href={href} title={label}>
              <Icon className="h-4 w-4 shrink-0" aria-hidden />
              <span className={collapsed ? "md:sr-only" : undefined}>{label}</span>
            </a>
          </Button>
        ))}
        <form action="/api/auth/sign-out" method="post">
          <Button type="submit" variant="ghost" className="w-full justify-start gap-2 px-2" title="Sign out">
            <LogOut className="h-4 w-4 shrink-0" aria-hidden />
            <span className={collapsed ? "md:sr-only" : undefined}>Sign out</span>
          </Button>
        </form>
      </nav>
    </aside>
  );
}
