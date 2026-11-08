import { redirect } from 'next/navigation';

// Print & Go was the single-shot generator. The Create page (chat-first
// Phase 2) replaced it as the front door: same topic in, but ready-made
// sheets first, a conversation to refine, and the sheet on screen.
export default function PrintGoRedirect() {
  redirect('/create');
}
