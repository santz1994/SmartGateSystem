/* Utilitas inti Smart Gate System (ARCH-04) — dimuat di base.html via window.SGS. */

(() => {
  const $ = (sel) => document.querySelector(sel);

  // Semua nilai dari server/OCR/pengguna wajib lewat esc() sebelum masuk innerHTML (C3).
  const esc = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // Token CSRF per sesi (H5) — dikirim sebagai header pada semua POST fetch.
  const csrfToken = () => document.querySelector('meta[name="csrf"]')?.content || '';
  const showStickerUI = () => document.querySelector('meta[name="sgs-show-sticker"]')?.content === '1';

  /* --- Toast & Dialog Konfirmasi Non-Blocking (UX-07) --- */
  function showToast(message, type = 'info') {
    const container = $('#toast-container');
    if (!container) return;
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.setAttribute('role', type === 'bad' ? 'alert' : 'status');
    el.textContent = String(message || '');
    container.append(el);
    setTimeout(() => el.remove(), 4000);
  }

  function showConfirm(message) {
    const dialog = $('#confirm-dialog');
    const msgEl = $('#confirm-dialog-msg');
    const okBtn = $('#confirm-ok');
    const cancelBtn = $('#confirm-cancel');
    if (!dialog || !msgEl || !okBtn || !cancelBtn || typeof dialog.showModal !== 'function') {
      return Promise.resolve(true);
    }
    msgEl.textContent = String(message || 'Lanjutkan tindakan ini?');
    return new Promise((resolve) => {
      const cleanup = (result) => {
        okBtn.removeEventListener('click', onOk);
        cancelBtn.removeEventListener('click', onCancel);
        dialog.removeEventListener('cancel', onCancel);
        if (dialog.open) dialog.close();
        resolve(result);
      };
      const onOk = () => cleanup(true);
      const onCancel = (ev) => {
        if (ev) ev.preventDefault();
        cleanup(false);
      };
      okBtn.addEventListener('click', onOk);
      cancelBtn.addEventListener('click', onCancel);
      dialog.addEventListener('cancel', onCancel);
      dialog.showModal();
    });
  }

  /* --- Tutup dropdown topbar bila klik di luar (UX-01) --- */
  document.addEventListener('click', (ev) => {
    document.querySelectorAll('details.nav-dropdown[open]').forEach((dd) => {
      if (!dd.contains(ev.target)) dd.removeAttribute('open');
    });
  });

  /* --- Lightbox Preview Foto Bukti via Event Delegation (UX-09) --- */
  (() => {
    const dialog = $('#lightbox-dialog');
    const imgEl = $('#lightbox-img');
    const capEl = $('#lightbox-caption');
    const closeBtn = $('#lightbox-close');
    if (!dialog || !imgEl) return;

    const closeBox = () => {
      if (dialog.open) dialog.close();
    };
    closeBtn?.addEventListener('click', closeBox);
    dialog.addEventListener('click', (ev) => {
      if (ev.target === dialog) closeBox();
    });
    document.addEventListener('click', (ev) => {
      const thumb = ev.target?.closest?.('img.thumb, img.snapshot');
      if (!thumb || !thumb.src) return;
      imgEl.src = thumb.src;
      imgEl.alt = thumb.alt || 'Pratinjau foto bukti';
      if (capEl) capEl.textContent = thumb.dataset.caption || thumb.alt || '';
      if (typeof dialog.showModal === 'function') dialog.showModal();
    });
  })();

  /* --- Pemilih arah gerbang cepat (IN / OUT) --- */
  document.querySelectorAll('button.dir-btn[data-dir-target]').forEach((button) => {
    button.addEventListener('click', () => {
      const targetId = button.dataset.dirTarget;
      const input = document.getElementById(targetId);
      if (!input) return;
      input.value = button.dataset.dir || 'IN';
      document.querySelectorAll(`button.dir-btn[data-dir-target="${targetId}"]`).forEach((b) => {
        const active = b === button;
        b.classList.toggle('active', active);
        b.setAttribute('aria-pressed', String(active));
      });
    });
  });

  /* --- Konfirmasi hapus via modal non-blocking (UX-07) --- */
  document.addEventListener('click', async (event) => {
    const button = event.target?.closest?.('button[data-confirm]');
    if (!button) return;
    if (button.dataset.confirmed === '1') {
      delete button.dataset.confirmed;
      return;
    }
    event.preventDefault();
    const accepted = await showConfirm(button.dataset.confirm);
    if (!accepted) return;
    button.dataset.confirmed = '1';
    const form = button.closest('form');
    if (form && typeof form.requestSubmit === 'function') {
      form.requestSubmit(button);
    } else {
      button.click();
    }
  });

  function badge(alert) {
    return `<span class="badge ${esc(alert)}">${esc(alert)}</span>`;
  }

  function renderResult(data) {
    const showSticker = showStickerUI();
    const roleLabel = (role) => {
      const r = String(role || 'manual').toLowerCase();
      if (r === 'gate' || r === 'gate_plate') return 'Plat Gerbang';
      if (r === 'gate_vehicle' || r === 'approach') return 'Kendaraan & Penguat';
      return role || 'manual';
    };
    const frames = data.frames
      .map(
        (f) => `<tr>
          <td>${esc(f.label)}</td>
          <td>${esc(roleLabel(f.cctv_role))}</td>
          <td><code>${esc(f.plate_text) || '—'}</code></td>
          <td>${f.plate_confidence.toFixed(2)}</td>
          ${showSticker ? `<td><code>${esc(f.sticker_code) || '—'}</code></td><td>${f.sticker_confidence.toFixed(2)}</td>` : ''}
          <td>${f.sharpness.toFixed(0)}</td>
          <td>${f.is_best_frame ? '<span class="badge GREEN">BEST</span>' : ''}</td>
        </tr>`
      )
      .join('');

    const vehicle = data.matched_vehicle
      ? `<tr><td>Pemilik</td><td>${esc(data.matched_vehicle.owner_name)} (${esc(data.matched_vehicle.owner_type)})</td></tr>`
      : '';

    const vehicleBooking = data.matched_vehicle_booking
      ? `<tr><td>Jadwal / Izin (HRGA)</td><td><code>#${esc(data.matched_vehicle_booking.id)}</code>
           ${esc(data.matched_vehicle_booking.visit_category || '')}
           ${esc(data.matched_vehicle_booking.valid_from || '')} s.d. ${esc(data.matched_vehicle_booking.valid_until || '')}</td></tr>`
      : '';

    // --- Diagnostik gagal baca (Tahap 4) ---------------------------------
    const vehicleClasses = (data.vehicle_classes || []).filter(Boolean);
    const vehicleTypesLabel = data.vehicle_types_label || '';
    const vehicleStatus = vehicleTypesLabel
      ? `Terdeteksi: ${esc(vehicleTypesLabel)} (${vehicleClasses.map((c) => esc(c)).join(', ')})`
      : (vehicleClasses.length
          ? `Terdeteksi: ${vehicleClasses.map((c) => esc(c)).join(', ')}`
          : (data.vehicle_detected ? 'Terdeteksi' : 'Tidak terdeteksi'));
    const gateInfo = data.gate && data.gate.active
      ? (data.gate.fast_exit
          ? `Aktif — FAST-EXIT, 0 panggilan OCR (${esc(data.gate.reason || '')})`
          : (data.gate.passed ? 'Aktif — plat di dalam kotak kendaraan' : `Aktif — ditolak (${esc(data.gate.reason || '')})`))
      : 'Nonaktif (model v7 1-class / deteksi plat nonaktif)';
    const rawOcr = (data.plate_raw_text || '')
      + (data.frames || []).map((f) => f.plate_raw_text || '').filter(Boolean).filter((t, i, arr) => arr.indexOf(t) === i).join(' · ');
    const failureDetail = (data.decision === 'OCR_FAILED' || data.decision === 'NO_MATCH')
      ? `<div class="gate-diagnostic">
          <p class="bad">Gagal baca — ${esc(data.reason)}</p>
          <table class="kv">
            <tr><td>Status deteksi kendaraan</td><td>${vehicleStatus}</td></tr>
            <tr><td>Vehicle-First Containment Gate</td><td>${gateInfo}</td></tr>
            <tr><td>Teks mentah OCR</td><td>${rawOcr.trim() ? `<code>${esc(rawOcr.trim())}</code>` : '— (tidak ada / dilewati gate)'}</td></tr>
          </table>
        </div>`
      : '';

    return `
      <div class="result-head">
        ${badge(data.alert)}
        <span class="big">${esc(data.decision_label)}</span>
      </div>
      ${failureDetail}
      <table class="kv">
        <tr><td>Kode keputusan</td><td><code>${esc(data.decision)}</code></td></tr>
        <tr><td>Alasan</td><td>${esc(data.reason)}</td></tr>
        <tr><td>Plat</td><td><code>${esc(data.plate_text) || '—'}</code> (${data.plate_confidence.toFixed(2)})</td></tr>
        <tr><td>OCR mentah</td><td>${rawOcr.trim() ? `<code>${esc(rawOcr.trim())}</code>` : '—'}</td></tr>
        <tr><td>Deteksi kendaraan</td><td>${vehicleStatus}</td></tr>
        <tr><td>Vehicle-First Gate</td><td>${gateInfo}</td></tr>
        ${showSticker ? `<tr><td>Stiker</td><td><code>${esc(data.sticker_code) || '—'}</code> (${data.sticker_confidence.toFixed(2)})</td></tr>` : ''}
        <tr><td>Skor fusi</td><td>${data.fused_score.toFixed(2)}${showSticker ? ` (plat ${data.plate_score.toFixed(2)} / stiker ${data.sticker_score.toFixed(2)})` : ''}</td></tr>
        <tr><td>Sumber citra</td><td>${data.sources}</td></tr>
        <tr><td>Backend OCR</td><td><code>${esc(data.ocr_backend)}</code></td></tr>
        <tr><td>Pembacaan plat</td><td>${data.plate_enabled ? 'Aktif' : 'Nonaktif'}</td></tr>
        ${showSticker ? `<tr><td>Pembacaan stiker</td><td>${data.sticker_enabled ? 'Aktif' : 'Nonaktif'}</td></tr>` : ''}
        ${vehicle}
        ${vehicleBooking}
        <tr><td>Session</td><td><code>${esc(data.session_id)}</code></td></tr>
      </table>
      ${data.snapshot_url ? `<p><img class="snapshot" src="/${esc(data.snapshot_url)}" alt="snapshot"></p>` : ''}
      ${data.frames.some((f) => f.diagnostic_paths && f.diagnostic_paths.length)
        ? `<p class="muted small">Crop diagnostik gagal:
            ${data.frames.flatMap((f) => f.diagnostic_paths || [])
              .map((path) => `<a href="/diagnostics/${esc(path.replace('diag/ocr_failed/', ''))}" target="_blank">${esc(path.split('/').pop())}</a>`)
              .join(' · ')}
          </p>`
        : ''}
      <div class="table-scroll">
      <table class="data">
        <thead><tr><th>Frame</th><th>Sumber</th><th>Plat</th><th>Conf</th>${showSticker ? '<th>Stiker</th><th>Conf</th>' : ''}<th>Ketajaman</th><th></th></tr></thead>
        <tbody>${frames}</tbody>
      </table>
      </div>
      ${data.log_skipped_low_score ? '<p class="muted small">Skor fusi di bawah 60% — hasil tidak dicatat ke Log Kendaraan.</p>' : ''}
      ${data.log_deduped ? '<p class="muted small">Plat sama baru saja dicatat — log tidak diduplikasi (1 kendaraan = 1 kejadian).</p>' : ''}
      ${data.log_id ? `<p><a class="btn" href="/logs/${esc(data.log_id)}">Lihat detail &amp; tahap pipeline</a></p>` : ''}
    `;
  }

  async function postJSON(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken() },
      body: JSON.stringify(body),
    });
    return { ok: res.ok, data: await res.json() };
  }

  async function populateVideoSelects(entries) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    try {
      const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput');
      for (const { select, saved } of entries) {
        if (!select) continue;
        const picked = select.value || saved || '';
        select.textContent = '';
        const autoOpt = document.createElement('option');
        autoOpt.value = '';
        autoOpt.textContent = 'Otomatis';
        select.append(autoOpt);
        cams.forEach((cam, idx) => {
          const opt = document.createElement('option');
          opt.value = cam.deviceId;
          opt.textContent = cam.label || `Kamera ${idx + 1}`;
          select.append(opt);
        });
        select.value = picked;
      }
    } catch { /* izin kamera belum diberikan */ }
  }

  window.SGS = {
    $,
    esc,
    csrfToken,
    showStickerUI,
    showToast,
    showConfirm,
    badge,
    renderResult,
    postJSON,
    populateVideoSelects,
  };
})();
