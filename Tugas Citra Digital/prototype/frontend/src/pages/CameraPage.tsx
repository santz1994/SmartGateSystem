import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Camera,
  Check,
  Play,
  RefreshCw,
  ScanLine,
  Settings2,
  ShieldCheck,
  ShieldAlert,
  Square,
  XCircle,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { decisionToTone, formatPercent, formatScore } from "@/lib/format";
import { Badge, Button, Modal, PlateChip, useToast } from "@/components/ui";
import type { CameraStatus, GateDirection } from "@/types/api";

interface DetectionBox {
  kind: "vehicle" | "plate" | "sticker" | "person";
  bbox: [number, number, number, number];
  confidence: number;
  class_name?: string;
  primary?: boolean;
  rejected?: boolean;
}

interface EvaluateFrameInfo {
  is_best_frame?: boolean;
  frame_width?: number;
  frame_height?: number;
  detections?: DetectionBox[];
}

interface EvaluateResponse {
  decision?: string;
  plate_text?: string | null;
  plate_confidence?: number;
  fused_score?: number;
  reason?: string;
  direction?: GateDirection;
  log_id?: number | null;
  session_id?: string;
  object_detect?: boolean;
  approach_corroborated?: boolean;
  is_registered?: boolean;
  has_active_booking?: boolean;
  modal_confidence_threshold?: number;
  matched_vehicle?: {
    owner_name?: string;
    owner_type?: string;
    vehicle_type?: string;
  } | null;
  matched_vehicle_booking?: {
    driver_or_guest_name?: string;
    company_or_vendor?: string;
    visit_purpose_or_host?: string;
    visit_category?: string;
  } | null;
  gate?: { fast_exit?: boolean };
  frames?: EvaluateFrameInfo[];
}

interface CamerasApiResponse {
  cameras: CameraStatus[];
}

interface GateModalContext {
  camera: CameraStatus;
  data: EvaluateResponse;
  isRegistered: boolean;
  hasBooking: boolean;
  isAuthorized: boolean;
  direction: GateDirection;
  plateText: string;
  plateConfidence: number;
  fusedScore: number;
  logId: number | null;
  sessionId: string;
}

const MODAL_COOLDOWN_MS = 25000;
const VISIT_CATEGORIES = [
  { value: "GUEST", label: "Tamu / Pengunjung" },
  { value: "CARGO_LOGISTIC", label: "Kargo / Logistik" },
  { value: "COMPANY_CAR", label: "Kendaraan Perusahaan" },
  { value: "EMPLOYEE", label: "Karyawan" },
];
const BC_DOC_TYPES = [
  "NONE",
  "BC 2.3",
  "BC 2.5",
  "BC 2.7",
  "BC 4.0",
  "BC 4.1",
  "SURAT_JALAN",
];

function computeContainRect(
  boxW: number,
  boxH: number,
  mediaW: number,
  mediaH: number,
) {
  if (!boxW || !boxH || !mediaW || !mediaH) {
    return { offsetX: 0, offsetY: 0, renderW: boxW, renderH: boxH };
  }
  const mediaAspect = mediaW / mediaH;
  const boxAspect = boxW / boxH;
  let renderW = boxW;
  let renderH = boxH;
  if (mediaAspect > boxAspect) {
    renderW = boxW;
    renderH = boxW / mediaAspect;
  } else {
    renderH = boxH;
    renderW = boxH * mediaAspect;
  }
  return {
    offsetX: (boxW - renderW) / 2,
    offsetY: (boxH - renderH) / 2,
    renderW,
    renderH,
  };
}

