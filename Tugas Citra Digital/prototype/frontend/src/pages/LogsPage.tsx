import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  Download,
  RefreshCw,
  Search,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import {
  alertToTone,
  formatDwell,
  toImageUrl,
  toLocalDateString,
} from "@/lib/format";
import {
  Badge,
  Button,
  ImageLightbox,
  PlateChip,
  useToast,
} from "@/components/ui";
import { LogQuickModal } from "@/components/LogQuickModal";
import type { QuickModalLog } from "@/components/LogQuickModal";
import type { AlertLevel } from "@/types/api";

interface LogPhoto {
  url: string;
  tag: string;
  time: string;
}

interface GroupedLogEntry {
  id: number;
  paired_id: number | null;
  is_paired: boolean;
  direction: "IN" | "OUT";
  in_date: string;
  in_time: string;
  out_date: string;
  out_time: string;
  plate_text: string;
  decision: string;
  driver: string;
  vendor: string;
  purpose: string;
  visit_category: string;
  dwell_minutes: number | null;
  photos: LogPhoto[];
  plate_crop_url: string | null;
  bc_doc_type: string;
  bc_doc_number: string;
  seal_number: string;
  fused_score: number;
  reason: string;
  created_at: string;
}

interface InsideVehicle {
  id: number;
  plate_text: string | null;
  visit_category: string;
  driver_or_guest_name: string;
  company_or_vendor: string;
  created_at: string;
  elapsed_minutes: number | null;
}

interface LogsApiResponse {
  filters: Record<string, string>;
  count: number;
  entries: GroupedLogEntry[];
  summary: {
    total: number;
    total_in: number;
    total_out: number;
    unclosed_in: number;
    cargo_bc: number;
    avg_dwell_minutes: number | null;
  };
  pagination: {
    page: number;
    per_page: number;
    total_count: number;
    total_pages: number;
    start: number;
    end: number;
    has_prev: boolean;
    has_next: boolean;
  };
  inside_vehicles: InsideVehicle[];
  decision_labels: Record<string, string>;
  decision_alerts: Record<string, AlertLevel>;
  visit_categories: string[];
  visit_category_labels: Record<string, string>;
  bc_doc_types: string[];
}

