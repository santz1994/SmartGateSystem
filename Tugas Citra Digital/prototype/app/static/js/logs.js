/* Halaman Log Kendaraan (/logs): preset tanggal cepat (WIB / GMT+7 Jakarta) & tombol cetak laporan. */

(() => {
  const { $ } = window.SGS;

  const filterForm = $('#logs-filter-form');
  const fromInp = $('#logs-date-from');
  const toInp = $('#logs-date-to');
  const pad2 = (n) => String(n).padStart(2, '0');
  const WIB_OFFSET_MS = 7 * 60 * 60 * 1000;

  // Hitung tanggal hari ini secara eksplisit di GMT+7 (Asia/Jakarta), independen dari TZ browser.
  function wibTodayParts() {
    const d = new Date(Date.now() + WIB_OFFSET_MS);
    return { year: d.getUTCFullYear(), month: d.getUTCMonth(), day: d.getUTCDate() };
  }
  function toISOUtc(d) {
    return `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())}`;
  }

  if (filterForm && fromInp && toInp) {
    document.querySelectorAll('button[data-date-preset]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const { year, month, day } = wibTodayParts();
        const preset = btn.dataset.datePreset;
        let start = new Date(Date.UTC(year, month, day));
        let end = new Date(Date.UTC(year, month, day));
        if (preset === 'yesterday') {
          start.setUTCDate(start.getUTCDate() - 1);
          end = new Date(start.getTime());
        } else if (preset === '7d') {
          start.setUTCDate(start.getUTCDate() - 6);
        } else if (preset === 'month') {
          start = new Date(Date.UTC(year, month, 1));
        }
        fromInp.value = toISOUtc(start);
        toInp.value = toISOUtc(end);
        filterForm.submit();
      });
    });
  }

  $('#logs-print-btn')?.addEventListener('click', () => window.print());
})();
