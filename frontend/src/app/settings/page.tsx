"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, Server, Sliders } from "lucide-react";
import { AppShell } from "@/components/layout/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { round1 } from "@/lib/utils";
import type { SystemHealth } from "@/types/api";

export default function SettingsPage() {
  const [defaultPageSize, setDefaultPageSize] = useState("A4");
  const [defaultMargins, setDefaultMargins] = useState({
    top: 100,
    bottom: 85,
    left: 45,
    right: 45,
  });

  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savedNotice, setSavedNotice] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getToolSettings(), api.health()])
      .then(([toolCfg, sysHealth]) => {
        setDefaultPageSize(toolCfg.default_page_size);
        setDefaultMargins({
          top: round1(toolCfg.default_margins_json?.top ?? 100),
          bottom: round1(toolCfg.default_margins_json?.bottom ?? 85),
          left: round1(toolCfg.default_margins_json?.left ?? 45),
          right: round1(toolCfg.default_margins_json?.right ?? 45),
        });
        setHealth(sysHealth);
        setHealthError(false);
      })
      .catch((err) => {
        setHealthError(true);
        setError(err instanceof ApiError ? err.message : "Could not load tool settings.");
      })
      .finally(() => setLoading(false));
  }, []);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setSavedNotice(false);
    try {
      const updated = await api.updateToolSettings({
        default_page_size: defaultPageSize,
        default_margins_json: defaultMargins,
      });
      setDefaultPageSize(updated.default_page_size);
      setDefaultMargins({
        top: round1(updated.default_margins_json?.top ?? 100),
        bottom: round1(updated.default_margins_json?.bottom ?? 85),
        left: round1(updated.default_margins_json?.left ?? 45),
        right: round1(updated.default_margins_json?.right ?? 45),
      });
      setSavedNotice(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not save tool defaults.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <AppShell>
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Tool Defaults</h1>
        <p className="text-sm text-slateMuted">
          Configure default output page dimensions, fallback safe margins, and check local PDF
          engine readiness.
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

      {savedNotice && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700 flex items-center gap-2"
        >
          <CheckCircle2 className="h-4 w-4" />
          Tool defaults saved.
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle as="h2" className="flex items-center gap-2">
              <Sliders className="h-4 w-4 text-cobalt-600" />
              Default Composition Layout
            </CardTitle>
            <CardDescription>
              Applied automatically as fallback geometry whenever a new composition starts without
              template overrides.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSave} className="space-y-4">
              <div className="space-y-1.5">
                <Label htmlFor="set-size">Default output page size</Label>
                <Select
                  id="set-size"
                  value={defaultPageSize}
                  disabled={loading}
                  onChange={(e) => setDefaultPageSize(e.target.value)}
                >
                  <option value="A4">A4</option>
                  <option value="A3">A3</option>
                  <option value="A5">A5</option>
                  <option value="Letter">Letter</option>
                  <option value="Legal">Legal</option>
                </Select>
              </div>

              <div className="space-y-1.5">
                <div className="text-xs font-medium text-slateMuted">
                  Fallback safe margins (points)
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  <div>
                    <Label htmlFor="set-m-top" className="text-[11px]">
                      Top
                    </Label>
                    <Input
                      id="set-m-top"
                      type="number"
                      step="any"
                      min={0}
                      disabled={loading}
                      className="font-mono"
                      value={defaultMargins.top}
                      onChange={(e) =>
                        setDefaultMargins((m) => ({ ...m, top: round1(Number(e.target.value)) }))
                      }
                    />
                  </div>
                  <div>
                    <Label htmlFor="set-m-bottom" className="text-[11px]">
                      Bottom
                    </Label>
                    <Input
                      id="set-m-bottom"
                      type="number"
                      step="any"
                      min={0}
                      disabled={loading}
                      className="font-mono"
                      value={defaultMargins.bottom}
                      onChange={(e) =>
                        setDefaultMargins((m) => ({
                          ...m,
                          bottom: round1(Number(e.target.value)),
                        }))
                      }
                    />
                  </div>
                  <div>
                    <Label htmlFor="set-m-left" className="text-[11px]">
                      Left
                    </Label>
                    <Input
                      id="set-m-left"
                      type="number"
                      step="any"
                      min={0}
                      disabled={loading}
                      className="font-mono"
                      value={defaultMargins.left}
                      onChange={(e) =>
                        setDefaultMargins((m) => ({ ...m, left: round1(Number(e.target.value)) }))
                      }
                    />
                  </div>
                  <div>
                    <Label htmlFor="set-m-right" className="text-[11px]">
                      Right
                    </Label>
                    <Input
                      id="set-m-right"
                      type="number"
                      step="any"
                      min={0}
                      disabled={loading}
                      className="font-mono"
                      value={defaultMargins.right}
                      onChange={(e) =>
                        setDefaultMargins((m) => ({
                          ...m,
                          right: round1(Number(e.target.value)),
                        }))
                      }
                    />
                  </div>
                </div>
              </div>

              <Button type="submit" disabled={loading || saving}>
                {saving ? "Saving…" : "Save tool defaults"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle as="h2" className="flex items-center gap-2">
              <Server className="h-4 w-4 text-cobalt-600" />
              Engine &amp; system diagnostics
            </CardTitle>
            <CardDescription>Live local PDF/DOCX processing capabilities</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between py-1.5 border-b border-borderSubtle">
              <span className="text-slateMuted">API Status</span>
              <Badge
                variant={
                  healthError
                    ? "danger"
                    : health?.status === "healthy"
                    ? "success"
                    : "warning"
                }
              >
                {healthError ? "Unreachable" : health?.status ?? "Checking…"}
              </Badge>
            </div>
            <div className="flex items-center justify-between py-1.5 border-b border-borderSubtle">
              <span className="text-slateMuted">Database dialect</span>
              <span className="font-mono text-xs text-ink">
                {health?.database_dialect ?? "—"}
              </span>
            </div>
            <div className="flex items-center justify-between py-1.5 border-b border-borderSubtle">
              <span className="text-slateMuted">LibreOffice Headless (Engine B)</span>
              <Badge
                variant={
                  health ? (health.libreoffice_available ? "success" : "danger") : "neutral"
                }
              >
                {health
                  ? health.libreoffice_available
                    ? "Available"
                    : "Unavailable"
                  : "—"}
              </Badge>
            </div>
            <div className="flex items-center justify-between py-1.5 border-b border-borderSubtle">
              <span className="text-slateMuted">Worker queue mode</span>
              <span className="font-mono text-xs text-ink">{health?.celery_mode ?? "—"}</span>
            </div>
            <div className="flex items-center justify-between py-1.5">
              <span className="text-slateMuted">ClamAV Antivirus Daemon</span>
              <Badge variant={health?.clamav_enabled ? "success" : "neutral"}>
                {health?.clamav_enabled
                  ? "Enabled"
                  : "Disabled (built-in PDF hazard scan active)"}
              </Badge>
            </div>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
