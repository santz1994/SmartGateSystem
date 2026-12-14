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
      const text = ok ? 'Pengaturan global 4CH tersimpan & worker di-reload.' : (data.error || 'Gagal menyimpan.');
      msg.textContent = text;
      showToast(text, ok ? 'ok' : 'bad');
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
    card.querySelectorAll('.cs-roi-x1, .cs-roi-y1, .cs-roi-x2, .cs-roi-y2').forEach((inp) => {
      inp.addEventListener('input', () => drawRoiPreview(card));
    });

    dirSel?.addEventListener('change', () => {
      if (laneSel) laneSel.value = dirSel.value === 'OUT' ? 'LANE_OUT' : 'LANE_IN';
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
      msgEl.textContent = 'Menyimpan konfigurasi & hot-reload…';
      btn.disabled = true;
      const payload = {
        name: card.querySelector('.cs-name')?.value || '',
        is_active: Boolean(card.querySelector('.cs-active')?.checked),
        object_detection_enabled: Boolean(card.querySelector('.cs-object-detect')?.checked),
        source_type: sourceSel?.value || 'webcam',
        direction: dirSel?.value || 'IN',
        lane_id: laneSel?.value || 'LANE_IN',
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
      try {
        const { ok, data } = await postJSON(`/api/cameras/${deviceId}/config`, payload);
        const text = ok
          ? 'Konfigurasi tersimpan & worker berhasil di-hot-reload.'
          : (data.error || 'Gagal menyimpan konfigurasi kamera.');
        msgEl.textContent = text;
        showToast(text, ok ? 'ok' : 'bad');
        if (ok) setTimeout(() => window.location.reload(), 650);
      } catch (err) {
        showToast(`Gagal menyimpan konfigurasi: ${err.message}`, 'bad');
      } finally {
        btn.disabled = false;
      }
    });
  });
})();
