import type { HTMLAttributes, ReactNode } from "react";
import type { UserRole } from "@/types/api";

export type BadgeTone =
  | "neutral"
  | "ok"
  | "warn"
  | "danger"
  | "info"
  | "in"
  | "out";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  children: ReactNode;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "bg-elevated text-ink-secondary border-border",
  ok: "bg-ok-bg text-ok-fg border-ok-border",
  warn: "bg-warn-bg text-warn-fg border-warn-border",
  danger: "bg-danger-bg text-danger-fg border-danger-border",
  info: "bg-info-bg text-info-fg border-info-border",
  in: "bg-ok-bg text-ok-fg border-ok-border",
  out: "bg-warn-bg text-warn-fg border-warn-border",
};

export function Badge({
  tone = "neutral",
  className = "",
  children,
  ...rest
}: BadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 text-xs font-semibold tracking-wide whitespace-nowrap ${TONE_CLASSES[tone]} ${className}`}
      {...rest}
    >
      {children}
    </span>
  );
}

const ROLE_BADGE_MAP: Record<UserRole, { label: string; classes: string }> = {
  admin: {
    label: "ADMIN",
    classes: "bg-danger-bg text-danger-fg border-danger-border",
  },
  satpam: {
    label: "SATPAM",
    classes: "bg-ok-bg text-ok-fg border-ok-border",
  },
  hrga: {
    label: "HRGA",
    classes: "bg-info-bg text-info-fg border-info-border",
  },
  beacukai: {
    label: "BEACUKAI",
    classes: "bg-warn-bg text-warn-fg border-warn-border",
  },
};

export function RoleBadge({ role }: { role: UserRole }) {
  const cfg = ROLE_BADGE_MAP[role];
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 font-mono text-[11px] font-bold tracking-wider whitespace-nowrap ${cfg.classes}`}
    >
      {cfg.label}
    </span>
  );
}
