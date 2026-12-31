import { useEffect, useRef, useState } from "react";
import type { DragEvent, FormEvent } from "react";
import { Link } from "react-router-dom";
import { ExternalLink, Trash2, UploadCloud } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { decisionToTone, formatPercent, formatScore } from "@/lib/format";
import { Badge, Button, PlateChip, useToast } from "@/components/ui";
import type { GateDirection } from "@/types/api";

const MAX_FILES = 6;
const MAX_FILE_BYTES = 16 * 1024 * 1024;

interface PreviewFile {
  id: string;
  file: File;
  previewUrl: string;
}

interface EvaluateResult {
  decision?: string;
  plate_text?: string | null;
  plate_confidence?: number;
  fused_score?: number;
  reason?: string;
  direction?: GateDirection;
  log_id?: number | null;
  session_id?: string;
}

export function UploadPage() {
  const toast = useToast();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [files, setFiles] = useState<PreviewFile[]>([]);
  const [direction, setDirection] = useState<GateDirection>("IN");
  const [dragActive, setDragActive] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<EvaluateResult | null>(null);

  const filesRef = useRef<PreviewFile[]>([]);
  filesRef.current = files;

  // Cleanup all object URLs on unmount
  useEffect(() => {
    return () => {
      for (const item of filesRef.current) {
        URL.revokeObjectURL(item.previewUrl);
      }
    };
  }, []);

  const addFiles = (incoming: FileList | File[]) => {
    const list = Array.from(incoming);
    if (!list.length) return;

    const accepted: PreviewFile[] = [];
    for (const file of list) {
      if (!file.type.startsWith("image/")) {
        toast.warning(`Berkas "${file.name}" bukan gambar.`);
        continue;
      }
      if (file.size > MAX_FILE_BYTES) {
        toast.warning(`Berkas "${file.name}" melebihi batas 16 MB.`);
        continue;
      }
      if (files.length + accepted.length >= MAX_FILES) {
        toast.warning(`Maksimal ${MAX_FILES} foto per sesi evaluasi.`);
        break;
      }
      accepted.push({
        id: `${file.name}-${file.size}-${Date.now()}-${Math.random()}`,
        file,
        previewUrl: URL.createObjectURL(file),
      });
    }
    if (accepted.length) {
      setFiles((prev) => [...prev, ...accepted]);
    }
  };

  const removeFile = (id: string) => {
    setFiles((prev) => {
      const target = prev.find((f) => f.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((f) => f.id !== id);
    });
  };

  const clearAll = () => {
    for (const f of files) URL.revokeObjectURL(f.previewUrl);
    setFiles([]);
    setResult(null);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    if (e.dataTransfer.files) addFiles(e.dataTransfer.files);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!files.length) {
      toast.warning("Pilih minimal 1 foto kendaraan terlebih dahulu.");
      return;
    }
    setSubmitting(true);
    setResult(null);
    try {
      const fd = new FormData();
      for (const item of files) {
        fd.append("images", item.file);
      }
      fd.append("direction", direction);
      const res = await api.post<EvaluateResult>(
        `/api/evaluate?direction=${direction}&persist=1`,
        fd,
      );
      setResult(res);
      toast.success(
        `Evaluasi selesai: ${res.plate_text || "Plat tidak terbaca"} (${res.decision || "—"})`,
      );
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal mengevaluasi foto.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div>
        <h1 className="text-lg font-bold tracking-tight text-ink">
          Evaluasi Foto Manual
        </h1>
        <p className="text-xs text-muted">
          Unggah 1–6 foto kendaraan (maks 16 MB/berkas) untuk pembacaan TNKB dan
          pencatatan otorisasi log gerbang.
        </p>
      </div>

      <form
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4 rounded-lg border border-border bg-surface p-5"
      >
        {/* Direction Switch */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-ink-secondary">
              Arah Gerbang:
            </span>
            <Button
              variant="toggle"
              size="sm"
              active={direction === "IN"}
              onClick={() => setDirection("IN")}
            >
              Masuk (IN)
            </Button>
            <Button
              variant="toggle"
              size="sm"
              active={direction === "OUT"}
              onClick={() => setDirection("OUT")}
            >
              Keluar (OUT)
            </Button>
          </div>
          <span className="text-xs text-muted tabular-nums">
            {files.length} / {MAX_FILES} foto dipilih
          </span>
        </div>

        {/* Drag & Drop Zone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          onClick={() => inputRef.current?.click()}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors ${
            dragActive
              ? "border-info bg-info-bg/30"
              : "border-border bg-inset hover:border-info"
          }`}
        >
          <UploadCloud className="h-8 w-8 text-info" aria-hidden="true" />
          <div className="mt-2 text-sm font-semibold text-ink">
            Tarik &amp; lepas foto kendaraan di sini, atau klik untuk memilih
          </div>
          <div className="mt-1 text-xs text-muted">
            Format JPG/PNG/WebP · Maksimal {MAX_FILES} berkas · Maks 16 MB per berkas
          </div>
          <input
            ref={inputRef}
            type="file"
            accept="image/*"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files) addFiles(e.target.files);
              e.target.value = "";
            }}
          />
        </div>

        {/* Thumbnails */}
        {files.length > 0 && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {files.map((item) => (
              <div
                key={item.id}
                className="overflow-hidden rounded-md border border-border bg-elevated"
              >
                <img
                  src={item.previewUrl}
                  alt={item.file.name}
                  className="h-32 w-full bg-inset object-contain"
                />
                <div className="flex items-center justify-between gap-2 border-t border-border-subtle px-2.5 py-1.5 text-[11px]">
                  <span className="truncate text-ink-secondary">
                    {item.file.name}
                  </span>
                  <button
                    type="button"
                    onClick={() => removeFile(item.id)}
                    aria-label={`Hapus ${item.file.name}`}
                    className="cursor-pointer rounded p-1 text-danger hover:bg-danger-bg"
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-3">
          {files.length > 0 && (
            <Button variant="ghost" size="sm" onClick={clearAll}>
              Bersihkan
            </Button>
          )}
          <Button
            type="submit"
            variant="primary"
            size="md"
            loading={submitting}
            disabled={files.length === 0}
          >
            Proses &amp; Evaluasi TNKB
          </Button>
        </div>
      </form>

      {/* Evaluation Result Card */}
      {result && (
        <section className="rounded-lg border border-border bg-surface p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
            <div className="flex flex-wrap items-center gap-2">
              <PlateChip plate={result.plate_text} size="lg" />
              <Badge tone={decisionToTone(result.decision)}>
                {result.decision || "—"}
              </Badge>
              <Badge tone={result.direction === "OUT" ? "out" : "in"}>
                {result.direction || direction}
              </Badge>
            </div>
            {result.log_id && (
              <Link
                to={`/logs/${result.log_id}`}
                className="inline-flex items-center gap-1.5 rounded-md border border-primary bg-primary px-3 py-1.5 text-xs font-medium text-primary-fg hover:bg-primary-hover"
              >
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                Lihat Detail Log #{result.log_id}
              </Link>
            )}
          </div>
          <dl className="mt-3 grid grid-cols-1 gap-2 text-xs tabular-nums sm:grid-cols-3">
            <div className="rounded-md border border-border-subtle bg-elevated p-2.5">
              <dt className="text-muted">Keyakinan Plat</dt>
              <dd className="mt-0.5 font-mono text-base font-bold text-ink">
                {formatPercent(result.plate_confidence)}
              </dd>
            </div>
            <div className="rounded-md border border-border-subtle bg-elevated p-2.5">
              <dt className="text-muted">Skor Fusi</dt>
              <dd className="mt-0.5 font-mono text-base font-bold text-ink">
                {formatScore(result.fused_score)}
              </dd>
            </div>
            <div className="rounded-md border border-border-subtle bg-elevated p-2.5">
              <dt className="text-muted">Alasan / Status</dt>
              <dd className="mt-0.5 text-ink">{result.reason || "—"}</dd>
            </div>
          </dl>
        </section>
      )}
    </div>
  );
}
