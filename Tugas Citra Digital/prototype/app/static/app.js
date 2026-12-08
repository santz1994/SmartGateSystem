/* Front-end prototipe: tanpa framework, tanpa build step. */

const $ = (sel) => document.querySelector(sel);

// Semua nilai dari server/OCR/pengguna wajib lewat esc() sebelum masuk
// innerHTML — C3 (plate, sticker, nama pemilik, alasan, path diagnostik).
const esc = (s) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// Token CSRF per sesi (H5) — dikirim sebagai header pada semua POST fetch.
const csrfToken = () => document.querySelector('meta[name="csrf"]')?.content || '';

function badge(alert) {
  return `<span class="badge ${esc(alert)}">${esc(alert)}</span>`;
}

function renderResult(data) {
  const frames = data.frames
    .map(
      (f) => `<tr>
        <td>${esc(f.label)}</td>
        <td>${esc(f.cctv_role || 'manual')}</td>
        <td><code>${esc(f.plate_text) || '—'}</code></td>
        <td>${f.plate_confidence.toFixed(2)}</td>
        <td><code>${esc(f.sticker_code) || '—'}</code></td>
        <td>${f.sticker_confidence.toFixed(2)}</td>
        <td>${f.sharpness.toFixed(0)}</td>
        <td>${f.is_best_frame ? '<span class="badge GREEN">BEST</span>' : ''}</td>
      </tr>`
    )
    .join('');

  const vehicle = data.matched_vehicle
    ? `<tr><td>Pemilik</td><td>${esc(data.matched_vehicle.owner_name)} (${esc(data.matched_vehicle.owner_type)})</td></tr>`
    : '';

  return `
    <div class="result-head">
      ${badge(data.alert)}
      <span class="big">${esc(data.decision_label)}</span>
    </div>
    <table class="kv">
      <tr><td>Kode keputusan</td><td><code>${esc(data.decision)}</code></td></tr>
      <tr><td>Alasan</td><td>${esc(data.reason)}</td></tr>
      <tr><td>Plat</td><td><code>${esc(data.plate_text) || '—'}</code> (${data.plate_confidence.toFixed(2)})</td></tr>
      <tr><td>Stiker</td><td><code>${esc(data.sticker_code) || '—'}</code> (${data.sticker_confidence.toFixed(2)})</td></tr>
      <tr><td>Skor fusi</td><td>${data.fused_score.toFixed(2)} (plat ${data.plate_score.toFixed(2)} / stiker ${data.sticker_score.toFixed(2)})</td></tr>
      <tr><td>Sumber citra</td><td>${data.sources}</td></tr>
      <tr><td>Backend OCR</td><td><code>${esc(data.ocr_backend)}</code></td></tr>
      <tr><td>Pembacaan plat</td><td>${data.plate_enabled ? 'Aktif' : 'Nonaktif'}</td></tr>
      <tr><td>Pembacaan stiker</td><td>${data.sticker_enabled ? 'Aktif' : 'Nonaktif'}</td></tr>
      ${vehicle}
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
      <thead><tr><th>Frame</th><th>Sumber</th><th>Plat</th><th>Conf</th><th>Stiker</th><th>Conf</th><th>Ketajaman</th><th></th></tr></thead>
      <tbody>${frames}</tbody>
    </table>
    </div>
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

/* --- Pemilih arah gerbang cepat (IN / OUT) --- */
document.querySelectorAll('button.dir-btn[data-dir-target]').forEach((button) => {
  button.addEventListener('click', () => {
    const targetId = button.dataset.dirTarget;
    const input = document.getElementById(targetId);
    if (!input) return;
    input.value = button.dataset.dir || 'IN';
    document
      .querySelectorAll(`button.dir-btn[data-dir-target="${targetId}"]`)
      .forEach((b) => {
        const active = b === button;
        b.classList.toggle('active', active);
        b.setAttribute('aria-pressed', String(active));
      });
  });
});

/* --- Panel kategori kunjungan dinamis (log_detail.html, CSP-safe via .is-hidden) --- */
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

/* --- Simulasi CCTV --- */
const simButton = $('#sim-run');
if (simButton) {
  simButton.addEventListener('click', async () => {
    simButton.disabled = true;
    simButton.textContent = 'Memproses…';
    try {
      const { ok, data } = await postJSON('/api/simulate', {
        plate: $('#sim-plate').value,
        sticker: $('#sim-sticker').value,
        hard: $('#sim-hard').checked,
        direction: $('#sim-direction') ? $('#sim-direction').value : 'IN',
        mode: $('#sim-mode') ? $('#sim-mode').value : '4ch',
      });
      if (!ok) throw new Error(data.error || 'Gagal');
      window.location.href = `/logs/${data.log_id}`;
    } catch (err) {
      alert(`Simulasi gagal: ${err.message}`);
    } finally {
      simButton.disabled = false;
      simButton.textContent = 'Jalankan Simulasi';
    }
  });
}

/* --- Upload foto manual --- */
const uploadForm = $('#upload-form');
if (uploadForm) {
  uploadForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const files = $('#upload-files').files;
    if (!files.length) return;
    const box = $('#upload-result');
    box.innerHTML = '<p class="muted">Memproses…</p>';

    const form = new FormData();
    for (const file of files) form.append('images', file);
    const dir = $('#upload-direction') ? $('#upload-direction').value : 'IN';
    form.append('direction', dir);

    try {
      const res = await fetch(`/api/evaluate?direction=${encodeURIComponent(dir)}`, {
        method: 'POST',
        body: form,
        headers: { 'X-CSRF-Token': csrfToken() },
      });
      const data = await res.json();
      box.innerHTML = res.ok ? renderResult(data) : `<p class="bad">${esc(data.error)}</p>`;
    } catch (err) {
      box.innerHTML = `<p class="bad">Gagal: ${esc(err.message)}</p>`;
    }
  });
}

/* --- Konfirmasi hapus via data-* (aman untuk konteks JS, H1) --- */
document.querySelectorAll('button[data-confirm]').forEach((button) => {
  button.addEventListener('click', (event) => {
    if (!confirm(button.dataset.confirm)) event.preventDefault();
  });
});

/* --- Tindakan satpam & metadata kunjungan terstruktur --- */
function collectVisitPayload() {
  const direction = $('#log-direction') ? $('#log-direction').value : 'IN';
  const visit_category = $('#log-category') ? $('#log-category').value : 'GUEST';
  const base = {
    direction,
    visit_category,
    driver_or_guest_name: '',
    company_or_vendor: '',
    visit_purpose_or_host: '',
    bc_doc_type: 'NONE',
    bc_doc_number: '',
    seal_number: '',
  };
  if (visit_category === 'GUEST') {
    base.driver_or_guest_name = ($('#f-guest-name')?.value || '').trim();
    base.company_or_vendor = ($('#f-guest-company')?.value || '').trim();
    base.visit_purpose_or_host = ($('#f-guest-host')?.value || '').trim();
  } else if (visit_category === 'CARGO_LOGISTIC') {
    base.company_or_vendor = ($('#f-cargo-company')?.value || '').trim();
    base.driver_or_guest_name = ($('#f-cargo-driver')?.value || '').trim();
    base.visit_purpose_or_host = ($('#f-cargo-purpose')?.value || '').trim();
    base.bc_doc_type = $('#f-bc-type')?.value || 'NONE';
    base.bc_doc_number = ($('#f-bc-number')?.value || '').trim();
    base.seal_number = ($('#f-seal-number')?.value || '').trim();
  } else {
    base.driver_or_guest_name = ($('#f-emp-driver')?.value || '').trim();
    base.company_or_vendor = ($('#f-emp-company')?.value || '').trim();
    base.visit_purpose_or_host = ($('#f-emp-purpose')?.value || '').trim();
  }
  return base;
}

document.querySelectorAll('button[data-action]').forEach((button) => {
  button.addEventListener('click', async () => {
    const action = button.dataset.action;
    const note = ($('#guard-note')?.value || '').trim();
    if (action !== 'update' && !note) {
      $('#guard-msg').textContent = 'Catatan wajib diisi untuk audit.';
      return;
    }
    const { ok, data } = await postJSON(`/api/logs/${button.dataset.log}/action`, {
      action,
      note,
      ...collectVisitPayload(),
    });
    $('#guard-msg').textContent = data.message || data.error || '';
    if (ok) setTimeout(() => window.location.reload(), 650);
  });
});

/* --- Multi-Kamera 4CH Grid (2 IN + 2 OUT, Hybrid RTSP + Webcam Round-Robin) --- */
const camGrid = $('#cam-grid');
if (camGrid) {
  const resultBox = $('#cam-result');
  const globalStatus = $('#cam-status');
  const slotEls = Array.from(camGrid.querySelectorAll('.cam-slot'));
  const slots = new Map();
  let plateEnabled = true;
  let stickerEnabled = true;
  let globalBusy = false;
  let autoTimer = null;
  let rrIndex = 0;
  let lastScanMs = 0;

  function parseRoiAttr(raw) {
    try {
      const arr = JSON.parse(raw || '[0.05,0.35,0.95,1.0]');
      if (Array.isArray(arr) && arr.length === 4) return arr.map(Number);
    } catch { /* fallback default */ }
    return [0.05, 0.35, 0.95, 1.0];
  }

  function updateToggle(button, enabled, label) {
    button.setAttribute('aria-pressed', String(enabled));
    button.textContent = `${label}: ${enabled ? 'Aktif' : 'Nonaktif'}`;
  }

  function drawSlotDetections(slot, data) {
    const media = slot.source === 'rtsp' ? slot.rtspImg : slot.video;
    const natW = slot.source === 'rtsp' ? (media?.naturalWidth || 0) : (media?.videoWidth || 0);
    const natH = slot.source === 'rtsp' ? (media?.naturalHeight || 0) : (media?.videoHeight || 0);
    if (!media || !media.clientWidth || !media.clientHeight) return;
    slot.overlay.width = media.clientWidth;
    slot.overlay.height = media.clientHeight;
    const ctx = slot.overlay.getContext('2d');
    ctx.clearRect(0, 0, slot.overlay.width, slot.overlay.height);

    const [rx1, ry1, rx2, ry2] = slot.roi;
    ctx.strokeStyle = 'rgba(0, 229, 255, 0.65)';
    ctx.setLineDash([10, 8]);
    ctx.lineWidth = 2;
    ctx.strokeRect(
      rx1 * slot.overlay.width,
      ry1 * slot.overlay.height,
      (rx2 - rx1) * slot.overlay.width,
      (ry2 - ry1) * slot.overlay.height
    );
    ctx.setLineDash([]);

    if (!data || !natW || !natH) return;
    const sx = slot.overlay.width / natW;
    const sy = slot.overlay.height / natH;
    const colors = { plate: '#22e06a', sticker: '#ffb020' };
    for (const frame of data.frames || []) {
      for (const det of frame.detections || []) {
        const [x1, y1, x2, y2] = det.bbox;
        if (!det.primary) {
          ctx.strokeStyle = 'rgba(255,255,255,0.30)';
          ctx.lineWidth = 1;
          ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
          continue;
        }
        ctx.strokeStyle = colors[det.kind] || '#ffffff';
        ctx.lineWidth = 3;
        ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
        ctx.font = '14px sans-serif';
        const tag = `${det.kind} ${det.confidence.toFixed(2)}`;
        ctx.fillStyle = colors[det.kind] || '#ffffff';
        ctx.fillRect(x1 * sx, y1 * sy - 18, ctx.measureText(tag).width + 8, 18);
        ctx.fillStyle = '#000';
        ctx.fillText(tag, x1 * sx + 4, y1 * sy - 4);
      }
    }
    if (data.plate_text) {
      ctx.font = 'bold 18px sans-serif';
      ctx.fillStyle = '#22e06a';
      ctx.fillText(`${data.plate_text} (${data.plate_confidence.toFixed(2)})`, 10, slot.overlay.height - 12);
    }
  }

  function snapSlotBlob(slot) {
    if (slot.source === 'rtsp') {
      return fetch(`/api/cameras/${encodeURIComponent(slot.code)}/snapshot`).then((res) => {
        if (!res.ok) throw new Error('Frame RTSP belum tersedia.');
        return res.blob();
      });
    }
    return new Promise((resolve, reject) => {
      if (!slot.stream || !slot.video.videoWidth) {
        reject(new Error('Webcam belum aktif.'));
        return;
      }
      const maxWidth = 960;
      const scale = Math.min(1, maxWidth / slot.video.videoWidth);
      slot.canvas.width = Math.round(slot.video.videoWidth * scale);
      slot.canvas.height = Math.round(slot.video.videoHeight * scale);
      slot.canvas.getContext('2d').drawImage(slot.video, 0, 0, slot.canvas.width, slot.canvas.height);
      slot.canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('Gagal capture frame.'))), 'image/jpeg', 0.78);
    });
  }

  async function scanSlot(slot, persist) {
    if (!slot.active) return;
    if (globalBusy) {
      if (persist) slot.statusEl.textContent = 'Antrean scan sedang berjalan — tunggu sebentar.';
      return;
    }
    if (slot.source === 'webcam' && (!slot.stream || !slot.video.videoWidth)) {
      if (persist) slot.statusEl.textContent = 'Kamera belum aktif — klik Aktifkan dulu.';
      return;
    }
    globalBusy = true;
    slot.statusEl.textContent = 'Memindai…';
    if (globalStatus) globalStatus.textContent = `Memindai ${slot.code}…`;
    const startedAt = performance.now();
    try {
      const form = new FormData();
      const shots = persist ? 3 : 1;
      for (let i = 0; i < shots; i += 1) {
        if (i) await new Promise((resolve) => setTimeout(resolve, 150));
        form.append('images', await snapSlotBlob(slot), `${slot.code}_${i + 1}.jpg`);
      }
      const autoSave = !persist && Boolean($('#cam-auto-save')?.checked);
      const params = new URLSearchParams({
        persist: (persist || autoSave) ? '1' : '0',
        persist_only_if_plate: autoSave ? '1' : '0',
        plate: plateEnabled ? '1' : '0',
        sticker: persist && stickerEnabled ? '1' : '0',
        fast: persist ? '0' : '1',
        direction: slot.direction,
        device_id: String(slot.deviceId),
        camera_code: slot.code,
        cctv_role: slot.role,
      });
      const res = await fetch(`/api/evaluate?${params.toString()}`, {
        method: 'POST',
        body: form,
        headers: { 'X-CSRF-Token': csrfToken() },
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'Gagal memindai');
      resultBox.innerHTML = renderResult(data);
      drawSlotDetections(slot, data);
      const elapsed = ((performance.now() - startedAt) / 1000).toFixed(1);
      const modeTag = persist
        ? ' (3 frame, simpan log)'
        : (autoSave ? (data.log_id ? ` (auto-simpan Log #${data.log_id})` : ' (auto-simpan aktif)') : ' (preview cepat)');
      resultBox.insertAdjacentHTML(
        'afterbegin',
        `<p class="muted small">Sumber: <code>${esc(slot.code)}</code> (${esc(slot.direction)} / ${esc(slot.role)}) · Waktu baca: ${elapsed} dtk${modeTag}</p>`
      );
      const logNote = data.log_id ? ` · Log #${data.log_id} tersimpan` : (data.log_deduped ? ' · Duplikat ditahan' : '');
      slot.statusEl.textContent = `Plat: ${data.plate_text || 'tidak terbaca'} (${data.plate_confidence.toFixed(2)}) — ${data.decision_label}${logNote} · ${elapsed} dtk`;
      if (globalStatus) globalStatus.textContent = `Terakhir: ${slot.code} → ${data.plate_text || '—'}${logNote} (${elapsed} dtk)`;
    } catch (err) {
      const elapsed = ((performance.now() - startedAt) / 1000).toFixed(1);
      slot.statusEl.textContent = `Gagal: ${err.message} (${elapsed} dtk)`;
    } finally {
      globalBusy = false;
      lastScanMs = performance.now() - startedAt;
      if ($('#cam-auto')?.checked) scheduleRoundRobin();
    }
  }

  async function fillAllSlotWebcams() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput');
    for (const slot of slots.values()) {
      if (!slot.deviceSelect) continue;
      const picked = slot.deviceSelect.value || slot.savedWebcamId || '';
      slot.deviceSelect.textContent = '';
      const autoOpt = document.createElement('option');
      autoOpt.value = '';
      autoOpt.textContent = 'Otomatis';
      slot.deviceSelect.append(autoOpt);
      cams.forEach((cam, idx) => {
        const opt = document.createElement('option');
        opt.value = cam.deviceId;
        opt.textContent = cam.label || `Kamera ${idx + 1}`;
        slot.deviceSelect.append(opt);
      });
      slot.deviceSelect.value = picked;
    }
  }

  async function startSlot(slot) {
    if (!slot.active || slot.source !== 'webcam') return;
    try {
      const devId = slot.deviceSelect?.value || slot.savedWebcamId || '';
      slot.stream = await navigator.mediaDevices.getUserMedia({
        video: devId ? { deviceId: { exact: devId }, width: { ideal: 1280 } } : { facingMode: 'environment', width: { ideal: 1280 } },
        audio: false,
      });
      slot.video.srcObject = slot.stream;
      slot.statusEl.textContent = 'Webcam aktif.';
      if (slot.statusBadge) {
        slot.statusBadge.textContent = 'ONLINE';
        slot.statusBadge.className = 'badge cam-ONLINE slot-status-badge';
      }
      fillAllSlotWebcams();
    } catch (err) {
      slot.statusEl.textContent = `Kamera gagal: ${err.message}`;
    }
  }

  function stopSlot(slot) {
    if (slot.stream) slot.stream.getTracks().forEach((t) => t.stop());
    slot.stream = null;
    if (slot.video) slot.video.srcObject = null;
    if (slot.overlay) {
      const ctx = slot.overlay.getContext('2d');
      ctx.clearRect(0, 0, slot.overlay.width, slot.overlay.height);
    }
    if (slot.source === 'webcam') {
      slot.statusEl.textContent = 'Kamera dimatikan.';
      if (slot.statusBadge) {
        slot.statusBadge.textContent = 'READY';
        slot.statusBadge.className = 'badge cam-READY slot-status-badge';
      }
    }
  }

  function readySlots() {
    return Array.from(slots.values()).filter(
      (s) => s.active && (s.source === 'rtsp' || (s.source === 'webcam' && s.stream && s.video.videoWidth))
    );
  }

  function scheduleRoundRobin(immediate = false) {
    if (autoTimer) clearTimeout(autoTimer);
    const interval = Number($('#cam-interval')?.value) || 1500;
    const ms = immediate ? 0 : Math.max(300, interval - (lastScanMs || 0));
    autoTimer = setTimeout(() => {
      autoTimer = null;
      const list = readySlots();
      if (!list.length) {
        if ($('#cam-auto')?.checked) scheduleRoundRobin(false);
        return;
      }
      const target = list[rrIndex % list.length];
      rrIndex = (rrIndex + 1) % list.length;
      scanSlot(target, false);
    }, ms);
  }

  slotEls.forEach((el) => {
    const slot = {
      el,
      deviceId: Number(el.dataset.deviceId),
      code: el.dataset.cameraCode || '',
      direction: el.dataset.direction || 'IN',
      role: el.dataset.role || 'approach',
      source: el.dataset.source || 'webcam',
      active: el.dataset.active === '1',
      roi: parseRoiAttr(el.dataset.roi),
      savedWebcamId: el.dataset.webcamId || '',
      video: el.querySelector('.slot-video'),
      rtspImg: el.querySelector('.slot-rtsp-img'),
      overlay: el.querySelector('.slot-overlay'),
      canvas: el.querySelector('.slot-canvas'),
      deviceSelect: el.querySelector('.slot-device'),
      statusEl: el.querySelector('.slot-status'),
      statusBadge: el.querySelector('.slot-status-badge'),
      stream: null,
    };
    slots.set(slot.code, slot);
    el.querySelector('.slot-start')?.addEventListener('click', () => startSlot(slot));
    el.querySelector('.slot-stop')?.addEventListener('click', () => stopSlot(slot));
    el.querySelector('.slot-scan')?.addEventListener('click', () => scanSlot(slot, true));
  });

  fillAllSlotWebcams();

  $('#cam-start-all')?.addEventListener('click', async () => {
    for (const slot of slots.values()) {
      if (slot.active && slot.source === 'webcam') await startSlot(slot);
    }
  });
  $('#cam-stop-all')?.addEventListener('click', () => {
    if (autoTimer) { clearTimeout(autoTimer); autoTimer = null; }
    if ($('#cam-auto')) $('#cam-auto').checked = false;
    for (const slot of slots.values()) stopSlot(slot);
    if (globalStatus) globalStatus.textContent = 'Semua webcam dimatikan.';
  });
  $('#cam-plate-toggle')?.addEventListener('click', (ev) => {
    plateEnabled = !plateEnabled;
    updateToggle(ev.currentTarget, plateEnabled, 'Plat');
  });
  $('#cam-sticker-toggle')?.addEventListener('click', (ev) => {
    stickerEnabled = !stickerEnabled;
    updateToggle(ev.currentTarget, stickerEnabled, 'Stiker');
  });
  $('#cam-auto')?.addEventListener('change', (ev) => {
    if (ev.target.checked) {
      if (globalStatus) globalStatus.textContent = 'Auto scan round-robin aktif (4 slot).';
      scheduleRoundRobin(true);
    } else if (autoTimer) {
      clearTimeout(autoTimer);
      autoTimer = null;
      if (globalStatus) globalStatus.textContent = 'Auto scan berhenti.';
    }
  });
}

