// A sample is scoped to one mounted class (or the unfiled view). Never cache across scopes.
const BATCH = 12;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const isText = (value, limit) => typeof value === 'string' && value.length <= limit && !/[<>]/.test(value);

export function previewCandidate(item) {
  return item.type === 'assignment' && ['slides', 'print'].includes(item.category)
    && item.status === 'complete' && item.preview_candidate === true && UUID.test(item.id)
    && Number.isSafeInteger(item.version) && item.version > 0;
}

export function checkedSample(row, version) {
  if (!version || row?.version !== version || !isText(row.prompt, 420) || !row.prompt.trim()) return null;
  const sample = { prompt: row.prompt, version };
  if (row.bullets !== undefined) {
    if (row.prompt.length > 120 || !Array.isArray(row.bullets) || row.bullets.length < 2 || row.bullets.length > 4
      || !row.bullets.every(line => isText(line, 180) && line.trim())) return null;
    sample.bullets = row.bullets;
  }
  if (row.png !== undefined) {
    // Never load a URL supplied by a record. The only picture transport is a bounded inline PNG.
    if (row.table !== undefined || typeof row.png !== 'string' || row.png.length > 86000
      || !/^iVBORw0KGgo[A-Za-z0-9+/]+={0,2}$/.test(row.png) || !isText(row.alt, 900) || !row.alt.trim()) return null;
    return { ...sample, image: 'data:image/png;base64,' + row.png, alt: row.alt };
  }
  if (row.table !== undefined) {
    if (!Array.isArray(row.table) || row.table.length < 2 || row.table.length > 7
      || !row.table.every(cells => Array.isArray(cells) && cells.length >= 1 && cells.length <= 4
        && cells.length === row.table[0].length && cells.every(cell => isText(cell, 36)))) return null;
    return { ...sample, table: row.table };
  }
  return sample;
}

/** Batch visible candidates, one request at a time. Scrolling past a queued card cancels its read. */
export function watchSamples(root, classId, request, publish, Observer = globalThis.IntersectionObserver) {
  if (!root || !Observer) return;
  const nodes = root.querySelectorAll('[data-sample-id]');
  if (!nodes.length) return;
  const controller = new AbortController();
  const { signal } = controller;
  const waiting = new Set();
  const requested = new Set();
  let busy = false;
  async function load() {
    if (busy || signal.aborted || !waiting.size) return;
    busy = true;
    try {
      while (waiting.size && !signal.aborted) {
        const versions = new Map();
        const params = new URLSearchParams(classId ? { class_id: classId } : {});
        for (const node of waiting) {
          const { sampleId: id, sampleVersion } = node.dataset;
          waiting.delete(node);
          observer.unobserve(node);
          requested.add(node);
          versions.set(id, Number(sampleVersion));
          params.append('ids', id);
          if (versions.size === BATCH) break;
        }
        try {
          const data = await request('/api/v1/library/work/previews?' + params, { signal, cache: 'no-store' });
          if (signal.aborted) return;
          // Remember unsupported items as icons until this class view unmounts.
          const next = Object.fromEntries([...versions.keys()].map(id => [id, null]));
          for (const row of data.items) {
            if (versions.has(row?.id)) next[row.id] = checkedSample(row, versions.get(row.id));
          }
          publish(next);
        } catch { /* Keep type icons. Preview availability never blocks Open or changes the list. */ }
      }
    } finally {
      busy = false;
    }
  }
  const observer = new Observer(entries => {
    for (const { target, isIntersecting } of entries) {
      if (isIntersecting && !requested.has(target)) waiting.add(target);
      else waiting.delete(target);
    }
    void load();
  });
  for (const node of nodes) observer.observe(node);
  return () => { controller.abort(); observer.disconnect(); };
}
