import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Check,
  Maximize2,
  Printer,
  Save,
  Upload,
  XCircle,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { alertToTone, formatScore, toImageUrl } from "@/lib/format";
import {
  Badge,
  Button,
  ConfirmDialog,
  ImageLightbox,
  PlateChip,
  useToast,
} from "@/components/ui";
import type {
  AlertLevel,
  CameraStatus,
  GateDirection,
  GateLog,
  PipelineStage,
} from "@/types/api";

interface DetectionEventRow {
  id: number;
  camera_code: string | null;
  source: string;
  direction: string | null;
  plate_text: string | null;
  plate_confidence: number;
  fused_score: number;
  sharpness: number;
  is_best_frame: number;
  ocr_backend: string | null;
  vehicle_class: string | null;
  created_at: string;
}

interface LogDetailResponse {
  log: GateLog;
  paired_log: GateLog | null;
  primary_device: CameraStatus | null;
  dwell_minutes: number | null;
  dwell_label: string;
  events: DetectionEventRow[];
  stages: PipelineStage[];
  plate_crop_url: string | null;
  pending: boolean;
  can_act: boolean;
  decision_labels: Record<string, string>;
  decision_alerts: Record<string, AlertLevel>;
  visit_categories: string[];
  visit_category_labels: Record<string, string>;
  bc_doc_types: string[];
}

