import { formats, lessons } from './lessonSamples.mjs';

const allowed = new Set(['visit', 'register_click', 'register_view', 'onboarding', 'tiktok_visit', 'tiktok_signup']);
for (const { id } of lessons) {
  for (const [format] of formats) {
    allowed.add(`preview.${id}.${format}`);
    allowed.add(`enlarge.${id}.${format}`);
  }
}

// Accept a fixed vocabulary and never read a request body or log user input.
// Bound work even if an automated client replays valid events.
export function sampleCounter() {
  let counts = {};
  let total = 0;
  return {
    count(request) {
      const event = request.headers.get('x-lulia-sample');
      // Next's Node adapter supplies a stream even for a zero-byte POST.
      // Require explicit zero length for streams and never consume a body.
      const length = request.headers.get('content-length');
      if (total >= 1200 || request.headers.get('sec-fetch-site') !== 'same-origin'
          || request.headers.get('dnt') === '1' || request.headers.get('sec-gpc') === '1'
          || !allowed.has(event) || request.headers.has('transfer-encoding')
          || (length === null ? request.body !== null : length !== '0')) return false;
      counts[event] = (counts[event] || 0) + 1;
      total++;
      return true;
    },
    flush() {
      const completed = counts;
      total = 0;
      counts = {};
      return completed;
    },
  };
}
