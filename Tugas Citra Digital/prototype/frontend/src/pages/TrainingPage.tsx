import { useCallback, useEffect, useState } from "react";
import { Cpu, Maximize2, RefreshCw } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import {
  Badge,
  Button,
  ConfirmDialog,
  ImageLightbox,
  useToast,
} from "@/components/ui";

interface VariantMetrics {
  test_map50?: number;
  plate_test_map50?: number | null;
  onnx_cpu_avg_ms?: number;
  onnx_cpu_p95_ms?: number;
  valid_format_rate?: number;
}

interface VariantInfo {
  ready: boolean;
  generation?: string;
  num_classes?: number;
  onnx_ready?: boolean;
  onnx_size_mb?: number;
  size_mb?: number;
  metrics?: VariantMetrics;
}

interface TrainingSummaryResponse {
  run_name: string;
  active_variant: string;
  variants: Record<string, VariantInfo>;
  epochs: Array<Record<string, string>>;
  latest: Record<string, string> | null;
  plot_urls: Array<{ name: string; url: string }>;
  weights_ready: boolean;
  weights_size_mb: number;
  onnx_ready: boolean;
  onnx_size_mb: number;
  ocr_backend: string;
  plate_backend: {
    backend?: string;
    runtime?: string;
    generation?: string;
    num_classes?: number;
    weights?: string;
  };
  model_info: {
    ready?: boolean;
    multi_class?: boolean;
    generation?: string;
    num_classes?: number;
  };
  summary: {
    test?: { mAP50?: number; mAP50_95?: number };
    test_per_class?: Record<string, { mAP50?: number }>;
    onnx_cpu_benchmark?: {
      avg_ms?: number;
      avg_latency_ms?: number;
      p95_ms?: number;
      p95_latency_ms?: number;
    };
    vehicle_first_gate_benchmark?: {
      unseen_fast_exit_count?: number;
      unseen_hard_negative_count?: number;
      hard_negative_ocr_calls?: number;
      test_fast_exit_skipped?: number;
      test_images?: number;
    };
    ocr_and_gate_benchmark?: {
      valid_format_rate?: number;
      valid_indonesian_format_count?: number;
      total_detected_plates?: number;
      avg_end_to_end_latency_ms?: number;
      p95_end_to_end_latency_ms?: number;
    };
  };
}