export function LogDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { showStickerUi, role } = useAuth();
  const toast = useToast();

  const [detail, setDetail] = useState<LogDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Guard action & metadata form
  const [direction, setDirection] = useState<GateDirection>("IN");
  const [visitCategory, setVisitCategory] = useState("GUEST");
  const [driverName, setDriverName] = useState("");
  const [vendor, setVendor] = useState("");
  const [purpose, setPurpose] = useState("");
  const [bcDocType, setBcDocType] = useState("NONE");
  const [bcDocNumber, setBcDocNumber] = useState("");
  const [sealNumber, setSealNumber] = useState("");
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [rejectConfirmOpen, setRejectConfirmOpen] = useState(false);

  // Photo upload
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoUploading, setPhotoUploading] = useState(false);

  // Lightbox
  const [lightbox, setLightbox] = useState<{ src: string; caption: string } | null>(
    null,
  );

  const fetchDetail = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.get<LogDetailResponse>(`/api/logs/${id}`);
      setDetail(res);
      setDirection(res.log.direction || "IN");
      setVisitCategory(res.log.visit_category || "GUEST");
      setDriverName(res.log.driver_or_guest_name || "");
      setVendor(res.log.company_or_vendor || "");
      setPurpose(res.log.visit_purpose_or_host || "");
      setBcDocType(res.log.bc_doc_type || "NONE");
      setBcDocNumber(res.log.bc_doc_number || "");
      setSealNumber(res.log.seal_number || "");
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Log kendaraan tidak ditemukan.",
      );
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void fetchDetail();
  }, [fetchDetail]);

  const submitGuardAction = async (action: "bypass" | "reject" | "update") => {
    if (!detail) return;
    if (action === "bypass" && !note.trim()) {
      toast.error("Catatan audit wajib diisi untuk tindakan Bypass.");
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.post<{ ok: boolean; message: string }>(
        `/api/logs/${detail.log.id}/action`,
        {
          action,
          note: note.trim(),
          direction,
          visit_category: visitCategory,
          driver_or_guest_name: driverName.trim(),
          company_or_vendor: vendor.trim(),
          visit_purpose_or_host: purpose.trim(),
          bc_doc_type: bcDocType,
          bc_doc_number: bcDocNumber.trim(),
          seal_number: sealNumber.trim(),
        },
      );
      toast.success(res.message || "Perubahan log berhasil disimpan.");
      setRejectConfirmOpen(false);
      void fetchDetail();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal menyimpan tindakan.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handlePhotoUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!detail || !photoFile) {
      toast.warning("Pilih berkas foto terlebih dahulu.");
      return;
    }
    setPhotoUploading(true);
    try {
      const fd = new FormData();
      fd.append("photo", photoFile);
      const res = await api.post<{ ok: boolean; message: string }>(
        `/api/logs/${detail.log.id}/photo`,
        fd,
      );
      toast.success(res.message || "Foto bukti berhasil diperbarui.");
      setPhotoFile(null);
      void fetchDetail();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal mengunggah foto bukti.",
      );
    } finally {
      setPhotoUploading(false);
    }
  };

  if (loading && !detail) {
    return (
      <div className="rounded-lg border border-border bg-surface p-8 text-center text-sm text-muted">
        Memuat detail log #{id}...
      </div>
    );
  }

  if (error || !detail) {
    return (
      <div className="rounded-lg border border-danger-border bg-surface p-6 text-center">
        <p className="text-sm font-medium text-danger-fg">
          {error || "Log tidak ditemukan."}
        </p>
        <Link
          to="/logs"
          className="mt-3 inline-flex items-center gap-1.5 text-xs font-medium text-info hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Kembali ke Log Kendaraan
        </Link>
      </div>
    );
  }

  const { log, paired_log, primary_device, dwell_label, events, stages, plate_crop_url, pending, can_act } =
    detail;
  const snapshotSrc = toImageUrl(log.snapshot_image_url || log.snapshot_url);
  const cropSrc = toImageUrl(plate_crop_url);

  return (
    <div className="space-y-4">
      {/* Breadcrumb */}
      <div className="flex flex-wrap items-center justify-between gap-2 print:hidden">
        <Link
          to="/logs"
          className="inline-flex items-center gap-1.5 rounded-md border border-border bg-elevated px-3 py-1.5 text-xs font-medium text-ink hover:bg-inset"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Kembali ke {role === "beacukai" ? "Log Bea Cukai" : "Log Kendaraan"}
        </Link>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => window.print()}
          leftIcon={<Printer className="h-3.5 w-3.5" aria-hidden="true" />}
        >
          Cetak Detail Log
        </Button>
      </div>

      {/* Top Grid */}
      <div className={`grid gap-4 ${can_act ? "lg:grid-cols-3" : "lg:grid-cols-2"}`}>
        {/* Card 1: Metadata */}
        <section className="rounded-lg border border-border bg-surface p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
            <h1 className="text-base font-bold text-ink">Log #{log.id}</h1>
            <PlateChip plate={log.plate_text} />
          </div>
          <div className="mt-3 flex flex-wrap gap-1.5">
            <Badge tone={alertToTone(detail.decision_alerts[log.decision])}>
              {detail.decision_labels[log.decision] || log.decision}
            </Badge>
            <Badge tone={log.direction === "OUT" ? "out" : "in"}>
              {log.direction === "OUT" ? "KELUAR (OUT)" : "MASUK (IN)"}
            </Badge>
            <Badge tone="neutral">
              {detail.visit_category_labels[log.visit_category] || log.visit_category}
            </Badge>
            {Boolean(log.assist_used) && <Badge tone="info">Cross-Lane Assist</Badge>}
          </div>

          <dl className="mt-3 divide-y divide-border-subtle text-xs tabular-nums">
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Session</dt>
              <dd className="font-mono text-ink">{log.session_id}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Waktu (WIB)</dt>
              <dd className="text-ink">{log.created_at}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Jalur / Kamera</dt>
              <dd className="text-right text-ink">
                <code className="font-mono">
                  {log.lane_id || (log.direction === "OUT" ? "LANE_OUT" : "LANE_IN")}
                </code>
                {primary_device && ` · ${primary_device.name}`}
              </dd>
            </div>
            {showStickerUi && (
              <div className="flex justify-between gap-2 py-2">
                <dt className="text-muted">Stiker</dt>
                <dd className="font-mono text-ink">{log.sticker_code || "—"}</dd>
              </div>
            )}
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Skor Fusi</dt>
              <dd className="font-mono font-semibold text-ink">
                {formatScore(log.fused_score)}
              </dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Alasan</dt>
              <dd className="text-right text-ink">{log.reason || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Pengemudi / Tamu</dt>
              <dd className="text-ink">{log.driver_or_guest_name || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Perusahaan / Vendor</dt>
              <dd className="text-ink">{log.company_or_vendor || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Tujuan / PIC</dt>
              <dd className="text-ink">{log.visit_purpose_or_host || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Dokumen BC</dt>
              <dd className="text-ink">
                {log.bc_doc_type !== "NONE" || log.bc_doc_number
                  ? `${log.bc_doc_type !== "NONE" ? log.bc_doc_type : "Dok"} ${log.bc_doc_number || ""}`
                  : "—"}
              </dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">No. Segel</dt>
              <dd className="font-mono text-ink">{log.seal_number || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Petugas Override</dt>
              <dd className="text-ink">{log.override_by || "—"}</dd>
            </div>
            <div className="flex justify-between gap-2 py-2">
              <dt className="text-muted">Catatan Audit</dt>
              <dd className="text-right text-ink">{log.override_note || "—"}</dd>
            </div>
          </dl>
        </section>

        {/* Card 2: Paired IN <-> OUT & Snapshot */}
        <section className="space-y-4 rounded-lg border border-border bg-surface p-4">
          <div>
            <h2 className="text-sm font-semibold text-ink">
              Pasangan Log Masuk ↔ Keluar
            </h2>
            {paired_log ? (
              <div className="mt-2.5 rounded-md border border-border bg-elevated p-3 text-xs">
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge tone={log.direction === "OUT" ? "out" : "in"}>
                    {log.direction} #{log.id}
                  </Badge>
                  <span className="text-muted">↔</span>
                  <Badge tone={paired_log.direction === "OUT" ? "out" : "in"}>
                    {paired_log.direction} #{paired_log.id}
                  </Badge>
                  <Badge tone="ok">{dwell_label}</Badge>
                </div>
                <div className="mt-2 flex items-center justify-between text-muted">
                  <span>Waktu {paired_log.direction}: {paired_log.created_at}</span>
                  <Link
                    to={`/logs/${paired_log.id}`}
                    className="font-medium text-info hover:underline"
                  >
                    Lihat #{paired_log.id} →
                  </Link>
                </div>
              </div>
            ) : log.direction === "IN" ? (
              <div className="mt-2">
                <Badge tone="warn">Masih di Dalam Area (Unclosed IN)</Badge>
                <p className="mt-1 text-xs text-muted">
                  Belum ada log OUT yang berpasangan untuk plat nomor ini.
                </p>
              </div>
            ) : (
              <p className="mt-2 text-xs text-muted">
                Tidak ada log IN terbuka yang cocok untuk dipasangkan.
              </p>
            )}
          </div>

          <div className="border-t border-border pt-3">
            <h2 className="text-sm font-semibold text-ink">
              Snapshot Bukti (Kendaraan &amp; Plat)
            </h2>
            {snapshotSrc ? (
              <button
                type="button"
                onClick={() =>
                  setLightbox({
                    src: snapshotSrc,
                    caption: `Log #${log.id} · ${log.plate_text || "—"} · Foto Kendaraan (${log.created_at})`,
                  })
                }
                className="relative mt-2 block w-full cursor-pointer overflow-hidden rounded-md border border-border bg-inset"
              >
                <img
                  src={snapshotSrc}
                  alt={`Foto kendaraan ${log.plate_text || ""}`}
                  className="max-h-56 w-full object-contain"
                />
                <span className="absolute right-2 bottom-2 inline-flex items-center gap-1 rounded bg-surface/90 px-2 py-1 text-[11px] font-medium text-ink">
                  <Maximize2 className="h-3 w-3" aria-hidden="true" />
                  Perbesar 1:1
                </span>
              </button>
            ) : (
              <p className="mt-2 rounded-md border border-dashed border-border bg-inset p-6 text-center text-xs text-muted">
                Belum ada foto kendaraan tersimpan.
              </p>
            )}

            {cropSrc && (
              <div className="mt-3 flex items-center justify-between gap-2 rounded-md border border-border bg-elevated p-2.5">
                <span className="text-xs font-medium text-ink-secondary">
                  Crop Plat Terdeteksi
                </span>
                <button
                  type="button"
                  onClick={() =>
                    setLightbox({
                      src: cropSrc,
                      caption: `Log #${log.id} · ${log.plate_text || "—"} · Crop Plat TNKB`,
                    })
                  }
                  className="cursor-pointer rounded border border-border bg-inset p-1"
                >
                  <img
                    src={cropSrc}
                    alt={`Crop plat ${log.plate_text || ""}`}
                    className="h-10 max-w-[160px] object-contain"
                  />
                </button>
              </div>
            )}

            {can_act && (
              <form
                onSubmit={(e) => void handlePhotoUpload(e)}
                className="mt-3 space-y-2 border-t border-border-subtle pt-3 print:hidden"
              >
                <label className="block text-xs font-medium text-ink-secondary">
                  Unggah / Ganti Foto Bukti (JPG/PNG)
                </label>
                <input
                  type="file"
                  accept="image/*"
                  onChange={(e) => setPhotoFile(e.target.files?.[0] || null)}
                  className="block w-full text-xs text-muted file:mr-2 file:rounded-md file:border file:border-border file:bg-elevated file:px-2.5 file:py-1 file:text-xs file:font-medium file:text-ink"
                />
                <Button
                  type="submit"
                  variant="secondary"
                  size="sm"
                  loading={photoUploading}
                  disabled={!photoFile}
                  leftIcon={<Upload className="h-3.5 w-3.5" aria-hidden="true" />}
                >
                  Simpan Foto Bukti
                </Button>
              </form>
            )}
          </div>
        </section>

        {/* Card 3: Guard Action & Metadata Form */}
        {can_act && (
          <section className="rounded-lg border border-border bg-surface p-4 print:hidden">
            <h2 className="text-sm font-semibold text-ink">
              {pending ? "Tindakan Satpam & Metadata" : "Lengkapi Metadata Kunjungan"}
            </h2>
            <p className="mt-1 text-xs text-muted">
              {pending
                ? "Bypass wajib disertai catatan audit. Tolak Akses langsung mencatat penolakan."
                : "Perbarui informasi pengemudi, perusahaan, atau dokumen BC."}
            </p>

            <div className="mt-3 space-y-2.5 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Arah
                  </label>
                  <select
                    value={direction}
                    onChange={(e) => setDirection(e.target.value as GateDirection)}
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                  >
                    <option value="IN">Masuk (IN)</option>
                    <option value="OUT">Keluar (OUT)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Kategori
                  </label>
                  <select
                    value={visitCategory}
                    onChange={(e) => setVisitCategory(e.target.value)}
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                  >
                    {detail.visit_categories.map((c) => (
                      <option key={c} value={c}>
                        {detail.visit_category_labels[c] || c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Nama Pengemudi / Tamu
                </label>
                <input
                  type="text"
                  value={driverName}
                  onChange={(e) => setDriverName(e.target.value)}
                  className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Perusahaan / Ekspedisi
                </label>
                <input
                  type="text"
                  value={vendor}
                  onChange={(e) => setVendor(e.target.value)}
                  className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                />
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Tujuan / PIC
                </label>
                <input
                  type="text"
                  value={purpose}
                  onChange={(e) => setPurpose(e.target.value)}
                  className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                />
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Dokumen BC
                  </label>
                  <select
                    value={bcDocType}
                    onChange={(e) => setBcDocType(e.target.value)}
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                  >
                    {detail.bc_doc_types.map((bc) => (
                      <option key={bc} value={bc}>
                        {bc}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    No. Dokumen
                  </label>
                  <input
                    type="text"
                    value={bcDocNumber}
                    onChange={(e) => setBcDocNumber(e.target.value)}
                    className="h-8 w-full rounded-md border border-border bg-inset px-2.5 font-mono text-ink"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  No. Segel
                </label>
                <input
                  type="text"
                  value={sealNumber}
                  onChange={(e) => setSealNumber(e.target.value)}
                  className="h-8 w-full rounded-md border border-border bg-inset px-2.5 font-mono text-ink"
                />
              </div>

              {pending && (
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Catatan Audit (wajib untuk Bypass)
                  </label>
                  <input
                    type="text"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Alasan otorisasi manual..."
                    className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  />
                </div>
              )}

              <div className="flex flex-wrap gap-2 pt-2">
                {pending ? (
                  <>
                    <Button
                      variant="success"
                      size="sm"
                      loading={submitting}
                      onClick={() => void submitGuardAction("bypass")}
                      leftIcon={<Check className="h-3.5 w-3.5" aria-hidden="true" />}
                    >
                      Catat Bypass
                    </Button>
                    <Button
                      variant="danger"
                      size="sm"
                      loading={submitting}
                      onClick={() => setRejectConfirmOpen(true)}
                      leftIcon={<XCircle className="h-3.5 w-3.5" aria-hidden="true" />}
                    >
                      Tolak Akses
                    </Button>
                  </>
                ) : null}
                <Button
                  variant="primary"
                  size="sm"
                  loading={submitting}
                  onClick={() => void submitGuardAction("update")}
                  leftIcon={<Save className="h-3.5 w-3.5" aria-hidden="true" />}
                >
                  Simpan Metadata
                </Button>
              </div>
            </div>
          </section>
        )}
      </div>

      {/* 7-Stage YOLO-to-OCR Pipeline Gallery */}
      <section className="rounded-lg border border-border bg-surface p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-ink">
              Galeri 7 Tahap Pipeline YOLO → OCR
            </h2>
            <p className="text-xs text-muted">
              Klik citra mana saja untuk membuka pratinjau Lightbox (zoom 1:1).
            </p>
          </div>
          <Badge tone="info">{stages.length} tahap tersimpan</Badge>
        </div>

        {stages.length === 0 ? (
          <p className="rounded-md border border-dashed border-border bg-inset py-6 text-center text-xs text-muted">
            Citra tahap pipeline tidak tersedia untuk sesi ini.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {stages.map((st) => (
              <div
                key={st.name}
                className="flex flex-col overflow-hidden rounded-md border border-border bg-elevated"
              >
                <button
                  type="button"
                  onClick={() =>
                    setLightbox({
                      src: st.url,
                      caption: `${st.step}: ${st.title} — ${st.desc}`,
                    })
                  }
                  className="cursor-pointer bg-inset p-2"
                >
                  <img
                    src={st.url}
                    alt={`${st.step} ${st.title}`}
                    className="h-32 w-full object-contain"
                  />
                </button>
                <div className="border-t border-border-subtle p-2.5">
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-[11px] font-bold text-info uppercase">
                      {st.step}
                    </span>
                  </div>
                  <div className="mt-0.5 text-xs font-semibold text-ink">
                    {st.title}
                  </div>
                  <div className="mt-0.5 text-[11px] text-muted">{st.desc}</div>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Detection Events Table */}
      <section className="overflow-hidden rounded-lg border border-border bg-surface">
        <div className="border-b border-border px-4 py-3">
          <h2 className="text-sm font-semibold text-ink">
            Frame Terdeteksi ({events.length})
          </h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-xs tabular-nums">
            <thead className="bg-elevated text-[11px] font-semibold tracking-wider text-muted uppercase">
              <tr className="border-b border-border">
                <th className="px-3.5 py-2 text-left">Kamera / Sumber</th>
                <th className="px-3.5 py-2 text-left">Plat Terbaca</th>
                <th className="px-3.5 py-2 text-right">Conf Plat</th>
                <th className="px-3.5 py-2 text-right">Skor Fusi</th>
                <th className="px-3.5 py-2 text-right">Ketajaman</th>
                <th className="px-3.5 py-2 text-left">Kelas / Backend</th>
                <th className="px-3.5 py-2 text-center">Best</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border-subtle">
              {events.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-6 text-center text-muted">
                    Belum ada baris detection_events untuk sesi ini.
                  </td>
                </tr>
              ) : (
                events.map((ev) => (
                  <tr key={ev.id}>
                    <td className="px-3.5 py-2 font-mono text-ink">
                      {ev.camera_code || ev.source}
                    </td>
                    <td className="px-3.5 py-2">
                      <PlateChip plate={ev.plate_text} />
                    </td>
                    <td className="px-3.5 py-2 text-right font-mono">
                      {formatScore(ev.plate_confidence)}
                    </td>
                    <td className="px-3.5 py-2 text-right font-mono">
                      {formatScore(ev.fused_score)}
                    </td>
                    <td className="px-3.5 py-2 text-right font-mono text-muted">
                      {ev.sharpness ? ev.sharpness.toFixed(1) : "—"}
                    </td>
                    <td className="px-3.5 py-2 text-muted">
                      {ev.vehicle_class || "—"} · {ev.ocr_backend || "—"}
                    </td>
                    <td className="px-3.5 py-2 text-center">
                      {ev.is_best_frame ? <Badge tone="ok">Best</Badge> : "—"}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <ConfirmDialog
        open={rejectConfirmOpen}
        onClose={() => setRejectConfirmOpen(false)}
        onConfirm={() => void submitGuardAction("reject")}
        title="Konfirmasi Tolak Akses"
        message={`Catat penolakan akses untuk Log #${log.id} (${log.plate_text || "tanpa plat"})? Tindakan ini akan tersimpan di jejak audit.`}
        confirmLabel="Ya, Tolak Akses"
        tone="danger"
        loading={submitting}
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
