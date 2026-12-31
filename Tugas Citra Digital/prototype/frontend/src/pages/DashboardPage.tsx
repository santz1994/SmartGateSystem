import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Camera,
  ChevronDown,
  ChevronUp,
  Play,
  RefreshCw,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import {
  alertToTone,
  decisionToTone,
  formatScore,
  isUserInteractingWithForm,
} from "@/lib/format";
import { Badge, Button, PlateChip, useToast } from "@/components/ui";
import { LogQuickModal } from "@/components/LogQuickModal";
import type { QuickModalLog } from "@/components/LogQuickModal";
import type { DashboardSummary, GateDirection, GateLog } from "@/types/api";

interface SimulateResult {
  decision?: string;
  plate_text?: string | null;
  fused_score?: number;
  direction?: GateDirection;
  log_id?: number | null;
  reason?: string;
}

export function DashboardPage() {
  const { role } = useAuth();
  const toast = useToast();

  const [data, setData] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [quickLog, setQuickLog] = useState<QuickModalLog | null>(null);

  // Admin 4CH Simulator state
  const [simOpen, setSimOpen] = useState(false);
  const [simPlate, setSimPlate] = useState("B 1234 XYZ");
  const [simDirection, setSimDirection] = useState<GateDirection>("IN");
  const [simMode, setSimMode] = useState<"4ch" | "2ch" | "assist">("4ch");
  const [simVehicle, setSimVehicle] = useState("car");
  const [simHard, setSimHard] = useState(false);
  const [simLoading, setSimLoading] = useState(false);
  const [simResult, setSimResult] = useState<SimulateResult | null>(null);

  const fetchSummary = useCallback(async (force = false) => {
    if (!force && (quickLog !== null || isUserInteractingWithForm())) {
      return;
    }
    try {
      const res = await api.get<DashboardSummary>("/api/dashboard/summary");
      setData(res);
    } catch (err) {
      if (force) {
        toast.error(
          err instanceof ApiError ? err.message : "Gagal memuat ringkasan dashboard.",
        );
      }
    } finally {
      setLoading(false);
    }
  }, [quickLog, toast]);

  useEffect(() => {
    void fetchSummary(true);
  }, [fetchSummary]);

  useEffect(() => {
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") {
        void fetchSummary(false);
      }
    }, 3000);
    return () => window.clearInterval(id);
  }, [fetchSummary]);

  const handleSimulate = async (e: FormEvent) => {
    e.preventDefault();
    setSimLoading(true);
    try {
      const res = await api.post<SimulateResult>("/api/simulate", {
        plate: simPlate.trim() || "B 1234 XYZ",
        direction: simDirection,
        mode: simMode,
        vehicle: simVehicle,
        hard: simHard,
      });
      setSimResult(res);
      toast.success(
        `Simulasi selesai: ${res.plate_text || "—"} (${res.decision || "OK"})`,
      );
      void fetchSummary(true);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Simulasi gagal dijalankan.",
      );
    } finally {
      setSimLoading(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="rounded-lg border border-border bg-surface p-8 text-center text-sm text-muted">
        Memuat ringkasan operasional gerbang...
      </div>
    );
  }

  const stats = data?.stats || {};
  const cameras = data?.cameras || [];
  const pending = data?.pending || [];
  const recentLogs = data?.recent_logs || [];
  const decisionStats = data?.decision_stats || {};
  const decisionLabels = data?.decision_labels || {};
  const decisionAlerts = data?.decision_alerts || {};
  const canOperate = Boolean(data?.permissions.can_operate);
  const isAdmin = Boolean(data?.permissions.is_admin);

  const openQuickModal = (row: GateLog) => {
    setQuickLog({
      ...row,
      decision_label: decisionLabels[row.decision] || row.decision,
    });
  };

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-ink">
            Dashboard Operasional
          </h1>
          <p className="text-xs text-muted">
            Pemantauan log otorisasi gerbang TNKB secara real-time · Auto-refresh 3 detik
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void fetchSummary(true)}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Refresh
          </Button>
          {canOperate && (
            <Link
              to="/camera"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-primary bg-primary px-3 text-xs font-medium text-primary-fg hover:bg-primary-hover"
            >
              <Camera className="h-3.5 w-3.5" aria-hidden="true" />
              Buka Live 4CH
            </Link>
          )}
        </div>
      </div>

      {/* KPI Strip */}
      <section
        aria-label="Ringkasan KPI Gerbang"
        className="grid grid-cols-2 gap-3 lg:grid-cols-5"
      >
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">Di Dalam Area (IN)</div>
          <div className="mt-1 text-2xl font-bold text-warn">
            {stats.UNCLOSED_IN ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            Kargo: {stats.UNCLOSED_CARGO_IN ?? 0} · Tamu/Dinas:{" "}
            {stats.ACTIVE_GUEST_COMPANY ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">Menunggu Satpam</div>
          <div className="mt-1 text-2xl font-bold text-danger">
            {pending.length}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            Perlu verifikasi manual
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">Total Log Tercatat</div>
          <div className="mt-1 text-2xl font-bold text-info">
            {stats.TOTAL ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            Kargo hari ini: {stats.CARGO_TODAY ?? 0}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">Master Kendaraan</div>
          <div className="mt-1 text-2xl font-bold text-ok">
            {stats.VEHICLES ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">Aktif terdaftar</div>
        </div>
        <div className="col-span-2 rounded-lg border border-border bg-surface p-3.5 tabular-nums lg:col-span-1">
          <div className="text-xs font-medium text-muted">Jadwal / Izin Aktif</div>
          <div className="mt-1 text-2xl font-bold text-ink">
            {stats.ACTIVE_BOOKINGS ?? 0}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">Berlaku saat ini</div>
        </div>
      </section>

      {/* 4CH Camera Health Bar */}
      <section
        aria-label="Status 4 Kanal Kamera"
        className="rounded-lg border border-border bg-surface p-3.5"
      >
        <div className="mb-2.5 flex items-center justify-between">
          <h2 className="text-xs font-semibold tracking-wider text-muted uppercase">
            Kesehatan Kamera 4CH
          </h2>
          {isAdmin && (
            <Link
              to="/cameras/settings"
              className="text-xs font-medium text-info hover:underline"
            >
              Atur Kamera &amp; ROI
            </Link>
          )}
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {cameras.map((cam) => {
            const live = (cam.live_status || cam.status || "OFFLINE").toUpperCase();
            const tone = !cam.is_active
              ? "neutral"
              : live === "ONLINE"
                ? "ok"
                : live === "DEGRADED"
                  ? "warn"
                  : "danger";
            return (
              <div
                key={cam.id}
                className="flex items-center justify-between gap-2 rounded-md border border-border-subtle bg-elevated px-3 py-2"
              >
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-ink">
                    {cam.name}
                  </div>
                  <div className="mt-0.5 flex items-center gap-1.5 text-[11px] text-muted">
                    <span className="font-mono">{cam.code}</span>
                    <span>·</span>
                    <span>{cam.direction}</span>
                    <span>·</span>
                    <span>{cam.source_type.toUpperCase()}</span>
                  </div>
                </div>
                <Badge tone={tone}>{cam.is_active ? live : "NONAKTIF"}</Badge>
              </div>
            );
          })}
        </div>
      </section>

      {/* 65% Main Column / 35% Side Column */}
      <div className="grid gap-4 lg:grid-cols-12">
        {/* Main Column (65% -> 8/12) */}
        <div className="min-w-0 space-y-4 lg:col-span-8">
          {/* Pending Guard Queue */}
          <section className="rounded-lg border border-border bg-surface">
            <div className="flex items-center justify-between border-b border-border px-4 py-3">
              <div className="flex items-center gap-2">
                <AlertTriangle
                  className="h-4 w-4 text-warn"
                  aria-hidden="true"
                />
                <h2 className="text-sm font-semibold text-ink">
                  Menunggu Tindakan Satpam
                </h2>
              </div>
              <Badge tone={pending.length > 0 ? "warn" : "ok"}>
                {pending.length} antrean
              </Badge>
            </div>
            <div className="p-3">
              {!canOperate ? (
                <p className="py-4 text-center text-xs text-muted">
                  Mode baca saja ({role === "beacukai" ? "Bea Cukai" : "HRGA"}).
                  Antrean tindakan gerbang hanya dikelola oleh Satpam dan Admin.
                </p>
              ) : pending.length === 0 ? (
                <p className="py-4 text-center text-xs text-muted">
                  Tidak ada kendaraan yang menunggu verifikasi satpam saat ini.
                </p>
              ) : (
                <div className="divide-y divide-border-subtle">
                  {pending.map((item) => (
                    <div
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-2 py-2.5 first:pt-0 last:pb-0"
                    >
                      <div className="flex flex-wrap items-center gap-2">
                        <PlateChip plate={item.plate_text} />
                        <Badge tone={item.direction === "OUT" ? "out" : "in"}>
                          {item.direction}
                        </Badge>
                        <Badge tone={decisionToTone(item.decision)}>
                          {decisionLabels[item.decision] || item.decision}
                        </Badge>
                        <span className="text-xs text-muted tabular-nums">
                          Skor {formatScore(item.fused_score)} · {item.created_at}
                        </span>
                      </div>
                      <Button
                        variant="warning"
                        size="sm"
                        onClick={() => openQuickModal(item)}
                      >
                        Tindaklanjuti
                      </Button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* Recent Logs */}
          <section className="overflow-hidden rounded-lg border border-border bg-surface">
            <div className="flex items-center justify-between border-b border-border px-4 py-3">
              <h2 className="text-sm font-semibold text-ink">
                {role === "beacukai" ? "Log Kargo Terbaru" : "Log Terbaru"}
              </h2>
              <Link
                to="/logs"
                className="text-xs font-medium text-info hover:underline"
              >
                Lihat Semua Log →
              </Link>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-xs tabular-nums">
                <thead className="bg-elevated text-[11px] font-semibold tracking-wider text-muted uppercase">
                  <tr className="border-b border-border">
                    <th className="px-3.5 py-2.5 text-left">Waktu</th>
                    <th className="px-3.5 py-2.5 text-left">Arah</th>
                    <th className="px-3.5 py-2.5 text-left">Plat TNKB</th>
                    <th className="px-3.5 py-2.5 text-left">Keputusan</th>
                    <th className="px-3.5 py-2.5 text-right">Skor</th>
                    <th className="px-3.5 py-2.5 text-right">Aksi</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-subtle">
                  {recentLogs.length === 0 ? (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-4 py-8 text-center text-muted"
                      >
                        {role === "beacukai"
                          ? "Belum ada log kendaraan kargo/logistik tercatat."
                          : "Belum ada aktivitas log kendaraan."}
                      </td>
                    </tr>
                  ) : (
                    recentLogs.map((row) => (
                      <tr
                        key={row.id}
                        className="transition-colors hover:bg-elevated/70"
                      >
                        <td className="px-3.5 py-2 whitespace-nowrap text-ink-secondary">
                          {row.created_at}
                        </td>
                        <td className="px-3.5 py-2">
                          <Badge tone={row.direction === "OUT" ? "out" : "in"}>
                            {row.direction}
                          </Badge>
                        </td>
                        <td className="px-3.5 py-2">
                          <PlateChip plate={row.plate_text} />
                        </td>
                        <td className="px-3.5 py-2">
                          <Badge tone={alertToTone(decisionAlerts[row.decision])}>
                            {decisionLabels[row.decision] || row.decision}
                          </Badge>
                        </td>
                        <td className="px-3.5 py-2 text-right font-mono text-ink">
                          {formatScore(row.fused_score)}
                        </td>
                        <td className="px-3.5 py-2 text-right">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => openQuickModal(row)}
                          >
                            Ringkasan
                          </Button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </div>

        {/* Side Column (35% -> 4/12) */}
        <div className="min-w-0 space-y-4 lg:col-span-4">
          {/* Decision Stats */}
          <section className="rounded-lg border border-border bg-surface p-4">
            <h2 className="text-sm font-semibold text-ink">
              Statistik Keputusan
            </h2>
            <p className="mt-0.5 text-xs text-muted">
              Distribusi otorisasi aplikasi pada seluruh log gerbang.
            </p>
            <dl className="mt-3 divide-y divide-border-subtle text-xs tabular-nums">
              {Object.entries(decisionLabels).map(([key, label]) => (
                <div
                  key={key}
                  className="flex items-center justify-between py-2"
                >
                  <dt className="flex items-center gap-2">
                    <Badge tone={alertToTone(decisionAlerts[key])}>{label}</Badge>
                  </dt>
                  <dd className="font-mono text-sm font-bold text-ink">
                    {decisionStats[key] ?? 0}
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          {/* Admin-only Collapsible 4CH Simulator */}
          {isAdmin && (
            <section className="rounded-lg border border-border bg-surface">
              <button
                type="button"
                onClick={() => setSimOpen((prev) => !prev)}
                aria-expanded={simOpen}
                className="flex w-full cursor-pointer items-center justify-between px-4 py-3 text-left"
              >
                <div>
                  <div className="text-sm font-semibold text-ink">
                    Simulator Multi-Kamera 4CH
                  </div>
                  <div className="text-[11px] text-muted">
                    Uji pipeline deteksi &amp; pencatatan (Khusus Admin)
                  </div>
                </div>
                {simOpen ? (
                  <ChevronUp className="h-4 w-4 text-muted" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-4 w-4 text-muted" aria-hidden="true" />
                )}
              </button>

              {simOpen && (
                <form
                  onSubmit={(e) => void handleSimulate(e)}
                  className="space-y-3 border-t border-border p-4"
                >
                  <div>
                    <label
                      htmlFor="sim-plate"
                      className="mb-1 block text-xs font-medium text-ink-secondary"
                    >
                      Nomor Plat Simulasi
                    </label>
                    <input
                      id="sim-plate"
                      type="text"
                      value={simPlate}
                      onChange={(e) => setSimPlate(e.target.value.toUpperCase())}
                      list="sim-active-plates"
                      className="h-9 w-full rounded-md border border-border bg-inset px-3 font-mono text-sm text-ink focus:border-info focus:outline-none"
                    />
                    <datalist id="sim-active-plates">
                      {(data?.vehicles || []).map((v) => (
                        <option key={v.plate_number} value={v.plate_number}>
                          {v.owner_name}
                        </option>
                      ))}
                    </datalist>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label
                        htmlFor="sim-dir"
                        className="mb-1 block text-xs font-medium text-ink-secondary"
                      >
                        Arah
                      </label>
                      <select
                        id="sim-dir"
                        value={simDirection}
                        onChange={(e) =>
                          setSimDirection(e.target.value as GateDirection)
                        }
                        className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
                      >
                        <option value="IN">Masuk (IN)</option>
                        <option value="OUT">Keluar (OUT)</option>
                      </select>
                    </div>
                    <div>
                      <label
                        htmlFor="sim-mode"
                        className="mb-1 block text-xs font-medium text-ink-secondary"
                      >
                        Mode Kamera
                      </label>
                      <select
                        id="sim-mode"
                        value={simMode}
                        onChange={(e) =>
                          setSimMode(e.target.value as "4ch" | "2ch" | "assist")
                        }
                        className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
                      >
                        <option value="4ch">4CH Standard</option>
                        <option value="2ch">2CH Pair</option>
                        <option value="assist">Cross-Lane Assist</option>
                      </select>
                    </div>
                  </div>

                  <div className="grid grid-cols-2 items-center gap-2.5">
                    <div>
                      <label
                        htmlFor="sim-vehicle"
                        className="mb-1 block text-xs font-medium text-ink-secondary"
                      >
                        Jenis Kendaraan
                      </label>
                      <select
                        id="sim-vehicle"
                        value={simVehicle}
                        onChange={(e) => setSimVehicle(e.target.value)}
                        className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-xs text-ink focus:border-info focus:outline-none"
                      >
                        <option value="car">Mobil</option>
                        <option value="motorcycle">Motor</option>
                        <option value="truck">Truk</option>
                      </select>
                    </div>
                    <label className="mt-4 flex cursor-pointer items-center gap-2 text-xs text-ink-secondary">
                      <input
                        type="checkbox"
                        checked={simHard}
                        onChange={(e) => setSimHard(e.target.checked)}
                        className="h-4 w-4 rounded border-border bg-inset"
                      />
                      Kondisi sulit (blur/gelap)
                    </label>
                  </div>

                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    loading={simLoading}
                    className="w-full"
                    leftIcon={<Play className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Jalankan Simulasi
                  </Button>

                  {simResult && (
                    <div className="rounded-md border border-border bg-elevated p-2.5 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <PlateChip plate={simResult.plate_text} />
                        <Badge tone={decisionToTone(simResult.decision)}>
                          {simResult.decision || "—"}
                        </Badge>
                      </div>
                      <div className="mt-1.5 text-muted">
                        Skor {formatScore(simResult.fused_score)} ·{" "}
                        {simResult.reason || "Evaluasi selesai"}
                      </div>
                      {simResult.log_id && (
                        <Link
                          to={`/logs/${simResult.log_id}`}
                          className="mt-1 inline-block font-medium text-info hover:underline"
                        >
                          Buka Log #{simResult.log_id} →
                        </Link>
                      )}
                    </div>
                  )}
                </form>
              )}
            </section>
          )}
        </div>
      </div>

      <LogQuickModal
        log={quickLog}
        onClose={() => setQuickLog(null)}
        canAct={canOperate}
        onUpdated={() => void fetchSummary(true)}
      />
    </div>
  );
}
