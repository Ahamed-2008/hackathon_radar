"use client";

import DashboardSidebar from "../Components/DashboardSidebar";
import { useToggleSidebar } from "@/utils/states";
import { cn } from "@/lib/utils";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const collapsed = useToggleSidebar((state) => state.isOpen);

  return (
    <div
      className={cn(
        "min-h-screen md:grid",
        collapsed ? "md:grid-cols-[4rem_minmax(0,1fr)]" : "md:grid-cols-[14rem_minmax(0,1fr)]",
      )}
    >
      <DashboardSidebar />
      <main className="min-w-0 bg-muted/40">
        <div className="mx-auto max-w-7xl p-4 sm:p-6 lg:p-8">{children}</div>
      </main>
    </div>
  );
}
