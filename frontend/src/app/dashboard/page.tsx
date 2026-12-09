"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowUpRight,
  CheckCircle2,
  Clock,
  Compass,
  Download,
  FilePlus2,
  FileText,
  FolderUp,
  Layers,
  Loader2,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { MainTourModal } from "@/components/tour/main-tour-modal";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api, resolveBackendUrl } from "@/lib/api";
import { getEditorHref } from "@/lib/routes";
import { cn, formatDateTime, pluralize } from "@/lib/utils";
import type { DashboardStats, ProcessingJob } from "@/types/api";

function JobStatusBadge({ job }: { job: ProcessingJob }) {
  if (job.status === "FAILED") {
    return <Badge variant="danger">Failed</Badge>;
  }
  if (job.status !== "COMPLETED") {
    return (
      <Badge variant="blue">
        <Clock className="h-3 w-3" />
        {job.status}
      </Badge>
    );
  }
  if (job.validation_report?.overall_severity === "error") {
    return (
      <Badge variant="danger">
        <AlertTriangle className="h-3 w-3" />
        {pluralize(job.validation_report.error_count, "error")}
      </Badge>
    );
  }
  if (job.validation_report?.overall_severity === "warning") {
    return (
      <Badge variant="warning">
        <AlertTriangle className="h-3 w-3" />
        {pluralize(job.validation_report.warning_count, "warning")}
      </Badge>
    );
  }
  return (
    <Badge variant="success">
      <CheckCircle2 className="h-3 w-3" />
      Validated
    </Badge>
  );
}

