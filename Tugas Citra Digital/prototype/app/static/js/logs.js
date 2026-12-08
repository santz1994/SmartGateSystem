/* Halaman Log Kendaraan (/logs): preset tanggal cepat & tombol cetak laporan. */

(() => {
  const { $ } = window.SGS;

  const filterForm = $('#logs-filter-form');
  const fromInp = $('#logs-date-from');
  const toInp = $('#logs-date-to');
  const pad2 = (n) => String(n).padStart(2, '0');
  const toISO = (d) => `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;

  if (filterForm && fromInp && toInp) {
    document.querySelectorAll('button[data-date-preset]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const now = new Date();
        const preset = btn.dataset.datePreset;
        let start = new Date(now.getFullYear(), now.getMonth(), now.getDate());
        let end = new Date(start);
        if (preset === 'yesterday') {
          start.setDate(start.getDate() - 1);
          end = new Date(start);
        } else if (preset === '7d') {
          start.setDate(start.getDate() - 6);
        } else if (preset === 'month') {
          start = new Date(now.getFullYear(), now.getMonth(), 1);
        }
        fromInp.value = toISO(start);
        toInp.value = toISO(end);
        filterForm.submit();
      });
    });
  }

  $('#logs-print-btn')?.addEventListener('click', () => window.print());
})();