export function TrainingPage() {
  const toast = useToast();
  const [data, setData] = useState<TrainingSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedVariant, setSelectedVariant] = useState("");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [switching, setSwitching] = useState(false);
  const [lightbox, setLightbox] = useState<{ src: string; caption: string } | null>(
    null,
  );

  const fetchSummary = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<TrainingSummaryResponse>("/api/training/summary");
      setData(res);
      setSelectedVariant(res.active_variant);
    } catch (err) {
      toast.error(
        err instanceof ApiError
          ? err.message
          : "Gagal memuat ringkasan training.",
      );
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void fetchSummary();
  }, [fetchSummary]);

  const handleConfirmSwitch = async () => {
    if (!selectedVariant) return;
    setSwitching(true);
    try {
      await api.post("/api/settings", { yolo_variant: selectedVariant });
      toast.success(`Model aktif diperbarui ke ${selectedVariant}.`);
      setConfirmOpen(false);
      void fetchSummary();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal mengganti model YOLO.",
      );
    } finally {
      setSwitching(false);
    }
  };

  if (loading && !data) {
    return (
      <div className="rounded-lg border border-border bg-surface p-8 text-center text-sm text-muted">
        Memuat ringkasan training &amp; benchmark model...
      </div>
    );
  }

  if (!data) return null;

  const sum = data.summary || {};
  const cpuB = sum.onnx_cpu_benchmark || {};
  const gateB = sum.vehicle_first_gate_benchmark || {};
  const ocrB = sum.ocr_and_gate_benchmark || {};
  const plateCls = sum.test_per_class?.["number-plate"];
  const mi = data.model_info || {};
  const reversedEpochs = [...(data.epochs || [])].reverse();

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Cpu className="h-5 w-5 text-info" aria-hidden="true" />
          <h1 className="text-lg font-bold tracking-tight text-ink">
            Training {data.active_variant.toUpperCase()} —{" "}
            <code className="font-mono text-sm text-info">{data.run_name}</code>
          </h1>
          {mi.multi_class ? (
            <Badge tone="ok">
              {(mi.generation || "v8").toUpperCase()} Multi-Class · {mi.num_classes} kelas
            </Badge>
          ) : (
            <Badge tone="warn">Legacy / Fallback</Badge>
          )}
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => void fetchSummary()}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
        >
          Refresh Status
        </Button>
      </div>

      {/* 4-Metric KPI Strip */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">Test mAP@50 (6 Kelas)</div>
          <div className="mt-1 text-2xl font-bold text-info">
            {((sum.test?.mAP50 || 0) * 100).toFixed(2)}%
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            mAP@50-95: {((sum.test?.mAP50_95 || 0) * 100).toFixed(2)}%
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">
            Plat mAP@50 (number-plate)
          </div>
          <div className="mt-1 text-2xl font-bold text-ok">
            {plateCls?.mAP50 !== undefined
              ? `${(plateCls.mAP50 * 100).toFixed(2)}%`
              : "—"}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            Epoch tercapai: {data.epochs.length}
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">
            ONNX CPU 1-Thread (Avg)
          </div>
          <div className="mt-1 text-2xl font-bold text-warn">
            {cpuB.avg_ms ?? cpuB.avg_latency_ms ?? "—"} ms
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            P95: {cpuB.p95_ms ?? cpuB.p95_latency_ms ?? "—"} ms
          </div>
        </div>
        <div className="rounded-lg border border-border bg-surface p-3.5 tabular-nums">
          <div className="text-xs font-medium text-muted">
            Vehicle-First Gate Skip
          </div>
          <div className="mt-1 text-2xl font-bold text-ok">
            {gateB.unseen_fast_exit_count !== undefined
              ? `${gateB.unseen_fast_exit_count}/${gateB.unseen_hard_negative_count ?? 0}`
              : "—"}
          </div>
          <div className="mt-0.5 text-[11px] text-muted">
            {gateB.hard_negative_ocr_calls ?? 0} panggilan OCR hard-neg
          </div>
        </div>
      </section>

      {/* 2-Column Benchmark & Model Switcher */}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-lg border border-border bg-surface p-4">
          <h2 className="text-sm font-semibold text-ink">
            Detail Benchmark &amp; Runtime
          </h2>
          <p className="mt-1 text-xs text-muted">
            Dataset v8 Multi-Class (6 kelas, Vehicle-First, Perpol No. 7 Tahun 2021).
            Inferensi produksi CPU-only menggunakan <code className="font-mono">best.onnx</code>.
          </p>
          <dl className="mt-3 divide-y divide-border-subtle text-xs tabular-nums">
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Bobot ONNX (best.onnx)</dt>
              <dd>
                {data.onnx_ready ? (
                  <Badge tone="ok">Siap ({data.onnx_size_mb} MB)</Badge>
                ) : (
                  <Badge tone="warn">Belum ada</Badge>
                )}
              </dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Bobot Fallback (best.pt)</dt>
              <dd>
                {data.weights_ready ? (
                  <Badge tone="ok">Siap ({data.weights_size_mb} MB)</Badge>
                ) : (
                  <Badge tone="warn">Belum ada</Badge>
                )}
              </dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">OCR Backend Aktif</dt>
              <dd className="font-mono text-ink">{data.ocr_backend}</dd>
            </div>
            {ocrB.valid_format_rate !== undefined && (
              <div className="flex justify-between gap-2 py-2">
                <dt className="text-muted">Valid Format OCR</dt>
                <dd className="font-mono text-ink">
                  {(ocrB.valid_format_rate * 100).toFixed(2)}% (
                  {ocrB.valid_indonesian_format_count ?? 0}/
                  {ocrB.total_detected_plates ?? 0})
                </dd>
              </div>
            )}
          </dl>
        </section>

        <section className="rounded-lg border border-border bg-surface p-4">
          <h2 className="text-sm font-semibold text-ink">
            Pilih Model Deteksi Aktif
          </h2>
          <p className="mt-1 text-xs text-muted">
            Bandingkan YOLOv11n vs YOLOv8n tanpa mengubah kode. Bobot dimuat ulang otomatis.
          </p>

          <div className="mt-3 space-y-2.5">
            {Object.entries(data.variants).map(([name, info]) => {
              const isSelected = selectedVariant === name;
              const isActive = data.active_variant === name;
              return (
                <label
                  key={name}
                  className={`flex cursor-pointer flex-col gap-1 rounded-md border p-3 transition-colors ${
                    isSelected
                      ? "border-info bg-elevated"
                      : "border-border bg-inset/40 hover:bg-elevated/60"
                  } ${!info.ready ? "cursor-not-allowed opacity-55" : ""}`}
                >
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <input
                      type="radio"
                      name="yolo_variant"
                      value={name}
                      checked={isSelected}
                      disabled={!info.ready}
                      onChange={() => setSelectedVariant(name)}
                    />
                    <strong className="font-mono text-sm text-ink">{name}</strong>
                    {isActive && <Badge tone="ok">Aktif</Badge>}
                    {info.ready ? (
                      <Badge tone="neutral">
                        {(info.generation || "v8").toUpperCase()} ·{" "}
                        {info.num_classes ?? 6} kelas ·{" "}
                        {info.onnx_ready
                          ? `ONNX ${info.onnx_size_mb} MB`
                          : `${info.size_mb} MB`}
                      </Badge>
                    ) : (
                      <Badge tone="warn">Bobot belum ada</Badge>
                    )}
                  </div>
                  {info.metrics && (
                    <div className="pl-5 text-[11px] text-muted tabular-nums">
                      Test mAP@50 {((info.metrics.test_map50 || 0) * 100).toFixed(2)}%
                      {info.metrics.plate_test_map50 !== undefined &&
                        info.metrics.plate_test_map50 !== null &&
                        ` (plat ${(info.metrics.plate_test_map50 * 100).toFixed(2)}%)`}
                      {info.metrics.onnx_cpu_avg_ms
                        ? ` · ONNX ${info.metrics.onnx_cpu_avg_ms} ms`
                        : ""}
                    </div>
                  )}
                </label>
              );
            })}
          </div>

          <Button
            variant="primary"
            size="sm"
            className="mt-3 w-full"
            disabled={!selectedVariant || selectedVariant === data.active_variant}
            onClick={() => setConfirmOpen(true)}
          >
            Aktifkan Model Terpilih
          </Button>
        </section>
      </div>

      {/* Bounded Scrollable 70-Epoch Table */}
      <section className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">
            Riwayat Epoch ({data.epochs.length})
          </h2>
          <span className="text-xs text-muted">
            Urutan terbaru di atas · Header terkunci
          </span>
        </div>
        <div className="max-h-80 overflow-auto">
          <table className="w-full border-collapse text-xs tabular-nums">
            <thead className="sticky top-0 z-20 bg-elevated text-[11px] font-semibold tracking-wider text-muted uppercase">
              <tr className="border-b border-border">
                <th className="px-3 py-2 text-left">Epoch</th>
                <th className="px-3 py-2 text-right">Waktu (s)</th>
                <th className="px-3 py-2 text-right">box_loss</th>
                <th className="px-3 py-2 text-right">cls_loss</th>
                <th className="px-3 py-2 text-right">Precision</th>
                <th className="px-3 py-2 text-right">Recall</th>
                <th className="px-3 py-2 text-right">mAP@50</th>
                <th className="px-3 py-2 text-right">mAP@50-95</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle font-mono">
              {reversedEpochs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-4 py-6 text-center font-sans text-muted">
                    Belum ada data results.csv untuk varian ini.
                  </td>
                </tr>
              ) : (
                reversedEpochs.map((ep, idx) => (
                  <tr key={ep.epoch || idx} className="hover:bg-elevated/70">
                    <td className="px-3 py-2 font-semibold text-ink">{ep.epoch}</td>
                    <td className="px-3 py-2 text-right text-muted">{ep.time || "—"}</td>
                    <td className="px-3 py-2 text-right text-ink-secondary">
                      {ep["train/box_loss"] || "—"}
                    </td>
                    <td className="px-3 py-2 text-right text-ink-secondary">
                      {ep["train/cls_loss"] || "—"}
                    </td>
                    <td className="px-3 py-2 text-right text-ink">
                      {ep["metrics/precision(B)"] || "—"}
                    </td>
                    <td className="px-3 py-2 text-right text-ink">
                      {ep["metrics/recall(B)"] || "—"}
                    </td>
                    <td className="px-3 py-2 text-right font-semibold text-ok">
                      {ep["metrics/mAP50(B)"] || "—"}
                    </td>
                    <td className="px-3 py-2 text-right text-info">
                      {ep["metrics/mAP50-95(B)"] || "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Evaluation Plots Grid */}
      {data.plot_urls.length > 0 && (
        <section className="rounded-lg border border-border bg-surface p-4">
          <h2 className="mb-3 text-sm font-semibold text-ink">
            Plot Evaluasi Training
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {data.plot_urls.map((plot) => (
              <button
                key={plot.name}
                type="button"
                onClick={() =>
                  setLightbox({
                    src: plot.url,
                    caption: `${data.run_name} · ${plot.name}`,
                  })
                }
                className="group relative flex cursor-pointer flex-col overflow-hidden rounded-md border border-border bg-elevated text-left"
              >
                <img
                  src={plot.url}
                  alt={plot.name}
                  className="h-44 w-full bg-inset object-contain p-2"
                />
                <div className="flex items-center justify-between border-t border-border-subtle px-3 py-2 text-xs">
                  <code className="font-mono text-ink">{plot.name}</code>
                  <Maximize2 className="h-3.5 w-3.5 text-muted" aria-hidden="true" />
                </div>
              </button>
            ))}
          </div>
        </section>
      )}

      <ConfirmDialog
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        onConfirm={() => void handleConfirmSwitch()}
        title="Konfirmasi Ganti Model YOLO"
        message={`Aktifkan model deteksi "${selectedVariant}" untuk seluruh kamera produksi? Bobot akan dimuat ulang segera.`}
        confirmLabel="Ya, Aktifkan Model"
        tone="primary"
        loading={switching}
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
