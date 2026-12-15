// Inspect structure, never table values. Private pages are decided before looking at a selection.
export function detectContext(url, sensitive, restricted, clips, reading) {
  const on = host => url.hostname === host || url.hostname.endsWith('.' + host);
  const shown = el => el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })
    && !el.closest('[hidden],[inert],[aria-hidden="true"]');
  const all = selector => Array.from(document.querySelectorAll(selector)).slice(0, 100).filter(shown);
  const option = (kind, title, attribution = '', extra = {}) => ({ kind, title, attribution, blocks: [], ...extra });
  const pdf = option('pdf', 'Choose a PDF', '', { hint: 'Choose a file and pages in Lulia' });
  const lesson = option('lesson', 'Textbook lesson', '', { hint: 'Enter lesson details in Lulia' });
  const article = option('article', 'Use your own reading', '', { hint: 'Paste a passage in Lulia' });
  const passage = option('selection', 'Use your own passage', '', { hint: 'Paste a passage in Lulia' });
  const manual = [pdf, article, lesson, passage];
  if (url.protocol === 'chrome-extension:') return manual;
  if (url.protocol !== 'https:' || url.username || url.password || document.querySelector?.('input[type="password"]')) return [];
  if (!url.port && on('ixl.com')) {
    return /^\/analytics\/score-grid(?:\/|$)/.test(url.pathname)
      ? [option('report', 'IXL Score Grid', 'Review one skill in Lulia', { vendor: true })] : [];
  }
  if (!url.port && on('optionc.com')) {
    const fill = all('table#tblAssignmentGrades input.points').length;
    const table = all('table');
    const gradebook = table.length && (/^\/gradebook\/?$/i.test(url.pathname)
      || all('h1,h2,h3').some(el => /\bgrade\s*book\b|\bclass grades\b/i.test(el.innerText))
      || table.some(el => /grade.?book|class.?grades/i.test(el.id + ' ' + el.getAttribute('aria-label'))));
    return fill || gradebook ? [option('gradebook', fill ? 'Fill this assignment' : 'School gradebook',
      fill ? 'OptionC · Check empty cells before saving' : 'OptionC · Review in Lulia',
      { vendor: true, only: fill ? 'fill_grades' : 'import_grades' })] : [];
  }
  if (!url.port && /^(www\.)?hmhco\.com$/.test(url.hostname)) {
    const m = url.pathname === '/ui/' && url.hash.match(/^#\/allResources\/([\w-]{1,80})\/pCID\/([A-Fa-f0-9]{32})\/?$/);
    if (!m) return [];
    const heading = all('aside h2,[role="complementary"] h2').find(el => /^Lesson\s*\d+/i.test(el.innerText));
    const title = heading?.innerText.trim().replace(/\s+/g,' ').slice(0, 180);
    return [option('lesson', title && !/[<>@]|https?:|password|token=/i.test(title) ? title : 'Textbook lesson',
      'HMH Ed · Lesson details only', { ref: m[1] + '/' + m[2].toUpperCase() })];
  }
  // Treat a Name column on an otherwise unfamiliar table as ambiguous. These
  // checks examine only visible column headings, never the names in the rows.
  const headers = document.querySelectorAll('th:not([scope="row"]),[role="columnheader"]');
  const school = headers.length > 500 || Array.from(headers).some(el => shown(el)
    && /\b(student|learner|grade|points?|score|roster|smartscore|e-?mail|pupil|first name|last name|surname|full name|family name)s?\b|^names?$/i.test(el.innerText.trim()));
  const tables = all('table,[role="grid"],[role="table"]');
  if (tables.length && (school || sensitive || /(?:^|\/)(?:reports?|results?)(?:\/|$)/i.test(url.pathname))) {
    return [option('report', 'Student score report', 'Select the columns to review')];
  }
  if (document.contentType === 'application/pdf' || /\.pdf$/i.test(url.pathname) || all('embed[type="application/pdf"]').length) return manual;
  const video = clips.length ? [option('video', 'Video')] : [];
  if (school) return [];
  if (sensitive || restricted || on('youtube.com') || on('youtu.be')) return video;
  const { selection, article: story } = reading();
  const choices = [selection, ...video, story].filter(Boolean);
  if (choices.length) return [...choices, lesson, pdf];
  if (tables.length) return [option('report', 'Review a table', 'Choose the student and score columns')];
  if (all('main,article').length) return [article, passage, lesson, pdf];
  return [];
}
