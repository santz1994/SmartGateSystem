/* Halaman Training YOLO (/training): ganti varian model deteksi aktif dengan konfirmasi modal. */

(() => {
  const { $, postJSON, showToast, showConfirm } = window.SGS;

  const modelForm = $('#model-form');
  if (!modelForm) return;

  modelForm.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const picked = document.querySelector('input[name="yolo_variant"]:checked');
    if (!picked) return;

    const accepted = await showConfirm(
      `Aktifkan model deteksi "${picked.value}" untuk seluruh kamera produksi? Bobot akan dimuat ulang segera.`,
      {
        title: 'Konfirmasi Ganti Model YOLO',
        okLabel: 'Ya, Aktifkan Model',
        variant: 'primary',
      }
    );
    if (!accepted) return;

    const submitBtn = modelForm.querySelector('button[type="submit"]');
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.classList.add('is-loading');
    }
    try {
      const { ok, data } = await postJSON('/api/settings', { yolo_variant: picked.value });
      if (ok) {
        showToast(`Model aktif diperbarui ke ${picked.value}.`, 'ok');
        setTimeout(() => location.reload(), 450);
      } else {
        showToast(data.error || 'Gagal mengganti model', 'bad');
      }
    } catch (err) {
      showToast(`Gagal mengganti model: ${err.message}`, 'bad');
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.classList.remove('is-loading');
      }
    }
  });
})();