function drawSlotDetections(
  canvas: HTMLCanvasElement | null,
  media: HTMLVideoElement | HTMLImageElement | null,
  roi: number[],
  objectDetect: boolean,
  data: EvaluateResponse | null,
) {
  if (!canvas || !media || !media.clientWidth || !media.clientHeight) return;
  const natW =
    media instanceof HTMLVideoElement ? media.videoWidth : media.naturalWidth;
  const natH =
    media instanceof HTMLVideoElement ? media.videoHeight : media.naturalHeight;

  canvas.width = media.clientWidth;
  canvas.height = media.clientHeight;
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  const primaryFrame =
    (data?.frames || []).find((f) => f.is_best_frame) ||
    (data?.frames || [])[0] ||
    null;
  const srcW = Number(primaryFrame?.frame_width) || natW;
  const srcH = Number(primaryFrame?.frame_height) || natH;

  const { offsetX, offsetY, renderW, renderH } = computeContainRect(
    canvas.width,
    canvas.height,
    natW || srcW,
    natH || srcH,
  );

  // Draw ROI guide
  const [rx1, ry1, rx2, ry2] =
    roi.length === 4 ? roi : [0.05, 0.35, 0.95, 1.0];
  ctx.strokeStyle = "rgba(56, 189, 248, 0.7)";
  ctx.setLineDash([8, 6]);
  ctx.lineWidth = 2;
  ctx.strokeRect(
    offsetX + rx1 * renderW,
    offsetY + ry1 * renderH,
    (rx2 - rx1) * renderW,
    (ry2 - ry1) * renderH,
  );
  ctx.setLineDash([]);

  if (!data || !srcW || !srcH) return;
  const sx = renderW / srcW;
  const sy = renderH / srcH;
  const drawObjects = Boolean(objectDetect && data.object_detect !== false);

  const colors: Record<string, string> = {
    vehicle: "#38bdf8",
    plate: "#10b981",
    sticker: "#f59e0b",
    person: "rgba(203, 213, 225, 0.45)",
  };
  const order: Record<string, number> = {
    vehicle: 0,
    plate: 1,
    sticker: 2,
    person: 3,
  };

  const boxes: DetectionBox[] = [];
  for (const frame of data.frames || []) {
    for (const det of frame.detections || []) {
      if (!drawObjects && (det.kind === "vehicle" || det.kind === "person")) {
        continue;
      }
      boxes.push(det);
    }
  }
  boxes.sort((a, b) => (order[a.kind] ?? 9) - (order[b.kind] ?? 9));

  for (const det of boxes) {
    const [x1, y1, x2, y2] = det.bbox;
    const dx = offsetX + x1 * sx;
    const dy = offsetY + y1 * sy;
    const dw = (x2 - x1) * sx;
    const dh = (y2 - y1) * sy;
    const color = colors[det.kind] || "#ffffff";
    const isVehicle = det.kind === "vehicle";
    const isPerson = det.kind === "person";
    const secondary = !det.primary && !isVehicle && !isPerson;
    const rejected = Boolean(det.rejected);

    if (isPerson) {
      ctx.strokeStyle = colors.person;
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 4]);
      ctx.strokeRect(dx, dy, dw, dh);
      ctx.setLineDash([]);
    } else if (secondary || rejected) {
      ctx.strokeStyle = "rgba(255,255,255,0.35)";
      ctx.lineWidth = 1;
      ctx.strokeRect(dx, dy, dw, dh);
    } else {
      ctx.strokeStyle = color;
      ctx.lineWidth = 3;
      ctx.strokeRect(dx, dy, dw, dh);
    }

    if (secondary || rejected) continue;
    const tag = `${det.class_name || det.kind} ${det.confidence.toFixed(2)}`;
    ctx.font = isPerson ? "11px sans-serif" : "13px sans-serif";
    const tagW = ctx.measureText(tag).width + 8;
    const tagH = isPerson ? 15 : 18;
    const labelY = Math.max(offsetY + tagH, dy);
    ctx.fillStyle = isPerson ? "rgba(30,41,59,0.85)" : color;
    ctx.fillRect(dx, labelY - tagH, tagW, tagH);
    ctx.fillStyle = isPerson ? "#e2e8f0" : "#0f172a";
    ctx.fillText(tag, dx + 4, labelY - 4);
  }

  if (data.plate_text) {
    ctx.font = "bold 17px monospace";
    ctx.fillStyle = "#10b981";
    ctx.fillText(
      `${data.plate_text} (${Math.round((data.plate_confidence || 0) * 100)}%)`,
      offsetX + 10,
      offsetY + renderH - 12,
    );
  } else if (drawObjects && data.gate?.fast_exit) {
    ctx.font = "bold 14px sans-serif";
    ctx.fillStyle = "#f59e0b";
    ctx.fillText(
      "Vehicle-First Gate: 0 panggilan OCR",
      offsetX + 10,
      offsetY + renderH - 12,
    );
  }
}

