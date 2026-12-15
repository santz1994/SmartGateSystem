/* Halaman Detail Log (/logs/<id>): panel kategori dinamis & aksi satpam. */

(() => {
  const { $, csrfToken, postJSON, showToast, showConfirm } = window.SGS;

  const logCatInput = $('#log-category');
  function syncCategoryPanels(category) {
    document.querySelectorAll('.cat-panel[data-cat-panel]').forEach((panel) => {
      const cats = (panel.dataset.catPanel || '').split(/\s+/);
      const visible = cats.includes(category);
      panel.classList.toggle('is-hidden', !visible);
      panel.setAttribute('aria-hidden', String(!visible));
    });
    document.querySelectorAll('button.cat-btn[data-cat]').forEach((btn) => {
      const active = btn.dataset.cat === category;
      btn.classList.toggle('active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
  }
  if (logCatInput) {
    syncCategoryPanels(logCatInput.value || 'GUEST');
    document.querySelectorAll('button.cat-btn[data-cat]').forEach((btn) => {
      btn.addEventListener('click', () => {
        logCatInput.value = btn.dataset.cat;
        syncCategoryPanels(btn.dataset.cat);
      });
    });
  }

  function collectVisitPayload() {
    const direction = $('#log-direction') ? $('#log-direction').value : 'IN';
    const visit_category = $('#log-category') ? $('#log-category').value : 'GUEST';
    const base = {
      direction,
      visit_category,
      driver_or_guest_name: '',
      company_or_vendor: '',
      visit_purpose_or_host: '',
      bc_doc_type: $('#f-bc-type')?.value || 'NONE',
      bc_doc_number: ($('#f-bc-number')?.value || '').trim(),
      seal_number: ($('#f-seal-number')?.value || '').trim(),
    };
    if (visit_category === 'GUEST') {
      base.driver_or_guest_name = ($('#f-guest-name')?.value || '').trim();
      base.company_or_vendor = ($('#f-guest-company')?.value || '').trim();
      base.visit_purpose_or_host = ($('#f-guest-host')?.value || '').trim();
    } else if (visit_category === 'CARGO_LOGISTIC') {
      base.company_or_vendor = ($('#f-cargo-company')?.value || '').trim();
      base.driver_or_guest_name = ($('#f-cargo-driver')?.value || '').trim();
      base.visit_purpose_or_host = ($('#f-cargo-purpose')?.value || '').trim();
    } else {
      base.driver_or_guest_name = ($('#f-emp-driver')?.value || '').trim();
      base.company_or_vendor = ($('#f-emp-company')?.value || '').trim();
      base.visit_purpose_or_host = ($('#f-emp-purpose')?.value || '').trim();
    }
    return base;
  }

  const actionButtons = Array.from(document.querySelectorAll('button[data-action]'));
  actionButtons.forEach((button) => {
    button.addEventListener('click', async () => {
      const action = button.dataset.action;
      const note = ($('#guard-note')?.value || '').trim();
      if (action === 'bypass' && !note) {
        $('#guard-msg').textContent = 'Catatan wajib diisi untuk Bypass (buka pintu manual).';
        showToast('Catatan wajib diisi untuk Bypass.', 'warn');
        return;
      }
      if (action === 'reject') {
        const accepted = await showConfirm(
          'Tolak akses kendaraan ini? Keputusan akan dicatat permanen di log audit.',
          { title: 'Konfirmasi Tolak Akses', okLabel: 'Ya, Tolak Akses', variant: 'danger' }
        );
        if (!accepted) return;
      }
      const body = action === 'reject'
        ? { action, note }
        : { action, note, ...collectVisitPayload() };
      actionButtons.forEach((b) => { b.disabled = true; });
      try {
        const { ok, data } = await postJSON(`/api/logs/${button.dataset.log}/action`, body);
        const msg = data.message || data.error || '';
        $('#guard-msg').textContent = msg;
        if (msg) showToast(msg, ok ? 'ok' : 'bad');
        if (ok) {
          setTimeout(() => window.location.reload(), 650);
        } else {
          actionButtons.forEach((b) => { b.disabled = false; });
        }
      } catch (err) {
        showToast(`Gagal mengirim aksi: ${err.message}`, 'bad');
        actionButtons.forEach((b) => { b.disabled = false; });
      }
    });
  });

  const photoBtn = $('#log-photo-upload-btn');
  const photoInput = $('#log-photo-input');
  const photoMsg = $('#log-photo-msg');
  const photoFilename = $('#log-photo-filename');

  $('#log-detail-print-btn')?.addEventListener('click', () => window.print());

  photoInput?.addEventListener('change', () => {
    const file = photoInput.files?.[0];
    if (photoFilename) {
      photoFilename.textContent = file
        ? `Berkas dipilih: ${file.name} (${Math.max(1, Math.round(file.size / 1024))} KB)`
        : 'Klik untuk memilih berkas gambar (JPG/PNG)';
    }
  });
  photoBtn?.addEventListener('click', async () => {
    const file = photoInput?.files?.[0];
    if (!file) {
      if (photoMsg) photoMsg.textContent = 'Pilih berkas foto terlebih dahulu.';
      showToast('Pilih berkas foto terlebih dahulu.', 'warn');
      return;
    }
    const form = new FormData();
    form.append('photo', file, file.name);
    photoBtn.disabled = true;
    if (photoMsg) photoMsg.textContent = 'Mengunggah foto bukti…';
    try {
      const res = await fetch(`/api/logs/${photoBtn.dataset.log}/photo`, {
        method: 'POST',
        body: form,
        headers: { 'X-CSRF-Token': csrfToken() },
      });
      const data = await res.json();
      const msg = data.message || data.error || '';
      if (photoMsg) photoMsg.textContent = msg;
      showToast(msg || (res.ok ? 'Foto tersimpan.' : 'Gagal mengunggah foto.'), res.ok ? 'ok' : 'bad');
      if (res.ok) setTimeout(() => window.location.reload(), 550);
      else photoBtn.disabled = false;
    } catch (err) {
      if (photoMsg) photoMsg.textContent = `Gagal mengunggah foto: ${err.message}`;
      showToast(`Gagal mengunggah foto: ${err.message}`, 'bad');
      photoBtn.disabled = false;
    }
  });
})();
