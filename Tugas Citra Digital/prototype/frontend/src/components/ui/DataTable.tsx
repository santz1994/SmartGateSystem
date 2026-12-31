import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "./Button";

export interface DataTableColumn<T> {
  key: string;
  header: ReactNode;
  render: (row: T, index: number) => ReactNode;
  align?: "left" | "center" | "right";
  sticky?: "left" | "right";
  headerClassName?: string;
  cellClassName?: string;
}

export interface PaginationInfo {
  page: number;
  perPage: number;
  totalCount: number;
  totalPages: number;
  onPageChange: (page: number) => void;
}

export interface DataTableProps<T> {
  columns: DataTableColumn<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string | number;
  emptyMessage?: string;
  loading?: boolean;
  maxHeightClass?: string;
  pagination?: PaginationInfo;
  caption?: string;
}

const ALIGN_CLASSES = {
  left: "text-left",
  center: "text-center",
  right: "text-right",
};

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  emptyMessage = "Tidak ada data yang cocok.",
  loading = false,
  maxHeightClass = "",
  pagination,
  caption,
}: DataTableProps<T>) {
  return (
    <div className="flex flex-col overflow-hidden rounded-lg border border-border bg-surface">
      <div className={`overflow-x-auto ${maxHeightClass ? `overflow-y-auto ${maxHeightClass}` : ""}`}>
        <table className="w-full border-collapse text-sm tabular-nums">
          {caption && <caption className="sr-only">{caption}</caption>}
          <thead className="sticky top-0 z-20 bg-elevated text-xs font-semibold tracking-wider text-muted uppercase">
            <tr className="border-b border-border">
              {columns.map((col) => {
                const stickyCls =
                  col.sticky === "left"
                    ? "sticky left-0 z-30 bg-elevated border-r border-border-subtle"
                    : col.sticky === "right"
                      ? "sticky right-0 z-30 bg-elevated border-l border-border-subtle"
                      : "";
                return (
                  <th
                    key={col.key}
                    scope="col"
                    className={`px-3.5 py-2.5 whitespace-nowrap ${ALIGN_CLASSES[col.align || "left"]} ${stickyCls} ${col.headerClassName || ""}`}
                  >
                    {col.header}
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody className="divide-y divide-border-subtle">
            {loading ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-4 py-10 text-center text-sm text-muted"
                >
                  Memuat data...
                </td>
              </tr>
            ) : rows.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-4 py-10 text-center text-sm text-muted"
                >
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              rows.map((row, idx) => (
                <tr
                  key={rowKey(row, idx)}
                  className="transition-colors hover:bg-elevated/70"
                >
                  {columns.map((col) => {
                    const stickyCls =
                      col.sticky === "left"
                        ? "sticky left-0 z-10 bg-surface border-r border-border-subtle"
                        : col.sticky === "right"
                          ? "sticky right-0 z-10 bg-surface border-l border-border-subtle"
                          : "";
                    return (
                      <td
                        key={col.key}
                        className={`px-3.5 py-2.5 align-middle text-ink ${ALIGN_CLASSES[col.align || "left"]} ${stickyCls} ${col.cellClassName || ""}`}
                      >
                        {col.render(row, idx)}
                      </td>
                    );
                  })}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {pagination && pagination.totalCount > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border bg-elevated px-3.5 py-2 text-xs text-muted tabular-nums">
          <span>
            Halaman <strong className="text-ink">{pagination.page}</strong> dari{" "}
            <strong className="text-ink">{pagination.totalPages}</strong> · Total{" "}
            <strong className="text-ink">{pagination.totalCount}</strong> baris
          </span>
          <div className="flex items-center gap-1.5">
            <Button
              variant="secondary"
              size="sm"
              disabled={pagination.page <= 1}
              onClick={() => pagination.onPageChange(pagination.page - 1)}
              leftIcon={<ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Sebelumnya
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={pagination.page >= pagination.totalPages}
              onClick={() => pagination.onPageChange(pagination.page + 1)}
              rightIcon={<ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Berikutnya
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
