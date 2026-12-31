import type { BadgeTone } from "@/components/ui/Badge";
import type { AlertLevel } from "@/types/api";

export type { AlertLevel };

export function alertToTone(alert?: string | null): BadgeTone {
  switch ((alert || "").toUpperCase()) {
    case "GREEN":
      return "ok";
    case "RED":
      return "danger";
    case "AMBER":
      return "warn";
    default:
      return "neutral";
  }
}

export function decisionToTone(decision?: string | null): BadgeTone {
  switch ((decision || "").toUpperCase()) {
    case "AUTO_OPEN":
    case "MANUAL_OVERRIDE":
      return "ok";
    case "REJECTED":
      return "danger";
    case "NO_MATCH":
    case "OCR_FAILED":
    case "LOW_CONFIDENCE":
      return "warn";
    default:
      return "neutral";
  }
}

export const PENDING_DECISIONS = new Set([
  "NO_MATCH",
  "OCR_FAILED",
  "LOW_CONFIDENCE",
]);

export function formatScore(score?: number | null): string {
  if (score === null || score === undefined || Number.isNaN(Number(score))) {
    return "0.00";
  }
  return Number(score).toFixed(2);
}

export function formatPercent(ratio?: number | null): string {
  if (ratio === null || ratio === undefined || Number.isNaN(Number(ratio))) {
    return "0%";
  }
  return `${Math.round(Number(ratio) * 100)}%`;
}

export function formatDwell(minutes?: number | null): string {
  if (minutes === null || minutes === undefined) return "—";
  const mins = Math.max(0, Math.round(minutes));
  const hours = Math.floor(mins / 60);
  const rem = mins % 60;
  if (hours && rem) return `${hours} jam ${rem} menit`;
  if (hours) return `${hours} jam`;
  return `${rem} menit`;
}

/** Local YYYY-MM-DD using browser local getters (NEVER toISOString). */
export function toLocalDateString(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/** Local YYYY-MM-DDTHH:MM for datetime-local inputs (NEVER toISOString). */
export function toLocalDatetimeInput(d: Date): string {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${y}-${m}-${day}T${hh}:${mm}`;
}

/** Convert 'YYYY-MM-DD HH:MM:SS' from DB to 'YYYY-MM-DDTHH:MM'. */
export function dbDatetimeToInput(raw?: string | null): string {
  const clean = (raw || "").trim().replace(" ", "T");
  return clean.length >= 16 ? clean.slice(0, 16) : clean;
}

export function isUserInteractingWithForm(): boolean {
  const el = document.activeElement;
  if (!el) return false;
  const tag = el.tagName.toUpperCase();
  return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
}

export function toImageUrl(path?: string | null): string | null {
  if (!path) return null;
  if (path.startsWith("/") || path.startsWith("data:")) return path;
  return `/${path}`;
}