export function CameraPage() {
  const { role } = useAuth();
  const toast = useToast();

  const [cameras, setCameras] = useState<CameraStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [videoDevices, setVideoDevices] = useState<MediaDeviceInfo[]>([]);

  // Per-slot UI state keyed by camera.code
  const [slotRunning, setSlotRunning] = useState<Record<string, boolean>>({});
  const [slotDeviceId, setSlotDeviceId] = useState<Record<string, string>>({});
  const [slotObjectDetect, setSlotObjectDetect] = useState<Record<string, boolean>>({});
  const [slotResults, setSlotResults] = useState<Record<string, EvaluateResponse>>({});
  const [slotScanning, setSlotScanning] = useState<Record<string, boolean>>({});

  // Global controls
  const [plateEnabled, setPlateEnabled] = useState(true);
  const [globalObjectMode, setGlobalObjectMode] = useState<"slot" | "on" | "off">("slot");
  const [autoScan, setAutoScan] = useState(false);
  const [autoSave, setAutoSave] = useState(true);
  const [lastResult, setLastResult] = useState<{
    camName: string;
    data: EvaluateResponse;
  } | null>(null);

  // Refs for DOM elements & streams
  const videoRefs = useRef<Record<string, HTMLVideoElement | null>>({});
  const imgRefs = useRef<Record<string, HTMLImageElement | null>>({});
  const canvasRefs = useRef<Record<string, HTMLCanvasElement | null>>({});
  const streamsRef = useRef<Record<string, MediaStream>>({});
  const busyRef = useRef(false);
  const rrIndexRef = useRef(0);
  const modalCooldownsRef = useRef<Map<string, number>>(new Map());

  // Gate Confirmation Modal (>= 77%)
  const [gateModal, setGateModal] = useState<GateModalContext | null>(null);
  const [gmDriver, setGmDriver] = useState("");
  const [gmCompany, setGmCompany] = useState("");
  const [gmNote, setGmNote] = useState("");
  const [gmCategory, setGmCategory] = useState("GUEST");
  const [gmBcType, setGmBcType] = useState("NONE");
  const [gmBcNumber, setGmBcNumber] = useState("");
  const [gmSealNumber, setGmSealNumber] = useState("");
  const [gmError, setGmError] = useState<string | null>(null);
  const [gmSubmitting, setGmSubmitting] = useState(false);

  const loadCameras = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<CamerasApiResponse>("/api/cameras");
      const active = res.cameras.filter((c) => c.is_active);
      setCameras(active);
      const objMap: Record<string, boolean> = {};
      const devMap: Record<string, string> = {};
      for (const cam of active) {
        objMap[cam.code] = Boolean(cam.object_detection_enabled);
        devMap[cam.code] = cam.webcam_device_id || "";
      }
      setSlotObjectDetect(objMap);
      setSlotDeviceId(devMap);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal memuat daftar kamera.",
      );
    } finally {
      setLoading(false);
    }
  }, [toast]);

  const enumerateWebcams = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    try {
      const devs = await navigator.mediaDevices.enumerateDevices();
      setVideoDevices(devs.filter((d) => d.kind === "videoinput"));
    } catch {
      // ignore if permission not granted yet
    }
  }, []);

  useEffect(() => {
    void loadCameras();
    void enumerateWebcams();
    return () => {
      for (const stream of Object.values(streamsRef.current)) {
        stream.getTracks().forEach((t) => t.stop());
      }
      streamsRef.current = {};
    };
  }, [loadCameras, enumerateWebcams]);

  const stopWebcam = useCallback((code: string) => {
    const existing = streamsRef.current[code];
    if (existing) {
      existing.getTracks().forEach((t) => t.stop());
      delete streamsRef.current[code];
    }
    const video = videoRefs.current[code];
    if (video) {
      video.srcObject = null;
    }
    setSlotRunning((prev) => ({ ...prev, [code]: false }));
  }, []);

  const startWebcam = useCallback(
    async (cam: CameraStatus, overrideDeviceId?: string) => {
      if (!navigator.mediaDevices?.getUserMedia) {
        toast.error("Browser tidak mendukung akses webcam WebRTC.");
        return;
      }
      stopWebcam(cam.code);
      const targetId = overrideDeviceId ?? slotDeviceId[cam.code];
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: targetId
            ? { deviceId: { exact: targetId }, width: { ideal: 1280 }, height: { ideal: 720 } }
            : { width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
        streamsRef.current[cam.code] = stream;
        const video = videoRefs.current[cam.code];
        if (video) {
          video.srcObject = stream;
          await video.play();
        }
        setSlotRunning((prev) => ({ ...prev, [cam.code]: true }));
        void enumerateWebcams();
      } catch (err) {
        toast.error(
          `Gagal menyalakan webcam ${cam.name}: ${err instanceof Error ? err.message : "Izin ditolak"}`,
        );
      }
    },
    [enumerateWebcams, slotDeviceId, stopWebcam, toast],
  );

  const effectiveObjectDetect = useCallback(
    (cam: CameraStatus) => {
      if (globalObjectMode === "on") return true;
      if (globalObjectMode === "off") return false;
      return slotObjectDetect[cam.code] ?? Boolean(cam.object_detection_enabled);
    },
    [globalObjectMode, slotObjectDetect],
  );

  const closeGateModal = useCallback(
    (applyCooldown = true) => {
      if (applyCooldown && gateModal) {
        const key = `${gateModal.direction}:${gateModal.plateText.replace(/\s+/g, "").toUpperCase()}`;
        modalCooldownsRef.current.set(key, Date.now());
      }
      setGateModal(null);
      setGmError(null);
      setGmSubmitting(false);
    },
    [gateModal],
  );

  const maybeOpenGateModal = useCallback(
    (cam: CameraStatus, data: EvaluateResponse) => {
      if (gateModal) return;
      const threshold = Number(data.modal_confidence_threshold ?? 0.77);
      const plate = (data.plate_text || "").trim();
      const conf = Number(data.plate_confidence || 0);
      if (!plate || conf < threshold) return;
      const dir = (data.direction || cam.direction || "IN") as GateDirection;
      const key = `${dir}:${plate.replace(/\s+/g, "").toUpperCase()}`;
      const lastMs = modalCooldownsRef.current.get(key);
      if (lastMs && Date.now() - lastMs < MODAL_COOLDOWN_MS) return;

      const isRegistered = Boolean(data.is_registered);
      const hasBooking = Boolean(
        data.has_active_booking || data.matched_vehicle_booking,
      );
      setGmDriver(data.matched_vehicle_booking?.driver_or_guest_name || "");
      setGmCompany(data.matched_vehicle_booking?.company_or_vendor || "");
      setGmCategory(data.matched_vehicle_booking?.visit_category || "GUEST");
      setGmBcType("NONE");
      setGmBcNumber("");
      setGmSealNumber("");
      setGmNote("");
      setGmError(null);
      setGateModal({
        camera: cam,
        data,
        isRegistered,
        hasBooking,
        isAuthorized: isRegistered || hasBooking,
        direction: dir,
        plateText: plate,
        plateConfidence: conf,
        fusedScore: Number(data.fused_score || conf),
        logId: data.log_id ?? null,
        sessionId: data.session_id || "",
      });
    },
    [gateModal],
  );

  const captureAndEvaluate = useCallback(
    async (cam: CameraStatus, persist: boolean) => {
      if (busyRef.current) return;
      busyRef.current = true;
      setSlotScanning((prev) => ({ ...prev, [cam.code]: true }));

      try {
        let blob: Blob | null = null;
        if (cam.source_type === "rtsp") {
          const resp = await fetch(`/api/cameras/${cam.code}/snapshot`, {
            credentials: "same-origin",
          });
          if (!resp.ok) throw new Error("Snapshot RTSP belum tersedia.");
          blob = await resp.blob();
        } else {
          const video = videoRefs.current[cam.code];
          if (!video || !video.videoWidth || !video.videoHeight) {
            return;
          }
          const off = document.createElement("canvas");
          off.width = video.videoWidth;
          off.height = video.videoHeight;
          const ctx = off.getContext("2d");
          if (!ctx) return;
          ctx.drawImage(video, 0, 0, off.width, off.height);
          blob = await new Promise<Blob | null>((resolve) =>
            off.toBlob(resolve, "image/jpeg", 0.9),
          );
        }

        if (!blob) return;
        const fd = new FormData();
        fd.append("images", blob, `${cam.code}.jpg`);
        const objDet = effectiveObjectDetect(cam);
        const qs = new URLSearchParams({
          camera_code: cam.code,
          device_id: String(cam.id),
          direction: cam.direction,
          plate: plateEnabled ? "1" : "0",
          sticker: "0",
          object_detect: objDet ? "1" : "0",
          persist: persist ? "1" : "0",
          persist_only_if_plate: "1",
          fast: "1",
        });

        const res = await api.post<EvaluateResponse>(
          `/api/evaluate?${qs.toString()}`,
          fd,
        );
        setSlotResults((prev) => ({ ...prev, [cam.code]: res }));
        setLastResult({ camName: cam.name, data: res });

        const media =
          cam.source_type === "rtsp"
            ? imgRefs.current[cam.code]
            : videoRefs.current[cam.code];
        drawSlotDetections(
          canvasRefs.current[cam.code],
          media,
          cam.roi,
          objDet,
          res,
        );
        maybeOpenGateModal(cam, res);
      } catch (err) {
        if (!autoScan) {
          toast.error(
            err instanceof Error ? err.message : `Gagal memindai ${cam.name}.`,
          );
        }
      } finally {
        busyRef.current = false;
        setSlotScanning((prev) => ({ ...prev, [cam.code]: false }));
      }
    },
    [autoScan, effectiveObjectDetect, maybeOpenGateModal, plateEnabled, toast],
  );

  // Round-robin auto-scan loop (paused while Gate Confirmation Modal is open)
  useEffect(() => {
    if (!autoScan || gateModal || cameras.length === 0) return;
    const timer = window.setInterval(() => {
      if (busyRef.current || document.visibilityState !== "visible") return;
      const readyCams = cameras.filter(
        (c) => c.source_type === "rtsp" || slotRunning[c.code],
      );
      if (readyCams.length === 0) return;
      const idx = rrIndexRef.current % readyCams.length;
      rrIndexRef.current = idx + 1;
      void captureAndEvaluate(readyCams[idx], autoSave);
    }, 1500);
    return () => window.clearInterval(timer);
  }, [autoScan, autoSave, cameras, captureAndEvaluate, gateModal, slotRunning]);

  const submitGateConfirm = useCallback(
    async (action: "confirm_registered" | "bypass" | "reject") => {
      if (!gateModal || gmSubmitting) return;
      if (action === "bypass" && !gmNote.trim()) {
        setGmError("Catatan audit wajib diisi untuk Bypass kendaraan tidak terdaftar.");
        return;
      }
      setGmError(null);
      setGmSubmitting(true);
      try {
        const res = await api.post<{ ok: boolean; message: string; log_id?: number }>(
          "/api/gate/confirm",
          {
            action,
            log_id: gateModal.logId,
            session_id: gateModal.sessionId,
            plate_text: gateModal.plateText,
            plate_confidence: gateModal.plateConfidence,
            fused_score: gateModal.fusedScore,
            direction: gateModal.direction,
            device_id: gateModal.camera.id,
            note: gmNote.trim(),
            visit_category: gmCategory,
            driver_or_guest_name: gmDriver.trim(),
            company_or_vendor: gmCompany.trim(),
            bc_doc_type: gmBcType,
            bc_doc_number: gmBcNumber.trim(),
            seal_number: gmSealNumber.trim(),
          },
        );
        toast.success(res.message || "Keputusan otorisasi berhasil dicatat.");
        closeGateModal(true);
      } catch (err) {
        setGmError(
          err instanceof ApiError ? err.message : "Gagal menyimpan konfirmasi.",
        );
      } finally {
        setGmSubmitting(false);
      }
    },
    [
      closeGateModal,
      gateModal,
      gmBcNumber,
      gmBcType,
      gmCategory,
      gmCompany,
      gmDriver,
      gmNote,
      gmSealNumber,
      gmSubmitting,
      toast,
    ],
  );

  // Enter shortcut for authorized modal confirmation
  useEffect(() => {
    if (!gateModal || !gateModal.isAuthorized) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Enter" && !gmSubmitting) {
        const tag = (e.target as HTMLElement | null)?.tagName?.toUpperCase();
        if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
          e.preventDefault();
          void submitGateConfirm("confirm_registered");
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [gateModal, gmSubmitting, submitGateConfirm]);

  return (
    <div className="space-y-4">
      {/* Header & Global Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-ink">
            Live Multi-Kamera 4CH
          </h1>
          <p className="text-xs text-muted">
            WebRTC + RTSP · Overlay deteksi 1:1 (contain) · Modal konfirmasi ≥ 77%
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="toggle"
            size="sm"
            active={plateEnabled}
            onClick={() => setPlateEnabled((p) => !p)}
          >
            Plat TNKB: {plateEnabled ? "Aktif" : "Nonaktif"}
          </Button>
          <Button
            variant="toggle"
            size="sm"
            active={globalObjectMode !== "off"}
            onClick={() =>
              setGlobalObjectMode((m) =>
                m === "slot" ? "on" : m === "on" ? "off" : "slot",
              )
            }
          >
            Deteksi Objek:{" "}
            {globalObjectMode === "slot"
              ? "Per Slot"
              : globalObjectMode === "on"
                ? "Semua Aktif"
                : "Plat-Only"}
          </Button>
          <Button
            variant="toggle"
            size="sm"
            active={autoScan}
            onClick={() => setAutoScan((p) => !p)}
            leftIcon={<ScanLine className="h-3.5 w-3.5" aria-hidden="true" />}
          >
            Auto-Scan: {autoScan ? "Aktif" : "Mati"}
          </Button>
          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-border bg-elevated px-2.5 py-1.5 text-xs text-ink-secondary">
            <input
              type="checkbox"
              checked={autoSave}
              onChange={(e) => setAutoSave(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-border bg-inset"
            />
            Auto-Simpan Log
          </label>
          {role === "admin" && (
            <Link
              to="/cameras/settings"
              className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-elevated px-3 text-xs font-medium text-ink hover:bg-inset"
            >
              <Settings2 className="h-3.5 w-3.5" aria-hidden="true" />
              Pengaturan
            </Link>
          )}
        </div>
      </div>

      {/* 4CH Grid */}
      {loading ? (
        <div className="rounded-lg border border-border bg-surface p-8 text-center text-sm text-muted">
          Memuat konfigurasi kamera 4CH...
        </div>
      ) : cameras.length === 0 ? (
        <div className="rounded-lg border border-border bg-surface p-8 text-center text-sm text-muted">
          Tidak ada kamera aktif. Aktifkan kanal kamera di{" "}
          <Link to="/cameras/settings" className="text-info hover:underline">
            Pengaturan Kamera
          </Link>
          .
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {cameras.map((cam) => {
            const isRtsp = cam.source_type === "rtsp";
            const isRunning = Boolean(slotRunning[cam.code]);
            const objDet = effectiveObjectDetect(cam);
            const res = slotResults[cam.code];
            const isScanning = Boolean(slotScanning[cam.code]);

            return (
              <section
                key={cam.code}
                className="flex flex-col overflow-hidden rounded-lg border border-border bg-surface"
              >
                {/* Slot Header */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-elevated px-3.5 py-2">
                  <div className="flex items-center gap-2">
                    <Camera className="h-4 w-4 text-info" aria-hidden="true" />
                    <span className="text-xs font-bold text-ink">{cam.name}</span>
                    <Badge tone={cam.direction === "OUT" ? "out" : "in"}>
                      {cam.direction}
                    </Badge>
                    <Badge tone="neutral">
                      {cam.cctv_role === "gate_plate"
                        ? "PLAT GERBANG"
                        : cam.cctv_role === "gate_vehicle"
                          ? "KENDARAAN & PENGUAT"
                          : cam.cctv_role.toUpperCase()}
                    </Badge>
                  </div>
                  <div className="flex items-center gap-1.5">
                    {res?.approach_corroborated && (
                      <Badge tone="ok">+6% Terkoroborasi</Badge>
                    )}
                    <Button
                      variant="toggle"
                      size="sm"
                      active={objDet}
                      onClick={() =>
                        setSlotObjectDetect((prev) => ({
                          ...prev,
                          [cam.code]: !objDet,
                        }))
                      }
                    >
                      {objDet ? "Objek + Plat" : "Plat + OCR Saja"}
                    </Button>
                  </div>
                </div>

                {/* Video / RTSP Viewport + 1:1 Contain Overlay Canvas */}
                <div className="relative aspect-video w-full overflow-hidden bg-inset">
                  {isRtsp ? (
                    <img
                      ref={(el) => {
                        imgRefs.current[cam.code] = el;
                      }}
                      src={`/api/cameras/${cam.code}/stream`}
                      alt={`Stream RTSP ${cam.name}`}
                      className="h-full w-full object-contain"
                    />
                  ) : (
                    <video
                      ref={(el) => {
                        videoRefs.current[cam.code] = el;
                      }}
                      playsInline
                      muted
                      className="h-full w-full object-contain"
                    />
                  )}
                  <canvas
                    ref={(el) => {
                      canvasRefs.current[cam.code] = el;
                    }}
                    className="pointer-events-none absolute inset-0 h-full w-full"
                  />
                  {!isRtsp && !isRunning && (
                    <div className="absolute inset-0 flex flex-col items-center justify-center bg-inset/80 text-xs text-muted">
                      <Camera className="mb-1.5 h-6 w-6 opacity-60" aria-hidden="true" />
                      <span>Webcam belum dinyalakan</span>
                    </div>
                  )}
                </div>

                {/* Slot Controls */}
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-elevated px-3 py-2">
                  {!isRtsp ? (
                    <div className="flex flex-wrap items-center gap-1.5">
                      <select
                        aria-label={`Pilih webcam untuk ${cam.name}`}
                        value={slotDeviceId[cam.code] || ""}
                        onChange={(e) => {
                          const val = e.target.value;
                          setSlotDeviceId((prev) => ({ ...prev, [cam.code]: val }));
                          if (isRunning) void startWebcam(cam, val);
                        }}
                        className="h-8 max-w-[170px] rounded-md border border-border bg-inset px-2 text-xs text-ink"
                      >
                        <option value="">Webcam Default</option>
                        {videoDevices.map((d, i) => (
                          <option key={d.deviceId} value={d.deviceId}>
                            {d.label || `Kamera ${i + 1}`}
                          </option>
                        ))}
                      </select>
                      <Button
                        variant="success"
                        size="sm"
                        onClick={() => void startWebcam(cam)}
                        leftIcon={<Play className="h-3.5 w-3.5" aria-hidden="true" />}
                      >
                        Nyalakan
                      </Button>
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={!isRunning}
                        onClick={() => stopWebcam(cam.code)}
                        leftIcon={<Square className="h-3.5 w-3.5" aria-hidden="true" />}
                      >
                        Matikan
                      </Button>
                    </div>
                  ) : (
                    <Badge tone="info">RTSP Live Stream</Badge>
                  )}

                  <div className="flex items-center gap-2">
                    {res?.plate_text && <PlateChip plate={res.plate_text} />}
                    <Button
                      variant="primary"
                      size="sm"
                      loading={isScanning}
                      disabled={!isRtsp && !isRunning}
                      onClick={() => void captureAndEvaluate(cam, autoSave)}
                      leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
                    >
                      Pindai
                    </Button>
                  </div>
                </div>
              </section>
            );
          })}
        </div>
      )}

      {/* Last Detection Result Strip */}
      {lastResult && (
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-muted">{lastResult.camName}:</span>
            <PlateChip plate={lastResult.data.plate_text} />
            <Badge tone={decisionToTone(lastResult.data.decision)}>
              {lastResult.data.decision || "—"}
            </Badge>
            <span className="font-mono text-ink tabular-nums">
              Conf {formatPercent(lastResult.data.plate_confidence)} · Skor{" "}
              {formatScore(lastResult.data.fused_score)}
            </span>
            <span className="text-muted">{lastResult.data.reason || ""}</span>
          </div>
          {lastResult.data.log_id && (
            <Link
              to={`/logs/${lastResult.data.log_id}`}
              className="font-medium text-info hover:underline"
            >
              Detail Log #{lastResult.data.log_id} →
            </Link>
          )}
        </section>
      )}

      {/* Gate Confirmation Modal (>= 77%) */}
      <Modal
        open={Boolean(gateModal)}
        onClose={() => closeGateModal(true)}
        size="md"
        title={
          gateModal ? (
            <div className="flex items-center gap-2">
              {gateModal.isAuthorized ? (
                <ShieldCheck className="h-5 w-5 text-ok" aria-hidden="true" />
              ) : (
                <ShieldAlert className="h-5 w-5 text-warn" aria-hidden="true" />
              )}
              <span>
                {gateModal.isAuthorized
                  ? "Konfirmasi Otorisasi Kendaraan Terdaftar"
                  : "Verifikasi Kendaraan Belum Terdaftar"}
              </span>
            </div>
          ) : (
            ""
          )
        }
      >
        {gateModal && (
          <div className="space-y-4">
            <div
              className={`flex flex-col items-center rounded-md border p-4 text-center ${
                gateModal.isAuthorized
                  ? "border-ok-border bg-ok-bg/40"
                  : "border-warn-border bg-warn-bg/40"
              }`}
            >
              <PlateChip plate={gateModal.plateText} size="lg" />
              <div className="mt-2 flex flex-wrap justify-center gap-1.5">
                <Badge tone={gateModal.direction === "OUT" ? "out" : "in"}>
                  {gateModal.direction === "OUT" ? "KELUAR (OUT)" : "MASUK (IN)"}
                </Badge>
                <Badge tone={gateModal.isAuthorized ? "ok" : "warn"}>
                  Keyakinan {formatPercent(gateModal.plateConfidence)}
                </Badge>
                {gateModal.data.approach_corroborated && (
                  <Badge tone="info">+6% Koroborasi</Badge>
                )}
              </div>
              {gateModal.data.matched_vehicle?.owner_name && (
                <p className="mt-2 text-xs font-medium text-ink">
                  Pemilik: {gateModal.data.matched_vehicle.owner_name} (
                  {gateModal.data.matched_vehicle.owner_type})
                </p>
              )}
              {gateModal.data.matched_vehicle_booking && (
                <p className="mt-1 text-xs text-ink-secondary">
                  Jadwal Aktif:{" "}
                  {gateModal.data.matched_vehicle_booking.driver_or_guest_name ||
                    "—"}{" "}
                  ·{" "}
                  {gateModal.data.matched_vehicle_booking.company_or_vendor || "—"}
                </p>
              )}
            </div>

            {gmError && (
              <div
                role="alert"
                className="rounded-md border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-fg"
              >
                {gmError}
              </div>
            )}

            {gateModal.isAuthorized ? (
              <div className="space-y-3 text-center">
                <p className="text-xs text-muted">
                  Tekan <kbd className="rounded border border-border bg-elevated px-1.5 py-0.5 font-mono text-ink">Enter</kbd>{" "}
                  atau klik tombol di bawah untuk mencatat otorisasi gerbang.
                </p>
                <div className="flex justify-center gap-2">
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => closeGateModal(true)}
                  >
                    Abaikan
                  </Button>
                  <Button
                    variant="success"
                    size="md"
                    loading={gmSubmitting}
                    onClick={() => void submitGateConfirm("confirm_registered")}
                    leftIcon={<Check className="h-4 w-4" aria-hidden="true" />}
                  >
                    Konfirmasi Otorisasi (Enter)
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-2.5 text-xs">
                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block font-medium text-ink-secondary">
                      Kategori Kunjungan
                    </label>
                    <select
                      value={gmCategory}
                      onChange={(e) => setGmCategory(e.target.value)}
                      className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                    >
                      {VISIT_CATEGORIES.map((c) => (
                        <option key={c.value} value={c.value}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block font-medium text-ink-secondary">
                      Dokumen BC
                    </label>
                    <select
                      value={gmBcType}
                      onChange={(e) => setGmBcType(e.target.value)}
                      className="h-8 w-full rounded-md border border-border bg-inset px-2 text-ink"
                    >
                      {BC_DOC_TYPES.map((bc) => (
                        <option key={bc} value={bc}>
                          {bc}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block font-medium text-ink-secondary">
                      Nama Pengemudi / Tamu
                    </label>
                    <input
                      type="text"
                      value={gmDriver}
                      onChange={(e) => setGmDriver(e.target.value)}
                      className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-medium text-ink-secondary">
                      Perusahaan / Vendor
                    </label>
                    <input
                      type="text"
                      value={gmCompany}
                      onChange={(e) => setGmCompany(e.target.value)}
                      className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <div>
                    <label className="mb-1 block font-medium text-ink-secondary">
                      No. Dokumen BC
                    </label>
                    <input
                      type="text"
                      value={gmBcNumber}
                      onChange={(e) => setGmBcNumber(e.target.value)}
                      className="h-8 w-full rounded-md border border-border bg-inset px-2.5 font-mono text-ink"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block font-medium text-ink-secondary">
                      No. Segel
                    </label>
                    <input
                      type="text"
                      value={gmSealNumber}
                      onChange={(e) => setGmSealNumber(e.target.value)}
                      className="h-8 w-full rounded-md border border-border bg-inset px-2.5 font-mono text-ink"
                    />
                  </div>
                </div>

                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Catatan Audit (wajib untuk Bypass)
                  </label>
                  <input
                    type="text"
                    value={gmNote}
                    onChange={(e) => setGmNote(e.target.value)}
                    placeholder="Alasan otorisasi manual..."
                    className="h-8 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  />
                </div>

                <div className="flex flex-wrap justify-end gap-2 border-t border-border pt-3">
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => closeGateModal(true)}
                  >
                    Tutup
                  </Button>
                  <Button
                    variant="danger"
                    size="sm"
                    loading={gmSubmitting}
                    onClick={() => void submitGateConfirm("reject")}
                    leftIcon={<XCircle className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Tolak Akses
                  </Button>
                  <Button
                    variant="warning"
                    size="sm"
                    loading={gmSubmitting}
                    onClick={() => void submitGateConfirm("bypass")}
                    leftIcon={<Check className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Catat Bypass
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
