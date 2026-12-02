// What a teacher is told when something fails (Phase 141). apiFetch throws `API <status>: <body>`, and code that needs the
// status still reads that. A page never shows it: it shows what plainError returns. Words the server wrote for a teacher
// are passed on; a server fault, a page of HTML, a list of field errors or a browser's own error becomes the fallback.

export const TRY_AGAIN = "Lulia couldn't do that. Try again in a moment.";
export const OFFLINE = "Lulia couldn't reach the server. Check your connection and try again.";

const SERVER_TEXT = /^API \d+:|^Upload \d+:/;
const NO_CONNECTION = /^(failed to fetch|networkerror|load failed|network request failed)/i;
// What a web framework answers when nobody wrote a sentence: true, and no use to a teacher.
const FRAMEWORK = /^(not found|method not allowed|internal server error|bad request|forbidden|unauthorized|not authenticated|unprocessable entity|bad gateway|service unavailable|gateway time-?out)\.?$/i;

function sentence(value) {
  if (typeof value !== 'string') return '';
  const text = value.trim();
  if (text.length < 3 || text.length > 400) return '';
  if (/[{}<>]|Traceback|\bat \w+ \(/.test(text) || FRAMEWORK.test(text)) return '';
  return text;
}

function said(body) {
  if (!body || typeof body !== 'object') return '';
  for (const key of ['detail', 'error', 'message']) {
    const value = body[key];
    const words = sentence(value) || (value && typeof value === 'object' && !Array.isArray(value)
      ? sentence(value.message) || sentence(value.error) : '');
    if (words) return words;
  }
  return '';
}

/** A sentence for the teacher: the server's own words when it wrote some, else `fallback`. */
export function plainError(error, fallback = TRY_AGAIN) {
  const text = String(error?.message ?? error ?? '').trim();
  if (!text) return fallback;
  if (NO_CONNECTION.test(text)) return OFFLINE;
  const match = text.match(/^(?:API|Upload) (\d+): ?([\s\S]*)$/);
  if (!match) {
    // An error the browser made (a mistake in the page, a reply that was not JSON) is not for the teacher either.
    const fromBrowser = error instanceof TypeError || error instanceof SyntaxError || error instanceof ReferenceError
      || error instanceof RangeError || error?.name === 'AbortError';
    return fromBrowser ? fallback : sentence(text) || fallback;
  }
  if (Number(match[1]) >= 500) return fallback;
  try {
    return said(JSON.parse(match[2])) || fallback;
  } catch {
    return fallback;
  }
}

/** Whether a message is the raw text apiFetch throws, which no page should print. */
export function isServerText(text) {
  return SERVER_TEXT.test(String(text || ''));
}