/* --- Halaman Pengaturan Kamera 4CH (/cameras/settings, khusus admin) --- */
const camSettingsList = $('#cam-settings-list');
if (camSettingsList) {
  function drawRoiPreview(card) {
    const canvas = card.querySelector('.roi-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const x1 = Math.max(0, Math.min(0.95, Number(card.querySelector('.cs-roi-x1')?.value) || 0));
    const y1 = Math.max(0, Math.min(0.95, Number(card.querySelector('.cs-roi-y1')?.value) || 0));
    const x2 = Math.max(x1 + 0.05, Math.min(1, Number(card.querySelector('.cs-roi-x2')?.value) || 1));
    const y2 = Math.max(y1 + 0.05, Math.min(1, Number(card.querySelector('.cs-roi-y2')?.value) || 1));

    ctx.fillStyle = 'rgba(0, 229, 255, 0.14)';
    ctx.fillRect(x1 * w, y1 * h, (x2 - x1) * w, (y2 - y1) * h);
    ctx.strokeStyle = '#00e5ff';
    ctx.lineWidth = 2;
    ctx.setLineDash([8, 6]);
    ctx.strokeRect(x1 * w, y1 * h, (x2 - x1) * w, (y2 - y1) * h);
    ctx.setLineDash([]);
    ctx.font = '12px sans-serif';
    ctx.fillStyle = '#00e5ff';
    ctx.fillText(`ROI [${x1.toFixed(2)}, ${y1.toFixed(2)}, ${x2.toFixed(2)}, ${y2.toFixed(2)}]`, 8, 18);
  }

  async function populateSettingsWebcams() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
    try {
      const cams = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === 'videoinput');
      camSettingsList.querySelectorAll('.cs-webcam').forEach((sel) => {
        const saved = sel.dataset.selected || '';
        sel.textContent = '';
        const autoOpt = document.createElement('option');
        autoOpt.value = '';
        autoOpt.textContent = 'Otomatis';
        sel.append(autoOpt);
        cams.forEach((cam, idx) => {
          const opt = document.createElement('option');
          opt.value = cam.deviceId;
          opt.textContent = cam.label || `Kamera ${idx + 1}`;
          sel.append(opt);
        });
        sel.value = saved;
      });
    } catch { /* izin kamera belum diberikan */ }
  }
  populateSettingsWebcams();

  $('#g-cam-save')?.addEventListener('click', async () => {
    const msg = $('#g-cam-msg');
    msg.textContent = 'Menyimpan pengaturan global…';
    const { ok, data } = await postJSON('/api/cameras/global', {
      motion_gate_enabled: Boolean($('#g-motion-gate')?.checked),
      cross_lane_assist_enabled: Boolean($('#g-cross-assist')?.checked),
      cross_dir_cooldown_seconds: Number($('#g-cross-cooldown')?.value) || 15,
    });
    msg.textContent = ok ? 'Pengaturan global 4CH tersimpan & worker di-reload.' : (data.error || 'Gagal menyimpan.');
  });

  camSettingsList.querySelectorAll('.cam-setting-card').forEach((card) => {
    const deviceId = Number(card.dataset.deviceId);
    const sourceSel = card.querySelector('.cs-source');
    const rtspBox = card.querySelector('.cs-rtsp-box');
    const webcamBox = card.querySelector('.cs-webcam-box');
    const msgEl = card.querySelector('.cs-msg');
    const previewImg = card.querySelector('.roi-preview-img');

    drawRoiPreview(card);
    card.querySelectorAll('.cs-roi-x1, .cs-roi-y1, .cs-roi-x2, .cs-roi-y2').forEach((inp) => {
      inp.addEventListener('input', () => drawRoiPreview(card));
    });

    sourceSel?.addEventListener('change', () => {
      const mode = sourceSel.value;
      rtspBox?.classList.toggle('is-hidden', mode !== 'rtsp');
      webcamBox?.classList.toggle('is-hidden', mode !== 'webcam');
    });

    card.querySelector('.cs-test')?.addEventListener('click', async () => {
      msgEl.textContent = 'Menguji koneksi stream kamera…';
      const { ok, data } = await postJSON(`/api/cameras/${deviceId}/test`, {
        rtsp_url: card.querySelector('.cs-rtsp')?.value || '',
      });
      msgEl.textContent = data.message || data.error || '';
      if (ok && data.image_data_url && previewImg) {
        previewImg.src = data.image_data_url;
        previewImg.classList.remove('is-hidden');
        drawRoiPreview(card);
      }
    });

    card.querySelector('.cs-save')?.addEventListener('click', async () => {
      msgEl.textContent = 'Menyimpan konfigurasi & hot-reload…';
      const payload = {
        name: card.querySelector('.cs-name')?.value || '',
        is_active: Boolean(card.querySelector('.cs-active')?.checked),
        source_type: sourceSel?.value || 'webcam',
        direction: card.querySelector('.cs-direction')?.value || 'IN',
        lane_id: card.querySelector('.cs-lane')?.value || 'LANE_IN',
        cctv_role: card.querySelector('.cs-role')?.value || 'approach',
        priority: Number(card.querySelector('.cs-priority')?.value) || 2,
        rtsp_url: card.querySelector('.cs-rtsp')?.value || '',
        sub_rtsp_url: card.querySelector('.cs-sub-rtsp')?.value || '',
        webcam_device_id: card.querySelector('.cs-webcam')?.value || '',
        assist_source_code: card.querySelector('.cs-assist')?.value || '',
        roi: [
          Number(card.querySelector('.cs-roi-x1')?.value) || 0,
          Number(card.querySelector('.cs-roi-y1')?.value) || 0,
          Number(card.querySelector('.cs-roi-x2')?.value) || 1,
          Number(card.querySelector('.cs-roi-y2')?.value) || 1,
        ],
      };
      const { ok, data } = await postJSON(`/api/cameras/${deviceId}/config`, payload);
      msgEl.textContent = ok
        ? 'Konfigurasi tersimpan & worker berhasil di-hot-reload.'
        : (data.error || 'Gagal menyimpan konfigurasi kamera.');
      if (ok) setTimeout(() => window.location.reload(), 650);
    });
  });
}

