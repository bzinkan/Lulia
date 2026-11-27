// Where Lulia may read the real page (names, headings and text) instead of the
// caption-only view. It is for public teaching sites. Sites that exist to hold
// student records never get it, whatever page is open; src/lms_agents/config/
// student_data_hosts.json is the server's copy and a test keeps the two equal.
export const STUDENT_DATA_HOSTS = [
  'google.com', 'instructure.com', 'schoology.com', 'powerschool.com', 'infinitecampus.org', 'infinitecampus.com',
  'clever.com', 'classlink.com', 'seesaw.me', 'blackboard.com', 'brightspace.com', 'd2l.com', 'moodlecloud.com',
  'skyward.com', 'aeries.net', 'aeries.com', 'illuminateed.com', 'renaissance.com', 'renlearn.com', 'nwea.org',
  'i-ready.com', 'curriculumassociates.com', 'mylexia.com', 'lexialearning.com', 'dreambox.com', 'prodigygame.com',
  'edpuzzle.com', 'nearpod.com', 'peardeck.com', 'kahoot.it', 'kahoot.com', 'quizizz.com', 'wayground.com',
  'formative.com', 'goformative.com', 'remind.com', 'parentsquare.com', 'talkingpts.org', 'bloomz.com', 'classtag.com',
  'microsoft.com', 'office.com', 'office365.com', 'sharepoint.com', 'live.com', 'outlook.com', 'gradelink.com',
  'jupitered.com', 'teacherease.com', 'edupoint.com', 'focusschoolsoftware.com', 'tylertech.com', 'gradecam.com',
  'turnitin.com', 'flip.com', 'padlet.com', 'zoom.us',
];

// Sites that have asked not to be worked this way. Add a domain here (and to the server's
// open_view_off_hosts.json) and Lulia goes back to its caption-only view and policy check there.
export const STAY_OFF_HOSTS = [];
export const CLOSED_HOSTS = [...STUDENT_DATA_HOSTS, ...STAY_OFF_HOSTS];

// The sites with their own Lulia workflow keep it; the general agent never reads them.
const DEDICATED = /(?:^|\.)(?:ixl\.(?:com|ca|co\.uk|com\.au|co\.nz|ie)|quill\.org|classdojo\.com|optionc\.com|youtube\.com|youtube-nocookie\.com|youtu\.be|lulialessonlab\.com)$/;

export function openViewHost(host) {
  const name = String(host ?? '').toLowerCase().replace(/\.$/, '');
  if (!name || DEDICATED.test(name)) return false;
  return !CLOSED_HOSTS.some((domain) => name === domain || name.endsWith('.' + domain));
}
