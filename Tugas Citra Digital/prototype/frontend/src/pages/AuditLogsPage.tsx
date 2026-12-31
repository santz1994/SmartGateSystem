import { Fragment, useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, ChevronRight, ExternalLink, RefreshCw, Search } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, RoleBadge, useToast } from "@/components/ui";
import type { UserRole } from "@/types/api";

interface AuditLogRow {
  id: number;
  actor: string;
  role: string;
  action: string;
  target_type: string;
  target_id: string;
  details_json: string | null;
  ip_address: string | null;
  created_at: string;
}

interface AuditLogsResponse {
  count: number;
  audit_logs: AuditLogRow[];
}

function getDeepLink(targetType: string, targetId: string): { to: string; label: string } | null {
  if (targetType === "gate_log" && targetId && /^\d+$/.test(targetId)) {
    return { to: `/logs/${targetId}`, label: `Log #${targetId}` };
  }
  if (targetType === "master_vehicle") {
    return { to: "/vehicles", label: "Master Kendaraan" };
  }
  if (targetType === "vehicle_booking") {
    return { to: "/bookings", label: "Jadwal / Izin" };
  }
  if (targetType === "gate_device" || targetType === "camera_global") {
    return { to: "/cameras/settings", label: "Pengaturan Kamera" };
  }
  return null;
}

function prettyDetails(raw: string | null): string {
  if (!raw) return "{}";
  try {
    return JSON.stringify(JSON.parse(raw), null, 2);
  } catch {
    return raw;
  }
}

