// Classify locally before considering a selection or article. Only inspect a possible
// score when headings alone cannot distinguish a subject from a roster field.
export function detectContext(url, sensitive, restricted, clips, reading, videoFirst = false) {
  const on = host => url.hostname === host || url.hostname.endsWith('.' + host);
  const shown = el => el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })
    && !el.closest('[hidden],[inert],[aria-hidden="true"]');
  const all = selector => Array.from(document.querySelectorAll(selector)).slice(0, 100).filter(shown);
  const option = (kind, title, attribution = '', extra = {}) => ({ kind, title, attribution, blocks: [], ...extra });
  const pdf = option('pdf', 'Choose a PDF', '', { hint: 'Choose a file and pages in Lulia' });
  const lesson = option('lesson', 'Textbook lesson', '', { hint: 'Enter lesson details in Lulia' });
  const article = option('article', 'Use your own reading', '', { hint: 'Paste a passage in Lulia' });
  const passage = option('selection', 'Use your own passage', '', { hint: 'Paste a passage in Lulia' });
  // Every click gets a panel. These choices need nothing from the page.
  const own = [article, pdf, lesson];
  const start = hint => [option('start', 'What would you like to use?', '', { hint }), ...own];
  if (url.protocol === 'chrome-extension:') {
    if (url.hash === '#pdf') return [pdf, article, lesson, passage];
    return start(url.hash === '#blocked' ? 'Chrome kept Reader off that page.' : 'Lulia reads nothing until you choose.');
  }
  // Many public pages carry a sign-in box they never show. Only one the teacher can see makes this a sign-in page.
  if (url.protocol !== 'https:' || url.username || url.password || all('input[type="password"]').length) {
    return start('This page stays private. Nothing on it goes to Lulia.');
  }
  const guide = (title, attribution, help, extras = {}) => [option('guide', title, attribution, { help, ...extras })];
  if (on('ixl.com')) {
    if (!url.port && /^\/analytics\/score-grid(?:\/|$)/.test(url.pathname)) {
      return [option('report', 'IXL Score Grid', 'Choose a skill in Lulia', { vendor: true })];
    }
    return guide('Open the Score Grid', 'IXL · Analytics',
      'Choose Analytics, then Score Grid. Open the class you want and click Reader again.');
  }
  if (on('optionc.com')) {
    const link = all('a[href]').find(a => a.href === url.origin + '/gradebook');
    const gradebook = !url.port && (link || url.hostname === 'nextgensms.optionc.com') ? url.origin + '/gradebook' : '';
    if (/^\/view-myclass\/?$/i.test(url.pathname)) {
      return guide('My Classes', 'OptionC · Class list',
        'Open Gradebook to see scores. Choose All Assignments and your class, click Go, then click Reader again.', { gradebook });
    }
    if (!url.port && all('table#tblAssignmentGrades input.points').length) {
      return [option('gradebook', 'Fill this assignment', 'From Lulia to OptionC',
        { vendor: true, only: 'fill_grades', gradebook })];
    }
    if (/^\/assignment-grades\/?$/i.test(url.pathname)) {
      return guide('Assignment grades', 'OptionC', 'Open an assignment with editable points to fill scores from Lulia. To bring scores into Lulia, open Gradebook.', { gradebook });
    }
    const overview = /^\/gradebook\/?$/i.test(url.pathname);
    const tables = all('table');
    const heading = all('h1,h2,h3').find(el => /\bgrade\s*book\b|\bclass grades\b/i.test(el.innerText));
    const marked = table => /grade.?book|class.?grades/i.test(table.id + ' ' + table.getAttribute('aria-label'));
    if (!url.port && (overview || heading || tables.some(marked))) {
      // Identify the fixed assignment headings and the separate scrolling roster
      // by their structure. Leave cell values and alignment to the import adapter.
      const candidates = [];
      for (const [i, table] of tables.entries()) {
        const rows = Array.from(table.rows || []).filter(shown);
        const at = rows.slice(0, 8).findIndex(row => {
          const cells = row.cells;
          return (overview && cells.length >= 3 && /^c\s*\*$/i.test(cells[1].innerText.trim()))
            || ((heading || marked(table)) && Array.from(cells).some(cell =>
              /^(?:student(?:s| names?)?|name|last name,\s*first name)$/i.test(cell.innerText.trim())));
        });
        if (at < 0) continue;
        const heads = Array.from(rows[at].cells);
        const summary = /^c\s*\*$/i.test(heads[1]?.innerText.trim());
        const after = rows.slice(at + 1);
        if (summary) {
          const points = after.slice(0, 6).find(row => /^total points\s*:?$/i.test(row.cells[0]?.innerText.trim()));
          if (!points) continue;
          const body = after.slice(after.indexOf(points) + 1);
          const hasRows = body.some(row => row.cells.length === heads.length &&
            !/^(?:average|category|due date)\s*:?$/i.test(row.cells[0].innerText.trim()));
          const split = Array.from(tables[i + 1]?.rows || []).some(row => shown(row) && row.cells.length === heads.length);
          if (!hasRows && !split) continue;
        } else if (!after.length) continue;
        const titles = heads.slice(summary ? 2 : 1).filter(shown).map(cell => cell.innerText.trim()).filter(Boolean);
        if (titles.length) candidates.push({ titles, summary });
      }
      if (candidates.length === 1) {
        const { titles, summary } = candidates[0];
        const label = optioncClassLabel();
        const count = summary ? ' · ' + titles.length + (titles.length === 1 ? ' assignment' : ' assignments') : '';
        return [option('gradebook', label || 'Class gradebook', 'OptionC' + count,
          { vendor: true, only: 'import_grades', titles })];
      }
      return guide('Class gradebook', 'OptionC · Waiting for grades',
        'Choose All Assignments and one class, then click Go. Leave Reader open while the grades load.',
        { watch: true });
    }
    return guide('Find your grades', 'OptionC',
      'Open Gradebook to bring scores into Lulia. To fill scores from Lulia, open an assignment’s grades.', { gradebook });
  }
  if (on('hmhco.com')) {
    const ed = !url.port && /^(www\.)?hmhco\.com$/.test(url.hostname);
    const m = ed && url.pathname === '/ui/' && url.hash.match(/^#\/allResources\/([\w-]{1,80})\/pCID\/([A-Fa-f0-9]{32})\/?$/);
    if (!m) {
      const book = ed && /^\/content\/.+?\/epub\/[A-Za-z0-9_.-]+\/?$/.test(url.pathname);
      if (book || (ed && /^\/ui(?:\/|$)/.test(url.pathname) && (!url.hash || /^#\/(?:home|discover|allResources)(?:\/|$)/.test(url.hash)))) {
        return [option('hmh', book ? 'Student eBook' : 'Program lessons',
          book ? 'HMH · Read page references' : 'HMH Ed · Table of contents', { vendor: true, book })];
      }
      return guide('Open your materials', 'HMH Ed', 'Open a program’s contents, a lesson or the Student eBook. Then click Reader again.');
    }
    const heading = all('aside h2,[role="complementary"] h2').find(el => /^Lesson\s*\d+/i.test(el.innerText));
    const title = heading?.innerText.trim().replace(/\s+/g,' ').slice(0, 180);
    return [option('lesson', title && !/[<>@]|https?:|password|token=/i.test(title) ? title : 'Textbook lesson',
      'HMH Ed · Lesson details only', { ref: m[1] + '/' + m[2].toUpperCase() })];
  }
  // A private-looking page is enough to block reading and video capture.
  // Offering score actions needs stronger evidence from the SAME visible report.
  const headers = document.querySelectorAll('th:not([scope="row"]),[role="columnheader"]');
  const tables = all('table,[role="grid"],[role="table"]');
  const school = headers.length > 500 || Array.from(headers).some(el => shown(el)
    && /\b(student|learner|participant|grade|points?|score|roster|smartscore|e-?mail|pupil|first name|last name|surname|full name|family name)s?\b|^names?$/i.test(el.innerText.trim()));
  const resultsPage = /(?:^|\/)(?:reports?|results?|grades?|gradebook)(?:\/|$)/i.test(url.pathname);
  // An ambiguous field with hidden descendants is not enough to offer a
  // transfer. The score preview separately extracts only visible text.
  const sample = cell => cell && shown(cell) && !Array.from(cell.querySelectorAll('*')).some(el => !shown(el))
    ? cell.innerText.trim() : '';
  const report = tables.some(table => {
    const rows = Array.from(table.querySelectorAll('tr,[role="row"]'))
      .filter(row => row.closest('table,[role="grid"],[role="table"]') === table && shown(row)).slice(0, 7);
    if (rows.length < 2) return false;
    const cells = row => Array.from(row.cells || row.querySelectorAll('td,th,[role="columnheader"],[role="cell"],[role="gridcell"],[role="rowheader"]'));
    const labels = cells(rows[0]).map(cell =>
      (cell.tagName === 'TH' && cell.getAttribute('scope') !== 'row' || cell.getAttribute('role') === 'columnheader')
        && shown(cell) ? cell.innerText.trim().replace(/\s+/g, ' ') : '');
    if (!labels.length || labels.length > 80) return false;
    const { likelyReport, possibleScores } = recognizeScores({ headers: labels, indexes: labels.map((_, i) => i) });
    if (likelyReport) return true;
    if (!possibleScores.length) return false;
    // A heading like "Fractions" needs a formatted score, or a number on a
    // results page. Never sample the student column, notes or contact fields.
    const results = resultsPage || /\b(?:scores?|grades?|results?|quiz|assessment)\b/i.test(sample(table.caption));
    return rows.slice(1).some(row => {
      const values = cells(row);
      return values.length === labels.length && possibleScores.some(i => {
        const value = sample(values[i]);
        return /^\d+(?:\.\d+)?\s*(?:%|(?:\/|out of)\s*\d+(?:\.\d+)?|pts?|points?)$/i.test(value)
          || (results && /^\d+(?:\.\d+)?$/.test(value));
      });
    });
  });
  if (report) return [option('report', 'Student scores', 'Check one assignment before sharing')];
  if (school || (tables.length && (sensitive || resultsPage))) {
    return [...guide('Open a score report', 'No clear student scores here',
      'Open an assignment or results page showing student names and scores, then click Reader again. You can also import an exported file.', { file: true }), ...own];
  }
  if (document.contentType === 'application/pdf' || /\.pdf$/i.test(url.pathname) || all('embed[type="application/pdf"]').length) return [pdf, article, lesson, passage];
  const video = clips.length ? [option('video', 'Video')] : [];
  if (video.length && (sensitive || restricted || on('youtube.com') || on('youtu.be'))) return video;
  if (on('docs.google.com') || on('drive.google.com')) {
    return start('Reader can’t open Google files yet. Paste the text or save it as a PDF.');
  }
  if (sensitive) return start('This page stays private. Nothing on it goes to Lulia.');
  if (on('youtube.com') || on('youtu.be')) return start('Open one video and click Reader again, or start here.');
  if (restricted) return start('Reader can’t use this site’s text. Start with your own.');
  const { selection, article: story } = reading();
  // A page that is mostly a reading opens as one, even with a clip in it. A video's own page stays a video.
  const long = !videoFirst && story?.blocks.reduce((size, block) => size + block.text.length, 0) >= 1500;
  const choices = (long ? [selection, story, ...video] : [selection, ...video, story]).filter(Boolean);
  if (choices.length) return [...choices, lesson, pdf];
  return start('No reading found. Highlight the text you want and click Reader again, or start here.');
}
