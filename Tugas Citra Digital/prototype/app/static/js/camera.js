/* Halaman Live Multi-Kamera 4CH (/camera): WebRTC + RTSP & round-robin auto-scan. */

(() => {
  const { $, esc, csrfToken, renderResult, populateVideoSelects } = window.SGS;

  const camGrid = $('#cam-grid');
  if (!camGrid) return;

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
    // Vehicle-First: kendaraan cyan, plat hijau di dalamnya, person redup/diagnostik.
    const colors = {
      vehicle: '#00e5ff',
      plate: '#22e06a',
      sticker: '#ffb020',
      person: 'rgba(255,255,255,0.35)',
    };
    // Gambar dari yang terbesar ke terkecil: kendaraan -> plat -> person.
    const order = { vehicle: 0, plate: 1, sticker: 2, person: 3 };
    const boxes = [];
    for (const frame of data.frames || []) {
      for (const det of frame.detections || []) boxes.push(det);
    }
    boxes.sort((a, b) => (order[a.kind] ?? 9) - (order[b.kind] ?? 9));

    for (const det of boxes) {
      const [x1, y1, x2, y2] = det.bbox;
      const color = colors[det.kind] || '#ffffff';
      const isVehicle = det.kind === 'vehicle';
      const isPerson = det.kind === 'person';
      const isSticker = det.kind === 'sticker';
      const secondary = !det.primary && !isVehicle && !isPerson;
      const rejected = Boolean(det.rejected);

      if (isPerson) {
        // Person tanpa kendaraan: tipis & redup — informasi diagnostik saja,
        // tidak pernah memicu OCR (Vehicle-First Containment Gate).
        ctx.strokeStyle = colors.person;
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
        ctx.setLineDash([]);
      } else if (secondary || rejected) {
        ctx.strokeStyle = 'rgba(255,255,255,0.30)';
        ctx.lineWidth = 1;
        ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
      } else {
        ctx.strokeStyle = color;
        ctx.lineWidth = isVehicle ? 3 : 3;
        ctx.strokeRect(x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy);
      }

      if (secondary || rejected) continue;
      const name = det.class_name || det.kind;
      const tag = isSticker ? `${det.kind} ${det.confidence.toFixed(2)}` : `${name} ${det.confidence.toFixed(2)}`;
      ctx.font = isPerson ? '11px sans-serif' : '14px sans-serif';
      const tagW = ctx.measureText(tag).width + 8;
      const tagH = isPerson ? 14 : 18;
      ctx.fillStyle = isPerson ? 'rgba(60,60,60,0.75)' : color;
      ctx.fillRect(x1 * sx, y1 * sy - tagH, tagW, tagH);
      ctx.fillStyle = isPerson ? '#ddd' : '#000';
      ctx.fillText(tag, x1 * sx + 4, y1 * sy - (isPerson ? 3 : 4));
    }

    if (data.plate_text) {
      ctx.font = 'bold 18px sans-serif';
      ctx.fillStyle = '#22e06a';
      ctx.fillText(`${data.plate_text} (${data.plate_confidence.toFixed(2)})`, 10, slot.overlay.height - 12);
    } else if (data.gate && data.gate.fast_exit) {
      ctx.font = 'bold 15px sans-serif';
      ctx.fillStyle = '#ffb020';
      ctx.fillText('Gate: 0 panggilan OCR', 10, slot.overlay.height - 12);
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

  function fillAllSlotWebcams() {
    const entries = Array.from(slots.values()).map((s) => ({
      select: s.deviceSelect,
      saved: s.savedWebcamId,
    }));
    return populateVideoSelects(entries);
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
})();
