import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, ExternalLink, Maximize2, XCircle } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import {
  decisionToTone,
  formatScore,
  PENDING_DECISIONS,
  toImageUrl,
} from "@/lib/format";
import {
  Badge,
  Button,
  ImageLightbox,
  Modal,
  PlateChip,
  useToast,
} from "@/components/ui";
import type { GateDirection } from "@/types/api";

export interface QuickModalLog {
  id: number;
  plate_text?: string | null;
  direction?: GateDirection | string;
  decision?: string;
  decision_label?: string;
  fused_score?: number;
  reason?: string | null;
  created_at?: string;
  paired_log_id?: number | null;
  snapshot_url?: string | null;
  snapshot_image_url?: string | null;
  plate_crop_url?: string | null;
  driver_or_guest_name?: string;
  company_or_vendor?: string;
  visit_category?: string;
}

export interface LogQuickModalProps {
  log: QuickModalLog | null;
  onClose: () => void;
  canAct: boolean;
  onUpdated?: () => void;
}

export function LogQuickModal({
  log,
  onClose,
  canAct,
  onUpdated,
}: LogQuickModalProps) {
  const toast = useToast();
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lightboxSrc, setLightboxSrc] = useState<string | null>(null);

  useEffect(() => {
    setNote("");
    setError(null);
    setSubmitting(false);
  }, [log?.id]);

  if (!log) return null;

  const isPending = PENDING_DECISIONS.has((log.decision || "").toUpperCase());
  const snapshotSrc = toImageUrl(log.snapshot_image_url || log.snapshot_url);
  const cropSrc = toImageUrl(log.plate_crop_url);

  const submitAction = async (action: "bypass" | "reject") => {
    if (action === "bypass" && !note.trim()) {
      setError("Catatan audit wajib diisi untuk tindakan Bypass.");
      return;
    }
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.post<{ ok: boolean; message: string }>(
        `/api/logs/${log.id}/action`,
        { action, note: note.trim() },
      );
      toast.success(
        res.message ||
          (action === "bypass"
            ? "Otorisasi bypass dicatat."
            : "Akses kendaraan ditolak."),
      );
      onUpdated?.();
      onClose();
    } catch (err) {
      setError(
        err instanceof ApiError ? err.message : "Gagal menyimpan tindakan.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <Modal
        open={Boolean(log)}
        onClose={onClose}
        size="lg"
        title={
          <div className="flex flex-wrap items-center gap-2">
            <span>Ringkasan Log #{log.id}</span>
            <PlateChip plate={log.plate_text} />
          </div>
        }
        footer={
          <div className="flex w-full flex-wrap items-center justify-between gap-2">
            <Link
              to={`/logs/${log.id}`}
              onClick={onClose}
              className="inline-flex items-center gap-1.5 text-xs font-medium text-info hover:underline"
            >
              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              Buka Halaman Detail &amp; 7-Stage Pipeline
            </Link>
            <Button variant="secondary" size="sm" onClick={onClose}>
              Tutup
            </Button>
          </div>
        }
      >
        <div className="grid gap-4 md:grid-cols-2">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone={decisionToTone(log.decision)}>
                {log.decision_label || log.decision || "—"}
              </Badge>
              <Badge tone={log.direction === "OUT" ? "out" : "in"}>
                {log.direction === "OUT" ? "KELUAR (OUT)" : "MASUK (IN)"}
              </Badge>
              {log.visit_category && (
                <Badge tone="neutral">{log.visit_category}</Badge>
              )}
            </div>

            <dl className="divide-y divide-border-subtle rounded-md border border-border bg-elevated text-xs tabular-nums">
              <div className="flex justify-between gap-2 px-3 py-2">
                <dt className="text-muted">Waktu</dt>
                <dd className="font-medium text-ink">{log.created_at || "—"}</dd>
              </div>
              <div className="flex justify-between gap-2 px-3 py-2">
                <dt className="text-muted">Skor Fusi</dt>
                <dd className="font-mono font-semibold text-ink">
                  {formatScore(log.fused_score)}
                </dd>
              </div>
              <div className="flex justify-between gap-2 px-3 py-2">
                <dt className="text-muted">Alasan / Sumber</dt>
                <dd className="text-right text-ink">{log.reason || "—"}</dd>
              </div>
              {log.driver_or_guest_name && (
                <div className="flex justify-between gap-2 px-3 py-2">
                  <dt className="text-muted">Pengemudi / Tamu</dt>
                  <dd className="text-ink">{log.driver_or_guest_name}</dd>
                </div>
              )}
              {log.company_or_vendor && (
                <div className="flex justify-between gap-2 px-3 py-2">
                  <dt className="text-muted">Perusahaan / Vendor</dt>
                  <dd className="text-ink">{log.company_or_vendor}</dd>
                </div>
              )}
              {log.paired_log_id && (
                <div className="flex justify-between gap-2 px-3 py-2">
                  <dt className="text-muted">Pasangan Log</dt>
                  <dd>
                    <Link
                      to={`/logs/${log.paired_log_id}`}
                      onClick={onClose}
                      className="font-medium text-info hover:underline"
                    >
                      Lihat Log #{log.paired_log_id}
                    </Link>
                  </dd>
                </div>
              )}
            </dl>
          </div>

          <div className="space-y-3">
            {snapshotSrc ? (
              <div className="overflow-hidden rounded-md border border-border bg-inset">
                <button
                  type="button"
                  onClick={() => setLightboxSrc(snapshotSrc)}
                  className="group relative block w-full cursor-pointer"
                  aria-label="Perbesar foto kendaraan"
                >
                  <img
                    src={snapshotSrc}
                    alt={`Foto bukti log ${log.id}`}
                    className="h-44 w-full object-contain"
                  />
                  <span className="absolute right-2 bottom-2 inline-flex items-center gap-1 rounded bg-surface/90 px-2 py-1 text-[11px] font-medium text-ink">
                    <Maximize2 className="h-3 w-3" aria-hidden="true" />
                    Perbesar
                  </span>
                </button>
              </div>
            ) : (
              <div className="flex h-36 items-center justify-center rounded-md border border-dashed border-border bg-inset text-xs text-muted">
                Belum ada foto bukti tersimpan.
              </div>
            )}

            {cropSrc && (
              <div className="flex items-center justify-between gap-3 rounded-md border border-border bg-elevated p-2">
                <span className="text-xs text-muted">Crop Plat TNKB</span>
                <button
                  type="button"
                  onClick={() => setLightboxSrc(cropSrc)}
                  className="cursor-pointer rounded border border-border bg-inset p-1"
                  aria-label="Perbesar crop plat"
                >
                  <img
                    src={cropSrc}
                    alt={`Crop plat ${log.plate_text || ""}`}
                    className="h-9 max-w-[140px] object-contain"
                  />
                </button>
              </div>
            )}
          </div>
        </div>

        {canAct && isPending && (
          <div className="mt-4 rounded-md border border-warn-border bg-elevated p-3.5">
            <h3 className="text-xs font-semibold tracking-wider text-warn-fg uppercase">
              Tindakan Cepat Satpam (Otorisasi Aplikasi)
            </h3>
            <p className="mt-1 text-xs text-muted">
              Bypass mencatat otorisasi manual beserta catatan audit permanen.
            </p>
            {error && (
              <div
                role="alert"
                className="mt-2 rounded border border-danger-border bg-danger-bg px-2.5 py-1.5 text-xs text-danger-fg"
              >
                {error}
              </div>
            )}
            <div className="mt-2.5">
              <label
                htmlFor="quick-modal-note"
                className="mb-1 block text-xs font-medium text-ink-secondary"
              >
                Catatan Audit (wajib untuk Bypass)
              </label>
              <input
                id="quick-modal-note"
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="Mis. Tamu terverifikasi oleh PIC / surat jalan valid"
                className="h-9 w-full rounded-md border border-border bg-inset px-3 text-sm text-ink placeholder:text-muted focus:border-info focus:outline-none"
              />
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Button
                variant="success"
                size="sm"
                loading={submitting}
                onClick={() => void submitAction("bypass")}
                leftIcon={<Check className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Catat Bypass
              </Button>
              <Button
                variant="danger"
                size="sm"
                loading={submitting}
                onClick={() => void submitAction("reject")}
                leftIcon={<XCircle className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Tolak Akses
              </Button>
            </div>
          </div>
        )}
      </Modal>

      <ImageLightbox
        open={Boolean(lightboxSrc)}
        src={lightboxSrc}
        caption={`Log #${log.id} · ${log.plate_text || "—"} (${log.created_at || ""})`}
        onClose={() => setLightboxSrc(null)}
      />
    </>
  );
}
