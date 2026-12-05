"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import { RotateCcw, ShieldAlert } from "lucide-react";
import { Button, buttonVariants } from "@/components/ui/button";

export default function RouteError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Letterhead Studio route error:", error);
  }, [error]);

  return (
    <main className="min-h-screen bg-pearl flex items-center justify-center p-6">
      <div className="max-w-md w-full rounded-2xl border border-borderSubtle bg-surface p-8 shadow-sheet text-center space-y-4">
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-red-50 text-red-600 border border-red-100">
          <ShieldAlert className="h-6 w-6" />
        </div>
        <h1 className="text-xl font-semibold tracking-tight text-ink">
          Something went wrong
        </h1>
        <p className="text-sm text-slateMuted">
          {error.message || "An unexpected client error interrupted rendering."}
        </p>
        <div className="flex flex-wrap justify-center gap-2.5 pt-2">
          <Button onClick={reset}>
            <RotateCcw className="h-4 w-4" />
            Try again
          </Button>
          <Link href="/dashboard" className={buttonVariants({ variant: "outline" })}>
            Open Dashboard
          </Link>
        </div>
      </div>
    </main>
  );
}
