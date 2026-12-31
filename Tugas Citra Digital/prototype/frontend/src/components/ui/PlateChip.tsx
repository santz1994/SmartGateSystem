export interface PlateChipProps {
  plate?: string | null;
  size?: "sm" | "lg";
  className?: string;
}

export function PlateChip({ plate, size = "sm", className = "" }: PlateChipProps) {
  const text = (plate || "").trim() || "—";
  const sizeCls =
    size === "lg"
      ? "px-4 py-1.5 text-xl font-bold tracking-[0.14em] border-2 rounded-md"
      : "px-2 py-0.5 text-xs font-semibold tracking-[0.08em] border rounded";

  return (
    <code
      className={`inline-flex items-center justify-center bg-plate-bg border-plate-border text-plate-fg font-mono whitespace-nowrap select-all ${sizeCls} ${className}`}
    >
      {text}
    </code>
  );
}
