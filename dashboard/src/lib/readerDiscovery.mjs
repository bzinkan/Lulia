// Build-time rollout switch. The authenticated guide remains reachable by link.
export const readerMenuItems = process.env.NEXT_PUBLIC_READER_MENU === 'on'
  ? [{ label: 'Chrome Extension', href: '/chrome-extension', reader: true }]
  : [];

export function demoAvailability(config, videoEnabled) {
  if (!config) return {};
  const scores = ['pilot', 'public'].includes(config.reader_score_table_mode);
  const reading = config.reader_sources_mode === 'public';
  const note = feature => feature + ' is currently unavailable here. You can still practice below.';
  return {
    video: !videoEnabled && note('Video creation'),
    reading: !reading && note('Creating from a reading'),
    lesson: !reading && note('Creating from a lesson'),
    scores: !scores && note('Score report import'),
    reteach: !(scores && config.reader_grade_support) && note('Score support'),
    optionc: !config.reader_grade_fill && note('Filling OptionC grades'),
  };
}
