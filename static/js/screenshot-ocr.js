const upload = document.querySelector('[data-screenshot-ocr]');

if (upload) {
  const form = upload.closest('form');
  const fileInput = upload.querySelector('input[type="file"]');
  const extract = upload.querySelector('button');
  const status = upload.querySelector('[role="status"]');
  const advert = form.elements.advert;
  const analyse = form.querySelector('[type="submit"]');
  const clear = form.querySelector('[data-clear]');
  const assetUrl = new URL(upload.dataset.screenshotOcr, window.location.href);
  const assetFolder = new URL('.', assetUrl);
  const imageTypes = new Set(['image/png', 'image/jpeg', 'image/webp']);
  const maxBytes = 8 * 1024 * 1024;
  let worker;
  let busy = false;

  async function loadWorker() {
    if (!window.Tesseract) {
      await new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = assetUrl.href;
        script.addEventListener('load', resolve, { once: true });
        script.addEventListener('error', reject, { once: true });
        document.head.append(script);
      });
    }

    return window.Tesseract.createWorker('eng', 1, {
      workerPath: new URL('worker.min.js', assetFolder).href,
      corePath: new URL('tesseract-core-lstm.wasm.js', assetFolder).href,
      langPath: assetFolder.href,
      workerBlobURL: false,
      cacheMethod: 'none',
      logger({status: stage, progress}) {
        if (stage === 'recognizing text') {
          status.textContent = `Reading screenshot… ${Math.round(progress * 100)}%`;
        }
      },
      errorHandler(error) {
        throw error;
      },
    });
  }

  async function imageCanvas(file) {
    const bitmap = await createImageBitmap(file);
    try {
      const scale = Math.min(1, 4200 / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const context = canvas.getContext('2d', { alpha: false });
      context.fillStyle = '#fff';
      context.fillRect(0, 0, canvas.width, canvas.height);
      context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      return canvas;
    } finally {
      bitmap.close();
    }
  }

  fileInput.addEventListener('change', () => {
    extract.disabled = fileInput.files.length === 0;
    status.textContent = '';
  });

  extract.addEventListener('click', async () => {
    if (busy) return;
    const file = fileInput.files[0];
    if (!file) return;
    if (!imageTypes.has(file.type) || file.size > maxBytes || file.size === 0) {
      status.textContent = 'Choose a PNG, JPG or WebP screenshot up to 8 MB.';
      return;
    }
    if (advert.value.trim() && !window.confirm('Replace the current advert text with text from this screenshot?')) return;

    busy = true;
    fileInput.disabled = extract.disabled = analyse.disabled = clear.disabled = advert.readOnly = true;
    status.textContent = 'Preparing screenshot…';
    let canvas;
    try {
      canvas = await imageCanvas(file);
      status.textContent = worker ? 'Reading screenshot…' : 'Loading the text reader…';
      worker ??= await loadWorker();
      const {data} = await worker.recognize(canvas);
      const text = data.text.trim();
      if (!text) {
        status.textContent = 'No text found. Try a sharper screenshot or paste the advert.';
        return;
      }
      advert.value = text.slice(0, advert.maxLength);
      advert.dispatchEvent(new Event('input', { bubbles: true }));
      status.textContent = text.length > advert.maxLength
        ? 'The screenshot exceeded 12,000 characters. Review the portion added before analysing.'
        : 'Text added. Review it for mistakes and remove personal details before analysing.';
    } catch {
      status.textContent = 'Could not read this screenshot. Try another image or paste the advert.';
      if (worker) {
        const failedWorker = worker;
        worker = undefined;
        await failedWorker.terminate().catch(() => {});
      }
    } finally {
      if (canvas) canvas.width = 0;
      busy = false;
      fileInput.disabled = extract.disabled = analyse.disabled = clear.disabled = advert.readOnly = false;
    }
  });

  form.addEventListener('submit', (event) => {
    if (busy) event.preventDefault();
  }, true);

  clear.addEventListener('click', () => {
    fileInput.value = '';
    extract.disabled = true;
    status.textContent = '';
  });

  upload.hidden = false;
}
