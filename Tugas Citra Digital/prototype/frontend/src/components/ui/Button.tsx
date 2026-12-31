import { forwardRef } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Loader2 } from "lucide-react";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "success"
  | "warning"
  | "danger"
  | "ghost"
  | "icon"
  | "toggle";

export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  active?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-primary text-primary-fg border-primary hover:bg-primary-hover active:opacity-95",
  secondary:
    "bg-elevated text-ink border-border hover:bg-inset active:opacity-95",
  success:
    "bg-ok text-white border-ok hover:opacity-90 active:opacity-95",
  warning:
    "bg-warn text-slate-950 border-warn hover:opacity-90 active:opacity-95",
  danger:
    "bg-danger text-white border-danger hover:opacity-90 active:opacity-95",
  ghost:
    "bg-transparent text-ink-secondary border-transparent hover:bg-elevated hover:text-ink",
  icon:
    "bg-transparent text-ink-secondary border-border hover:bg-elevated hover:text-ink",
  toggle:
    "bg-elevated text-ink-secondary border-border hover:text-ink",
};

const ACTIVE_TOGGLE_CLASSES =
  "bg-primary text-primary-fg border-primary hover:bg-primary-hover hover:text-primary-fg";

const SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-8 px-2.5 text-xs gap-1.5",
  md: "h-9 px-3.5 text-sm gap-2",
  lg: "h-10 px-4 text-sm gap-2",
};

const ICON_SIZE_CLASSES: Record<ButtonSize, string> = {
  sm: "h-8 w-8 p-0",
  md: "h-9 w-9 p-0",
  lg: "h-10 w-10 p-0",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      variant = "secondary",
      size = "md",
      loading = false,
      active = false,
      disabled,
      leftIcon,
      rightIcon,
      className = "",
      type = "button",
      children,
      ...rest
    },
    ref,
  ) {
    const isIconOnly = variant === "icon";
    const sizeCls = isIconOnly ? ICON_SIZE_CLASSES[size] : SIZE_CLASSES[size];
    const variantCls =
      variant === "toggle" && active
        ? ACTIVE_TOGGLE_CLASSES
        : VARIANT_CLASSES[variant];

    return (
      <button
        ref={ref}
        type={type}
        disabled={disabled || loading}
        aria-pressed={variant === "toggle" ? active : rest["aria-pressed"]}
        className={`inline-flex shrink-0 cursor-pointer items-center justify-center rounded-md border font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${sizeCls} ${variantCls} ${className}`}
        {...rest}
      >
        {loading ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        ) : (
          leftIcon
        )}
        {children}
        {!loading && rightIcon}
      </button>
    );
  },
);