/* --- Halaman Audit Logs Operator (/audit-logs, khusus admin) --- */
const auditPage = $('#audit-logs-page');
if (auditPage) {
  const form = $('#audit-filter-form');
  const actionSel = $('#audit-action');
  const actorInp = $('#audit-actor');
  const limitSel = $('#audit-limit');
  const countEl = $('#audit-count');
  const statusEl = $('#audit-status');
  const tbody = $('#audit-table-body');

  function formatAuditJson(raw) {
    if (!raw || raw === '{}') return '';
    try {
      const parsed = typeof raw === 'string' ? JSON.parse(raw) : raw;
      if (parsed && typeof parsed === 'object' && !Object.keys(parsed).length) return '';
      return JSON.stringify(parsed, null, 2);
    } catch {
      return String(raw);
    }
  }

  function actionBadgeClass(action) {
    if (action.includes('FAIL') || action.includes('DELETE') || action.includes('REJECT') || action.includes('RATE_LIMIT')) {
      return 'RED';
    }
    if (action.includes('OVERRIDE') || action.includes('UPDATE') || action.includes('STATUS')) {
      return 'AMBER';
    }
    return 'GREEN';
  }

  async function loadAuditLogs() {
    statusEl.textContent = 'Memuat jejak audit…';
    const params = new URLSearchParams();
    if (actionSel?.value) params.set('action', actionSel.value);
    if (actorInp?.value.trim()) params.set('actor', actorInp.value.trim());
    params.set('limit', limitSel?.value || '100');

    try {
      const res = await fetch(`/api/audit-logs?${params.toString()}`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.message || data.error || `HTTP ${res.status}`);
      const rows = data.audit_logs || [];
      if (countEl) countEl.textContent = String(rows.length);
      if (!rows.length) {
        tbody.innerHTML = '<tr><td colspan="7" class="muted">Tidak ada entri audit yang cocok dengan filter.</td></tr>';
        statusEl.textContent = '0 entri ditemukan.';
        return;
      }
      tbody.innerHTML = rows
        .map((row) => {
          const target = row.target_type
            ? `<code>${esc(row.target_type)}</code>${row.target_id ? ` #${esc(row.target_id)}` : ''}`
            : '—';
          const pretty = formatAuditJson(row.details_json);
          const detailsHtml = pretty
            ? `<details class="audit-details"><summary>Lihat JSON</summary><pre class="audit-json">${esc(pretty)}</pre></details>`
            : '<span class="muted">—</span>';
          const roleHtml = row.role
            ? `<span class="badge role-${esc(row.role)}">${esc(row.role)}</span>`
            : '<span class="muted">—</span>';
          return `<tr>
            <td class="muted small">${esc(row.created_at)}</td>
            <td><code>${esc(row.actor)}</code></td>
            <td>${roleHtml}</td>
            <td><span class="badge ${actionBadgeClass(String(row.action || ''))}">${esc(row.action)}</span></td>
            <td class="small">${target}</td>
            <td class="muted small"><code>${esc(row.ip_address || '—')}</code></td>
            <td>${detailsHtml}</td>
          </tr>`;
        })
        .join('');
      statusEl.textContent = `Menampilkan ${rows.length} entri audit terbaru.`;
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" class="bad">Gagal memuat audit logs: ${esc(err.message)}</td></tr>`;
      statusEl.textContent = `Gagal: ${err.message}`;
    }
  }

  form?.addEventListener('submit', (ev) => {
    ev.preventDefault();
    loadAuditLogs();
  });
  $('#audit-refresh')?.addEventListener('click', loadAuditLogs);
  $('#audit-reset')?.addEventListener('click', () => {
    if (actionSel) actionSel.value = '';
    if (actorInp) actorInp.value = '';
    if (limitSel) limitSel.value = '100';
    loadAuditLogs();
  });

  loadAuditLogs();
}

