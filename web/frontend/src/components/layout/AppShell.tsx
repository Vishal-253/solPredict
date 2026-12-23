import React, { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  BarChart3,
  BookOpen,
  CloudSun,
  Compass,
  Database,
  LayoutDashboard,
  Menu,
  Moon,
  WifiOff,
  Sun,
  X,
  Zap,
} from "lucide-react";
import { api } from "@/services/api";
import { useTheme } from "@/hooks/useTheme";
import { cn } from "@/utils/cn";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/weather", label: "Weather History", icon: CloudSun },
  { to: "/power", label: "Power & Angles", icon: Zap },
  { to: "/tracking", label: "Tracking Simulator", icon: Compass },
  { to: "/energy", label: "Energy Performance", icon: Activity },
  { to: "/evaluation", label: "Evaluation", icon: BarChart3 },
  { to: "/datasets", label: "Dataset Explorer", icon: Database },
  { to: "/about", label: "About & Limits", icon: BookOpen },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { theme, toggle } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const location = useLocation();

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => api.health(signal),
    staleTime: 60_000,
    retry: 1,
  });

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMobileOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [mobileOpen]);

  const status = healthQuery.data?.data.status;
  const apiReachable = healthQuery.isSuccess;

  const NavContent = (
    <div className="flex h-full flex-col">
      <div className="flex items-center gap-2.5 border-b px-4 py-4">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-amber-500 to-orange-600 text-white shadow-sm">
          <Sun className="h-5 w-5" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <p className="truncate text-sm font-bold tracking-tight text-foreground">solPredict</p>
          <p className="truncate text-[11px] text-muted-foreground">Solar Tracking ML Lab</p>
        </div>
      </div>

      <nav aria-label="Main navigation" className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === "/"}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors",
                isActive
                  ? "bg-accent text-accent-foreground shadow-sm"
                  : "text-muted-foreground hover:bg-muted hover:text-foreground",
              )
            }
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="truncate">{label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="space-y-2.5 border-t px-3 py-3 text-[11px]">
        <div className="rounded-md border bg-muted/50 p-2.5 space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-muted-foreground">API Status</span>
            <span
              className={cn(
                "font-semibold",
                !apiReachable
                  ? "text-destructive"
                  : status === "ready"
                    ? "text-teal-700 dark:text-teal-400"
                    : "text-amber-700 dark:text-amber-400",
              )}
            >
              {healthQuery.isLoading ? "Checking…" : !apiReachable ? "Offline" : status === "ready" ? "Ready" : "Degraded"}
            </span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1 text-muted-foreground">
              <WifiOff className="h-3 w-3" aria-hidden="true" /> Radar Feed
            </span>
            <span className="font-medium text-muted-foreground">Unavailable</span>
          </div>
          <div className="flex items-center justify-between gap-2">
            <span className="text-muted-foreground">Hardware</span>
            <span className="font-medium text-muted-foreground">Offline</span>
          </div>
        </div>

        <button
          type="button"
          onClick={toggle}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          className="flex w-full items-center justify-between rounded-md border bg-card px-3 py-2 text-xs font-medium text-foreground hover:bg-muted transition-colors"
        >
          <span>{theme === "dark" ? "Dark Mode" : "Light Mode"}</span>
          {theme === "dark" ? <Moon className="h-3.5 w-3.5 text-amber-400" /> : <Sun className="h-3.5 w-3.5 text-amber-600" />}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-background text-foreground">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:text-primary-foreground"
      >
        Skip to main content
      </a>

      {/* Desktop rail */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r bg-card lg:block">
        {NavContent}
      </aside>

      {/* Mobile / Tablet header */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b bg-card/95 px-4 backdrop-blur lg:hidden">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            aria-expanded={mobileOpen}
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border bg-card hover:bg-muted"
          >
            <Menu className="h-4 w-4" />
          </button>
          <span className="flex items-center gap-1.5 text-sm font-bold tracking-tight">
            <Sun className="h-4 w-4 text-primary" aria-hidden="true" /> solPredict
          </span>
        </div>
        <button
          type="button"
          onClick={toggle}
          aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
          className="inline-flex h-9 w-9 items-center justify-center rounded-md border bg-card hover:bg-muted"
        >
          {theme === "dark" ? <Moon className="h-4 w-4 text-amber-400" /> : <Sun className="h-4 w-4 text-amber-600" />}
        </button>
      </header>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <div
            className="fixed inset-0 bg-black/50 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <div className="fixed inset-y-0 left-0 w-64 border-r bg-card shadow-xl">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation menu"
              className="absolute right-2.5 top-3.5 inline-flex h-8 w-8 items-center justify-center rounded-md border hover:bg-muted"
            >
              <X className="h-4 w-4" />
            </button>
            {NavContent}
          </div>
        </div>
      )}

      {/* Main content */}
      <main id="main-content" className="lg:pl-60">
        <div className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6 lg:px-8">{children}</div>
      </main>
    </div>
  );
}
