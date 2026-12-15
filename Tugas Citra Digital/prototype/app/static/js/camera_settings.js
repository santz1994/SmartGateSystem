/* Halaman Pengaturan Kamera 4CH (/cameras/settings, khusus admin). */

(() => {
  const { $, postJSON, showToast, populateVideoSelects } = window.SGS;

  const camSettingsList = $('#cam-settings-list');
  if (!camSettingsList) return;

  function drawRoiPreview(card) {
    const canvas = card.querySelector('.roi-canvas');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    const previewImg = card.querySelector('.roi-preview-img');
    const hasPreview = previewImg && !previewImg.classList.contains('is-hidden') && previewImg.src;
    if (!hasPreview) {
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.16)';
      ctx.lineWidth = 1;
      for (let i = 1; i < 3; i += 1) {
        ctx.beginPath();
        ctx.moveTo((w * i) / 3, 0);
        ctx.lineTo((w * i) / 3, h);
        ctx.moveTo(0, (h * i) / 3);
        ctx.lineTo(w, (h * i) / 3);
        ctx.stroke();
      }
      ctx.font = '12px sans-serif';
      ctx.fillStyle = '#94a3b8';
      ctx.textAlign = 'center';
      ctx.fillText('Tarik kursor untuk atur ROI · Klik "Uji Koneksi" (RTSP) untuk snapshot', w / 2, h / 2);
      ctx.textAlign = 'left';
    }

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

  function populateSettingsWebcams() {
    const entries = Array.from(camSettingsList.querySelectorAll('.cs-webcam')).map((sel) => ({
      select: sel,
      saved: sel.dataset.selected || '',
    }));
    return populateVideoSelects(entries);
  }
  populateSettingsWebcams();

  function buildCardPayload(card) {
    return {
      name: card.querySelector('.cs-name')?.value || '',
      is_active: Boolean(card.querySelector('.cs-active')?.checked),
      object_detection_enabled: Boolean(card.querySelector('.cs-object-detect')?.checked),
      source_type: card.querySelector('.cs-source')?.value || 'webcam',
      direction: card.querySelector('.cs-direction')?.value || 'IN',
      lane_id: card.querySelector('.cs-lane')?.value || 'LANE_IN',
      cctv_role: card.querySelector('.cs-role')?.value || 'gate_vehicle',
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
  }

  async function saveCardConfig(card, { reload = false } = {}) {
    const deviceId = Number(card.dataset.deviceId);
    const msgEl = card.querySelector('.cs-msg');
    if (msgEl) msgEl.textContent = 'Menyimpan konfigurasi & hot-reload…';
    const { ok, data } = await postJSON(`/api/cameras/${deviceId}/config`, buildCardPayload(card));
    const text = ok
      ? 'Konfigurasi tersimpan & worker berhasil di-hot-reload.'
      : (data.error || 'Gagal menyimpan konfigurasi kamera.');
    if (msgEl) msgEl.textContent = text;
    if (ok) {
      delete card.dataset.dirty;
      card.querySelector('.cs-dirty-badge')?.classList.add('is-hidden');
      if (reload) setTimeout(() => window.location.reload(), 650);
    }
    return { ok, text };
  }

  $('#g-cam-probe')?.addEventListener('click', async (ev) => {
    const btn = ev.currentTarget;
    const msg = $('#g-cam-msg');
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showToast('Browser tidak mendukung akses daftar webcam.', 'bad');
      return;
    }
    btn.disabled = true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
      stream.getTracks().forEach((t) => t.stop());
      await populateSettingsWebcams();
      if (msg) msg.textContent = 'Daftar perangkat webcam berhasil dimuat — silakan pilih lalu klik Simpan.';
      showToast('Daftar perangkat webcam diperbarui.', 'ok');
    } catch (err) {
      if (msg) msg.textContent = `Izin webcam ditolak/gagal: ${err.message}`;
      showToast(`Gagal memuat daftar webcam: ${err.message}`, 'bad');
    } finally {
      btn.disabled = false;
    }
  });

  $('#g-cam-save')?.addEventListener('click', async (ev) => {
    const btn = ev.currentTarget;
    const msg = $('#g-cam-msg');
    msg.textContent = 'Menyimpan pengaturan global…';
    btn.disabled = true;
    try {
      const { ok, data } = await postJSON('/api/cameras/global', {
        motion_gate_enabled: Boolean($('#g-motion-gate')?.checked),
        cross_lane_assist_enabled: Boolean($('#g-cross-assist')?.checked),
        cross_dir_cooldown_seconds: Number($('#g-cross-cooldown')?.value) || 15,
      });
      if (!ok) {
        const errText = data.error || 'Gagal menyimpan pengaturan global.';
        msg.textContent = errText;
        showToast(errText, 'bad');
        return;
      }
      // Simpan juga seluruh kartu slot kamera yang sempat diubah sebelum klik tombol atas.
      const dirtyCards = Array.from(camSettingsList.querySelectorAll('.cam-setting-card[data-dirty="1"]'));
      let failed = 0;
      for (const card of dirtyCards) {
        const res = await saveCardConfig(card, { reload: false });
        if (!res.ok) failed += 1;
      }
      const savedSlots = dirtyCards.length - failed;
      const text = failed > 0
        ? `Pengaturan global tersimpan, tetapi ${failed} slot gagal disimpan (cek pesan di kartu slot).`
        : (savedSlots > 0
            ? `Pengaturan global & ${savedSlots} perubahan slot kamera tersimpan dan di-hot-reload.`
            : 'Pengaturan global 4CH tersimpan & worker di-reload.');
      msg.textContent = text;
      showToast(text, failed > 0 ? 'warn' : 'ok');
      if (savedSlots > 0 && failed === 0) setTimeout(() => window.location.reload(), 650);
    } catch (err) {
      showToast(`Gagal menyimpan pengaturan global: ${err.message}`, 'bad');
    } finally {
      btn.disabled = false;
    }
  });

  camSettingsList.querySelectorAll('.cam-setting-card').forEach((card) => {
    const deviceId = Number(card.dataset.deviceId);
    const sourceSel = card.querySelector('.cs-source');
    const dirSel = card.querySelector('.cs-direction');
    const laneSel = card.querySelector('.cs-lane');
    const rtspBox = card.querySelector('.cs-rtsp-box');
    const webcamBox = card.querySelector('.cs-webcam-box');
    const msgEl = card.querySelector('.cs-msg');
    const previewImg = card.querySelector('.roi-preview-img');
    const roiCanvas = card.querySelector('.roi-canvas');

    drawRoiPreview(card);
    card.querySelectorAll('input, select').forEach((el) => {
      el.addEventListener('change', () => {
        card.dataset.dirty = '1';
        card.querySelector('.cs-dirty-badge')?.classList.remove('is-hidden');
        if (msgEl) msgEl.textContent = 'Perubahan belum disimpan — klik Simpan & Hot-Reload.';
      });
    });
    card.querySelectorAll('.cs-roi-x1, .cs-roi-y1, .cs-roi-x2, .cs-roi-y2').forEach((inp) => {
      inp.addEventListener('input', () => {
        card.dataset.dirty = '1';
        card.querySelector('.cs-dirty-badge')?.classList.remove('is-hidden');
        drawRoiPreview(card);
      });
    });

    dirSel?.addEventListener('change', () => {
      if (laneSel) laneSel.value = dirSel.value === 'OUT' ? 'LANE_OUT' : 'LANE_IN';
    });

    const roleSel = card.querySelector('.cs-role');
    const objDetChk = card.querySelector('.cs-object-detect');
    const prioSel = card.querySelector('.cs-priority');
    roleSel?.addEventListener('change', () => {
      const isPlate = roleSel.value === 'gate' || roleSel.value === 'gate_plate';
      if (objDetChk) objDetChk.checked = !isPlate;
      if (prioSel) prioSel.value = isPlate ? '1' : '2';
    });

    if (roiCanvas) {
      let dragStart = null;
      const toNorm = (ev) => {
        const rect = roiCanvas.getBoundingClientRect();
        const nx = Math.max(0, Math.min(1, (ev.clientX - rect.left) / Math.max(1, rect.width)));
        const ny = Math.max(0, Math.min(1, (ev.clientY - rect.top) / Math.max(1, rect.height)));
        return { x: nx, y: ny };
      };
      const applyDrag = (start, end) => {
        const x1 = Math.max(0, Math.min(0.95, Math.min(start.x, end.x)));
        const y1 = Math.max(0, Math.min(0.95, Math.min(start.y, end.y)));
        const x2 = Math.max(x1 + 0.05, Math.min(1, Math.max(start.x, end.x)));
        const y2 = Math.max(y1 + 0.05, Math.min(1, Math.max(start.y, end.y)));
        const iX1 = card.querySelector('.cs-roi-x1');
        const iY1 = card.querySelector('.cs-roi-y1');
        const iX2 = card.querySelector('.cs-roi-x2');
        const iY2 = card.querySelector('.cs-roi-y2');
        if (iX1) iX1.value = x1.toFixed(2);
        if (iY1) iY1.value = y1.toFixed(2);
        if (iX2) iX2.value = x2.toFixed(2);
        if (iY2) iY2.value = y2.toFixed(2);
        drawRoiPreview(card);
      };
      roiCanvas.addEventListener('pointerdown', (ev) => {
        dragStart = toNorm(ev);
        if (typeof roiCanvas.setPointerCapture === 'function') roiCanvas.setPointerCapture(ev.pointerId);
      });
      roiCanvas.addEventListener('pointermove', (ev) => {
        if (!dragStart) return;
        applyDrag(dragStart, toNorm(ev));
      });
      const finishDrag = (ev) => {
        if (!dragStart) return;
        applyDrag(dragStart, toNorm(ev));
        dragStart = null;
      };
      roiCanvas.addEventListener('pointerup', finishDrag);
      roiCanvas.addEventListener('pointercancel', () => { dragStart = null; });
    }

    sourceSel?.addEventListener('change', () => {
      const mode = sourceSel.value;
      rtspBox?.classList.toggle('is-hidden', mode !== 'rtsp');
      webcamBox?.classList.toggle('is-hidden', mode !== 'webcam');
    });

    card.querySelector('.cs-test')?.addEventListener('click', async (ev) => {
      const btn = ev.currentTarget;
      msgEl.textContent = 'Menguji koneksi stream kamera…';
      btn.disabled = true;
      try {
        const { ok, data } = await postJSON(`/api/cameras/${deviceId}/test`, {
          rtsp_url: card.querySelector('.cs-rtsp')?.value || '',
        });
        const text = data.message || data.error || '';
        msgEl.textContent = text;
        if (text) showToast(text, ok ? 'ok' : 'bad');
        if (ok && data.image_data_url && previewImg) {
          previewImg.src = data.image_data_url;
          previewImg.classList.remove('is-hidden');
          drawRoiPreview(card);
        }
      } catch (err) {
        showToast(`Gagal menguji kamera: ${err.message}`, 'bad');
      } finally {
        btn.disabled = false;
      }
    });

    card.querySelector('.cs-save')?.addEventListener('click', async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const { ok, text } = await saveCardConfig(card, { reload: true });
        showToast(text, ok ? 'ok' : 'bad');
      } catch (err) {
        showToast(`Gagal menyimpan konfigurasi: ${err.message}`, 'bad');
      } finally {
        btn.disabled = false;
      }
    });
  });
})();
