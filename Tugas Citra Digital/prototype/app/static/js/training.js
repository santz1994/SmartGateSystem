/* Halaman Training YOLO (/training): ganti varian model deteksi aktif. */

(() => {
  const { $, postJSON, showToast } = window.SGS;

  const modelForm = $('#model-form');
  if (!modelForm) return;

  modelForm.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const picked = document.querySelector('input[name="yolo_variant"]:checked');
    if (!picked) return;
    const submitBtn = modelForm.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    try {
      const { ok, data } = await postJSON('/api/settings', { yolo_variant: picked.value });
      if (ok) {
        location.reload();
      } else {
        showToast(data.error || 'Gagal mengganti model', 'bad');
      }
    } catch (err) {
      showToast(`Gagal mengganti model: ${err.message}`, 'bad');
    } finally {
      if (submitBtn) submitBtn.disabled = false;
    }
  });
})();
