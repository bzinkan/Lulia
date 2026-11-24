const OCR_HOME = '/report-ocr';
const MAX_READ_DIMENSION = 1920;
const SAMPLE_WIDTH = 64;
const SAMPLE_HEIGHT = 40;
const WORKER_TIMEOUT = 25_000;
const READER_ERROR = 'The local report reader could not finish.';
const READER_CLOSED = 'The local report reader is closed.';

export function tsvTokens(tsv) {
  return String(tsv ?? '').split(/\r?\n/).flatMap((row) => {
    const cells = row.split('\t');
    if (cells[0] !== '5' || cells.length < 12 || !cells[11]?.trim()) return [];
    const [x, y, width, height, confidence] = cells.slice(6, 11).map(Number);
    if (![x, y, width, height, confidence].every(Number.isFinite)) return [];
    return [{ text: cells[11].trim(), x, y, width, height, confidence }];
  });
}

export function captureSampler(video, sampler) {
  if (video.readyState < 2 || !video.videoWidth || !video.videoHeight) return null;
  sampler.width = SAMPLE_WIDTH;
  sampler.height = SAMPLE_HEIGHT;
  const ctx = sampler.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(video, 0, 0, SAMPLE_WIDTH, SAMPLE_HEIGHT);
  const px = ctx.getImageData(0, 0, SAMPLE_WIDTH, SAMPLE_HEIGHT).data;
  let hash = 2166136261;
  for (let index = 0; index < px.length; index += 4) {
    const gray = (px[index] + px[index + 1] + px[index + 2]) / 3;
    hash = Math.imul(hash ^ (Math.floor(gray / 24)), 16777619);
  }
  ctx.clearRect(0, 0, SAMPLE_WIDTH, SAMPLE_HEIGHT);
  return hash >>> 0;
}

// Own the worker from its first message so closing the panel can terminate
// Tesseract even during initialization. The bundled worker protocol is pinned.
export function createWorkerChannel(worker) {
  let sequence = 0;
  let pending = null;
  let closed = false;

  function takePending() {
    const job = pending;
    pending = null;
    if (job) clearTimeout(job.timer);
    return job;
  }

  function close(reason = READER_CLOSED) {
    if (closed) return;
    closed = true;
    takePending()?.reject(new Error(reason));
    worker.terminate();
  }

  worker.addEventListener('message', ({ data }) => {
    if (!pending || pending.jobId !== data?.jobId || data.status === 'progress') return;
    const job = takePending();
    if (data.status === 'resolve') job.resolve(data.data);
    else job.reject(new Error(READER_ERROR));
  });
  worker.addEventListener('error', () => close(READER_ERROR));

  function call(action, payload, transfer = []) {
    if (closed) return Promise.reject(new Error(READER_CLOSED));
    if (pending) return Promise.reject(new Error(READER_ERROR));
    return new Promise((resolve, reject) => {
      const jobId = String(++sequence);
      pending = { jobId, resolve, reject, timer: setTimeout(() => close(READER_ERROR), WORKER_TIMEOUT) };
      try {
        worker.postMessage({ workerId: 'lulia-report-ocr', jobId, action, payload }, transfer);
      } catch {
        close(READER_ERROR);
      }
    });
  }

  return { call, close };
}

export function createReportOcr() {
  const root = new URL(OCR_HOME + '/', window.location.origin).href;
  const reader = createWorkerChannel(new Worker(root + 'worker.min.js'));
  const ready = (async () => {
    await reader.call('load', { options: { lstmOnly: true, corePath: root, logging: false } });
    await reader.call('loadLanguage', {
      langs: ['eng'],
      options: { langPath: root, cacheMethod: 'none', gzip: true, lstmOnly: true },
    });
    await reader.call('initialize', { langs: ['eng'], oem: 1, config: {} });
    await reader.call('setParameters', { params: { tessedit_pageseg_mode: '11', preserve_interword_spaces: '1' } });
  })();
  const canvas = document.createElement('canvas');
  return {
    ready,
    async read(video) {
      await ready;
      if (!video.videoWidth || !video.videoHeight) return [];
      const scale = Math.min(1, MAX_READ_DIMENSION / Math.max(video.videoWidth, video.videoHeight));
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      const context = canvas.getContext('2d');
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise((resolve) => canvas.toBlob(resolve));
      canvas.width = 0;
      canvas.height = 0;
      if (!blob) return [];
      const buffer = await blob.arrayBuffer();
      const result = await reader.call('recognize', {
        image: new Uint8Array(buffer), options: {}, output: { text: false, tsv: true },
      }, [buffer]);
      return tsvTokens(result.tsv);
    },
    dispose() {
      canvas.width = 0;
      canvas.height = 0;
      reader.close();
    },
  };
}
