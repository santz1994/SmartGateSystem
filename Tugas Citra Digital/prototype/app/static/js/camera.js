/* Halaman Live Multi-Kamera 4CH (/camera): WebRTC + RTSP, overlay 1:1, mode Plat-Only & modal konfirmasi satpam. */

(() => {
  const { $, esc, csrfToken, postJSON, showToast, renderResult, populateVideoSelects } = window.SGS;

  const camGrid = $('#cam-grid');
  if (!camGrid) return;

  const resultBox = $('#cam-result');
  const globalStatus = $('#cam-status');
  const slotEls = Array.from(camGrid.querySelectorAll('.cam-slot'));
  const slots = new Map();
  let plateEnabled = true;
  let stickerEnabled = true;
  let globalObjectOverride = null; // null = ikuti default per slot, true/false = paksa semua slot
  let globalBusy = false;
  let autoTimer = null;
  let rrIndex = 0;
  let lastScanMs = 0;

  // --- Modal Konfirmasi Pembukaan Gerbang (>= 77%) ---
  const modal = $('#gate-confirm-modal');
  const gmBadge = $('#gm-badge');
  const gmMetaLine = $('#gm-meta-line');
  const gmTitle = $('#gm-title');
  const gmDetails = $('#gm-details');
  const gmBookingBox = $('#gm-booking-box');
  const gmUnregFields = $('#gm-unreg-fields');
  const gmDriverInput = $('#gm-driver-name');
  const gmCompanyInput = $('#gm-company');
  const gmNoteInput = $('#gm-note');
  const gmBcPanel = $('#gm-bc-panel');
  const gmVisitCategory = $('#gm-visit-category');
  const gmBcType = $('#gm-bc-type');
  const gmBcNumber = $('#gm-bc-number');
  const gmSealNumber = $('#gm-seal-number');
  const gmError = $('#gm-error');
  const gmActionsReg = $('#gm-actions-reg');
  const gmActionsUnreg = $('#gm-actions-unreg');
  const MODAL_COOLDOWN_MS = 25000;
  const modalCooldowns = new Map(); // key: "DIR:PLATE" -> timestamp ms
  let modalOpen = false;
  let modalCtx = null;
  let modalSubmitting = false;

  function parseRoiAttr(raw) {
    try {
      const arr = JSON.parse(raw || '[0.05,0.35,0.95,1.0]');
      if (Array.isArray(arr) && arr.length === 4) return arr.map(Number);
    } catch { /* fallback default */ }
    return [0.05, 0.35, 0.95, 1.0];
  }

  function updateToggle(button, enabled, label) {
    if (!button) return;
    button.setAttribute('aria-pressed', String(enabled));
    button.textContent = `${label}: ${enabled ? 'Aktif' : 'Nonaktif'}`;
  }

  function updateSlotObjectBtn(slot) {
    if (!slot.objToggleBtn) return;
    slot.objToggleBtn.setAttribute('aria-pressed', String(slot.objectDetect));
    slot.objToggleBtn.textContent = slot.objectDetect ? 'Objek + Plat' : 'Plat + OCR Saja';
  }

  function computeContainRect(boxW, boxH, mediaW, mediaH) {
    if (!boxW || !boxH || !mediaW || !mediaH) {
      return { offsetX: 0, offsetY: 0, renderW: boxW, renderH: boxH };
    }
    const mediaAspect = mediaW / mediaH;
    const boxAspect = boxW / boxH;
    let renderW = boxW;
    let renderH = boxH;
    if (mediaAspect > boxAspect) {
      renderW = boxW;
      renderH = boxW / mediaAspect;
    } else {
      renderH = boxH;
      renderW = boxH * mediaAspect;
    }
    return {
      offsetX: (boxW - renderW) / 2,
      offsetY: (boxH - renderH) / 2,
      renderW,
      renderH,
    };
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

    const primaryFrame = (data?.frames || []).find((f) => f.is_best_frame) || (data?.frames || [])[0] || null;
    const srcW = Number(primaryFrame?.frame_width) || natW;
    const srcH = Number(primaryFrame?.frame_height) || natH;
    const { offsetX, offsetY, renderW, renderH } = computeContainRect(
      slot.overlay.width,
      slot.overlay.height,
      natW || srcW,
      natH || srcH
    );

    const [rx1, ry1, rx2, ry2] = slot.roi;
    ctx.strokeStyle = 'rgba(0, 229, 255, 0.65)';
    ctx.setLineDash([10, 8]);
    ctx.lineWidth = 2;
    ctx.strokeRect(
      offsetX + rx1 * renderW,
      offsetY + ry1 * renderH,
      (rx2 - rx1) * renderW,
      (ry2 - ry1) * renderH
    );
    ctx.setLineDash([]);

    if (!data || !srcW || !srcH) return;
    const sx = renderW / srcW;
    const sy = renderH / srcH;
    const drawObjects = Boolean(slot.objectDetect && data.object_detect !== false);

    // Vehicle-First: kendaraan cyan, plat hijau di dalamnya, person redup/diagnostik.
    const colors = {
      vehicle: '#00e5ff',
      plate: '#22e06a',
      sticker: '#ffb020',
      person: 'rgba(255,255,255,0.35)',
    };
    const order = { vehicle: 0, plate: 1, sticker: 2, person: 3 };
    const boxes = [];
    for (const frame of data.frames || []) {
      for (const det of frame.detections || []) {
        if (!drawObjects && (det.kind === 'vehicle' || det.kind === 'person')) continue;
        boxes.push(det);
      }
    }
    boxes.sort((a, b) => (order[a.kind] ?? 9) - (order[b.kind] ?? 9));

    for (const det of boxes) {
      const [x1, y1, x2, y2] = det.bbox;
      const dx = offsetX + x1 * sx;
      const dy = offsetY + y1 * sy;
      const dw = (x2 - x1) * sx;
      const dh = (y2 - y1) * sy;
      const color = colors[det.kind] || '#ffffff';
      const isVehicle = det.kind === 'vehicle';
      const isPerson = det.kind === 'person';
      const isSticker = det.kind === 'sticker';
      const secondary = !det.primary && !isVehicle && !isPerson;
      const rejected = Boolean(det.rejected);

      if (isPerson) {
        ctx.strokeStyle = colors.person;
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.strokeRect(dx, dy, dw, dh);
        ctx.setLineDash([]);
      } else if (secondary || rejected) {
        ctx.strokeStyle = 'rgba(255,255,255,0.30)';
        ctx.lineWidth = 1;
        ctx.strokeRect(dx, dy, dw, dh);
      } else {
        ctx.strokeStyle = color;
        ctx.lineWidth = 3;
        ctx.strokeRect(dx, dy, dw, dh);
      }

      if (secondary || rejected) continue;
      const name = det.class_name || det.kind;
      const tag = isSticker ? `${det.kind} ${det.confidence.toFixed(2)}` : `${name} ${det.confidence.toFixed(2)}`;
      ctx.font = isPerson ? '11px sans-serif' : '14px sans-serif';
      const tagW = ctx.measureText(tag).width + 8;
      const tagH = isPerson ? 14 : 18;
      const labelY = Math.max(offsetY + tagH, dy);
      ctx.fillStyle = isPerson ? 'rgba(60,60,60,0.75)' : color;
      ctx.fillRect(dx, labelY - tagH, tagW, tagH);
      ctx.fillStyle = isPerson ? '#ddd' : '#000';
      ctx.fillText(tag, dx + 4, labelY - (isPerson ? 3 : 4));
    }

    if (data.plate_text) {
      ctx.font = 'bold 18px sans-serif';
      ctx.fillStyle = '#22e06a';
      ctx.fillText(`${data.plate_text} (${(data.plate_confidence * 100).toFixed(0)}%)`, offsetX + 10, offsetY + renderH - 12);
    } else if (drawObjects && data.gate && data.gate.fast_exit) {
      ctx.font = 'bold 15px sans-serif';
      ctx.fillStyle = '#ffb020';
      ctx.fillText('Gate: 0 panggilan OCR', offsetX + 10, offsetY + renderH - 12);
    }
  }

  function modalCooldownKey(direction, plateText) {
    return `${String(direction || 'IN').toUpperCase()}:${String(plateText || '').replace(/\s+/g, '').toUpperCase()}`;
  }

  function isModalCoolingDown(direction, plateText) {
    const key = modalCooldownKey(direction, plateText);
    const last = modalCooldowns.get(key);
    return Boolean(last && (Date.now() - last) < MODAL_COOLDOWN_MS);
  }

  function markModalCooldown(direction, plateText) {
    if (!plateText) return;
    modalCooldowns.set(modalCooldownKey(direction, plateText), Date.now());
  }

  function closeGateModal(applyCooldown = true) {
    if (applyCooldown && modalCtx) {
      markModalCooldown(modalCtx.direction, modalCtx.plateText);
    }
    modalOpen = false;
    modalCtx = null;
    modalSubmitting = false;
    if (modal && modal.open) modal.close();
    if ($('#cam-auto')?.checked && !globalBusy) scheduleRoundRobin(false);
  }

  function openGateModal(slot, data) {
    if (!modal || modalOpen) return;
    const threshold = Number(data.modal_confidence_threshold ?? 0.77);
    const plate = (data.plate_text || '').trim();
    const conf = Number(data.plate_confidence || 0);
    if (!plate || conf < threshold) return;
    const direction = data.direction || slot.direction || 'IN';
    if (isModalCoolingDown(direction, plate)) return;

    if (autoTimer) {
      clearTimeout(autoTimer);
      autoTimer = null;
    }

    const isReg = Boolean(data.is_registered);
    const mv = data.matched_vehicle || null;
    const vb = data.matched_vehicle_booking || null;
    const hasBooking = Boolean(data.has_active_booking || vb);
    const isAuthorized = isReg || hasBooking;

    modalOpen = true;
    modalSubmitting = false;
    modalCtx = {
      slot,
      data,
      isRegistered: isReg,
      hasBooking,
      isAuthorized,
      direction,
      plateText: plate,
      plateConfidence: conf,
      fusedScore: Number(data.fused_score || conf),
      logId: data.log_id || null,
      sessionId: data.session_id || '',
      deviceId: slot.deviceId,
    };

    if (gmBadge) {
      if (isReg) {
        gmBadge.textContent = 'KENDARAAN TERDAFTAR';
        gmBadge.className = 'badge GREEN';
      } else if (hasBooking) {
        gmBadge.textContent = 'TERDAFTAR DI JADWAL / IZIN (HRGA)';
        gmBadge.className = 'badge GREEN';
      } else {
        gmBadge.textContent = 'KENDARAAN TIDAK TERDAFTAR';
        gmBadge.className = 'badge AMBER';
      }
    }
    if (gmMetaLine) {
      gmMetaLine.textContent = `${direction} · ${slot.code} · ${(conf * 100).toFixed(1)}%`;
    }
    if (gmTitle) gmTitle.textContent = plate;

    if (gmDetails) {
      const boostNote = data.approach_corroborated
        ? ` (+${Math.round((Number(data.approach_boost) || 0) * 100)}% diperkuat Kamera Kendaraan & Penguat)`
        : '';
      const detectedType = data.vehicle_types_label || '';
      const rows = [
        ['Skor Keyakinan', `${(conf * 100).toFixed(1)}%${boostNote} (ambang modal ${(threshold * 100).toFixed(0)}%)`],
        ['Arah / Kamera', `${direction} — ${slot.name}`],
      ];
      if (detectedType) {
        rows.push(['Jenis Kendaraan (Kamera)', detectedType]);
      }
      if (isReg && mv) {
        rows.push(['Pemilik', mv.owner_name || '—']);
        rows.push(['Jenis / Tipe', `${mv.vehicle_type || '—'} (${mv.owner_type || '—'})`]);
      } else if (hasBooking && vb) {
        rows.push(['Sumber Otorisasi', `Jadwal / Izin Aktif HRGA #${vb.id}`]);
        rows.push(['Pengemudi / Tamu', vb.driver_or_guest_name || '—']);
        rows.push(['Perusahaan / Vendor', vb.company_or_vendor || '—']);
        rows.push(['Tujuan / PIC', vb.visit_purpose_or_host || '—']);
        rows.push(['Berlaku s.d.', vb.valid_until || '—']);
      } else {
        rows.push(['Status', 'Tidak terdaftar di Master Kendaraan maupun Jadwal / Izin']);
      }
      gmDetails.innerHTML = rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('');
    }

    if (gmBookingBox) {
      if (vb) {
        gmBookingBox.innerHTML = `<strong>Jadwal / Izin HRGA Aktif (#${esc(vb.id)}):</strong> ${esc(vb.driver_or_guest_name || '—')} — ${esc(vb.company_or_vendor || '—')} (${esc(vb.visit_purpose_or_host || '—')})${vb.bc_doc_number ? ` · BC: <code>${esc(vb.bc_doc_number)}</code>` : ''}`;
        gmBookingBox.classList.remove('is-hidden');
      } else {
        gmBookingBox.textContent = '';
        gmBookingBox.classList.add('is-hidden');
      }
    }

    const confirmTextEl = $('#gm-confirm-reg-text');
    const confirmBtn = $('#gm-confirm-reg');
    const confirmLabel = isReg
      ? 'Konfirmasi Buka Gerbang'
      : 'Konfirmasi Buka Gerbang (Jadwal Aktif)';
    if (confirmTextEl) {
      confirmTextEl.textContent = confirmLabel;
    } else if (confirmBtn) {
      confirmBtn.textContent = confirmLabel;
    }

    modal.classList.toggle('gate-modal--authorized', isAuthorized);
    modal.classList.toggle('gate-modal--unregistered', !isAuthorized);

    if (gmDriverInput) gmDriverInput.value = (!isAuthorized && vb?.driver_or_guest_name) ? vb.driver_or_guest_name : '';
    if (gmCompanyInput) gmCompanyInput.value = (!isAuthorized && vb?.company_or_vendor) ? vb.company_or_vendor : '';
    if (gmNoteInput) gmNoteInput.value = '';
    if (gmVisitCategory) gmVisitCategory.value = vb?.visit_category || ((data.vehicle_classes || []).includes('truck') ? 'CARGO_LOGISTIC' : '');
    if (gmBcType) gmBcType.value = vb?.bc_doc_type || 'NONE';
    if (gmBcNumber) gmBcNumber.value = vb?.bc_doc_number || '';
    if (gmSealNumber) gmSealNumber.value = '';
    if (gmBcPanel) gmBcPanel.open = Boolean(vb && ((vb.bc_doc_type && vb.bc_doc_type !== 'NONE') || vb.bc_doc_number));
    if (gmError) {
      gmError.textContent = '';
      gmError.classList.add('is-hidden');
    }

    gmUnregFields?.classList.toggle('is-hidden', isAuthorized);
    gmActionsReg?.classList.toggle('is-hidden', !isAuthorized);
    gmActionsUnreg?.classList.toggle('is-hidden', isAuthorized);

    if (typeof modal.showModal === 'function') {
      modal.showModal();
    } else {
      modal.setAttribute('open', 'open');
    }
    if (isAuthorized) {
      $('#gm-confirm-reg')?.focus();
    } else {
      gmNoteInput?.focus();
    }
  }

  async function submitGateModal(action) {
    if (!modalCtx || modalSubmitting) return;
    const note = (gmNoteInput?.value || '').trim();
    const driverName = (gmDriverInput?.value || '').trim();
    const companyName = (gmCompanyInput?.value || '').trim();
    const visitCategory = (gmVisitCategory?.value || '').trim();
    const bcDocType = (gmBcType?.value || 'NONE').trim();
    const bcDocNumber = (gmBcNumber?.value || '').trim();
    const sealNumber = (gmSealNumber?.value || '').trim();
    if (action === 'bypass' && !note) {
      if (gmError) {
        gmError.textContent = 'Catatan wajib diisi untuk Buka Manual (Bypass).';
        gmError.classList.remove('is-hidden');
      }
      gmNoteInput?.focus();
      return;
    }
    modalSubmitting = true;
    if (gmError) gmError.classList.add('is-hidden');
    try {
      const payload = {
        action,
        log_id: modalCtx.logId,
        session_id: modalCtx.sessionId,
        plate_text: modalCtx.plateText,
        plate_confidence: modalCtx.plateConfidence,
        fused_score: modalCtx.fusedScore,
        direction: modalCtx.direction,
        device_id: modalCtx.deviceId,
        note,
      };
      if (driverName) payload.driver_or_guest_name = driverName;
      if (companyName) payload.company_or_vendor = companyName;
      if (visitCategory) payload.visit_category = visitCategory;
      if (bcDocType && bcDocType !== 'NONE') payload.bc_doc_type = bcDocType;
      if (bcDocNumber) payload.bc_doc_number = bcDocNumber;
      if (sealNumber) payload.seal_number = sealNumber;
      const { ok, data } = await postJSON('/api/gate/confirm', payload);
      if (!ok) {
        if (gmError) {
          gmError.textContent = data.error || 'Gagal menyimpan keputusan gerbang.';
          gmError.classList.remove('is-hidden');
        }
        modalSubmitting = false;
        return;
      }
      const msg = `${data.message || 'Keputusan tersimpan'}${data.log_id ? ` (Log #${data.log_id})` : ''}`;
      showToast(msg, action === 'reject' ? 'warn' : 'ok');
      if (modalCtx.slot?.statusEl) {
        modalCtx.slot.statusEl.textContent = `${modalCtx.plateText} — ${data.decision_label || action} · Log #${data.log_id || '-'}`;
      }
      closeGateModal(true);
    } catch (err) {
      if (gmError) {
        gmError.textContent = `Gagal menghubungi server: ${err.message}`;
        gmError.classList.remove('is-hidden');
      }
      modalSubmitting = false;
    }
  }

  $('#gm-confirm-reg')?.addEventListener('click', () => submitGateModal('confirm_registered'));
  $('#gm-cancel-reg')?.addEventListener('click', () => closeGateModal(true));
  $('#gm-bypass-btn')?.addEventListener('click', () => submitGateModal('bypass'));
  $('#gm-reject-btn')?.addEventListener('click', () => submitGateModal('reject'));
  $('#gm-cancel-unreg')?.addEventListener('click', () => closeGateModal(true));
  modal?.addEventListener('cancel', (ev) => {
    ev.preventDefault();
    closeGateModal(true);
  });
  modal?.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter' && modalCtx?.isAuthorized && !modalSubmitting) {
      ev.preventDefault();
      submitGateModal('confirm_registered');
    }
  });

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
      const maxWidth = 1280;
      const scale = Math.min(1, maxWidth / slot.video.videoWidth);
      slot.canvas.width = Math.round(slot.video.videoWidth * scale);
      slot.canvas.height = Math.round(slot.video.videoHeight * scale);
      slot.canvas.getContext('2d').drawImage(slot.video, 0, 0, slot.canvas.width, slot.canvas.height);
      slot.canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error('Gagal capture frame.'))), 'image/jpeg', 0.90);
    });
  }

  async function scanSlot(slot, persist) {
    if (!slot.active || modalOpen) return;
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
      // Kamera 2 Depan Gerbang (Jenis Kendaraan & Penguat Plat) hanya menyimpan
      // sementara di RAM untuk menentukan jenis kendaraan & memperkuat akurasi Kamera 1
      // (Plat Nomor) — tidak auto-simpan log ganda dan tidak membuka modal gerbang sendiri.
      const isVehicleBoosterRole = slot.role === 'gate_vehicle' || slot.role === 'approach';
      const isBoosterPreview = !persist && isVehicleBoosterRole;
      const autoSave = !persist && !isBoosterPreview && Boolean($('#cam-auto-save')?.checked);
      const params = new URLSearchParams({
        persist: (persist || autoSave) ? '1' : '0',
        persist_only_if_plate: autoSave ? '1' : '0',
        plate: plateEnabled ? '1' : '0',
        sticker: persist && stickerEnabled ? '1' : '0',
        fast: persist ? '0' : '1',
        object_detect: slot.objectDetect ? '1' : '0',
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
      const detectModeTag = slot.objectDetect ? 'Objek + Plat' : 'Plat-Only';
      const roleDisplay = isVehicleBoosterRole ? 'Kendaraan & Penguat' : 'Plat Gerbang';
      const vehTypeNote = data.vehicle_types_label ? ` · Jenis: ${data.vehicle_types_label}` : '';
      const boosterTag = data.approach_cached
        ? ' · Penguat plat disimpan sementara (RAM)'
        : (data.approach_corroborated
            ? ` · Diperkuat Kamera Kendaraan (+${Math.round((Number(data.approach_boost) || 0) * 100)}%)`
            : '');
      const modeTag = persist
        ? ` (3 frame, simpan log, ${detectModeTag}${vehTypeNote}${boosterTag})`
        : (autoSave ? (data.log_id ? ` (auto-simpan Log #${data.log_id}, ${detectModeTag}${vehTypeNote}${boosterTag})` : ` (auto-simpan aktif, ${detectModeTag}${vehTypeNote}${boosterTag})`) : ` (preview cepat, ${detectModeTag}${vehTypeNote}${boosterTag})`);
      resultBox.insertAdjacentHTML(
        'afterbegin',
        `<p class="muted small">Sumber: <code>${esc(slot.code)}</code> (${esc(slot.direction)} / ${esc(roleDisplay)}) · Waktu baca: ${elapsed} dtk${modeTag}</p>`
      );
      const logNote = data.log_id ? ` · Log #${data.log_id} tersimpan` : (data.log_deduped ? ' · Duplikat ditahan' : '');
      if (isBoosterPreview && (data.approach_cached || data.vehicle_types_label)) {
        const parts = [];
        if (data.vehicle_types_label) parts.push(`Jenis: ${data.vehicle_types_label}`);
        if (data.approach_cached && data.plate_text) {
          parts.push(`Penguat Plat: ${data.plate_text} (${(data.plate_confidence * 100).toFixed(0)}%)`);
        }
        slot.statusEl.textContent = `${parts.join(' · ')} — disinkronkan ke Kamera Plat · ${elapsed} dtk`;
      } else {
        slot.statusEl.textContent = `Plat: ${data.plate_text || 'tidak terbaca'} (${(data.plate_confidence * 100).toFixed(0)}%)${vehTypeNote} — ${data.decision_label}${boosterTag}${logNote} · ${elapsed} dtk`;
      }
      if (globalStatus) globalStatus.textContent = `Terakhir: ${slot.name} → ${data.plate_text || (data.vehicle_types_label || '—')}${boosterTag}${logNote} (${elapsed} dtk)`;

      if (!isBoosterPreview) {
        openGateModal(slot, data);
      }
    } catch (err) {
      const elapsed = ((performance.now() - startedAt) / 1000).toFixed(1);
      slot.statusEl.textContent = `Gagal: ${err.message} (${elapsed} dtk)`;
    } finally {
      globalBusy = false;
      lastScanMs = performance.now() - startedAt;
      if ($('#cam-auto')?.checked && !modalOpen) scheduleRoundRobin();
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
    if (slot.stream) {
      slot.stream.getTracks().forEach((t) => t.stop());
      slot.stream = null;
    }
    try {
      const devId = slot.deviceSelect?.value || slot.savedWebcamId || '';
      try {
        slot.stream = await navigator.mediaDevices.getUserMedia({
          video: devId
            ? { deviceId: { exact: devId }, width: { ideal: 1920 }, height: { ideal: 1080 } }
            : { facingMode: 'environment', width: { ideal: 1920 }, height: { ideal: 1080 } },
          audio: false,
        });
      } catch (innerErr) {
        if (devId && (innerErr.name === 'OverconstrainedError' || innerErr.name === 'NotFoundError')) {
          slot.savedWebcamId = '';
          slot.stream = await navigator.mediaDevices.getUserMedia({
            video: { facingMode: 'environment', width: { ideal: 1280 } },
            audio: false,
          });
        } else {
          throw innerErr;
        }
      }
      slot.video.srcObject = slot.stream;
      const activeTrack = slot.stream.getVideoTracks()[0];
      const activeDevId = activeTrack?.getSettings?.()?.deviceId || devId;
      if (activeDevId) slot.savedWebcamId = activeDevId;
      slot.statusEl.textContent = `Webcam aktif${activeTrack?.label ? ` (${activeTrack.label})` : ''}.`;
      if (slot.statusBadge) {
        slot.statusBadge.textContent = 'ONLINE';
        slot.statusBadge.className = 'badge cam-ONLINE slot-status-badge';
      }
      if (slot.stopBtn) slot.stopBtn.disabled = false;
      await fillAllSlotWebcams();
      if (slot.deviceSelect && activeDevId) {
        slot.deviceSelect.value = activeDevId;
      }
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
      if (slot.stopBtn) slot.stopBtn.disabled = true;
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
    if (modalOpen) return;
    if (autoTimer) clearTimeout(autoTimer);
    const interval = Number($('#cam-interval')?.value) || 1500;
    const ms = immediate ? 0 : Math.max(300, interval - (lastScanMs || 0));
    autoTimer = setTimeout(() => {
      autoTimer = null;
      if (modalOpen) return;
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
    const slotRole = (el.dataset.role || 'gate_vehicle').toLowerCase();
    const defaultObj = el.dataset.objectDetect !== undefined
      ? el.dataset.objectDetect === '1'
      : (slotRole !== 'gate' && slotRole !== 'gate_plate');
    const slot = {
      el,
      deviceId: Number(el.dataset.deviceId),
      code: el.dataset.cameraCode || '',
      name: el.querySelector('h2')?.textContent?.trim() || el.dataset.cameraCode || '',
      direction: el.dataset.direction || 'IN',
      role: slotRole,
      source: el.dataset.source || 'webcam',
      active: el.dataset.active === '1',
      defaultObjectDetect: defaultObj,
      objectDetect: defaultObj,
      roi: parseRoiAttr(el.dataset.roi),
      savedWebcamId: el.dataset.webcamId || '',
      video: el.querySelector('.slot-video'),
      rtspImg: el.querySelector('.slot-rtsp-img'),
      overlay: el.querySelector('.slot-overlay'),
      canvas: el.querySelector('.slot-canvas'),
      deviceSelect: el.querySelector('.slot-device'),
      statusEl: el.querySelector('.slot-status'),
      statusBadge: el.querySelector('.slot-status-badge'),
      objToggleBtn: el.querySelector('.slot-object-toggle'),
      stopBtn: el.querySelector('.slot-stop'),
      stream: null,
    };
    slots.set(slot.code, slot);
    updateSlotObjectBtn(slot);
    el.querySelector('.slot-start')?.addEventListener('click', () => startSlot(slot));
    el.querySelector('.slot-stop')?.addEventListener('click', () => stopSlot(slot));
    el.querySelector('.slot-scan')?.addEventListener('click', () => scanSlot(slot, true));
    slot.deviceSelect?.addEventListener('change', () => {
      slot.savedWebcamId = slot.deviceSelect.value || '';
      if (slot.stream) startSlot(slot);
    });
    slot.objToggleBtn?.addEventListener('click', () => {
      slot.objectDetect = !slot.objectDetect;
      updateSlotObjectBtn(slot);
      slot.statusEl.textContent = slot.objectDetect
        ? 'Mode slot: Deteksi Objek + Plat (Vehicle-First Gate).'
        : 'Mode slot: Plat + OCR Saja (cepat untuk gerbang).';
    });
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
  $('#cam-object-toggle')?.addEventListener('click', (ev) => {
    const btn = ev.currentTarget;
    if (globalObjectOverride === null) {
      globalObjectOverride = false;
    } else if (globalObjectOverride === false) {
      globalObjectOverride = true;
    } else {
      globalObjectOverride = null;
    }
    for (const slot of slots.values()) {
      slot.objectDetect = globalObjectOverride === null ? slot.defaultObjectDetect : globalObjectOverride;
      updateSlotObjectBtn(slot);
    }
    if (globalObjectOverride === null) {
      btn.setAttribute('aria-pressed', 'false');
      btn.textContent = 'Deteksi Objek: Default Slot';
    } else {
      btn.setAttribute('aria-pressed', String(globalObjectOverride));
      btn.textContent = `Deteksi Objek: ${globalObjectOverride ? 'Semua Aktif' : 'Semua Plat-Only'}`;
    }
  });
  $('#cam-sticker-toggle')?.addEventListener('click', (ev) => {
    stickerEnabled = !stickerEnabled;
    updateToggle(ev.currentTarget, stickerEnabled, 'Stiker');
  });
  $('#cam-auto')?.addEventListener('change', (ev) => {
    if (ev.target.checked) {
      if (globalStatus) globalStatus.textContent = 'Auto scan round-robin aktif (4 slot).';
      if (!modalOpen) scheduleRoundRobin(true);
    } else if (autoTimer) {
      clearTimeout(autoTimer);
      autoTimer = null;
      if (globalStatus) globalStatus.textContent = 'Auto scan berhenti.';
    }
  });
})();
