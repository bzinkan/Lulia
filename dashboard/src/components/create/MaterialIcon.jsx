import GoogleIcon from '@/components/GoogleIcon';

const artwork = {
  worksheet: 'worksheet.svg',
  slides: 'chalkboard.svg',
  quiz_test: 'clipboard.png',
  more: 'materials.svg',
  warm_up: 'clock.png',
  exit_ticket: 'check.png',
  task_cards: 'postit.png',
  homework_packet: 'planner.png',
  study_guide: 'book.png',
  key_terms: 'key.svg',
  teacher_guide: 'lightbulb.png',
};

export default function MaterialIcon({ kind, size = 32 }) {
  if (kind === 'google_slides' || kind === 'google_form') return <GoogleIcon product={kind} size={size} />;
  return <img src={`/icons/${artwork[kind] || artwork.more}`} width={size} height={size} alt="" />;
}
