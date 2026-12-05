"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Compass,
  FilePlus2,
  FolderUp,
  History,
  LayoutDashboard,
  Layers,
  Menu,
  Settings,
  SlidersHorizontal,
  X,
} from "lucide-react";
import { MainTourModal } from "@/components/tour/main-tour-modal";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/create", label: "Create Document", icon: FilePlus2 },
  { href: "/workspace", label: "Upload Workspace", icon: FolderUp },
  { href: "/templates", label: "Template Library", icon: Layers },
  { href: "/editor", label: "Document Editor", icon: SlidersHorizontal },
  { href: "/history", label: "Processing History", icon: History },
  { href: "/settings", label: "Tool Defaults", icon: Settings },
];

export function AppShell({
  children,
  fullBleed = false,
  onTourDemoCreated,
}: {
  children: React.ReactNode;
  fullBleed?: boolean;
  onTourDemoCreated?: () => void;
}) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);

  const menuButtonRef = useRef<HTMLButtonElement | null>(null);
  const drawerCloseRef = useRef<HTMLButtonElement | null>(null);
  const drawerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!mobileOpen) return;
    drawerCloseRef.current?.focus();

    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setMobileOpen(false);
        menuButtonRef.current?.focus();
        return;
      }
      if (e.key === "Tab" && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }

    window.addEventListener("keydown", handleKey);
    return () => {
      window.removeEventListener("keydown", handleKey);
    };
  }, [mobileOpen]);

  function renderSidebarBody(inDrawer: boolean) {
    return (
      <div className="flex h-full flex-col justify-between overflow-y-auto">
        <div>
          <div className="flex items-center justify-between gap-2 px-4 py-4 border-b border-borderSubtle">
            <Link
              href="/"
              onClick={() => setMobileOpen(false)}
              className="flex items-center gap-2.5 min-w-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-cobalt-600 rounded-md"
            >
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-cobalt-600 text-white text-xs font-semibold shadow-sm">
                LS
              </div>
              <div className="min-w-0">
                <div className="text-sm font-semibold tracking-tight text-ink truncate">
                  Letterhead Studio
                </div>
                <div className="text-[11px] text-slateMuted truncate">Open-Source Tool</div>
              </div>
            </Link>
            {inDrawer && (
              <Button
                ref={drawerCloseRef}
                variant="ghost"
                size="icon"
                aria-label="Close navigation menu"
                onClick={() => {
                  setMobileOpen(false);
                  menuButtonRef.current?.focus();
                }}
              >
                <X className="h-5 w-5" />
              </Button>
            )}
          </div>

          <nav aria-label="Workspace navigation" className="p-3 space-y-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active =
                pathname === item.href ||
                (item.href !== "/dashboard" && pathname.startsWith(item.href + "/"));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  onClick={() => setMobileOpen(false)}
                  className={cn(
                    "flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors min-h-[40px]",
                    active
                      ? "bg-cobalt-50 text-cobalt-700 border border-cobalt-100"
                      : "text-slateMuted hover:bg-subtle hover:text-ink border border-transparent"
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span className="truncate">{item.label}</span>
                </Link>
              );
            })}
          </nav>

          <div className="px-3 pt-1">
            <Button
              variant="outline"
              size="sm"
              className="w-full justify-start border-cobalt-200 bg-cobalt-50/50 text-cobalt-700 hover:bg-cobalt-50"
              onClick={() => {
                setMobileOpen(false);
                setTourOpen(true);
              }}
            >
              <Compass className="h-4 w-4" />
              Main Product Tour
            </Button>
          </div>
        </div>

        <div className="border-t border-borderSubtle p-3 space-y-2">
          <div className="rounded-lg bg-subtle px-3 py-2 space-y-0.5">
            <div className="text-xs font-medium text-ink truncate">Local Composition Tool</div>
            <div className="text-[11px] text-slateMuted truncate">GNU AGPL-3.0 · No Sign-In</div>
          </div>

          <div className="flex items-center justify-between px-1 pt-0.5 text-[11px] text-slateMuted">
            <Link href="/privacy" className="hover:underline">
              Privacy
            </Link>
            <span>·</span>
            <Link href="/terms" className="hover:underline">
              Terms
            </Link>
            <span>·</span>
            <Link href="/" className="hover:underline">
              Home
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      className={cn(
        "bg-pearl flex flex-col lg:flex-row",
        fullBleed ? "h-screen overflow-hidden" : "min-h-screen"
      )}
    >
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-cobalt-600 focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white focus:shadow-lg"
      >
        Skip to main content
      </a>

      {/* Desktop Sidebar */}
      <aside
        aria-label="Workspace sidebar"
        className="hidden lg:block w-60 shrink-0 border-r border-borderSubtle bg-surface"
      >
        <div className="sticky top-0 h-screen">{renderSidebarBody(false)}</div>
      </aside>

      {/* Mobile Header */}
      <header className="lg:hidden shrink-0 flex items-center justify-between border-b border-borderSubtle bg-surface px-4 py-2.5 sticky top-0 z-30">
        <Link href="/dashboard" className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-cobalt-600 text-white text-xs font-semibold">
            LS
          </div>
          <span className="text-sm font-semibold text-ink">Letterhead Studio</span>
        </Link>
        <div className="flex items-center gap-1.5">
          <Button
            variant="ghost"
            size="sm"
            aria-label="Open product tour"
            onClick={() => setTourOpen(true)}
          >
            <Compass className="h-4 w-4" />
            Tour
          </Button>
          <Button
            ref={menuButtonRef}
            variant="ghost"
            size="icon"
            aria-label="Open navigation menu"
            aria-expanded={mobileOpen}
            onClick={() => setMobileOpen(true)}
          >
            <Menu className="h-5 w-5" />
          </Button>
        </div>
      </header>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-slate-900/30 backdrop-blur-[1px]"
            aria-hidden="true"
            onClick={() => {
              setMobileOpen(false);
              menuButtonRef.current?.focus();
            }}
          />
          <div
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-label="Navigation menu"
            className="relative z-10 w-72 max-w-[85vw] bg-surface border-r border-borderSubtle h-full shadow-sheet"
          >
            {renderSidebarBody(true)}
          </div>
        </div>
      )}

      {/* Main Content */}
      <main
        id="main-content"
        tabIndex={-1}
        className={cn(
          "flex-1 min-w-0 focus:outline-none",
          fullBleed ? "flex flex-col min-h-0 overflow-hidden" : "p-4 sm:p-6 lg:p-8"
        )}
      >
        {fullBleed ? (
          children
        ) : (
          <div className="mx-auto max-w-6xl space-y-6">{children}</div>
        )}
      </main>

      <MainTourModal
        open={tourOpen}
        onClose={() => setTourOpen(false)}
        onDemoCreated={onTourDemoCreated}
      />
    </div>
  );
}
