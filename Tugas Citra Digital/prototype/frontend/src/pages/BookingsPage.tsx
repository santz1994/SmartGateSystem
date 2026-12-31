import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Ban, Pencil, Plus, Search } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { dbDatetimeToInput, toLocalDatetimeInput } from "@/lib/format";
import {
  Badge,
  Button,
  ConfirmDialog,
  DataTable,
  Modal,
  PlateChip,
  useToast,
} from "@/components/ui";
import type { BadgeTone, DataTableColumn } from "@/components/ui";
import type { Booking, BookingStatus } from "@/types/api";

interface BookingsApiResponse {
  count: number;
  bookings: Booking[];
  can_edit: boolean;
  visit_categories: string[];
  visit_category_labels: Record<string, string>;
  bc_doc_types: string[];
  booking_statuses: BookingStatus[];
}

interface BookingFormState {
  id: number | null;
  plate_number: string;
  visit_category: string;
  driver_or_guest_name: string;
  company_or_vendor: string;
  visit_purpose_or_host: string;
  bc_doc_type: string;
  bc_doc_number: string;
  valid_from: string;
  valid_until: string;
}

function buildDefaultBookingForm(): BookingFormState {
  const now = new Date();
  const plus8h = new Date(now.getTime() + 8 * 60 * 60 * 1000);
  return {
    id: null,
    plate_number: "",
    visit_category: "GUEST",
    driver_or_guest_name: "",
    company_or_vendor: "",
    visit_purpose_or_host: "",
    bc_doc_type: "NONE",
    bc_doc_number: "",
    valid_from: toLocalDatetimeInput(now),
    valid_until: toLocalDatetimeInput(plus8h),
  };
}

function bookingStatusTone(status: BookingStatus): BadgeTone {
  switch (status) {
    case "ACTIVE":
      return "ok";
    case "USED":
      return "info";
    case "EXPIRED":
      return "warn";
    case "CANCELLED":
      return "danger";
    default:
      return "neutral";
  }
}

