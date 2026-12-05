"use client";

import React from "react";
import Link from "next/link";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-[#f8f9fb] text-[#0f172a] flex items-center justify-center p-6 font-sans">
        <main className="max-w-md w-full rounded-2xl border border-[#e2e7ef] bg-white p-8 shadow-lg text-center space-y-4">
          <h1 className="text-xl font-semibold">Application recovery</h1>
          <p className="text-sm text-[#475569]">
            {error.message || "A critical layout error occurred."}
          </p>
          <div className="flex justify-center gap-3">
            <button
              type="button"
              onClick={reset}
              className="rounded-lg bg-[#2563eb] px-4 py-2 text-sm font-medium text-white hover:bg-[#1d4ed8]"
            >
              Reload view
            </button>
            <Link
              href="/"
              className="rounded-lg border border-[#e2e7ef] bg-white px-4 py-2 text-sm font-medium text-[#0f172a] hover:bg-[#f1f4f8]"
            >
              Return home
            </Link>
          </div>
        </main>
      </body>
    </html>
  );
}
