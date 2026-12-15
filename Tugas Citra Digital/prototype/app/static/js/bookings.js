/* Halaman Jadwal & Izin Kendaraan (/bookings): Modal CRUD Tambah / Ubah instan (waktu lokal WIB). */

(() => {
  const { $, openModal } = window.SGS;

  const modal = $('#booking-modal');
  const form = $('#booking-form');
  if (!modal || !form) return;

  const titleEl = $('#booking-modal-title');
  const submitBtn = $('#bf-submit');
  const errEl = $('#bf-error');
  const idInp = $('#bf-id');
  const plateInp = $('#bf-plate');
  const catSel = $('#booking-category');
  const driverInp = $('#bf-driver');
  const vendorInp = $('#bf-vendor');
  const purposeInp = $('#bf-purpose');
  const bcTypeSel = $('#bf-bc-type');
  const bcNumInp = $('#bf-bc-number');
  const fromInp = $('#bf-valid-from');
  const untilInp = $('#bf-valid-until');

  const pad2 = (n) => String(n).padStart(2, '0');

  // Format waktu lokal WIB menggunakan komponen lokal (getFullYear..getMinutes), bukan toISOString().
  function toLocalDateTimeValue(dateObj) {
    return `${dateObj.getFullYear()}-${pad2(dateObj.getMonth() + 1)}-${pad2(dateObj.getDate())}T${pad2(dateObj.getHours())}:${pad2(dateObj.getMinutes())}`;
  }

  function clearError() {
    if (!errEl) return;
    errEl.textContent = '';
    errEl.classList.add('is-hidden');
  }

  $('#btn-add-booking')?.addEventListener('click', (ev) => {
    ev.preventDefault();
    clearError();
    form.reset();
    const now = new Date();
    const later = new Date(now.getTime() + 8 * 60 * 60 * 1000);
    if (idInp) idInp.value = '';
    if (plateInp) plateInp.value = '';
    if (catSel) catSel.value = 'GUEST';
    if (driverInp) driverInp.value = '';
    if (vendorInp) vendorInp.value = '';
    if (purposeInp) purposeInp.value = '';
    if (bcTypeSel) bcTypeSel.value = 'NONE';
    if (bcNumInp) bcNumInp.value = '';
    if (fromInp) fromInp.value = toLocalDateTimeValue(now);
    if (untilInp) untilInp.value = toLocalDateTimeValue(later);
    if (titleEl) titleEl.textContent = 'Tambah Jadwal / Izin Kendaraan (HRGA)';
    if (submitBtn) submitBtn.textContent = 'Simpan Jadwal / Izin';
    openModal(modal, { focusSelector: '#bf-plate' });
  });

  document.addEventListener('click', (ev) => {
    const editBtn = ev.target?.closest?.('.js-edit-booking');
    if (!editBtn) return;
    ev.preventDefault();
    clearError();
    const d = editBtn.dataset;
    if (idInp) idInp.value = d.id || '';
    if (plateInp) plateInp.value = d.plate || '';
    if (catSel && d.category) catSel.value = d.category;
    if (driverInp) driverInp.value = d.driver || '';
    if (vendorInp) vendorInp.value = d.vendor || '';
    if (purposeInp) purposeInp.value = d.purpose || '';
    if (bcTypeSel && d.bcType) bcTypeSel.value = d.bcType;
    if (bcNumInp) bcNumInp.value = d.bcNumber || '';
    if (fromInp) fromInp.value = d.validFrom || '';
    if (untilInp) untilInp.value = d.validUntil || '';
    if (titleEl) titleEl.textContent = 'Ubah Jadwal / Izin Kendaraan';
    if (submitBtn) submitBtn.textContent = 'Simpan Perubahan';
    openModal(modal, { focusSelector: '#bf-plate' });
  });
})();