export default function DashboardPage() {
  const router = useRouter();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [seedingDemo, setSeedingDemo] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.dashboard();
      setStats(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  async function handleQuickDemo() {
    setSeedingDemo(true);
    setError(null);
    try {
      const demo = await api.seedDemoWorkspace();
      await loadDashboard();
      if (demo.jobs.length > 0) {
        router.push(getEditorHref(demo.jobs[0].id));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load sample workspace.");
    } finally {
      setSeedingDemo(false);
    }
  }

  return (
    <AppShell onTourDemoCreated={() => void loadDashboard()}>
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Dashboard</h1>
          <p className="text-sm text-slateMuted">
            Compose fixed-layout PDFs and reflow editable documents onto reusable letterheads.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <Link href="/workspace" className={buttonVariants({ variant: "outline" })}>
            <FolderUp className="h-4 w-4" />
            Upload workspace
          </Link>
          <Link href="/create" className={buttonVariants({ variant: "default" })}>
            <FilePlus2 className="h-4 w-4" />
            Create document
          </Link>
        </div>
      </div>

      {/* Main Tour & Open-Source Sample Banner */}
      <div className="rounded-xl border border-cobalt-100 bg-cobalt-50/60 p-4 flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div className="flex items-start gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-cobalt-600 text-white">
            <Compass className="h-4 w-4" />
          </div>
          <div className="space-y-0.5">
            <div className="text-sm font-semibold text-ink">
              Interactive Main Tour &amp; Sandbox Demo
            </div>
            <p className="text-xs text-slateMuted">
              Walk through PDF Overlay vs. Smart Reflow, Safe Zones, and Editor alignment—or load
              synthetic sample documents right away.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <Button variant="outline" size="sm" onClick={() => setTourOpen(true)}>
            <Compass className="h-3.5 w-3.5 text-cobalt-600" />
            Start Main Tour
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={seedingDemo}
            onClick={() => void handleQuickDemo()}
          >
            {seedingDemo ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Creating demo…
              </>
            ) : (
              <>
                <Sparkles className="h-3.5 w-3.5 text-cobalt-600" />
                Load Sample Docs
              </>
            )}
          </Button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
        >
          {error}
        </div>
      )}

      {/* KPI Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Documents processed</CardDescription>
            <CardTitle as="h2" className="text-2xl font-semibold tabular-nums">
              {loading ? "—" : stats?.total_documents_processed ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slateMuted">
            Completed compositions in workspace storage
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Saved templates</CardDescription>
            <CardTitle as="h2" className="text-2xl font-semibold tabular-nums">
              {loading ? "—" : stats?.saved_templates_count ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slateMuted">
            Reusable PDF &amp; image letterheads
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Requiring attention</CardDescription>
            <CardTitle as="h2" className="text-2xl font-semibold tabular-nums">
              {loading ? "—" : stats?.attention_jobs_count ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slateMuted">
            Completed outputs with layout warnings or alerts
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Failed jobs</CardDescription>
            <CardTitle as="h2" className="text-2xl font-semibold tabular-nums">
              {loading ? "—" : stats?.failed_jobs_count ?? 0}
            </CardTitle>
          </CardHeader>
          <CardContent className="text-xs text-slateMuted">
            Execution or rendering failures
          </CardContent>
        </Card>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Recent Documents / Processing Activity */}
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle as="h2">Recent documents &amp; activity</CardTitle>
              <CardDescription>Latest composed outputs ordered by update time</CardDescription>
            </div>
            <Link
              href="/history"
              className="inline-flex items-center gap-1 text-xs font-medium text-cobalt-600 hover:underline shrink-0"
            >
              View history
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent>
            {loading ? (
              <p className="py-8 text-center text-sm text-slateMuted">Loading recent activity…</p>
            ) : !stats || stats.recent_jobs.length === 0 ? (
              <div className="rounded-lg border border-dashed border-borderSubtle bg-pearl/70 p-8 text-center space-y-3">
                <FileText className="mx-auto h-8 w-8 text-slate-400" />
                <div className="text-sm font-medium text-ink">No documents composed yet</div>
                <p className="text-xs text-slateMuted max-w-sm mx-auto">
                  Upload a company letterhead or load the interactive sample workspace to try PDF
                  Overlay and Smart Reflow immediately.
                </p>
                <div className="flex flex-wrap justify-center gap-2 pt-1">
                  <Link href="/create" className={buttonVariants({ size: "sm" })}>
                    Create first document
                  </Link>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={seedingDemo}
                    onClick={() => void handleQuickDemo()}
                  >
                    <Sparkles className="h-3.5 w-3.5 text-cobalt-600" />
                    Load sample workspace
                  </Button>
                </div>
              </div>
            ) : (
              <div className="divide-y divide-borderSubtle">
                {stats.recent_jobs.map((job) => {
                  const dlUrl = resolveBackendUrl(job.download_url);
                  return (
                    <div
                      key={job.id}
                      className="flex flex-col gap-3 py-3.5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="truncate text-sm font-medium text-ink">
                            {job.document?.original_filename ?? "Document"}
                          </span>
                          <Badge variant="neutral">
                            {job.processing_mode === "pdf_overlay" ? "PDF Overlay" : "Smart Reflow"}
                          </Badge>
                          <JobStatusBadge job={job} />
                        </div>
                        <div className="text-xs text-slateMuted">
                          {pluralize(job.page_count, "page")} · Updated{" "}
                          {formatDateTime(job.updated_at)}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <Link
                          href={getEditorHref(job.id)}
                          className={buttonVariants({ size: "sm", variant: "outline" })}
                        >
                          <SlidersHorizontal className="h-3.5 w-3.5" />
                          Editor
                        </Link>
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
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Letterhead Templates & Quick Actions */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0">
            <div>
              <CardTitle as="h2">Letterhead templates</CardTitle>
              <CardDescription>Saved branding &amp; safe zones</CardDescription>
            </div>
            <Link
              href="/templates"
              className="inline-flex items-center gap-1 text-xs font-medium text-cobalt-600 hover:underline shrink-0"
            >
              Manage
              <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="space-y-3">
            {loading ? (
              <p className="py-6 text-center text-sm text-slateMuted">Loading templates…</p>
            ) : !stats || stats.recent_templates.length === 0 ? (
              <div className="rounded-lg border border-dashed border-borderSubtle bg-pearl/70 p-6 text-center space-y-2.5">
                <Layers className="mx-auto h-7 w-7 text-slate-400" />
                <div className="text-xs font-medium text-ink">No saved letterheads</div>
                <Link
                  href="/templates"
                  className={cn(buttonVariants({ size: "sm", variant: "outline" }))}
                >
                  Upload letterhead
                </Link>
              </div>
            ) : (
              stats.recent_templates.map((tpl) => {
                const thumbUrl = resolveBackendUrl(tpl.preview_url);
                return (
                  <Link
                    key={tpl.id}
                    href="/templates"
                    className="flex items-center gap-3 rounded-lg border border-borderSubtle p-2.5 hover:bg-subtle/60 transition-colors"
                  >
                    <div className="h-12 w-9 shrink-0 overflow-hidden rounded border border-borderSubtle bg-white flex items-center justify-center">
                      {thumbUrl ? (
                        <img
                          src={thumbUrl}
                          alt={`${tpl.name} letterhead preview`}
                          className="h-full w-full object-contain"
                        />
                      ) : (
                        <Layers className="h-4 w-4 text-slate-400" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span className="truncate text-sm font-medium text-ink">{tpl.name}</span>
                        {tpl.is_default && <Badge variant="blue">Default</Badge>}
                      </div>
                      <div className="text-xs text-slateMuted">
                        {tpl.page_size_name} · {tpl.orientation}
                      </div>
                    </div>
                  </Link>
                );
              })
            )}
          </CardContent>
        </Card>
      </div>

      <MainTourModal
        open={tourOpen}
        onClose={() => setTourOpen(false)}
        onDemoCreated={() => void loadDashboard()}
      />
    </AppShell>
  );
}