/* --- Ganti model deteksi aktif (halaman /training) --- */
const modelForm = $('#model-form');
if (modelForm) {
  modelForm.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const picked = document.querySelector('input[name="yolo_variant"]:checked');
    if (!picked) return;
    const { ok, data } = await postJSON('/api/settings', { yolo_variant: picked.value });
    if (ok) {
      location.reload();
    } else {
      alert(data.error || 'Gagal mengganti model');
    }
  });
}

/* --- Polling alert dashboard --- */
if (document.querySelector('meta[name="sgs-poll"]')) {
  let lastId = 0;
  let timer = null;

  // Patch parsial (M5): ganti panel yang berubah, bukan reload seluruh halaman.
  const refreshPanels = async () => {
    const res = await fetch('/');
    const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
    for (const sel of ['#kpi-strip', '#cam-health-strip', '#pending-list', '#stats-table', '#log-table-body']) {
      const fresh = doc.querySelector(sel);
      const current = document.querySelector(sel);
      if (fresh && current) current.replaceChildren(...fresh.childNodes);
    }
  };

  const poll = async () => {
    try {
      const res = await fetch('/api/alerts');
      const data = await res.json();
      if (lastId && data.latest_id > lastId) await refreshPanels();
      lastId = data.latest_id;
    } catch {
      /* dashboard tetap jalan walau polling gagal */
    }
  };

  const start = () => {
    if (!timer) timer = setInterval(poll, 3000);
    poll();
  };
  const stop = () => {
    clearInterval(timer);
    timer = null;
  };
  // Tab di background tidak perlu dipolling (hemat API + CPU).
  document.addEventListener('visibilitychange', () => (document.hidden ? stop() : start()));
  start();
}
