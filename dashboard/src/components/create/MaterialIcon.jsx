// Google Workspace product art is served locally, unchanged from Google's editor icons.
// https://www.gstatic.com/images/branding/productlogos/{slides,forms}_2026/v2/web/192px.svg
const artwork = {
  worksheet: 'worksheet.svg',
  google_slides: 'google-slides.svg',
  google_form: 'google-forms.svg',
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
  return <img src={`/icons/${artwork[kind] || artwork.more}`} width={size} height={size} alt="" />;
}
