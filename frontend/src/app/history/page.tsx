"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  Loader2,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input, Select } from "@/components/ui/input";
import { api, ApiError, resolveBackendUrl } from "@/lib/api";
import { getEditorHref } from "@/lib/routes";
import { cn, formatDateTime, pluralize } from "@/lib/utils";
import type { ProcessingJob } from "@/types/api";

const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "CANCELLED"]);

function ValidationCellBadge({ job }: { job: ProcessingJob }) {
  if (job.status === "FAILED") {
    return (
      <Badge variant="danger" className="whitespace-nowrap">
        Failed
      </Badge>
    );
  }
  if (!TERMINAL_STATUSES.has(job.status)) {
    return (
      <Badge variant="blue" className="whitespace-nowrap">
        <Clock className="h-3 w-3" />
        {job.status}
      </Badge>
    );
  }
  if (job.validation_report?.overall_severity === "error") {
    return (
      <Badge variant="danger" className="whitespace-nowrap">
        <AlertTriangle className="h-3 w-3" />
        {pluralize(job.validation_report.error_count, "error")}
      </Badge>
    );
  }
  if (job.validation_report?.overall_severity === "warning") {
    return (
      <Badge variant="warning" className="whitespace-nowrap">
        <AlertTriangle className="h-3 w-3" />
        {pluralize(job.validation_report.warning_count, "warning")}
      </Badge>
    );
  }
  return (
    <Badge variant="success" className="whitespace-nowrap">
      <CheckCircle2 className="h-3 w-3" />
      Valid
    </Badge>
  );
}

