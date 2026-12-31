import { useCallback, useEffect, useRef, useState } from "react";
import type { MouseEvent } from "react";
import {
  Camera,
  Crop,
  RefreshCw,
  Save,
  Wifi,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { Badge, Button, Modal, useToast } from "@/components/ui";
import type { CameraStatus, GateDirection } from "@/types/api";

interface GlobalSettings {
  motion_gate_enabled: boolean;
  cross_lane_assist_enabled: boolean;
  cross_dir_cooldown_seconds: number;
}

interface CamerasSettingsResponse {
  cameras: CameraStatus[];
  global: GlobalSettings;
}

interface CameraDraft {
  id: number;
  code: string;
  name: string;
  direction: GateDirection;
  lane_id: string;
  cctv_role: CameraStatus["cctv_role"];
  source_type: CameraStatus["source_type"];
  rtsp_url: string;
  sub_rtsp_url: string;
  webcam_device_id: string;
  roi: [number, number, number, number];
  priority: number;
  object_detection_enabled: boolean;
  is_active: boolean;
  dirty: boolean;
}

function toDraft(c: CameraStatus): CameraDraft {
  const roi =
    Array.isArray(c.roi) && c.roi.length === 4
      ? ([Number(c.roi[0]), Number(c.roi[1]), Number(c.roi[2]), Number(c.roi[3])] as [
          number,
          number,
          number,
          number,
        ])
      : ([0.05, 0.35, 0.95, 1.0] as [number, number, number, number]);
  return {
    id: c.id,
    code: c.code,
    name: c.name,
    direction: c.direction,
    lane_id: c.lane_id,
    cctv_role: c.cctv_role,
    source_type: c.source_type,
    rtsp_url: c.rtsp_url || "",
    sub_rtsp_url: c.sub_rtsp_url || "",
    webcam_device_id: c.webcam_device_id || "",
    roi,
    priority: c.priority,
    object_detection_enabled: Boolean(c.object_detection_enabled),
    is_active: Boolean(c.is_active),
    dirty: false,
  };
}

export function CameraSettingsPage() {
  const toast = useToast();

  const [drafts, setDrafts] = useState<CameraDraft[]>([]);
  const [globalCfg, setGlobalCfg] = useState<GlobalSettings>({
    motion_gate_enabled: true,
    cross_lane_assist_enabled: false,
    cross_dir_cooldown_seconds: 15,
  });
  const [globalDirty, setGlobalDirty] = useState(false);
  const [loading, setLoading] = useState(true);
  const [savingAll, setSavingAll] = useState(false);
  const [webcams, setWebcams] = useState<MediaDeviceInfo[]>([]);

  // Per-camera RTSP test preview
  const [testingId, setTestingId] = useState<number | null>(null);
  const [testPreviews, setTestPreviews] = useState<Record<number, string>>({});

  // ROI Calibration Modal
  const [roiCamId, setRoiCamId] = useState<number | null>(null);
  const [roiRect, setRoiRect] = useState<[number, number, number, number]>([
    0.05, 0.35, 0.95, 1.0,
  ]);
  const roiCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const dragStartRef = useRef<{ x: number; y: number } | null>(null);

  const fetchSettings = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<CamerasSettingsResponse>("/api/cameras");
      setDrafts(res.cameras.map(toDraft));
      setGlobalCfg(res.global);
      setGlobalDirty(false);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal memuat pengaturan kamera.",
      );
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => {
    void fetchSettings();
  }, [fetchSettings]);

  const loadWebcams = async () => {
    if (!navigator.mediaDevices?.enumerateDevices) {
      toast.warning("Browser tidak mendukung enumerasi perangkat webcam.");
      return;
    }
    try {
      // Request brief permission so labels are populated
      const tmp = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      tmp.getTracks().forEach((t) => t.stop());
    } catch {
      // continue to enumerate anyway
    }
    const devs = await navigator.mediaDevices.enumerateDevices();
    const list = devs.filter((d) => d.kind === "videoinput");
    setWebcams(list);
    toast.info(`Ditemukan ${list.length} perangkat webcam.`);
  };

  const updateDraft = (id: number, patch: Partial<CameraDraft>) => {
    setDrafts((prev) =>
      prev.map((d) => (d.id === id ? { ...d, ...patch, dirty: true } : d)),
    );
  };

  const handleSaveAll = async () => {
    const dirtyDrafts = drafts.filter((d) => d.dirty);
    if (!globalDirty && dirtyDrafts.length === 0) {
      toast.info("Tidak ada perubahan yang perlu disimpan.");
      return;
    }
    setSavingAll(true);
    try {
      if (globalDirty) {
        await api.post("/api/cameras/global", globalCfg);
      }
      for (const d of dirtyDrafts) {
        await api.put(`/api/cameras/${d.id}`, {
          name: d.name,
          direction: d.direction,
          lane_id: d.direction === "OUT" ? "LANE_OUT" : "LANE_IN",
          cctv_role: d.cctv_role,
          source_type: d.source_type,
          rtsp_url: d.rtsp_url,
          sub_rtsp_url: d.sub_rtsp_url,
          webcam_device_id: d.webcam_device_id,
          roi: d.roi,
          priority: d.priority,
          object_detection_enabled: d.object_detection_enabled,
          is_active: d.is_active,
        });
      }
      toast.success(
        `Pengaturan tersimpan (${dirtyDrafts.length} kanal kamera diperbarui).`,
      );
      void fetchSettings();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal menyimpan pengaturan kamera.",
      );
    } finally {
      setSavingAll(false);
    }
  };

  const handleTestRtsp = async (d: CameraDraft) => {
    setTestingId(d.id);
    try {
      const res = await api.post<{
        ok: boolean;
        message: string;
        image_data_url?: string;
      }>(`/api/cameras/${d.id}/test`, { rtsp_url: d.rtsp_url });
      if (res.image_data_url) {
        setTestPreviews((prev) => ({ ...prev, [d.id]: res.image_data_url! }));
      }
      toast.success(res.message || "Koneksi RTSP berhasil.");
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Uji koneksi RTSP gagal.",
      );
    } finally {
      setTestingId(null);
    }
  };

  // Draw ROI calibration canvas with 3x3 guide grid
  const drawRoiCanvas = useCallback(
    (rect: [number, number, number, number], bgUrl?: string) => {
      const canvas = roiCanvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const renderOverlay = () => {
        const w = canvas.width;
        const h = canvas.height;
        // 3x3 guide grid
        ctx.strokeStyle = "rgba(148, 163, 184, 0.35)";
        ctx.lineWidth = 1;
        for (const frac of [1 / 3, 2 / 3]) {
          ctx.beginPath();
          ctx.moveTo(w * frac, 0);
          ctx.lineTo(w * frac, h);
          ctx.stroke();
          ctx.beginPath();
          ctx.moveTo(0, h * frac);
          ctx.lineTo(w, h * frac);
          ctx.stroke();
        }
        // Selected ROI box
        const [x1, y1, x2, y2] = rect;
        ctx.fillStyle = "rgba(56, 189, 248, 0.16)";
        ctx.fillRect(x1 * w, y1 * h, (x2 - x1) * w, (y2 - y1) * h);
        ctx.strokeStyle = "#38bdf8";
        ctx.lineWidth = 2.5;
        ctx.strokeRect(x1 * w, y1 * h, (x2 - x1) * w, (y2 - y1) * h);
      };

      ctx.fillStyle = "#0b1120";
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      if (bgUrl) {
        const img = new Image();
        img.onload = () => {
          ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
          renderOverlay();
        };
        img.src = bgUrl;
      } else {
        renderOverlay();
      }
    },
    [],
  );

  useEffect(() => {
    if (roiCamId === null) return;
    const preview = testPreviews[roiCamId];
    window.requestAnimationFrame(() => drawRoiCanvas(roiRect, preview));
  }, [roiCamId, roiRect, testPreviews, drawRoiCanvas]);

  const canvasCoords = (e: MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    return { x, y };
  };

  const dirtyCount = drafts.filter((d) => d.dirty).length + (globalDirty ? 1 : 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-ink">
            Pengaturan Kamera 4CH &amp; Kalibrasi ROI
          </h1>
          <p className="text-xs text-muted">
            Konfigurasi RTSP/Webcam, motion gate, dan zona deteksi ROI per kanal.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            onClick={() => void loadWebcams()}
            leftIcon={<Camera className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Muat Daftar Webcam
          </Button>
          <Button
            variant="primary"
            size="sm"
            loading={savingAll}
            disabled={dirtyCount === 0}
            onClick={() => void handleSaveAll()}
            leftIcon={<Save className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Simpan Perubahan {dirtyCount > 0 ? `(${dirtyCount})` : ""}
          </Button>
        </div>
      </div>

      {/* Global Controls */}
      <section className="rounded-lg border border-border bg-surface p-4">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-ink">Pengaturan Global</h2>
          {globalDirty && <Badge tone="warn">Belum Disimpan</Badge>}
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <label className="flex cursor-pointer items-center gap-2.5 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={globalCfg.motion_gate_enabled}
              onChange={(e) => {
                setGlobalCfg((g) => ({
                  ...g,
                  motion_gate_enabled: e.target.checked,
                }));
                setGlobalDirty(true);
              }}
              className="h-4 w-4 rounded border-border bg-inset"
            />
            <span>Aktifkan Motion Gate (hemat CPU saat idle)</span>
          </label>
          <label className="flex cursor-pointer items-center gap-2.5 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={globalCfg.cross_lane_assist_enabled}
              onChange={(e) => {
                setGlobalCfg((g) => ({
                  ...g,
                  cross_lane_assist_enabled: e.target.checked,
                }));
                setGlobalDirty(true);
              }}
              className="h-4 w-4 rounded border-border bg-inset"
            />
            <span>Aktifkan Cross-Lane Assist</span>
          </label>
          <div className="flex items-center gap-2 text-xs">
            <label
              htmlFor="global-cooldown"
              className="whitespace-nowrap text-ink-secondary"
            >
              Cooldown Lintas-Arah (detik):
            </label>
            <input
              id="global-cooldown"
              type="number"
              min={0}
              max={300}
              value={globalCfg.cross_dir_cooldown_seconds}
              onChange={(e) => {
                setGlobalCfg((g) => ({
                  ...g,
                  cross_dir_cooldown_seconds: Number(e.target.value),
                }));
                setGlobalDirty(true);
              }}
              className="h-8 w-20 rounded-md border border-border bg-inset px-2 font-mono text-ink tabular-nums"
            />
          </div>
        </div>
      </section>

      {/* Camera Slots */}
      {loading ? (
        <div className="rounded-lg border border-border bg-surface p-8 text-center text-sm text-muted">
          Memuat kanal kamera...
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {drafts.map((d) => (
            <section
              key={d.id}
              className="space-y-3 rounded-lg border border-border bg-surface p-4 text-xs"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2.5">
                <div className="flex items-center gap-2">
                  <code className="rounded bg-elevated px-2 py-0.5 font-mono font-semibold text-info">
                    {d.code}
                  </code>
                  <Badge tone={d.direction === "OUT" ? "out" : "in"}>
                    {d.direction}
                  </Badge>
                  {d.dirty && <Badge tone="warn">Diubah</Badge>}
                </div>
                <label className="flex cursor-pointer items-center gap-1.5 text-ink-secondary">
                  <input
                    type="checkbox"
                    checked={d.is_active}
                    onChange={(e) =>
                      updateDraft(d.id, { is_active: e.target.checked })
                    }
                    className="h-4 w-4 rounded border-border bg-inset"
                  />
                  Aktif
                </label>
              </div>

              <div className="grid grid-cols-2 gap-2.5">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Nama Kamera
                  </label>
                  <input
                    type="text"
                    value={d.name}
                    onChange={(e) => updateDraft(d.id, { name: e.target.value })}
                    className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Sumber Kamera
                  </label>
                  <select
                    value={d.source_type}
                    onChange={(e) =>
                      updateDraft(d.id, {
                        source_type: e.target.value as CameraStatus["source_type"],
                      })
                    }
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                  >
                    <option value="webcam">Webcam (WebRTC)</option>
                    <option value="rtsp">RTSP IP Camera</option>
                    <option value="manual">Manual</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2.5">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Arah
                  </label>
                  <select
                    value={d.direction}
                    onChange={(e) =>
                      updateDraft(d.id, {
                        direction: e.target.value as GateDirection,
                      })
                    }
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                  >
                    <option value="IN">IN (Masuk)</option>
                    <option value="OUT">OUT (Keluar)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Peran Kamera
                  </label>
                  <select
                    value={d.cctv_role}
                    onChange={(e) =>
                      updateDraft(d.id, {
                        cctv_role: e.target.value as CameraStatus["cctv_role"],
                      })
                    }
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                  >
                    <option value="gate_plate">PLAT GERBANG</option>
                    <option value="gate_vehicle">KENDARAAN &amp; PENGUAT</option>
                    <option value="gate">GATE</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Prioritas (1–3)
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={3}
                    value={d.priority}
                    onChange={(e) =>
                      updateDraft(d.id, { priority: Number(e.target.value) })
                    }
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 font-mono text-ink"
                  />
                </div>
              </div>

              {d.source_type === "rtsp" ? (
                <div className="space-y-2">
                  <div>
                    <label className="mb-1 block font-medium text-ink-secondary">
                      URL RTSP Utama
                    </label>
                    <input
                      type="text"
                      value={d.rtsp_url}
                      onChange={(e) =>
                        updateDraft(d.id, { rtsp_url: e.target.value })
                      }
                      placeholder="rtsp://user:pass@192.168.1.10:554/stream1"
                      className="h-8 w-full rounded-md border border-border bg-inset px-2.5 font-mono text-ink"
                    />
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      loading={testingId === d.id}
                      onClick={() => void handleTestRtsp(d)}
                      leftIcon={<Wifi className="h-3.5 w-3.5" aria-hidden="true" />}
                    >
                      Uji Koneksi RTSP
                    </Button>
                    {testPreviews[d.id] && (
                      <Badge tone="ok">Frame Uji Tersedia</Badge>
                    )}
                  </div>
                </div>
              ) : (
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Perangkat Webcam
                  </label>
                  <select
                    value={d.webcam_device_id}
                    onChange={(e) =>
                      updateDraft(d.id, { webcam_device_id: e.target.value })
                    }
                    className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                  >
                    <option value="">Default Browser</option>
                    {webcams.map((w, i) => (
                      <option key={w.deviceId} value={w.deviceId}>
                        {w.label || `Webcam ${i + 1}`}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border-subtle pt-2.5">
                <label className="flex cursor-pointer items-center gap-1.5 text-ink-secondary">
                  <input
                    type="checkbox"
                    checked={d.object_detection_enabled}
                    onChange={(e) =>
                      updateDraft(d.id, {
                        object_detection_enabled: e.target.checked,
                      })
                    }
                    className="h-4 w-4 rounded border-border bg-inset"
                  />
                  Deteksi Objek + Plat
                </label>

                <div className="flex items-center gap-2">
                  <code className="font-mono text-[11px] text-muted">
                    ROI [{d.roi.map((n) => n.toFixed(2)).join(", ")}]
                  </code>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setRoiCamId(d.id);
                      setRoiRect([...d.roi]);
                    }}
                    leftIcon={<Crop className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Kalibrasi ROI
                  </Button>
                </div>
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Visual ROI Calibration Modal */}
      <Modal
        open={roiCamId !== null}
        onClose={() => setRoiCamId(null)}
        title="Kalibrasi Zona ROI (Tarik Kotak di Kanvas)"
        size="lg"
        footer={
          <div className="flex w-full items-center justify-between gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setRoiRect([0.05, 0.35, 0.95, 1.0])}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Reset Default
            </Button>
            <div className="flex gap-2">
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setRoiCamId(null)}
              >
                Batal
              </Button>
              <Button
                variant="primary"
                size="sm"
                onClick={() => {
                  if (roiCamId !== null) {
                    updateDraft(roiCamId, { roi: roiRect });
                  }
                  setRoiCamId(null);
                }}
              >
                Terapkan ROI
              </Button>
            </div>
          </div>
        }
      >
        <div className="space-y-3">
          <p className="text-xs text-muted">
            Klik dan tarik pada kanvas untuk menentukan area fokus deteksi TNKB (grid panduan 3×3).
          </p>
          <div className="overflow-hidden rounded-md border border-border bg-inset">
            <canvas
              ref={roiCanvasRef}
              width={640}
              height={360}
              onMouseDown={(e) => {
                dragStartRef.current = canvasCoords(e);
              }}
              onMouseMove={(e) => {
                if (!dragStartRef.current) return;
                const cur = canvasCoords(e);
                const x1 = Math.min(dragStartRef.current.x, cur.x);
                const y1 = Math.min(dragStartRef.current.y, cur.y);
                const x2 = Math.max(dragStartRef.current.x, cur.x);
                const y2 = Math.max(dragStartRef.current.y, cur.y);
                if (x2 - x1 > 0.05 && y2 - y1 > 0.05) {
                  setRoiRect([
                    Number(x1.toFixed(3)),
                    Number(y1.toFixed(3)),
                    Number(x2.toFixed(3)),
                    Number(y2.toFixed(3)),
                  ]);
                }
              }}
              onMouseUp={() => {
                dragStartRef.current = null;
              }}
              onMouseLeave={() => {
                dragStartRef.current = null;
              }}
              className="block w-full cursor-crosshair"
            />
          </div>
          <div className="flex items-center justify-between text-xs text-muted tabular-nums">
            <span>
              Koordinat Normalisasi:{" "}
              <code className="font-mono text-ink">
                [{roiRect.map((n) => n.toFixed(2)).join(", ")}]
              </code>
            </span>
          </div>
        </div>
      </Modal>
    </div>
  );
}
