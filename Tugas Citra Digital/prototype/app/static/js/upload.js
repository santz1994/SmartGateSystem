/* Halaman Foto Manual (/upload). */

(() => {
  const { $, esc, csrfToken, renderResult } = window.SGS;

  const uploadForm = $('#upload-form');
  if (!uploadForm) return;

  uploadForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const files = $('#upload-files').files;
    if (!files.length) return;
    const submitBtn = uploadForm.querySelector('button[type="submit"]');
    const box = $('#upload-result');
    box.innerHTML = '<p class="muted">Memproses…</p>';
    if (submitBtn) submitBtn.disabled = true;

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
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });
})();
