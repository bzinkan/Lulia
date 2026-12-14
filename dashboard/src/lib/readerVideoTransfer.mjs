// Shared by Create and the packaged MV3 worker. Keep the handoff independent of grades.
export const READER_VIDEO_FORMATS = ['worksheet', 'slide_deck', 'quiz_test'];
export const READER_VIDEO_CLAIM = 'claim-reader-video';
const ticket = /^#reader-video=([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/i;

export function readerVideoToken(hash) {
  return typeof hash === 'string' ? ticket.exec(hash)?.[1] ?? null : null;
}

function label(value, limit) {
  if (typeof value !== 'string' || value.length > limit || /[\p{Cc}\p{Cf}<>@]|:\/\/|\bwww\.|\b(?:password|token|auth|key|signature)=/iu.test(value)) return null;
  return value.trim().replace(/\s+/gu, ' ') || null;
}

export function cleanReaderVideo(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  const { kind, format, videoId, nasaId } = value;
  const title = label(value.title, 180);
  const publisher = label(value.publisher, 80);
  const untitled = kind === 'lookup' && value.title === '';
  if ((!title && !untitled) || !publisher || !READER_VIDEO_FORMATS.includes(format)) return null;
  // Rebuild from allowed fields only. Never forward a page URL, DOM, captions or player parameters.
  const selection = { kind, format, title: title || '', publisher };
  if (kind === 'youtube' && typeof videoId === 'string' && /^[\w-]{11}$/.test(videoId)) return { ...selection, videoId };
  if (kind === 'nasa' && typeof nasaId === 'string' && /^[1-9]\d{3,5}$/.test(nasaId)) return { ...selection, nasaId };
  return kind === 'lookup' || kind === 'topic' ? selection : null;
}