export default function ProcessingHistoryPage() {
  const [jobs, setJobs] = useState<ProcessingJob[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [modeFilter, setModeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [busyJobId, setBusyJobId] = useState<string | null>(null);
  const [confirmDelete, setConfirmDelete] = useState<ProcessingJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api.listJobs({
        mode: modeFilter || undefined,
        status: statusFilter || undefined,
      });
      setJobs(list);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load processing history.");
    } finally {
      setLoading(false);
    }
  }, [modeFilter, statusFilter]);

  useEffect(() => {
    void loadJobs();
  }, [loadJobs]);

  const hasPending = useMemo(
    () => jobs.some((j) => !TERMINAL_STATUSES.has(j.status)),
    [jobs]
  );

  useEffect(() => {
    if (!hasPending) return;
    let active = true;
    const timer = setInterval(() => {
      const pending = jobs.filter((j) => !TERMINAL_STATUSES.has(j.status));
      if (pending.length === 0) return;
      void Promise.all(pending.map((j) => api.getJob(j.id).catch(() => j))).then(
        (updated) => {
          if (!active) return;
          const byId = new Map(updated.map((u) => [u.id, u]));
          setJobs((prev) => prev.map((j) => byId.get(j.id) ?? j));
        }
      );
    }, 1500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [hasPending, jobs]);

  async function handleReprocess(jobId: string) {
    setBusyJobId(jobId);
    setError(null);
    try {
      const updated = await api.reprocessJob(jobId);
      setJobs((prev) => prev.map((j) => (j.id === jobId ? updated : j)));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Reprocess failed.");
    } finally {
      setBusyJobId(null);
    }
  }

  async function executeDelete() {
    if (!confirmDelete) return;
    const jobId = confirmDelete.id;
    setBusyJobId(jobId);
    setError(null);
    try {
      await api.deleteJob(jobId);
      setJobs((prev) => prev.filter((j) => j.id !== jobId));
      setConfirmDelete(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    } finally {
      setBusyJobId(null);
    }
  }

  const filtered = jobs.filter((j) => {
    const name = j.document?.original_filename?.toLowerCase() ?? "";
    return !search.trim() || name.includes(search.trim().toLowerCase());
  });

  const hasActiveFilters = Boolean(search.trim() || modeFilter || statusFilter);

  return (
    <AppShell>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Processing History</h1>
        <p className="text-sm text-slateMuted">
          Inspect composed outputs, validation reports, reprocess settings, or delete files.
        </p>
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
          <CardTitle as="h2">Jobs ({filtered.length})</CardTitle>
          <div className="flex flex-wrap gap-2">
            <div className="relative w-full sm:w-52">
              <Search className="absolute left-2.5 top-3 sm:top-2.5 h-4 w-4 text-slate-500" />
              <Input
                id="hist-search"
                name="search"
                aria-label="Search jobs by filename"
                className="pl-8"
                placeholder="Search filename…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <Select
              id="hist-engine"
              name="mode_filter"
              aria-label="Filter by processing engine"
              className="w-full sm:w-36"
              value={modeFilter}
              onChange={(e) => setModeFilter(e.target.value)}
            >
              <option value="">All engines</option>
              <option value="pdf_overlay">PDF Overlay</option>
              <option value="smart_reflow">Smart Reflow</option>
            </Select>
            <Select
              id="hist-status"
              name="status_filter"
              aria-label="Filter by job status"
              className="w-full sm:w-36"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All statuses</option>
              <option value="COMPLETED">Completed</option>
              <option value="FAILED">Failed</option>
            </Select>
          </div>
        </CardHeader>

        <CardContent>
          {loading ? (
            <p className="py-10 text-center text-sm text-slateMuted">Loading jobs…</p>
          ) : filtered.length === 0 ? (
            <div className="py-10 text-center space-y-3">
              <p className="text-sm text-slateMuted">No matching jobs found.</p>
              {hasActiveFilters && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    setSearch("");
                    setModeFilter("");
                    setStatusFilter("");
                  }}
                >
                  Clear filters
                </Button>
              )}
            </div>
          ) : (
            <>
              {/* Mobile & Small-Laptop Card Stack (< 1280px) — zero horizontal clipping */}
              <div className="xl:hidden space-y-3">
                {filtered.map((job) => {
                  const dlUrl = resolveBackendUrl(job.download_url);
                  const fname = job.document?.original_filename ?? job.id;
                  const isBusy = busyJobId === job.id;
                  return (
                    <div
                      key={job.id}
                      className="rounded-xl border border-borderSubtle bg-pearl/50 p-3.5 space-y-3"
                    >
                      <div className="space-y-1.5 min-w-0">
                        <div className="text-sm font-semibold text-ink break-words">{fname}</div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Badge variant="neutral" className="whitespace-nowrap">
                            {job.processing_mode === "pdf_overlay" ? "PDF Overlay" : "Smart Reflow"}
                          </Badge>
                          <ValidationCellBadge job={job} />
                          <span className="text-xs font-mono text-slateMuted whitespace-nowrap">
                            {pluralize(job.page_count, "page")}
                          </span>
                        </div>
                        <div className="text-xs text-slateMuted">
                          Updated {formatDateTime(job.updated_at)}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2 pt-1 border-t border-borderSubtle">
                        <Link
                          href={getEditorHref(job.id)}
                          className={buttonVariants({ size: "sm", variant: "outline" })}
                        >
                          <SlidersHorizontal className="h-3.5 w-3.5" />
                          Edit
                        </Link>
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={isBusy}
                          onClick={() => void handleReprocess(job.id)}
                        >
                          {isBusy ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <RefreshCw className="h-3.5 w-3.5" />
                          )}
                          Reprocess
                        </Button>
                        {dlUrl && job.status === "COMPLETED" && (
                          <a
                            href={dlUrl}
                            target="_blank"
                            rel="noreferrer"
                            className={buttonVariants({ size: "sm", variant: "secondary" })}
                          >
                            <Download className="h-3.5 w-3.5" />
                            PDF
                          </a>
                        )}
                        <Button
                          size="icon"
                          variant="ghost"
                          aria-label={`Delete ${fname}`}
                          disabled={isBusy}
                          onClick={() => setConfirmDelete(job)}
                        >
                          <Trash2 className="h-4 w-4 text-red-600" />
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Desktop Table (>= 1280px) sized carefully to fit cleanly without clipping */}
              <div className="hidden xl:block overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-borderSubtle text-xs text-slateMuted">
                    <tr>
                      <th className="py-2.5 pr-3 font-medium">Document</th>
                      <th className="py-2.5 pr-3 font-medium whitespace-nowrap">Engine</th>
                      <th className="py-2.5 pr-3 font-medium whitespace-nowrap">Pages</th>
                      <th className="py-2.5 pr-3 font-medium whitespace-nowrap">Validation</th>
                      <th className="py-2.5 pr-3 font-medium whitespace-nowrap">Updated</th>
                      <th className="py-2.5 text-right font-medium whitespace-nowrap">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderSubtle">
                    {filtered.map((job) => {
                      const dlUrl = resolveBackendUrl(job.download_url);
                      const fname = job.document?.original_filename ?? job.id;
                      const isBusy = busyJobId === job.id;
                      return (
                        <tr key={job.id} className="hover:bg-pearl/60">
                          <td className="py-3 pr-3 font-medium text-ink max-w-[190px] xl:max-w-[260px] truncate">
                            {fname}
                          </td>
                          <td className="py-3 pr-3 whitespace-nowrap">
                            <Badge variant="neutral" className="whitespace-nowrap">
                              {job.processing_mode === "pdf_overlay" ? "PDF Overlay" : "Smart Reflow"}
                            </Badge>
                          </td>
                          <td className="py-3 pr-3 font-mono text-xs text-slateMuted whitespace-nowrap">
                            {job.page_count}
                          </td>
                          <td className="py-3 pr-3 whitespace-nowrap">
                            <ValidationCellBadge job={job} />
                          </td>
                          <td className="py-3 pr-3 text-xs text-slateMuted whitespace-nowrap">
                            {formatDateTime(job.updated_at)}
                          </td>
                          <td className="py-3 text-right whitespace-nowrap">
                            <div className="inline-flex items-center gap-1">
                              <Link
                                href={getEditorHref(job.id)}
                                className={buttonVariants({ size: "sm", variant: "outline" })}
                              >
                                <SlidersHorizontal className="h-3.5 w-3.5" />
                                Edit
                              </Link>
                              <Button
                                size="icon"
                                variant="ghost"
                                aria-label={`Reprocess ${fname}`}
                                disabled={isBusy}
                                onClick={() => void handleReprocess(job.id)}
                              >
                                <RefreshCw
                                  className={cn("h-3.5 w-3.5", isBusy && "animate-spin")}
                                />
                              </Button>
                              {dlUrl && job.status === "COMPLETED" && (
                                <a
                                  href={dlUrl}
                                  target="_blank"
                                  rel="noreferrer"
                                  aria-label={`Download composed PDF for ${fname}`}
                                  className={buttonVariants({ size: "icon", variant: "ghost" })}
                                >
                                  <Download className="h-3.5 w-3.5 text-cobalt-600" />
                                </a>
                              )}
                              <Button
                                size="icon"
                                variant="ghost"
                                aria-label={`Delete ${fname}`}
                                disabled={isBusy}
                                onClick={() => setConfirmDelete(job)}
                              >
                                <Trash2 className="h-3.5 w-3.5 text-red-600" />
                              </Button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <ConfirmDialog
        open={Boolean(confirmDelete)}
        title="Delete processing job and files?"
        description={
          confirmDelete
            ? `Permanently delete "${
                confirmDelete.document?.original_filename ?? confirmDelete.id
              }" and its rendered output/preview PDFs from storage?`
            : ""
        }
        confirmLabel="Delete job"
        busy={Boolean(confirmDelete && busyJobId === confirmDelete.id)}
        onCancel={() => setConfirmDelete(null)}
        onConfirm={executeDelete}
      />
    </AppShell>
  );
}
