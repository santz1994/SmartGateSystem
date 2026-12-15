/* Halaman Foto Manual (/upload): drag-and-drop dropzone, preview thumbnail, & evaluasi API. */

(() => {
  const { $, esc, csrfToken, renderResult, showToast } = window.SGS;

  const uploadForm = $('#upload-form');
  if (!uploadForm) return;

  const MAX_FILES = 6;
  const MAX_BYTES = 16 * 1024 * 1024;
  const fileInput = $('#upload-files');
  const dropzone = $('#upload-dropzone');
  const previewStrip = $('#upload-preview-strip');
  let previewUrls = [];

  function revokePreviews() {
    previewUrls.forEach((u) => URL.revokeObjectURL(u));
    previewUrls = [];
  }

  window.addEventListener('pagehide', revokePreviews);

  function validateFiles(files) {
    if (!files || !files.length) return false;
    if (files.length > MAX_FILES) {
      showToast(`Maksimal ${MAX_FILES} berkas per unggahan.`, 'warn');
      return false;
    }
    for (const file of files) {
      if (file.size > MAX_BYTES) {
        showToast(`Berkas "${file.name}" melebihi batas 16 MB.`, 'warn');
        return false;
      }
    }
    return true;
  }

  function renderPreviews(files) {
    revokePreviews();
    if (!previewStrip) return;
    if (!files || !files.length) {
      previewStrip.textContent = '';
      previewStrip.classList.add('is-hidden');
      return;
    }
    previewStrip.textContent = '';
    Array.from(files).slice(0, 6).forEach((file) => {
      const item = document.createElement('div');
      item.className = 'upload-preview-item';
      const url = URL.createObjectURL(file);
      previewUrls.push(url);
      const img = document.createElement('img');
      img.src = url;
      img.alt = file.name;
      const meta = document.createElement('span');
      const kb = Math.max(1, Math.round(file.size / 1024));
      meta.textContent = `${file.name} (${kb} KB)`;
      item.append(img, meta);
      previewStrip.append(item);
    });
    previewStrip.classList.remove('is-hidden');
  }

  fileInput?.addEventListener('change', () => renderPreviews(fileInput.files));

  if (dropzone && fileInput) {
    ['dragenter', 'dragover'].forEach((evt) => {
      dropzone.addEventListener(evt, (ev) => {
        ev.preventDefault();
        dropzone.classList.add('is-dragover');
      });
    });
    ['dragleave', 'drop'].forEach((evt) => {
      dropzone.addEventListener(evt, (ev) => {
        ev.preventDefault();
        dropzone.classList.remove('is-dragover');
      });
    });
    dropzone.addEventListener('drop', (ev) => {
      const dropped = ev.dataTransfer?.files;
      if (!dropped || !dropped.length) return;
      try {
        const dt = new DataTransfer();
        Array.from(dropped).forEach((f) => dt.items.add(f));
        fileInput.files = dt.files;
      } catch { /* fallback browser tanpa DataTransfer */ }
      renderPreviews(fileInput.files);
    });
  }

  uploadForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    const files = fileInput?.files;
    if (!validateFiles(files)) return;
    const submitBtn = uploadForm.querySelector('button[type="submit"]');
    const box = $('#upload-result');
    box.innerHTML = '<p class="muted">Memproses citra…</p>';
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.classList.add('is-loading');
    }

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
      box.innerHTML = res.ok ? renderResult(data) : `<p class="form-alert form-alert--danger">${esc(data.error)}</p>`;
    } catch (err) {
      box.innerHTML = `<p class="form-alert form-alert--danger">Gagal: ${esc(err.message)}</p>`;
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.classList.remove('is-loading');
      }
    }
  });
})();
