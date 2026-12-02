import { isSlides } from './materialView.mjs';

// Older assignment rows use a UTC timestamp without a zone suffix.
export function generationDelayed(artifact, nowMs = Date.now()) {
  if (artifact?.status !== 'generating') return false;
  const iso = artifact.generation_started_at || artifact.created_at;
  if (typeof iso !== 'string') return false;
  const zone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(iso);
  const startMs = Date.parse(zone ? iso : iso + 'Z');
  return Number.isFinite(startMs) && nowMs - startMs >= 5 * 60_000;
}

export function previewToggleText(artifact, open) {
  if (artifact?.status !== 'complete') return open ? 'Hide status' : 'View status';
  const material = isSlides(artifact) ? 'slides' : 'sheet';
  return (open ? 'Hide ' : 'View saved ') + material;
}

const legacyEstimate = ' About a minute; it will show up on the right.';

export function generationMessage(message) {
  const text = message.text;
  if (message.role === 'lulia' && message.kind === 'make' && message.artifact_id && text?.endsWith(legacyEstimate)) {
    return text.slice(0, -legacyEstimate.length).replace(/^Making /, 'Requested ');
  }
  return text;
}

export function generationReadFailure(error, assignmentId, generating) {
  const status = error?.status;
  const accessMessages = {
    401: 'Sign in to Lulia to open this material.',
    403: 'This account no longer has access to this material.',
    404: 'Lulia could not find this material.',
    410: 'This material has been removed.',
  };
  if (accessMessages[status]) {
    return {
      unavailable: { assignment_id: assignmentId, status: 'unavailable', error: accessMessages[status] },
      retryAfterMs: null,
    };
  }
  const transient = !status || status === 408 || status === 429 || (status >= 500 && status <= 599);
  return { unavailable: null, retryAfterMs: generating && transient ? 30_000 : null };
}
