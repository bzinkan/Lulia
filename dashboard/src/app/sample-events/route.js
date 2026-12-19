import { sampleCounter } from '@/lib/sampleCounts.mjs';

// Best-effort, per-process counts in the dashboard's existing logs, with at
// most one aggregate entry per minute. Never log an individual request.
const samples = sampleCounter();
let flush;

export function POST(request) {
  if (samples.count(request) && !flush) {
    flush = setTimeout(() => {
      flush = null;
      console.info(JSON.stringify({ metric: 'lesson_samples', counts: samples.flush() }));
    }, 60_000);
    flush.unref?.();
  }
  return new Response(null, { status: 204 });
}