export function AuditLogsPage() {
  const toast = useToast();
  const [actionFilter, setActionFilter] = useState("");
  const [actorFilter, setActorFilter] = useState("");
  const [limit, setLimit] = useState(100);
  const [rows, setRows] = useState<AuditLogRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});

  const fetchAudit = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ limit: String(limit) });
      if (actionFilter.trim()) params.set("action", actionFilter.trim());
      if (actorFilter.trim()) params.set("actor", actorFilter.trim());
      const res = await api.get<AuditLogsResponse>(
        `/api/audit-logs?${params.toString()}`,
      );
      setRows(res.audit_logs);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal memuat log audit.",
      );
    } finally {
      setLoading(false);
    }
  }, [actionFilter, actorFilter, limit, toast]);

  useEffect(() => {
    void fetchAudit();
  }, [fetchAudit]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void fetchAudit();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-ink">
            Audit Log Operator
          </h1>
          <p className="text-xs text-muted">
            Jejak permanen login, bypass/tolak satpam, perubahan master kendaraan,
            jadwal, dan konfigurasi kamera.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => void fetchAudit()}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
        >
          Refresh
        </Button>
      </div>

      {/* Single-Row Filter Bar */}
      <form
        onSubmit={handleSubmit}
        className="flex flex-wrap items-center gap-2.5 rounded-lg border border-border bg-surface p-3"
      >
        <div className="relative min-w-[180px] flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <input
            type="text"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value.toUpperCase())}
            placeholder="Filter aksi (mis. LOGIN_SUCCESS, MANUAL_OVERRIDE)..."
            className="h-9 w-full rounded-md border border-border bg-inset pr-3 pl-8 font-mono text-xs text-ink placeholder:font-sans placeholder:text-muted focus:border-info focus:outline-none"
          />
        </div>
        <input
          type="text"
          value={actorFilter}
          onChange={(e) => setActorFilter(e.target.value)}
          placeholder="Filter aktor (username)..."
          className="h-9 w-44 rounded-md border border-border bg-inset px-3 text-xs text-ink placeholder:text-muted focus:border-info focus:outline-none"
        />
        <select
          aria-label="Jumlah baris audit"
          value={limit}
          onChange={(e) => setLimit(Number(e.target.value))}
          className="h-9 rounded-md border border-border bg-inset px-2.5 text-xs text-ink"
        >
          <option value={50}>50 baris</option>
          <option value={100}>100 baris</option>
          <option value={250}>250 baris</option>
          <option value={500}>500 baris</option>
        </select>
        <Button type="submit" variant="primary" size="sm">
          Filter
        </Button>
      </form>

      {/* Audit Table with Shimmer Skeletons */}
      <section className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="max-h-[68vh] overflow-auto">
          <table className="w-full border-collapse text-xs tabular-nums">
            <thead className="sticky top-0 z-20 bg-elevated text-[11px] font-semibold tracking-wider text-muted uppercase">
              <tr className="border-b border-border">
                <th className="w-8 px-2 py-2.5 text-center">#</th>
                <th className="px-3 py-2.5 text-left">Waktu (WIB)</th>
                <th className="px-3 py-2.5 text-left">Aktor &amp; Peran</th>
                <th className="px-3 py-2.5 text-left">Aksi</th>
                <th className="px-3 py-2.5 text-left">Target</th>
                <th className="px-3 py-2.5 text-left">IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {loading ? (
                Array.from({ length: 6 }).map((_, idx) => (
                  <tr key={idx} className="animate-pulse">
                    <td className="px-2 py-3">
                      <div className="mx-auto h-3 w-3 rounded bg-elevated" />
                    </td>
                    <td className="px-3 py-3">
                      <div className="h-3 w-32 rounded bg-elevated" />
                    </td>
                    <td className="px-3 py-3">
                      <div className="h-3 w-24 rounded bg-elevated" />
                    </td>
                    <td className="px-3 py-3">
                      <div className="h-4 w-28 rounded bg-elevated" />
                    </td>
                    <td className="px-3 py-3">
                      <div className="h-3 w-28 rounded bg-elevated" />
                    </td>
                    <td className="px-3 py-3">
                      <div className="h-3 w-20 rounded bg-elevated" />
                    </td>
                  </tr>
                ))
              ) : rows.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-muted">
                    Tidak ada catatan audit yang cocok.
                  </td>
                </tr>
              ) : (
                rows.map((row) => {
                  const isOpen = Boolean(expanded[row.id]);
                  const link = getDeepLink(row.target_type, String(row.target_id || ""));
                  const validRole =
                    row.role === "admin" ||
                    row.role === "satpam" ||
                    row.role === "hrga" ||
                    row.role === "beacukai"
                      ? (row.role as UserRole)
                      : null;

                  return (
                    <Fragment key={row.id}>
                      <tr
                        className="transition-colors hover:bg-elevated/70"
                      >
                        <td className="px-2 py-2.5 text-center">
                          <button
                            type="button"
                            onClick={() =>
                              setExpanded((prev) => ({
                                ...prev,
                                [row.id]: !isOpen,
                              }))
                            }
                            aria-expanded={isOpen}
                            aria-label={`Detail audit ${row.id}`}
                            className="cursor-pointer rounded p-0.5 text-muted hover:text-ink"
                          >
                            {isOpen ? (
                              <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                            ) : (
                              <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                            )}
                          </button>
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap text-ink-secondary">
                          {row.created_at}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-1.5">
                            <span className="font-medium text-ink">
                              {row.actor || "anonymous"}
                            </span>
                            {validRole && <RoleBadge role={validRole} />}
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          <Badge
                            tone={
                              row.action.includes("FAIL") ||
                              row.action.includes("REJECT") ||
                              row.action.includes("RATE_LIMIT")
                                ? "danger"
                                : row.action.includes("OVERRIDE") ||
                                    row.action.includes("DELETE")
                                  ? "warn"
                                  : "info"
                            }
                          >
                            {row.action}
                          </Badge>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex items-center gap-2">
                            <code className="font-mono text-ink-secondary">
                              {row.target_type}
                              {row.target_id ? `:${row.target_id}` : ""}
                            </code>
                            {link && (
                              <Link
                                to={link.to}
                                className="inline-flex items-center gap-1 font-medium text-info hover:underline"
                              >
                                <ExternalLink className="h-3 w-3" aria-hidden="true" />
                                {link.label}
                              </Link>
                            )}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 font-mono text-muted">
                          {row.ip_address || "—"}
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="bg-inset/70">
                          <td colSpan={6} className="px-4 py-3">
                            <pre className="overflow-x-auto rounded border border-border bg-inset p-3 font-mono text-[11px] text-ink-secondary">
                              {prettyDetails(row.details_json)}
                            </pre>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