export function LogsPage() {
  const { role } = useAuth();
  const toast = useToast();
  const canAct = role === "admin" || role === "satpam";

  const [q, setQ] = useState("");
  const [direction, setDirection] = useState("");
  const [visitCategory, setVisitCategory] = useState(
    role === "beacukai" ? "CARGO_LOGISTIC" : "",
  );
  const [status, setStatus] = useState("");
  const [bcDocType, setBcDocType] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(1);
  const [perPage, setPerPage] = useState(50);

  const [data, setData] = useState<LogsApiResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [insideOpen, setInsideOpen] = useState(false);
  const [quickLog, setQuickLog] = useState<QuickModalLog | null>(null);
  const [lightbox, setLightbox] = useState<{ src: string; caption: string } | null>(
    null,
  );

  const buildQueryString = useCallback(
    (includePaging = true) => {
      const params = new URLSearchParams();
      if (q.trim()) params.set("q", q.trim());
      if (direction) params.set("direction", direction);
      if (visitCategory) params.set("visit_category", visitCategory);
      if (status) params.set("status", status);
      if (bcDocType) params.set("bc_doc_type", bcDocType);
      if (dateFrom) params.set("date_from", dateFrom);
      if (dateTo) params.set("date_to", dateTo);
      if (includePaging) {
        params.set("page", String(page));
        params.set("per_page", String(perPage));
      }
      return params.toString();
    },
    [q, direction, visitCategory, status, bcDocType, dateFrom, dateTo, page, perPage],
  );

  const fetchLogs = useCallback(async () => {
    setLoading(true);
    try {
      const qs = buildQueryString(true);
      const res = await api.get<LogsApiResponse>(`/api/logs?${qs}`);
      setData(res);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal memuat data log.",
      );
    } finally {
      setLoading(false);
    }
  }, [buildQueryString, toast]);

  useEffect(() => {
    void fetchLogs();
  }, [fetchLogs]);

  const applyDatePreset = (preset: "today" | "yesterday" | "7d" | "month" | "clear") => {
    const now = new Date();
    if (preset === "clear") {
      setDateFrom("");
      setDateTo("");
      setPage(1);
      return;
    }
    if (preset === "today") {
      const s = toLocalDateString(now);
      setDateFrom(s);
      setDateTo(s);
    } else if (preset === "yesterday") {
      const y = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1);
      const s = toLocalDateString(y);
      setDateFrom(s);
      setDateTo(s);
    } else if (preset === "7d") {
      const start = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6);
      setDateFrom(toLocalDateString(start));
      setDateTo(toLocalDateString(now));
    } else if (preset === "month") {
      const start = new Date(now.getFullYear(), now.getMonth(), 1);
      setDateFrom(toLocalDateString(start));
      setDateTo(toLocalDateString(now));
    }
    setPage(1);
  };

  const handleFilterSubmit = (e: FormEvent) => {
    e.preventDefault();
    setPage(1);
    void fetchLogs();
  };

  const summary = data?.summary;
  const pagination = data?.pagination;
  const entries = data?.entries || [];
  const insideVehicles = data?.inside_vehicles || [];
  const decisionLabels = data?.decision_labels || {};
  const decisionAlerts = data?.decision_alerts || {};
  const visitCategories = data?.visit_categories || [];
  const visitCategoryLabels = data?.visit_category_labels || {};
  const bcDocTypes = data?.bc_doc_types || [];

  const exportUrl = `/api/logs/export.csv?${buildQueryString(false)}`;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-ink">
            {role === "beacukai" ? "Log Bea Cukai (Kargo)" : "Log Kendaraan"}
          </h1>
          <p className="text-xs text-muted">
            Logbook berpasangan Masuk ↔ Keluar · Zona waktu WIB (GMT+7 Jakarta)
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void fetchLogs()}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Refresh
          </Button>
          <a
            href={exportUrl}
            className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-elevated px-3 text-xs font-medium text-ink hover:bg-inset"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Ekspor CSV
          </a>
        </div>
      </div>

      {/* Slim Inside Vehicles Banner */}
      <section className="rounded-lg border border-warn-border bg-surface">
        <button
          type="button"
          onClick={() => setInsideOpen((prev) => !prev)}
          aria-expanded={insideOpen}
          className="flex w-full cursor-pointer items-center justify-between gap-2 px-4 py-2.5 text-left"
        >
          <div className="flex items-center gap-2">
            <Badge tone="warn">{insideVehicles.length}</Badge>
            <span className="text-xs font-semibold text-ink">
              Kendaraan Masih di Dalam Area (Unclosed IN)
            </span>
          </div>
          {insideOpen ? (
            <ChevronUp className="h-4 w-4 text-muted" aria-hidden="true" />
          ) : (
            <ChevronDown className="h-4 w-4 text-muted" aria-hidden="true" />
          )}
        </button>
        {insideOpen && (
          <div className="border-t border-border p-3">
            {insideVehicles.length === 0 ? (
              <p className="text-xs text-muted">
                Tidak ada kendaraan yang tercatat masih berada di dalam area.
              </p>
            ) : (
              <div className="flex flex-wrap gap-2">
                {insideVehicles.map((v) => (
                  <Link
                    key={v.id}
                    to={`/logs/${v.id}`}
                    className="inline-flex items-center gap-2 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs hover:border-info"
                  >
                    <PlateChip plate={v.plate_text} />
                    <span className="text-muted tabular-nums">
                      {formatDwell(v.elapsed_minutes)}
                    </span>
                  </Link>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* 6-Metric Summary Strip */}
      <section
        aria-label="Ringkasan Filter Log"
        className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-6"
      >
        <div className="rounded-lg border border-border bg-surface p-3 tabular-nums">
          <div className="text-[11px] font-medium text-muted">Total Log</div>
          <div className="mt-0.5 text-xl font-bold text-ink">
            {summary?.total ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3 tabular-nums">
          <div className="text-[11px] font-medium text-muted">Masuk (IN)</div>
          <div className="mt-0.5 text-xl font-bold text-ok">
            {summary?.total_in ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3 tabular-nums">
          <div className="text-[11px] font-medium text-muted">Keluar (OUT)</div>
          <div className="mt-0.5 text-xl font-bold text-warn">
            {summary?.total_out ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3 tabular-nums">
          <div className="text-[11px] font-medium text-muted">Di Dalam Area</div>
          <div className="mt-0.5 text-xl font-bold text-danger">
            {summary?.unclosed_in ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3 tabular-nums">
          <div className="text-[11px] font-medium text-muted">Kargo / BC</div>
          <div className="mt-0.5 text-xl font-bold text-info">
            {summary?.cargo_bc ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3 tabular-nums">
          <div className="text-[11px] font-medium text-muted">Rata-rata Durasi</div>
          <div className="mt-0.5 text-lg font-bold text-ink">
            {formatDwell(summary?.avg_dwell_minutes)}
          </div>
        </div>
      </section>

      {/* Proportional Filter Bar + Date Presets */}
      <form
        onSubmit={handleFilterSubmit}
        className="space-y-3 rounded-lg border border-border bg-surface p-3.5"
      >
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-6">
          <div className="relative lg:col-span-2">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={q}
              onChange={(e) => {
                setQ(e.target.value);
                setPage(1);
              }}
              placeholder="Cari plat, sopir, vendor, no. BC, segel..."
              className="h-9 w-full rounded-md border border-border bg-inset pr-3 pl-8 text-xs text-ink placeholder:text-muted focus:border-info focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter arah"
            value={direction}
            onChange={(e) => {
              setDirection(e.target.value);
              setPage(1);
            }}
            className="h-9 rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
          >
            <option value="">Semua Arah</option>
            <option value="IN">Masuk (IN)</option>
            <option value="OUT">Keluar (OUT)</option>
          </select>

          <select
            aria-label="Filter kategori kunjungan"
            value={visitCategory}
            onChange={(e) => {
              setVisitCategory(e.target.value);
              setPage(1);
            }}
            className="h-9 rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
          >
            <option value="">Semua Kategori</option>
            {visitCategories.map((c) => (
              <option key={c} value={c}>
                {visitCategoryLabels[c] || c}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter status keputusan"
            value={status}
            onChange={(e) => {
              setStatus(e.target.value);
              setPage(1);
            }}
            className="h-9 rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
          >
            <option value="">Semua Status</option>
            <option value="UNCLOSED_IN">Masih di Dalam Area (Unclosed IN)</option>
            {Object.entries(decisionLabels).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter dokumen BC"
            value={bcDocType}
            onChange={(e) => {
              setBcDocType(e.target.value);
              setPage(1);
            }}
            className="h-9 rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
          >
            <option value="">Semua Dokumen BC</option>
            {bcDocTypes.map((bc) => (
              <option key={bc} value={bc}>
                {bc}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2.5 border-t border-border-subtle pt-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="date"
              aria-label="Dari tanggal"
              value={dateFrom}
              onChange={(e) => {
                setDateFrom(e.target.value);
                setPage(1);
              }}
              className="h-8 rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
            />
            <span className="text-xs text-muted">s.d.</span>
            <input
              type="date"
              aria-label="Sampai tanggal"
              value={dateTo}
              onChange={(e) => {
                setDateTo(e.target.value);
                setPage(1);
              }}
              className="h-8 rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
            />
            <Button variant="secondary" size="sm" onClick={() => applyDatePreset("today")}>
              Hari Ini
            </Button>
            <Button variant="secondary" size="sm" onClick={() => applyDatePreset("yesterday")}>
              Kemarin
            </Button>
            <Button variant="secondary" size="sm" onClick={() => applyDatePreset("7d")}>
              7 Hari
            </Button>
            <Button variant="secondary" size="sm" onClick={() => applyDatePreset("month")}>
              Bulan Ini
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                setQ("");
                setDirection("");
                setVisitCategory(role === "beacukai" ? "CARGO_LOGISTIC" : "");
                setStatus("");
                setBcDocType("");
                applyDatePreset("clear");
              }}
            >
              Reset
            </Button>
          </div>

          <div className="flex items-center gap-2">
            <select
              aria-label="Baris per halaman"
              value={perPage}
              onChange={(e) => {
                setPerPage(Number(e.target.value));
                setPage(1);
              }}
              className="h-8 rounded-md border border-border bg-inset px-2 text-xs text-ink"
            >
              <option value={25}>25 / hal</option>
              <option value={50}>50 / hal</option>
              <option value={100}>100 / hal</option>
            </select>
            <Button type="submit" variant="primary" size="sm">
              Terapkan
            </Button>
          </div>
        </div>
      </form>

      {/* Grouped IN <-> OUT Table */}
      <section className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="max-h-[65vh] overflow-auto">
          <table className="w-full border-collapse text-xs tabular-nums">
            <thead className="sticky top-0 z-20 bg-elevated text-[11px] font-semibold tracking-wider text-muted uppercase">
              <tr className="border-b border-border">
                <th className="px-3 py-2.5 text-left">Tanggal</th>
                <th className="px-3 py-2.5 text-left">Plat Nomor</th>
                <th className="px-3 py-2.5 text-left">Driver / Tamu</th>
                <th className="px-3 py-2.5 text-left">Vendor / Tujuan</th>
                <th className="px-3 py-2.5 text-left">Waktu (IN | OUT)</th>
                <th className="px-3 py-2.5 text-left">Foto</th>
                <th className="px-3 py-2.5 text-left">Dokumen / Status</th>
                <th className="px-3 py-2.5 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {loading ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-muted">
                    Memuat log kendaraan...
                  </td>
                </tr>
              ) : entries.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-muted">
                    Tidak ada log kendaraan yang cocok dengan filter aktif.
                  </td>
                </tr>
              ) : (
                entries.map((entry) => (
                  <tr
                    key={`${entry.id}-${entry.paired_id ?? "single"}`}
                    className="transition-colors hover:bg-elevated/70"
                  >
                    <td className="px-3 py-2.5 align-top whitespace-nowrap text-ink-secondary">
                      <div>IN: {entry.in_date}</div>
                      <div className="text-muted">OUT: {entry.out_date}</div>
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <PlateChip plate={entry.plate_text} />
                      <div className="mt-1 text-[11px] text-muted">
                        {visitCategoryLabels[entry.visit_category] || entry.visit_category}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 align-top text-ink">
                      {entry.driver || "—"}
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <div className="text-ink">{entry.vendor || "—"}</div>
                      {entry.purpose && (
                        <div className="text-[11px] text-muted">{entry.purpose}</div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 align-top whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <Badge tone="in">IN</Badge>
                        <span>{entry.in_time}</span>
                      </div>
                      <div className="mt-1 flex items-center gap-1.5">
                        <Badge tone="out">OUT</Badge>
                        <span>{entry.out_time}</span>
                      </div>
                      {entry.dwell_minutes !== null && (
                        <div className="mt-1 text-[11px] text-muted">
                          Durasi: {formatDwell(entry.dwell_minutes)}
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <div className="flex flex-wrap gap-1.5">
                        {entry.photos.length === 0 ? (
                          <span className="text-muted">—</span>
                        ) : (
                          entry.photos.map((p) => (
                            <button
                              key={p.url}
                              type="button"
                              onClick={() =>
                                setLightbox({
                                  src: toImageUrl(p.url) || p.url,
                                  caption: `Log #${entry.id} · ${entry.plate_text} · ${p.tag} (${p.time})`,
                                })
                              }
                              className="cursor-pointer overflow-hidden rounded border border-border bg-inset"
                              title={`Lihat foto ${p.tag}`}
                            >
                              <img
                                src={toImageUrl(p.url) || p.url}
                                alt={`Foto ${p.tag} ${entry.plate_text}`}
                                className="h-10 w-14 object-cover"
                              />
                            </button>
                          ))
                        )}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 align-top">
                      <Badge tone={alertToTone(decisionAlerts[entry.decision])}>
                        {decisionLabels[entry.decision] || entry.decision}
                      </Badge>
                      {(entry.bc_doc_type !== "NONE" || entry.bc_doc_number) && (
                        <div className="mt-1 text-[11px] text-ink-secondary">
                          {entry.bc_doc_type !== "NONE" ? entry.bc_doc_type : "Dok"}{" "}
                          {entry.bc_doc_number && (
                            <code className="font-mono">{entry.bc_doc_number}</code>
                          )}
                        </div>
                      )}
                      {entry.seal_number && (
                        <div className="text-[11px] text-muted">
                          Segel: <code className="font-mono">{entry.seal_number}</code>
                        </div>
                      )}
                    </td>
                    <td className="px-3 py-2.5 align-top text-right whitespace-nowrap">
                      <div className="flex flex-col items-end gap-1">
                        <Button
                          variant="secondary"
                          size="sm"
                          onClick={() =>
                            setQuickLog({
                              id: entry.id,
                              plate_text: entry.plate_text,
                              direction: entry.direction,
                              decision: entry.decision,
                              decision_label:
                                decisionLabels[entry.decision] || entry.decision,
                              fused_score: entry.fused_score,
                              reason: entry.reason,
                              created_at: entry.created_at,
                              paired_log_id: entry.paired_id,
                              snapshot_image_url: entry.photos[0]?.url || null,
                              plate_crop_url: entry.plate_crop_url,
                              driver_or_guest_name: entry.driver,
                              company_or_vendor: entry.vendor,
                              visit_category: entry.visit_category,
                            })
                          }
                        >
                          Ringkasan
                        </Button>
                        <Link
                          to={`/logs/${entry.id}`}
                          className="text-[11px] font-medium text-info hover:underline"
                        >
                          Detail #{entry.id}
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {pagination && pagination.total_count > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-elevated px-4 py-2.5 text-xs text-muted tabular-nums">
            <span>
              Menampilkan <strong className="text-ink">{pagination.start}–{pagination.end}</strong>{" "}
              dari <strong className="text-ink">{pagination.total_count}</strong> baris
              (Halaman {pagination.page}/{pagination.total_pages})
            </span>
            <div className="flex items-center gap-1.5">
              <Button
                variant="secondary"
                size="sm"
                disabled={!pagination.has_prev}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                leftIcon={<ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Sebelumnya
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={!pagination.has_next}
                onClick={() => setPage((p) => p + 1)}
                rightIcon={<ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Berikutnya
              </Button>
            </div>
          </div>
        )}
      </section>

      <LogQuickModal
        log={quickLog}
        onClose={() => setQuickLog(null)}
        canAct={canAct}
        onUpdated={() => void fetchLogs()}
      />

      <ImageLightbox
        open={Boolean(lightbox)}
        src={lightbox?.src || null}
        caption={lightbox?.caption}
        onClose={() => setLightbox(null)}
      />
    </div>
  );
}
