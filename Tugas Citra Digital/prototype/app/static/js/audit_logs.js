/* Halaman Audit Logs Operator (/audit-logs, khusus admin). */

(() => {
  const { $, esc } = window.SGS;

  const auditPage = $('#audit-logs-page');
  if (!auditPage) return;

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
})();
