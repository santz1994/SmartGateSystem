/* Halaman Dashboard: simulasi 4CH (khusus admin) & polling alert parsial. */

(() => {
  const { $, postJSON, showToast } = window.SGS;

  const simButton = $('#sim-run');
  if (simButton) {
    simButton.addEventListener('click', async () => {
      simButton.disabled = true;
      simButton.classList.add('is-loading');
      simButton.textContent = 'Memproses…';
      try {
        const { ok, data } = await postJSON('/api/simulate', {
          plate: $('#sim-plate').value,
          sticker: $('#sim-sticker')?.value || '',
          hard: $('#sim-hard').checked,
          direction: $('#sim-direction') ? $('#sim-direction').value : 'IN',
          mode: $('#sim-mode') ? $('#sim-mode').value : '4ch',
        });
        if (!ok) throw new Error(data.error || 'Gagal');
        window.location.href = `/logs/${data.log_id}`;
      } catch (err) {
        showToast(`Simulasi gagal: ${err.message}`, 'bad');
      } finally {
        simButton.disabled = false;
        simButton.classList.remove('is-loading');
        simButton.textContent = 'Jalankan Simulasi';
      }
    });
  }

  if (document.querySelector('meta[name="sgs-poll"]')) {
    let lastSig = null;
    let timer = null;

    const refreshPanels = async (force = false) => {
      const res = await fetch('/');
      const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
      const activeEl = document.activeElement;
      for (const sel of ['#kpi-strip', '#cam-health-strip', '#pending-list', '#stats-table', '#log-table-body']) {
        const fresh = doc.querySelector(sel);
        const current = document.querySelector(sel);
        if (!fresh || !current) continue;
        if (!force && activeEl && current.contains(activeEl)) continue;
        current.replaceChildren(...fresh.childNodes);
      }
    };

    document.addEventListener('sgs:log-updated', (ev) => {
      ev.preventDefault();
      refreshPanels(true);
    });

    const poll = async () => {
      try {
        const res = await fetch('/api/alerts');
        const data = await res.json();
        const sig = `${data.latest_id ?? 0}|${data.pending_count ?? 0}|${data.camera_signature ?? ''}`;
        if (lastSig !== null && sig !== lastSig) await refreshPanels();
        lastSig = sig;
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
    document.addEventListener('visibilitychange', () => (document.hidden ? stop() : start()));
    start();
  }
})();
