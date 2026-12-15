/* Halaman Master Kendaraan (/vehicles): Modal CRUD Tambah / Ubah instan. */

(() => {
  const { $, openModal } = window.SGS;

  const modal = $('#vehicle-modal');
  const form = $('#vehicle-form');
  if (!modal || !form) return;

  const titleEl = $('#vehicle-modal-title');
  const errEl = $('#vf-error');
  const idInp = $('#vf-id');
  const plateInp = $('#vf-plate');
  const stickerInp = $('#vf-sticker');
  const ownerNameInp = $('#vf-owner-name');
  const ownerTypeSel = $('#vf-owner-type');
  const vehicleTypeSel = $('#vf-vehicle-type');
  const validUntilInp = $('#vf-valid-until');
  const reqBookingChk = $('#vf-requires-booking');
  const isActiveChk = $('#vf-is-active');

  function clearError() {
    if (!errEl) return;
    errEl.textContent = '';
    errEl.classList.add('is-hidden');
  }

  $('#btn-add-vehicle')?.addEventListener('click', (ev) => {
    ev.preventDefault();
    clearError();
    form.reset();
    if (idInp) idInp.value = '';
    if (plateInp) plateInp.value = '';
    if (stickerInp) stickerInp.value = '';
    if (ownerNameInp) ownerNameInp.value = '';
    if (validUntilInp) validUntilInp.value = '';
    if (reqBookingChk) reqBookingChk.checked = false;
    if (isActiveChk) isActiveChk.checked = true;
    if (titleEl) titleEl.textContent = 'Tambah Kendaraan';
    openModal(modal, { focusSelector: '#vf-plate' });
  });

  document.addEventListener('click', (ev) => {
    const editBtn = ev.target?.closest?.('.js-edit-vehicle');
    if (!editBtn) return;
    ev.preventDefault();
    clearError();
    const d = editBtn.dataset;
    if (idInp) idInp.value = d.id || '';
    if (plateInp) plateInp.value = d.plate || '';
    if (stickerInp) stickerInp.value = d.sticker || '';
    if (ownerNameInp) ownerNameInp.value = d.ownerName || '';
    if (ownerTypeSel && d.ownerType) ownerTypeSel.value = d.ownerType;
    if (vehicleTypeSel && d.vehicleType) vehicleTypeSel.value = d.vehicleType;
    if (validUntilInp) validUntilInp.value = d.validUntil || '';
    if (reqBookingChk) reqBookingChk.checked = d.requiresBooking === '1';
    if (isActiveChk) isActiveChk.checked = d.isActive !== '0';
    if (titleEl) titleEl.textContent = 'Ubah Data Kendaraan';
    openModal(modal, { focusSelector: '#vf-plate' });
  });
})();
