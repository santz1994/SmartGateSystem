/* Utilitas inti Smart Gate System (ARCH-04 + Unified Modal Engine) — dimuat via window.SGS. */

(() => {
  const $ = (sel) => document.querySelector(sel);

  // Semua nilai dari server/OCR/pengguna wajib lewat esc() sebelum masuk innerHTML (C3).
  const esc = (s) =>
    String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  // Token CSRF per sesi (H5) — dikirim sebagai header pada semua POST fetch.
  const csrfToken = () => document.querySelector('meta[name="csrf"]')?.content || '';
  const showStickerUI = () => document.querySelector('meta[name="sgs-show-sticker"]')?.content === '1';

  /* --- Unified Modal Engine (Native <dialog> + Focus Restore + Backdrop) --- */
  const modalTriggerMap = new WeakMap();

  function resolveDialog(dialogOrId) {
    if (!dialogOrId) return null;
    if (typeof dialogOrId === 'string') return document.getElementById(dialogOrId);
    return dialogOrId;
  }

  function syncBodyScrollLock() {
    const anyOpen = Boolean(document.querySelector('dialog[open]'));
    document.body.classList.toggle('has-modal-open', anyOpen);
  }

  function openModal(dialogOrId, { focusSelector } = {}) {
    const dialog = resolveDialog(dialogOrId);
    if (!dialog) return null;
    if (!dialog.open) {
      modalTriggerMap.set(dialog, document.activeElement);
      if (typeof dialog.showModal === 'function') {
        dialog.showModal();
      } else {
        dialog.setAttribute('open', 'open');
      }
    }
    syncBodyScrollLock();
    const target = focusSelector
      ? dialog.querySelector(focusSelector)
      : dialog.querySelector('[data-autofocus], input:not([type="hidden"]):not([readonly]):not([disabled]), select:not([disabled]), textarea:not([disabled]), button.btn-primary');
    if (target && typeof target.focus === 'function') {
      target.focus();
    }
    return dialog;
  }

  function closeModal(dialogOrId) {
    const dialog = resolveDialog(dialogOrId);
    if (!dialog) return;
    if (dialog.open && typeof dialog.close === 'function') {
      dialog.close();
    } else {
      dialog.removeAttribute('open');
    }
    syncBodyScrollLock();
    const lastTrigger = modalTriggerMap.get(dialog);
    modalTriggerMap.delete(dialog);
    const openDialogs = Array.from(document.querySelectorAll('dialog[open]'));
    const topOpen = openDialogs.length ? openDialogs[openDialogs.length - 1] : null;
    if (lastTrigger && document.contains(lastTrigger) && (!topOpen || topOpen.contains(lastTrigger)) && typeof lastTrigger.focus === 'function') {
      lastTrigger.focus();
    } else if (topOpen) {
      topOpen.querySelector('button, a[href], input:not([type="hidden"])')?.focus();
    }
  }

  // Event delegation global untuk [data-modal-open], [data-modal-close], dan klik backdrop
  document.addEventListener('click', (ev) => {
    const openBtn = ev.target?.closest?.('[data-modal-open]');
    if (openBtn) {
      const targetId = openBtn.dataset.modalOpen;
      if (targetId) {
        ev.preventDefault();
        openModal(targetId);
      }
      return;
    }

    const closeBtn = ev.target?.closest?.('[data-modal-close]');
    if (closeBtn) {
      const dlg = closeBtn.closest('dialog');
      if (dlg && dlg.id !== 'confirm-dialog') {
        ev.preventDefault();
        closeModal(dlg);
      }
      return;
    }

    // Backdrop click pada <dialog> selain confirm-dialog dan modal statis
    if (
      ev.target instanceof HTMLDialogElement &&
      ev.target.open &&
      ev.target.id !== 'confirm-dialog' &&
      ev.target.id !== 'gate-confirm-modal' &&
      ev.target.dataset.backdropStatic !== '1'
    ) {
      closeModal(ev.target);
    }
  });

  // Pastikan scroll lock lepas saat dialog ditutup lewat tombol Esc (event close)
  document.addEventListener(
    'close',
    (ev) => {
      if (ev.target instanceof HTMLDialogElement) syncBodyScrollLock();
    },
    true
  );

  // Auto-open modal yang dirender server dengan data-auto-open="1" (?edit=<id> atau HTTP 400 error)
  document.querySelectorAll('dialog[data-auto-open="1"]').forEach((dlg) => {
    openModal(dlg);
  });

  /* --- Toast Notification dengan Tombol Dismiss (UX-07) --- */
  function showToast(message, type = 'info') {
    const container = $('#toast-container');
    if (!container) return;
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.setAttribute('role', type === 'bad' ? 'alert' : 'status');

    const textEl = document.createElement('span');
    textEl.textContent = String(message || '');

    const closeBtn = document.createElement('button');
    closeBtn.type = 'button';
    closeBtn.className = 'toast-close';
    closeBtn.setAttribute('aria-label', 'Tutup notifikasi');
    closeBtn.textContent = '✕';

    const timer = setTimeout(() => el.remove(), 4200);
    closeBtn.addEventListener('click', () => {
      clearTimeout(timer);
      el.remove();
    });

    el.append(textEl, closeBtn);
    container.append(el);
  }

  /* --- Universal Confirm Modal (#confirm-dialog) --- */
  const CONFIRM_VARIANT_CLASS = {
    danger: 'btn btn-danger',
    warning: 'btn btn-warning',
    primary: 'btn btn-primary',
    success: 'btn btn-success',
  };

  function showConfirm(message, opts = {}) {
    const dialog = $('#confirm-dialog');
    const titleEl = $('#confirm-dialog-title');
    const msgEl = $('#confirm-dialog-msg');
    const okBtn = $('#confirm-ok');
    const cancelBtn = $('#confirm-cancel');
    const headerClose = dialog?.querySelector('[data-modal-close]');
    if (!dialog || !msgEl || !okBtn || !cancelBtn || typeof dialog.showModal !== 'function') {
      return Promise.resolve(true);
    }

    const variant = opts.variant || 'danger';
    if (titleEl) titleEl.textContent = String(opts.title || 'Konfirmasi Tindakan');
    msgEl.textContent = String(message || 'Lanjutkan tindakan ini?');
    okBtn.textContent = String(opts.okLabel || 'Lanjutkan');
    cancelBtn.textContent = String(opts.cancelLabel || 'Batal');
    okBtn.className = CONFIRM_VARIANT_CLASS[variant] || CONFIRM_VARIANT_CLASS.danger;

    return new Promise((resolve) => {
      const cleanup = (result) => {
        okBtn.removeEventListener('click', onOk);
        cancelBtn.removeEventListener('click', onCancel);
        headerClose?.removeEventListener('click', onCancel);
        dialog.removeEventListener('cancel', onCancel);
        dialog.removeEventListener('click', onBackdrop);
        closeModal(dialog);
        resolve(result);
      };
      const onOk = () => cleanup(true);
      const onCancel = (ev) => {
        if (ev) ev.preventDefault();
        cleanup(false);
      };
      const onBackdrop = (ev) => {
        if (ev.target === dialog) cleanup(false);
      };
      okBtn.addEventListener('click', onOk);
      cancelBtn.addEventListener('click', onCancel);
      headerClose?.addEventListener('click', onCancel);
      dialog.addEventListener('cancel', onCancel);
      dialog.addEventListener('click', onBackdrop);
      openModal(dialog, { focusSelector: variant === 'danger' ? '#confirm-cancel' : '#confirm-ok' });
    });
  }

  /* --- Tutup dropdown topbar bila klik di luar (UX-01) --- */
  document.addEventListener('click', (ev) => {
    document.querySelectorAll('details.nav-dropdown[open]').forEach((dd) => {
      if (!dd.contains(ev.target)) dd.removeAttribute('open');
    });
  });

  /* --- Mobile Topbar Hamburger Collapse (<= 860px) --- */
  (() => {
    const toggleBtn = $('#nav-toggle');
    const collapseEl = $('#topbar-collapse');
    if (!toggleBtn || !collapseEl) return;

    const setExpanded = (open) => {
      collapseEl.classList.toggle('is-open', open);
      toggleBtn.setAttribute('aria-expanded', String(open));
      const glyph = toggleBtn.querySelector('[aria-hidden="true"]');
      if (glyph) glyph.textContent = open ? '✕' : '☰';
      else toggleBtn.textContent = open ? '✕' : '☰';
    };

    toggleBtn.addEventListener('click', () => {
      setExpanded(!collapseEl.classList.contains('is-open'));
    });

    document.addEventListener('keydown', (ev) => {
      if (ev.key === 'Escape' && collapseEl.classList.contains('is-open')) {
        setExpanded(false);
        toggleBtn.focus();
      }
    });

    window.addEventListener('resize', () => {
      if (window.innerWidth > 860 && collapseEl.classList.contains('is-open')) {
        setExpanded(false);
      }
    });
  })();

  /* --- Toggle Lihat / Sembunyikan Password (/login) --- */
  (() => {
    const btn = $('#toggle-password');
    const pwInput = document.querySelector('input[name="password"]');
    if (!btn || !pwInput) return;
    btn.addEventListener('click', () => {
      const showing = pwInput.type === 'text';
      pwInput.type = showing ? 'password' : 'text';
      btn.setAttribute('aria-pressed', String(!showing));
      btn.setAttribute('aria-label', showing ? 'Tampilkan password' : 'Sembunyikan password');
      const glyph = btn.querySelector('[aria-hidden="true"]');
      if (glyph) glyph.textContent = showing ? '👁' : '🙈';
      else btn.textContent = showing ? '👁' : '🙈';
    });
  })();

  /* --- Lightbox Preview Foto Bukti & Plot Evaluasi dengan Zoom 1:1 (UX-09) --- */
  (() => {
    const dialog = $('#lightbox-dialog');
    const imgEl = $('#lightbox-img');
    const capEl = $('#lightbox-caption');
    const closeBtn = $('#lightbox-close');
    const zoomBtn = $('#lightbox-zoom-toggle');
    if (!dialog || !imgEl) return;

    const setZoom = (zoomed) => {
      dialog.classList.toggle('is-zoomed', zoomed);
      if (zoomBtn) {
        zoomBtn.setAttribute('aria-pressed', String(zoomed));
        zoomBtn.textContent = zoomed ? 'Pas Layar' : 'Perbesar 1:1';
      }
    };

    const closeBox = () => {
      setZoom(false);
      closeModal(dialog);
    };

    closeBtn?.addEventListener('click', closeBox);
    zoomBtn?.addEventListener('click', () => {
      setZoom(!dialog.classList.contains('is-zoomed'));
    });

    document.addEventListener('click', (ev) => {
      const thumb = ev.target?.closest?.('img.thumb, img.snapshot, .stages figure img, .training-plot-img');
      if (!thumb || !thumb.src) return;
      if (thumb.closest('#lightbox-dialog')) return;
      setZoom(false);
      imgEl.src = thumb.src;
      imgEl.alt = thumb.alt || 'Pratinjau foto bukti';
      if (capEl) capEl.textContent = thumb.dataset.caption || thumb.alt || '';
      openModal(dialog, { focusSelector: '#lightbox-close' });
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

  /* --- Konfirmasi aksi via modal non-blocking (UX-07) --- */
  document.addEventListener('click', async (event) => {
    const button = event.target?.closest?.('button[data-confirm]');
    if (!button) return;
    if (button.dataset.confirmed === '1') {
      delete button.dataset.confirmed;
      return;
    }
    event.preventDefault();
    const accepted = await showConfirm(button.dataset.confirm, {
      title: button.dataset.confirmTitle || 'Konfirmasi Tindakan',
      okLabel: button.dataset.confirmOk || 'Lanjutkan',
      variant: button.dataset.confirmVariant || 'danger',
    });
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
          <td><code class="plate-chip">${esc(f.plate_text) || '—'}</code></td>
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
        <tr><td>Plat</td><td><code class="plate-chip">${esc(data.plate_text) || '—'}</code> (${data.plate_confidence.toFixed(2)})</td></tr>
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
      ${data.snapshot_url ? `<p><img class="snapshot" src="/${esc(data.snapshot_url)}" alt="Foto kendaraan" data-caption="Foto Kendaraan · ${esc(data.plate_text || '—')}"></p>` : ''}
      ${data.plate_crop_url ? `<div class="plate-evidence-box mt-sm"><span class="muted small"><strong>Crop Plat Nomor</strong></span><img class="snapshot snapshot-plate" src="/${esc(data.plate_crop_url)}" alt="Crop plat nomor" data-caption="Crop Plat Nomor · ${esc(data.plate_text || '—')}"></div>` : ''}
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
      ${data.log_id ? `<p><a class="btn btn-secondary" href="/logs/${esc(data.log_id)}">Lihat detail &amp; tahap pipeline</a></p>` : ''}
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

  /* --- Quick-Action / Preview Log Modal (#log-quick-modal, via Event Delegation) --- */
  (() => {
    const modal = $('#log-quick-modal');
    if (!modal) return;

    const PENDING_DECISIONS = new Set(['NO_MATCH', 'OCR_FAILED', 'LOW_CONFIDENCE']);
    let activeLogId = null;
    let activeMeta = {};
    let submitting = false;

    const setText = (sel, val) => {
      const el = $(sel);
      if (el) el.textContent = val || '—';
    };

    document.addEventListener('click', (ev) => {
      const trigger = ev.target?.closest?.('.js-log-quick');
      if (!trigger) return;
      ev.preventDefault();
      const d = trigger.dataset;
      activeLogId = d.logId || null;
      activeMeta = {
        direction: d.direction || 'IN',
        visit_category: d.categoryCode || 'GUEST',
      };
      submitting = false;

      setText('#qm-plate', d.plate || '—');
      const decBadge = $('#qm-decision-badge');
      if (decBadge) {
        decBadge.textContent = d.decisionLabel || d.decision || '—';
        decBadge.className = `badge ${d.alert || 'MUTED'}`;
      }
      const dirBadge = $('#qm-dir-badge');
      if (dirBadge) {
        dirBadge.textContent = d.direction || 'IN';
        dirBadge.className = `badge dir-${d.direction || 'IN'}`;
      }
      setText('#qm-title', `Log #${d.logId || '-'} · ${d.created || '—'} WIB`);

      const img = $('#qm-snapshot');
      const noImg = $('#qm-no-snapshot');
      if (d.snapshot && img) {
        img.src = d.snapshot;
        img.dataset.caption = `Log #${d.logId || '-'} · ${d.plate || '—'} · ${d.created || ''}`;
        img.classList.remove('is-hidden');
        noImg?.classList.add('is-hidden');
      } else {
        if (img) {
          img.src = '';
          img.classList.add('is-hidden');
        }
        noImg?.classList.remove('is-hidden');
      }

      setText('#qm-score', d.score || '—');
      setText('#qm-reason', d.reason || '—');
      const pairText = d.pairedId
        ? `Pasangan #${d.pairedId}${d.dwell ? ` · Durasi ${d.dwell}` : ''}`
        : (d.dwell || 'Belum berpasangan');
      setText('#qm-pair-info', pairText);

      setText('#qm-category', d.categoryLabel || d.categoryCode || '—');
      setText('#qm-driver-val', d.driver || '—');
      setText('#qm-vendor-val', d.vendor || '—');
      setText('#qm-purpose-val', d.purpose || '—');
      const bcParts = [];
      if (d.bcType && d.bcType !== 'NONE') bcParts.push(d.bcType);
      if (d.bcNumber) bcParts.push(d.bcNumber);
      setText('#qm-bc-val', bcParts.length ? bcParts.join(' · ') : '—');
      setText('#qm-seal-val', d.seal || '—');

      const detailLink = $('#qm-detail-link');
      if (detailLink && activeLogId) detailLink.href = `/logs/${encodeURIComponent(activeLogId)}`;

      const pairLink = $('#qm-pair-link');
      if (pairLink) {
        if (d.pairedId) {
          pairLink.href = `/logs/${encodeURIComponent(d.pairedId)}`;
          pairLink.textContent = `Lihat Pasangan #${d.pairedId}`;
          pairLink.classList.remove('is-hidden');
        } else {
          pairLink.classList.add('is-hidden');
        }
      }

      const canAct = d.canAct === '1' && PENDING_DECISIONS.has(d.decision || '');
      const guardBox = $('#qm-guard-box');
      guardBox?.classList.toggle('is-hidden', !canAct);
      const errEl = $('#qm-error');
      if (errEl) {
        errEl.textContent = '';
        errEl.classList.add('is-hidden');
      }
      const driverInp = $('#qm-driver-input');
      const vendorInp = $('#qm-vendor-input');
      const noteInp = $('#qm-note');
      if (driverInp) driverInp.value = d.driver || '';
      if (vendorInp) vendorInp.value = d.vendor || '';
      if (noteInp) noteInp.value = '';

      openModal(modal, { focusSelector: canAct ? '#qm-note' : '#qm-detail-link' });
    });

    async function submitQuickAction(action) {
      if (!activeLogId || submitting) return;
      const note = ($('#qm-note')?.value || '').trim();
      const errEl = $('#qm-error');
      if (action === 'bypass' && !note) {
        if (errEl) {
          errEl.textContent = 'Catatan audit wajib diisi untuk Bypass (Buka Manual).';
          errEl.classList.remove('is-hidden');
        }
        $('#qm-note')?.focus();
        return;
      }
      submitting = true;
      errEl?.classList.add('is-hidden');
      const bypassBtn = $('#qm-bypass-btn');
      const rejectBtn = $('#qm-reject-btn');
      if (bypassBtn) bypassBtn.disabled = true;
      if (rejectBtn) rejectBtn.disabled = true;

      try {
        const body = action === 'reject'
          ? { action, note }
          : {
              action,
              note,
              ...activeMeta,
              driver_or_guest_name: ($('#qm-driver-input')?.value || '').trim(),
              company_or_vendor: ($('#qm-vendor-input')?.value || '').trim(),
            };
        const { ok, data } = await postJSON(`/api/logs/${encodeURIComponent(activeLogId)}/action`, body);
        if (!ok) {
          if (errEl) {
            errEl.textContent = data.message || data.error || 'Gagal menyimpan tindakan.';
            errEl.classList.remove('is-hidden');
          }
          return;
        }
        showToast(data.message || 'Tindakan berhasil disimpan.', action === 'reject' ? 'warn' : 'ok');
        closeModal(modal);
        const handled = !document.dispatchEvent(new CustomEvent('sgs:log-updated', { cancelable: true }));
        if (!handled) setTimeout(() => window.location.reload(), 400);
      } catch (err) {
        if (errEl) {
          errEl.textContent = `Gagal menghubungi server: ${err.message}`;
          errEl.classList.remove('is-hidden');
        }
      } finally {
        submitting = false;
        if (bypassBtn) bypassBtn.disabled = false;
        if (rejectBtn) rejectBtn.disabled = false;
      }
    }

    $('#qm-bypass-btn')?.addEventListener('click', () => submitQuickAction('bypass'));
    $('#qm-reject-btn')?.addEventListener('click', () => submitQuickAction('reject'));
  })();

  window.SGS = {
    $,
    esc,
    csrfToken,
    showStickerUI,
    openModal,
    closeModal,
    showToast,
    showConfirm,
    badge,
    renderResult,
    postJSON,
    populateVideoSelects,
  };
})();
