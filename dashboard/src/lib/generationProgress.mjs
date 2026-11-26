// Older assignment rows use a UTC timestamp without a zone suffix.
export function generationDelayed(artifact, nowMs = Date.now()) {
  if (artifact?.status !== 'generating' || typeof artifact.created_at !== 'string') return false;
  const iso = artifact.created_at;
  const zone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso);
  const startMs = Date.parse(zone ? iso : iso + 'Z');
  return Number.isFinite(startMs) && nowMs - startMs >= 20 * 60_000;
}

export function previewToggleText(artifact, open) {
  if (artifact?.status !== 'complete') return open ? 'Hide status' : 'View status';
  const material = artifact.output_template_id === 'slide_deck' ? 'slides' : 'sheet';
  return (open ? 'Hide ' : 'View saved ') + material;
}