export function BookingsPage() {
  const toast = useToast();

  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [rows, setRows] = useState<Booking[]>([]);
  const [canEdit, setCanEdit] = useState(false);
  const [visitCategories, setVisitCategories] = useState<string[]>([]);
  const [visitLabels, setVisitLabels] = useState<Record<string, string>>({});
  const [bcDocTypes, setBcDocTypes] = useState<string[]>(["NONE"]);
  const [bookingStatuses, setBookingStatuses] = useState<BookingStatus[]>([]);
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState<BookingFormState>(buildDefaultBookingForm);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [cancelTarget, setCancelTarget] = useState<Booking | null>(null);
  const [cancelling, setCancelling] = useState(false);

  const fetchBookings = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (q.trim()) params.set("q", q.trim());
      if (statusFilter) params.set("status", statusFilter);
      const res = await api.get<BookingsApiResponse>(
        `/api/bookings?${params.toString()}`,
      );
      setRows(res.bookings);
      setCanEdit(res.can_edit);
      setVisitCategories(res.visit_categories);
      setVisitLabels(res.visit_category_labels);
      setBcDocTypes(res.bc_doc_types);
      setBookingStatuses(res.booking_statuses);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal memuat jadwal kendaraan.",
      );
    } finally {
      setLoading(false);
    }
  }, [q, statusFilter, toast]);

  useEffect(() => {
    void fetchBookings();
  }, [fetchBookings]);

  const openCreate = () => {
    setForm(buildDefaultBookingForm());
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (b: Booking) => {
    setForm({
      id: b.id,
      plate_number: b.plate_number,
      visit_category: b.visit_category,
      driver_or_guest_name: b.driver_or_guest_name,
      company_or_vendor: b.company_or_vendor,
      visit_purpose_or_host: b.visit_purpose_or_host,
      bc_doc_type: b.bc_doc_type || "NONE",
      bc_doc_number: b.bc_doc_number || "",
      valid_from: dbDatetimeToInput(b.valid_from),
      valid_until: dbDatetimeToInput(b.valid_until),
    });
    setFormError(null);
    setModalOpen(true);
  };

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setSaving(true);
    const payload = {
      plate_number: form.plate_number.trim().toUpperCase(),
      visit_category: form.visit_category,
      driver_or_guest_name: form.driver_or_guest_name.trim(),
      company_or_vendor: form.company_or_vendor.trim(),
      visit_purpose_or_host: form.visit_purpose_or_host.trim(),
      bc_doc_type: form.bc_doc_type,
      bc_doc_number: form.bc_doc_number.trim(),
      valid_from: form.valid_from,
      valid_until: form.valid_until,
    };
    try {
      if (form.id) {
        await api.put(`/api/bookings/${form.id}`, payload);
        toast.success(`Jadwal ${payload.plate_number} diperbarui.`);
      } else {
        await api.post("/api/bookings", payload);
        toast.success(`Jadwal ${payload.plate_number} ditambahkan.`);
      }
      setModalOpen(false);
      void fetchBookings();
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Gagal menyimpan jadwal.",
      );
    } finally {
      setSaving(false);
    }
  };

  const handleCancelBooking = async () => {
    if (!cancelTarget) return;
    setCancelling(true);
    try {
      await api.patch(`/api/bookings/${cancelTarget.id}/status`, {
        status: "CANCELLED",
      });
      toast.success(`Jadwal ${cancelTarget.plate_number} dibatalkan.`);
      setCancelTarget(null);
      void fetchBookings();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal membatalkan jadwal.",
      );
    } finally {
      setCancelling(false);
    }
  };

  const columns = useMemo<DataTableColumn<Booking>[]>(() => {
    const cols: DataTableColumn<Booking>[] = [
      {
        key: "plate",
        header: "Plat Nomor",
        sticky: "left",
        render: (r) => <PlateChip plate={r.plate_number} />,
      },
      {
        key: "category",
        header: "Kategori",
        render: (r) => (
          <Badge tone="neutral">
            {visitLabels[r.visit_category] || r.visit_category}
          </Badge>
        ),
      },
      {
        key: "guest",
        header: "Pengemudi / Vendor",
        render: (r) => (
          <div>
            <div className="font-medium text-ink">
              {r.driver_or_guest_name || "—"}
            </div>
            <div className="text-[11px] text-muted">
              {r.company_or_vendor || "—"}
              {r.visit_purpose_or_host ? ` · ${r.visit_purpose_or_host}` : ""}
            </div>
          </div>
        ),
      },
      {
        key: "bc",
        header: "Dokumen BC",
        render: (r) =>
          r.bc_doc_type !== "NONE" || r.bc_doc_number ? (
            <span className="text-xs">
              {r.bc_doc_type !== "NONE" ? r.bc_doc_type : "Dok"}{" "}
              <code className="font-mono">{r.bc_doc_number}</code>
            </span>
          ) : (
            <span className="text-muted">—</span>
          ),
      },
      {
        key: "window",
        header: "Jendela Berlaku (WIB)",
        render: (r) => (
          <div className="text-xs whitespace-nowrap">
            <div>{r.valid_from}</div>
            <div className="text-muted">s.d. {r.valid_until}</div>
          </div>
        ),
      },
      {
        key: "status",
        header: "Status",
        render: (r) => (
          <Badge tone={bookingStatusTone(r.status)}>{r.status}</Badge>
        ),
      },
    ];

    if (canEdit) {
      cols.push({
        key: "actions",
        header: "Aksi",
        align: "right",
        sticky: "right",
        render: (r) => (
          <div className="flex justify-end gap-1.5">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => openEdit(r)}
              leftIcon={<Pencil className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Ubah
            </Button>
            {r.status === "ACTIVE" && (
              <Button
                variant="danger"
                size="sm"
                onClick={() => setCancelTarget(r)}
                leftIcon={<Ban className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Batalkan
              </Button>
            )}
          </div>
        ),
      });
    }
    return cols;
  }, [canEdit, visitLabels]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-ink">
            Jadwal / Izin Kendaraan
          </h1>
          <p className="text-xs text-muted">
            Izin kunjungan tamu, ekspedisi kargo, dan kendaraan operasional (WIB GMT+7).
            {!canEdit && " (Mode baca saja untuk Satpam)"}
          </p>
        </div>
        {canEdit && (
          <Button
            variant="primary"
            size="sm"
            onClick={openCreate}
            leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
          >
            Tambah Jadwal / Izin
          </Button>
        )}
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center gap-2.5 rounded-lg border border-border bg-surface p-3">
        <div className="relative min-w-[220px] flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-muted"
            aria-hidden="true"
          />
          <input
            type="search"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Cari plat, sopir, vendor, tujuan, no. BC..."
            className="h-9 w-full rounded-md border border-border bg-inset pr-3 pl-8 text-xs text-ink placeholder:text-muted focus:border-info focus:outline-none"
          />
        </div>
        <select
          aria-label="Filter status jadwal"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="h-9 rounded-md border border-border bg-inset px-3 text-xs text-ink"
        >
          <option value="">Semua Status</option>
          {bookingStatuses.map((st) => (
            <option key={st} value={st}>
              {st}
            </option>
          ))}
        </select>
        <Badge tone="neutral">{rows.length} jadwal</Badge>
      </div>

      <DataTable
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        loading={loading}
        emptyMessage="Belum ada jadwal/izin kendaraan yang cocok."
        maxHeightClass="max-h-[65vh]"
        caption="Tabel Jadwal dan Izin Kendaraan"
      />

      {canEdit && (
        <>
          <Modal
            open={modalOpen}
            onClose={() => setModalOpen(false)}
            title={form.id ? "Ubah Jadwal / Izin" : "Tambah Jadwal / Izin Kendaraan"}
            size="md"
          >
            <form onSubmit={(e) => void handleSave(e)} className="space-y-3 text-xs">
              {formError && (
                <div
                  role="alert"
                  className="rounded-md border border-danger-border bg-danger-bg px-3 py-2 text-danger-fg"
                >
                  {formError}
                </div>
              )}

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Plat Nomor *
                  </label>
                  <input
                    type="text"
                    required
                    maxLength={16}
                    value={form.plate_number}
                    onChange={(e) =>
                      setForm((f) => ({
                        ...f,
                        plate_number: e.target.value.toUpperCase(),
                      }))
                    }
                    placeholder="B 7788 XYZ"
                    className="h-9 w-full rounded-md border border-border bg-inset px-3 font-mono text-sm text-ink"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Kategori Kunjungan
                  </label>
                  <select
                    value={form.visit_category}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, visit_category: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  >
                    {visitCategories.map((c) => (
                      <option key={c} value={c}>
                        {visitLabels[c] || c}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Nama Pengemudi / Tamu
                  </label>
                  <input
                    type="text"
                    value={form.driver_or_guest_name}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, driver_or_guest_name: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-3 text-ink"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Perusahaan / Vendor
                  </label>
                  <input
                    type="text"
                    value={form.company_or_vendor}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, company_or_vendor: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-3 text-ink"
                  />
                </div>
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Tujuan / PIC
                </label>
                <input
                  type="text"
                  value={form.visit_purpose_or_host}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, visit_purpose_or_host: e.target.value }))
                  }
                  className="h-9 w-full rounded-md border border-border bg-inset px-3 text-ink"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Jenis Dokumen BC
                  </label>
                  <select
                    value={form.bc_doc_type}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, bc_doc_type: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  >
                    {bcDocTypes.map((bc) => (
                      <option key={bc} value={bc}>
                        {bc}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    No. Dokumen BC / Surat Jalan
                  </label>
                  <input
                    type="text"
                    value={form.bc_doc_number}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, bc_doc_number: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-3 font-mono text-ink"
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Mulai Berlaku (WIB) *
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={form.valid_from}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, valid_from: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  />
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Berakhir (WIB) *
                  </label>
                  <input
                    type="datetime-local"
                    required
                    value={form.valid_until}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, valid_until: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2 border-t border-border pt-3">
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => setModalOpen(false)}
                >
                  Batal
                </Button>
                <Button type="submit" variant="primary" size="sm" loading={saving}>
                  Simpan Jadwal
                </Button>
              </div>
            </form>
          </Modal>

          <ConfirmDialog
            open={Boolean(cancelTarget)}
            onClose={() => setCancelTarget(null)}
            onConfirm={() => void handleCancelBooking()}
            title="Batalkan Jadwal / Izin"
            message={`Batalkan jadwal aktif untuk plat ${cancelTarget?.plate_number || ""}?`}
            confirmLabel="Ya, Batalkan"
            tone="danger"
            loading={cancelling}
          />
        </>
      )}
    </div>
  );
}
