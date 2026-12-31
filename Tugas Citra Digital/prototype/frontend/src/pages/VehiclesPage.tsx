import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Pencil, Plus, Search, Trash2 } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import {
  Badge,
  Button,
  ConfirmDialog,
  DataTable,
  Modal,
  PlateChip,
  useToast,
} from "@/components/ui";
import type { DataTableColumn } from "@/components/ui";
import type { Vehicle } from "@/types/api";

interface VehiclesApiResponse {
  count: number;
  vehicles: Vehicle[];
  can_edit: boolean;
  vehicle_types: Array<{ value: string; label: string }>;
  vehicle_type_labels: Record<string, string>;
  owner_types: string[];
}

interface VehicleFormState {
  id: number | null;
  plate_number: string;
  sticker_code: string;
  owner_name: string;
  owner_type: "warga" | "karyawan" | "tamu";
  vehicle_type: "car" | "motorcycle" | "truck" | "custom";
  requires_booking: boolean;
  valid_until: string;
  is_active: boolean;
}

const EMPTY_FORM: VehicleFormState = {
  id: null,
  plate_number: "",
  sticker_code: "",
  owner_name: "",
  owner_type: "karyawan",
  vehicle_type: "car",
  requires_booking: false,
  valid_until: "",
  is_active: true,
};

