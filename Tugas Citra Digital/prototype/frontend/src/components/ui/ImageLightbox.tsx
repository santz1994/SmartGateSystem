import { useEffect, useRef, useState } from "react";
import type { MouseEvent } from "react";
import { Maximize2, Minimize2, X } from "lucide-react";
import { Button } from "./Button";

export interface ImageLightboxProps {
  open: boolean;
  src: string | null;
  caption?: string;
  alt?: string;
  onClose: () => void;
}

export function ImageLightbox({
  open,
  src,
  caption,
  alt = "Pratinjau foto bukti",
  onClose,
}: ImageLightboxProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const [zoomOneToOne, setZoomOneToOne] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      setZoomOneToOne(false);
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    const handleCancel = (e: Event) => {
      e.preventDefault();
      onClose();
    };
    dialog.addEventListener("cancel", handleCancel);
    return () => dialog.removeEventListener("cancel", handleCancel);
  }, [onClose]);

  const handleBackdropClick = (e: MouseEvent<HTMLDialogElement>) => {
    if (e.target === dialogRef.current) onClose();
  };

  return (
    <dialog
      ref={dialogRef}
      aria-label="Pratinjau Foto Bukti"
      onClick={handleBackdropClick}
      className="sgs-dialog w-[min(96vw,76rem)]"
    >
      {open && src && (
        <div className="flex max-h-[92vh] flex-col">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-elevated px-4 py-2.5">
            <span className="truncate text-xs font-medium text-muted">
              {caption || "Pratinjau Citra"}
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="toggle"
                size="sm"
                active={zoomOneToOne}
                onClick={() => setZoomOneToOne((prev) => !prev)}
                leftIcon={
                  zoomOneToOne ? (
                    <Minimize2 className="h-3.5 w-3.5" aria-hidden="true" />
                  ) : (
                    <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
                  )
                }
              >
                {zoomOneToOne ? "Fit Layar" : "Perbesar 1:1"}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={onClose}
                leftIcon={<X className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Tutup
              </Button>
            </div>
          </div>
          <div className="flex flex-1 items-center justify-center overflow-auto bg-inset p-3">
            <img
              src={src}
              alt={alt}
              className={
                zoomOneToOne
                  ? "max-w-none rounded border border-border"
                  : "max-h-[78vh] max-w-full rounded border border-border object-contain"
              }
            />
          </div>
        </div>
      )}
    </dialog>
  );
}
