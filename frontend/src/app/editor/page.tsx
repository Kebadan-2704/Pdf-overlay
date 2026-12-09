"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { FilePlus2, Search, SlidersHorizontal } from "lucide-react";
import { DocumentEditorView } from "@/components/editor/document-editor-view";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { getEditorHref } from "@/lib/routes";
import { formatDateTime, pluralize } from "@/lib/utils";
import type { ProcessingJob } from "@/types/api";

function EditorPickerContent() {
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listJobs()
      .then(setJobs)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Failed to load editable documents.")
      )
      .finally(() => setLoading(false));
  }, []);

  const filtered = jobs.filter((j) => {
    const name = j.document?.original_filename?.toLowerCase() ?? "";
    return !search.trim() || name.includes(search.trim().toLowerCase());
  });

  return (
    <AppShell>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Document Editor</h1>
          <p className="text-sm text-slateMuted">
            Select a composed document to inspect pages, tune margins, and validate layout.
          </p>
        </div>
        <Link href="/create" className={buttonVariants({ variant: "default" })}>
          <FilePlus2 className="h-4 w-4" />
          New composition
        </Link>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <CardTitle as="h2">Recent editable compositions</CardTitle>
            <CardDescription>Open any job in the visual PDF studio</CardDescription>
          </div>
          <div className="relative w-full sm:w-60">
            <Search className="absolute left-2.5 top-3 sm:top-2.5 h-4 w-4 text-slate-500" />
            <Input
              aria-label="Filter documents by filename"
              className="pl-8"
              placeholder="Filter filename…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </CardHeader>
        <CardContent>
          {loading ? (
            <p className="py-8 text-center text-sm text-slateMuted">Loading documents…</p>
          ) : filtered.length === 0 ? (
            <div className="py-10 text-center space-y-3">
              <p className="text-sm text-slateMuted">
                {jobs.length === 0
                  ? "No documents available yet. Create a document to open the visual editor."
                  : "No compositions match that filename filter."}
              </p>
              <Link href="/create" className={buttonVariants({ size: "sm" })}>
                Create document
              </Link>
            </div>
          ) : (
            <div className="divide-y divide-borderSubtle">
              {filtered.map((job) => (
                <div
                  key={job.id}
                  className="flex flex-col gap-2 py-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-sm font-medium text-ink truncate">
                        {job.document?.original_filename ?? job.id}
                      </span>
                      <Badge variant="neutral" className="whitespace-nowrap">
                        {job.processing_mode === "pdf_overlay" ? "PDF Overlay" : "Smart Reflow"}
                      </Badge>
                      <Badge
                        variant={
                          job.validation_report?.overall_severity === "error"
                            ? "danger"
                            : job.validation_report?.overall_severity === "warning"
                            ? "warning"
                            : "success"
                        }
                        className="whitespace-nowrap"
                      >
                        {pluralize(job.page_count, "page")}
                      </Badge>
                    </div>
                    <div className="text-xs text-slateMuted">
                      Updated {formatDateTime(job.updated_at)}
                    </div>
                  </div>
                  <Link
                    href={getEditorHref(job.id)}
                    className={buttonVariants({ size: "sm" })}
                  >
                    <SlidersHorizontal className="h-3.5 w-3.5" />
                    Open editor
                  </Link>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </AppShell>
  );
}

function EditorPageRouter() {
  const searchParams = useSearchParams();
  const jobId = searchParams.get("jobId");
  if (jobId) {
    return <DocumentEditorView jobId={jobId} />;
  }
  return <EditorPickerContent />;
}

export default function EditorPickerPage() {
  return (
    <Suspense
      fallback={
        <AppShell>
          <p className="py-12 text-center text-sm text-slateMuted">Loading Document Editor…</p>
        </AppShell>
      }
    >
      <EditorPageRouter />
    </Suspense>
  );
}