export function VehiclesPage() {
  const { showStickerUi } = useAuth();
  const toast = useToast();

  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "inactive">("all");
  const [rows, setRows] = useState<Vehicle[]>([]);
  const [canEdit, setCanEdit] = useState(false);
  const [vehicleTypes, setVehicleTypes] = useState<Array<{ value: string; label: string }>>([]);
  const [typeLabels, setTypeLabels] = useState<Record<string, string>>({});
  const [ownerTypes, setOwnerTypes] = useState<string[]>(["warga", "karyawan", "tamu"]);
  const [loading, setLoading] = useState(true);

  const [modalOpen, setModalOpen] = useState(false);
  const [form, setForm] = useState<VehicleFormState>(EMPTY_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [deleteTarget, setDeleteTarget] = useState<Vehicle | null>(null);
  const [deleting, setDeleting] = useState(false);

  const fetchVehicles = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (q.trim()) params.set("q", q.trim());
      if (statusFilter !== "all") params.set("status", statusFilter);
      const res = await api.get<VehiclesApiResponse>(
        `/api/vehicles?${params.toString()}`,
      );
      setRows(res.vehicles);
      setCanEdit(res.can_edit);
      setVehicleTypes(res.vehicle_types);
      setTypeLabels(res.vehicle_type_labels);
      setOwnerTypes(res.owner_types);
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal memuat master kendaraan.",
      );
    } finally {
      setLoading(false);
    }
  }, [q, statusFilter, toast]);

  useEffect(() => {
    void fetchVehicles();
  }, [fetchVehicles]);

  const openCreate = () => {
    setForm(EMPTY_FORM);
    setFormError(null);
    setModalOpen(true);
  };

  const openEdit = (v: Vehicle) => {
    setForm({
      id: v.id,
      plate_number: v.plate_number,
      sticker_code: v.sticker_code || "",
      owner_name: v.owner_name,
      owner_type: v.owner_type,
      vehicle_type: v.vehicle_type,
      requires_booking: Boolean(v.requires_booking),
      valid_until: v.valid_until || "",
      is_active: Boolean(v.is_active),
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
      sticker_code: showStickerUi ? form.sticker_code.trim().toUpperCase() || null : null,
      owner_name: form.owner_name.trim(),
      owner_type: form.owner_type,
      vehicle_type: form.vehicle_type,
      requires_booking: form.requires_booking,
      valid_until: form.valid_until.trim() || null,
      is_active: form.is_active,
    };
    try {
      if (form.id) {
        await api.put(`/api/vehicles/${form.id}`, payload);
        toast.success(`Kendaraan ${payload.plate_number} diperbarui.`);
      } else {
        await api.post("/api/vehicles", payload);
        toast.success(`Kendaraan ${payload.plate_number} ditambahkan.`);
      }
      setModalOpen(false);
      void fetchVehicles();
    } catch (err) {
      setFormError(
        err instanceof ApiError ? err.message : "Gagal menyimpan kendaraan.",
      );
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      const res = await api.delete<{ ok: boolean; mode: string }>(
        `/api/vehicles/${deleteTarget.id}`,
      );
      toast.success(
        res.mode === "soft_deactivate"
          ? `${deleteTarget.plate_number} dinonaktifkan (tercatat di log audit).`
          : `${deleteTarget.plate_number} berhasil dihapus.`,
      );
      setDeleteTarget(null);
      void fetchVehicles();
    } catch (err) {
      toast.error(
        err instanceof ApiError ? err.message : "Gagal menghapus kendaraan.",
      );
    } finally {
      setDeleting(false);
    }
  };

  const columns = useMemo<DataTableColumn<Vehicle>[]>(() => {
    const cols: DataTableColumn<Vehicle>[] = [
      {
        key: "plate",
        header: "Plat Nomor",
        sticky: "left",
        render: (r) => <PlateChip plate={r.plate_number} />,
      },
      {
        key: "owner",
        header: "Pemilik",
        render: (r) => (
          <div>
            <div className="font-medium text-ink">{r.owner_name}</div>
            <div className="text-[11px] text-muted capitalize">{r.owner_type}</div>
          </div>
        ),
      },
      {
        key: "type",
        header: "Jenis",
        render: (r) => typeLabels[r.vehicle_type] || r.vehicle_type,
      },
      {
        key: "booking",
        header: "Wajib Jadwal",
        render: (r) =>
          r.requires_booking ? (
            <Badge tone="info">Wajib Booking</Badge>
          ) : (
            <span className="text-muted">Bebas</span>
          ),
      },
      {
        key: "valid_until",
        header: "Berlaku s.d.",
        render: (r) => r.valid_until || "Tanpa batas",
      },
      {
        key: "status",
        header: "Status",
        render: (r) =>
          r.is_active ? (
            <Badge tone="ok">Aktif</Badge>
          ) : (
            <Badge tone="neutral">Nonaktif</Badge>
          ),
      },
    ];

    if (showStickerUi) {
      cols.splice(1, 0, {
        key: "sticker",
        header: "Stiker",
        render: (r) => <code className="font-mono text-xs">{r.sticker_code || "—"}</code>,
      });
    }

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
            <Button
              variant="danger"
              size="sm"
              onClick={() => setDeleteTarget(r)}
              leftIcon={<Trash2 className="h-3.5 w-3.5" aria-hidden="true" />}
            >
              Hapus
            </Button>
          </div>
        ),
      });
    }
    return cols;
  }, [canEdit, showStickerUi, typeLabels]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-bold tracking-tight text-ink">
            Master Kendaraan
          </h1>
          <p className="text-xs text-muted">
            Daftar kendaraan terdaftar untuk otorisasi otomatis berbasis TNKB.
            {!canEdit && " (Mode baca saja)"}
          </p>
        </div>
        {canEdit && (
          <Button
            variant="primary"
            size="sm"
            onClick={openCreate}
            leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
          >
            Tambah Kendaraan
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
            placeholder="Cari plat nomor atau nama pemilik..."
            className="h-9 w-full rounded-md border border-border bg-inset pr-3 pl-8 text-xs text-ink placeholder:text-muted focus:border-info focus:outline-none"
          />
        </div>
        <select
          aria-label="Filter status kendaraan"
          value={statusFilter}
          onChange={(e) =>
            setStatusFilter(e.target.value as "all" | "active" | "inactive")
          }
          className="h-9 rounded-md border border-border bg-inset px-3 text-xs text-ink"
        >
          <option value="all">Semua Status</option>
          <option value="active">Aktif</option>
          <option value="inactive">Nonaktif</option>
        </select>
        <Badge tone="neutral">{rows.length} kendaraan</Badge>
      </div>

      <DataTable
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        loading={loading}
        emptyMessage="Belum ada kendaraan terdaftar yang cocok."
        maxHeightClass="max-h-[65vh]"
        caption="Tabel Master Kendaraan"
      />

      {canEdit && (
        <>
          <Modal
            open={modalOpen}
            onClose={() => setModalOpen(false)}
            title={form.id ? "Ubah Master Kendaraan" : "Tambah Master Kendaraan"}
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

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Plat Nomor (TNKB) *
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
                  placeholder="B 1234 XYZ"
                  className="h-9 w-full rounded-md border border-border bg-inset px-3 font-mono text-sm text-ink focus:border-info focus:outline-none"
                />
              </div>

              {showStickerUi && (
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Kode Stiker (Opsional)
                  </label>
                  <input
                    type="text"
                    maxLength={64}
                    value={form.sticker_code}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, sticker_code: e.target.value }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-3 font-mono text-sm text-ink"
                  />
                </div>
              )}

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Nama Pemilik *
                </label>
                <input
                  type="text"
                  required
                  value={form.owner_name}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, owner_name: e.target.value }))
                  }
                  className="h-9 w-full rounded-md border border-border bg-inset px-3 text-sm text-ink focus:border-info focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Jenis Pemilik
                  </label>
                  <select
                    value={form.owner_type}
                    onChange={(e) =>
                      setForm((f) => ({
                        ...f,
                        owner_type: e.target.value as VehicleFormState["owner_type"],
                      }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  >
                    {ownerTypes.map((ot) => (
                      <option key={ot} value={ot}>
                        {ot}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1 block font-medium text-ink-secondary">
                    Jenis Kendaraan
                  </label>
                  <select
                    value={form.vehicle_type}
                    onChange={(e) =>
                      setForm((f) => ({
                        ...f,
                        vehicle_type: e.target.value as VehicleFormState["vehicle_type"],
                      }))
                    }
                    className="h-9 w-full rounded-md border border-border bg-inset px-2.5 text-ink"
                  >
                    {vehicleTypes.map((vt) => (
                      <option key={vt.value} value={vt.value}>
                        {vt.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="mb-1 block font-medium text-ink-secondary">
                  Berlaku s.d. (Opsional, YYYY-MM-DD)
                </label>
                <input
                  type="date"
                  value={form.valid_until}
                  onChange={(e) =>
                    setForm((f) => ({ ...f, valid_until: e.target.value }))
                  }
                  className="h-9 w-full rounded-md border border-border bg-inset px-3 text-ink"
                />
              </div>

              <div className="flex flex-wrap gap-5 pt-1">
                <label className="flex cursor-pointer items-center gap-2 text-ink-secondary">
                  <input
                    type="checkbox"
                    checked={form.requires_booking}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, requires_booking: e.target.checked }))
                    }
                    className="h-4 w-4 rounded border-border bg-inset"
                  />
                  Wajib jadwal / booking aktif
                </label>
                <label className="flex cursor-pointer items-center gap-2 text-ink-secondary">
                  <input
                    type="checkbox"
                    checked={form.is_active}
                    onChange={(e) =>
                      setForm((f) => ({ ...f, is_active: e.target.checked }))
                    }
                    className="h-4 w-4 rounded border-border bg-inset"
                  />
                  Status Aktif
                </label>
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
                  Simpan Kendaraan
                </Button>
              </div>
            </form>
          </Modal>

          <ConfirmDialog
            open={Boolean(deleteTarget)}
            onClose={() => setDeleteTarget(null)}
            onConfirm={() => void handleDelete()}
            title="Hapus Kendaraan"
            message={`Hapus kendaraan ${deleteTarget?.plate_number || ""}? Jika sudah tercatat di riwayat log gerbang, statusnya akan otomatis dinonaktifkan (soft deactivate).`}
            confirmLabel="Ya, Hapus"
            tone="danger"
            loading={deleting}
          />
        </>
      )}
    </div>
  );
}
