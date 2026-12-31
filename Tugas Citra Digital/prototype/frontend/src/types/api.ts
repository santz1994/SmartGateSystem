export type UserRole = "admin" | "satpam" | "hrga" | "beacukai";

export interface AuthState {
  authenticated: boolean;
  username: string | null;
  role: UserRole | null;
  role_label: string;
  csrf_token: string;
  show_sticker_ui: boolean;
  app_version: string;
}

export interface LoginResponse extends AuthState {
  ok: boolean;
  default_route: string;
  error?: string;
}

export interface LogoutResponse extends AuthState {
  ok: boolean;
}

export type GateDirection = "IN" | "OUT";

export type DecisionCode =
  | "AUTO_OPEN"
  | "NO_MATCH"
  | "OCR_FAILED"
  | "LOW_CONFIDENCE"
  | "MANUAL_OVERRIDE"
  | "REJECTED";

export type AlertLevel = "GREEN" | "AMBER" | "RED";

export type VisitCategory =
  | "COMPANY_CAR"
  | "EMPLOYEE"
  | "CARGO_LOGISTIC"
  | "GUEST";

export type BookingStatus = "ACTIVE" | "USED" | "EXPIRED" | "CANCELLED";

export interface CameraStatus {
  id: number;
  code: string;
  name: string;
  lane_id: string;
  direction: GateDirection;
  cctv_role: "gate" | "gate_plate" | "gate_vehicle" | "approach";
  source_type: "rtsp" | "webcam" | "manual";
  rtsp_url?: string | null;
  sub_rtsp_url?: string | null;
  webcam_device_id?: string | null;
  roi: number[];
  priority: number;
  assist_source_code?: string | null;
  status: string;
  live_status?: string;
  last_seen_at?: string | null;
  object_detection_enabled: boolean;
  is_active: boolean;
}

export interface GateLog {
  id: number;
  session_id: string;
  decision: DecisionCode;
  decision_label?: string;
  decision_alert?: AlertLevel;
  plate_text: string | null;
  sticker_code?: string | null;
  fused_score: number;
  matched_vehicle_id: number | null;
  snapshot_url: string | null;
  snapshot_image_url?: string | null;
  plate_crop_url?: string | null;
  reason: string | null;
  override_by: string | null;
  override_note: string | null;
  override_at: string | null;
  direction: GateDirection;
  visit_category: VisitCategory;
  paired_log_id: number | null;
  dwell_minutes: number | null;
  driver_or_guest_name: string;
  company_or_vendor: string;
  visit_purpose_or_host: string;
  bc_doc_type: string;
  bc_doc_number: string;
  seal_number: string;
  primary_device_id: number | null;
  lane_id: string | null;
  assist_used: number;
  created_at: string;
}

export interface Vehicle {
  id: number;
  plate_number: string;
  sticker_code: string | null;
  owner_name: string;
  owner_type: "warga" | "karyawan" | "tamu";
  vehicle_type: "car" | "motorcycle" | "truck" | "custom";
  requires_booking: number;
  valid_until: string | null;
  is_active: number;
}

export interface Booking {
  id: number;
  plate_number: string;
  visit_category: VisitCategory;
  driver_or_guest_name: string;
  company_or_vendor: string;
  visit_purpose_or_host: string;
  bc_doc_type: string;
  bc_doc_number: string;
  valid_from: string;
  valid_until: string;
  status: BookingStatus;
  created_by: string;
  created_at: string;
}

export interface PipelineStage {
  step: string;
  title: string;
  desc: string;
  name: string;
  url: string;
}

export interface DashboardSummary {
  stats: Record<string, number>;
  decision_stats: Record<string, number>;
  cameras: CameraStatus[];
  pending: GateLog[];
  pending_count: number;
  recent_logs: GateLog[];
  decision_labels: Record<string, string>;
  decision_alerts: Record<string, AlertLevel>;
  visit_category_labels: Record<string, string>;
  ocr_backend: string;
  plate_backend: Record<string, unknown>;
  vehicles: Array<{
    plate_number: string;
    sticker_code: string | null;
    owner_name: string;
    owner_type: string;
    requires_booking: number;
  }>;
  permissions: {
    is_admin: boolean;
    can_operate: boolean;
    can_manage_bookings: boolean;
  };
}
