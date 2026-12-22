import { STATE_NAME } from './usStates.js';
import { C3_PDF, NGSS_PDF, referencePreview } from './referenceTopics.mjs';

// What a teacher is told about standards when they pick their state: at sign-up, in onboarding and in Settings.
//
// The note used to promise "<State> state standards" to every teacher, though Lulia holds only some states' lists.
// It now says one of three things, and never more than Lulia knows:
//   loaded === true   At least one list has standards. Individual classes may have gaps.
//   loaded === false  Lulia does not have them yet, and says what it uses meanwhile.
//   loaded === null   Lulia could not find out (still asking, or the request failed), so it promises neither.

/** Whether `code` is in the list `GET /standards/states` gave. `states` is null until that list is known. */
export function stateLoaded(states, code) {
  const wanted = String(code || '').trim().toUpperCase();
  if (!wanted || !Array.isArray(states)) return null;
  return states.some((row) => String(row?.state_code || '').toUpperCase() === wanted);
}

/** What Lulia uses for a state it does not have: true of every such state, so Settings says it too. */
export const MEANWHILE = 'math and English use Common Core, and science and social studies are made from your topic and grade';

const UPLOAD = ' You can also upload your own standards.';

/**
 * The note in three parts, so the page can set the middle one in bold: { before, strong, after }.
 * `name` is the state's full name ("Texas").
 */
export function standardsNote(name, loaded) {
  if (loaded === true) {
    return { before: 'Lulia has ', strong: `${name} state standards`, after: ` for some classes. Check Curriculum for your grade and subject.${UPLOAD}` };
  }
  if (loaded === false) {
    return { before: "Lulia doesn't have ", strong: `${name} standards`, after: ` yet. For now, ${MEANWHILE}.${UPLOAD}` };
  }
  return {
    before: 'Lulia uses ', strong: `${name} standards`,
    after: ` where it has them, and Common Core for math and English where it does not.${UPLOAD}`,
  };
}

/** Settings, after a teacher saves a state Lulia does not have. */
export function savedWithoutStandards(name) {
  return `Saved. Lulia doesn't have ${name} standards yet. For now, ${MEANWHILE}.`;
}

/** A state-wide catalog is separate from the edition used by a specific class. */
export function coverageLine(review) {
  const state = STATE_NAME[String(review?.key || review?.state_code || '').split('/')[0].toUpperCase()];
  const owner = state ? `${state}'s` : "your state's";
  switch (review?.status) {
    case 'verified': return `Verified against the ${review.edition} edition`;
    case 'spot_checked': return `Spot-checked against ${owner} published ${review.edition || review.publication?.edition || 'standards'}`;
    case 'unverified': return `Not yet checked against ${owner} published standards`;
    case 'national_fallback': return 'National standards used for this class';
    case 'custom': return 'Your uploaded standards';
    case 'ambiguous': return 'Some codes have conflicting editions or wording. Check the source before using them.';
    case 'mixed': return 'This selection uses more than one framework';
    case 'unavailable': return 'No standards selected for this class';
    default: return '';
  }
}

/** Keep the catalog's printed scope. A band is not an individual class grade. */
export function gradeScope(value) {
  const label = String(value ?? '').trim();
  if (!label) return 'Grade not listed';
  if (/^(?:grade\s+)?k(?:indergarten)?$/i.test(label)) return 'Kindergarten';
  const single = label.match(/^(?:grade\s+)?([1-9]|1[0-2])$/i);
  if (single) return 'Grade ' + single[1];
  const band = label.match(/^(?:grades?\s+)?(K|[1-9]|1[0-2])\s*(?:-|–|to)\s*([1-9]|1[0-2])$/i);
  if (band && (band[1].toUpperCase() === 'K' || Number(band[1]) < Number(band[2]))) {
    return 'Grades ' + band[1].toUpperCase() + '–' + band[2];
  }
  return label;
}

function sourceLink(value) {
  if (typeof value !== 'string' || !/^https:\/\/[^/\\\s]/i.test(value)) return '';
  try {
    const url = new URL(value);
    return url.username || url.password ? '' : url.href;
  } catch {
    return '';
  }
}

/** A state may provide a comparison document even if this class uses a national list. */
export function publicationDetails(review) {
  if (!['unverified', 'verified', 'spot_checked', 'ambiguous', 'national_fallback', 'unavailable'].includes(review?.status)) return null;
  const publication = review.publication;
  const agency = sourceLink(publication?.info_url);
  const source = sourceLink(publication?.source_url) || (['verified', 'spot_checked'].includes(review.status) ? sourceLink(review.source_url) : '');
  const transition = publication?.transition || '';
  if (!source && !agency && !transition) return null;
  const file = source && new URL(source).pathname.match(/\.(pdf|xlsx|docx|zip|csv)$/i);
  return {
    agency: agency === source ? '' : agency,
    source,
    fileType: file ? file[1].toUpperCase() : '',
    edition: publication?.edition || review.edition || '',
    referenceOnly: review.status === 'national_fallback' || review.status === 'unavailable',
    transition,
    guidance: transition ? sourceLink(publication.guidance_url) : '',
  };
}

/** Adoption notes are guidance only. They never establish a match to an imported edition. */
export function stateGuidance(review) {
  if (review?.publication || !['unverified', 'ambiguous', 'national_fallback', 'unavailable'].includes(review?.status)) return null;
  const hint = review.agency_note;
  const url = sourceLink(hint?.url);
  if (url && typeof hint.note === 'string' && hint.note.trim() && review.key?.split('/').length === 3) {
    const guide = { url, label: 'Open state guidance', note: hint.note };
    // A secondary page is always in the same PDF, including any edition query.
    const source = new URL(url);
    const page = source.hash.match(/^#page=([1-9]\d*)$/);
    if (['unverified', 'ambiguous'].includes(review.status) && page && /\.pdf$/i.test(source.pathname)) {
      guide.label = 'Open PDF page ' + page[1];
      const other = hint.compare_page;
      if (Number.isSafeInteger(other) && other > 0 && other !== Number(page[1])) {
        source.hash = 'page=' + other;
        guide.compareUrl = source.href;
        guide.compareLabel = 'Compare page ' + other;
      }
    }
    if (review.key === 'CA/9/Social Studies' && review.status === 'unavailable') {
      guide.localList = '/curriculum?tab=own';
      guide.localRequest = 'Could you share the approved local standards for [course name], our grade 9 social studies elective, for [school year]? Please include the codes, descriptions and edition or link.';
    }
    return guide;
  }
  const match = /^VA\/(K|[1-9]|1[0-2])\/(Math|Science)$/.exec(review.key || '');
  if (!match) return null;
  const secondary = Number(match[1]) >= 9;
  if (match[2] === 'Math') return {
    url: 'https://content.govdelivery.com/accounts/VADOE/bulletins/38f8954',
    label: 'Virginia math guidance',
    note: 'Compare the 2023 math standards with your district materials. Lulia has not verified the wording for this class.',
  };
  return {
    url: secondary ? 'https://content.govdelivery.com/accounts/VADOE/bulletins/3ff77b7'
      : 'https://www.doe.virginia.gov/teaching-learning-assessment/k-12-standards-instruction/science/standards-of-learning',
    label: secondary ? 'Virginia high school science update' : 'Virginia science standards',
    note: secondary
      ? 'Check which science course and edition your school uses. The 2025 expansion applies to specific courses.'
      : 'Use the corrected 2018 science standards to check your grade. Lulia has not verified the wording for this class.',
  };
}

function pageNote(note) {
  if (note?.kind === 'geometry') return 'Washington’s workbook and PDF use different geometry codes. Check page 59.';
  if (note?.kind === 'not_applicable') return 'Arizona marks this standard as inapplicable to literature.';
  if (note?.kind !== 'deferred' || !/^(?:[1-9]|1[0-2])$/.test(note.starts_in)) return '';
  return sourceLink(note.related)
    ? 'Arizona’s grade 3 documents differ. Confirm the grade before teaching.'
    : 'Arizona introduces this standard in grade ' + note.starts_in + '.';
}

export function reviewPages(review) {
  if (!['unverified', 'ambiguous'].includes(review?.status)) return [];
  return Object.entries(review.review_pages || {}).flatMap(([code, note]) => {
    const label = pageNote(note);
    const url = sourceLink(note?.url);
    if (!label || !url || !Number.isSafeInteger(note.page) || note.page < 1) return [];
    return [{ code, label, page: note.page, href: url.split('#')[0] + '#page=' + note.page, related: sourceLink(note.related) }];
  });
}

/** Use the code as displayed. Only the server resolves framework aliases. */
export function standardCheck(review, code) {
  if (!['unverified', 'ambiguous'].includes(review?.status)) return '';
  const note = pageNote(review.review_pages?.[code]);
  if (note) return (review.code_checks?.[code] === 'conflict' ? 'Conflicting entries · ' : '') + note;
  switch (review.code_checks?.[code]) {
    case 'review': return 'Check the example or code in the state PDF before teaching';
    case 'sources': return 'State publications disagree · Confirm the wording before teaching';
    case 'conflict': return 'Conflicting entries · Check the edition';
    case 'wording': return 'Wording differs from the state publication';
    case 'other': return 'Code absent from this state publication';
    default: return '';
  }
}

/** Keep automated source comparisons separate from human review. */
export function publicationLine(review) {
  const source = review?.publication;
  if (!source || !['unverified', 'ambiguous'].includes(review.status) ||
      !Array.isArray(source.unexpected) || !Array.isArray(source.missing) ||
      !Number.isSafeInteger(source.matched) || !Number.isSafeInteger(source.expected) ||
      source.matched < 0 || source.matched > source.expected) return '';
  const extra = source.unexpected.length;
  const match = `${source.matched} of ${source.expected} published codes appear in this list.`;
  const lines = [match];
  if (source.expected > 0 && source.matched === 0) {
    lines.push('Check the framework and edition for your class before choosing a standard.');
  }
  if (extra) lines.push(`${extra} other ${extra === 1 ? 'code needs' : 'codes need'} review.`);
  const disputed = source.source_disagreements;
  if (Array.isArray(disputed) && disputed.length) {
    lines.push(`State publications disagree on ${disputed.join(', ')}. Confirm the wording with your curriculum lead.`);
  }
  const held = source.source_review;
  if (Array.isArray(held) && held.length && !(source.id === 'or-social-2024' && source.transition)) {
    if (source.id === 'mn-math-2007' && held.length === 1 && held[0] === '8.2.4.7') {
      lines.push('Check benchmark 8.2.4.7 against your district copy. Some copies run the last two numbers together.');
    } else {
      lines.push(source.id === 'wa-math-2026'
        ? 'Compare the workbook and PDF for ' + held.join(', ') + ' before teaching.'
        : 'Check the printed examples or numbering for ' + held.join(', ') + ' with your curriculum lead.');
    }
  }
  const differences = source.different_wording?.length;
  if (differences) {
    lines.push(`The wording differs for ${differences} ${differences === 1 ? 'code' : 'codes'}. Check the state publication before teaching.`);
  } else if (review.status === 'unverified' && source.matching_wording === source.expected && !extra && !disputed?.length && !held?.length) {
    lines.push('The automated wording comparison found no differences.');
  }
  return lines.join(' ');
}

// A page number is read-only and tied to the grade and exact PDF on the server.
export function referencePage(review, code) {
  if (!['unavailable', 'national_fallback'].includes(review?.status)) return null;
  const source = review.publication;
  const href = sourceLink(source?.source_url);
  const page = source?.reference_pages?.[code];
  if (!source?.id || !href || !/\.pdf$/i.test(new URL(href).pathname)
      || source.matched !== 0 || !Number.isSafeInteger(page) || page < 1
      || !Array.isArray(source.missing) || source.expected !== source.missing.length
      || !source.missing.includes(code)) return null;
  return { href: href.split('#')[0] + '#page=' + page, page };
}

// Only the indexed PDF families have a controlled mapping from code to topic.
// A topic helps navigation. It never supplies a course or an alignment.
function referenceTopic(source, code) {
  if (!Number.isSafeInteger(source.reference_pages?.[code])) return '';
  if (source.id === 'ct-ngss-2015') {
    const strand = /^HS-(ESS|ETS|LS|PS)\d+-\d+$/.exec(code)?.[1];
    return { ESS: 'Earth and space science', ETS: 'Engineering design', LS: 'Life science', PS: 'Physical science' }[strand];
  }
  if (source.id === 'vt-social-2017') {
    const strand = /^(D[134]|D2\.(?:CIV|ECO|GEO|HIS))\./.exec(code)?.[1];
    return { D1: 'Questions and inquiry', D3: 'Sources and evidence', D4: 'Conclusions and action',
      'D2.CIV': 'Civics', 'D2.ECO': 'Economics', 'D2.GEO': 'Geography', 'D2.HIS': 'History' }[strand];
  }
  if (source.id === 'or-social-2024') {
    const strand = /^K\.([CEGH])\./.exec(code)?.[1];
    return { C: 'Civics', E: 'Economics', G: 'Geography', H: 'History' }[strand];
  }
  return '';
}

// Copy public identifiers from the two pinned reference PDFs only. Never
// serialize search terms, class details, arbitrary source metadata or URL queries.
function referenceText(review, groups) {
  if (review.status !== 'unavailable' || !groups.length) return '';
  const source = review.publication;
  const vt = /^VT\/(K|[1-9]|1[0-2])\/Social Studies$/.exec(review.key);
  const ct = /^CT\/(9|10|11|12)\/Science$/.test(review.key);
  const grade = vt && (vt[1] === 'K' ? 0 : Number(vt[1]));
  const band = grade <= 2 ? 'K-2' : grade <= 5 ? '3-5' : grade <= 8 ? '6-8' : '9-12';
  let credit, pdf;
  if (vt && source.id === 'vt-social-2017') {
    credit = 'Vermont social studies · C3 Framework (adopted 2017) · Grades ' + band;
    pdf = C3_PDF;
  } else if (ct && source.id === 'ct-ngss-2015') {
    credit = 'Connecticut science · Next Generation Science Standards (adopted 2015) · Grades 9-12';
    pdf = NGSS_PDF;
  } else return '';

  const lines = [credit, 'Reference only. These codes are not approved or selected for planning.'];
  for (const { label, codes } of groups) {
    const pages = new Map();
    for (const code of codes) {
      const valid = vt
        ? /^(?:D[134]|D2\.(?:CIV|ECO|GEO|HIS))\.\d+\.(K-2|3-5|6-8|9-12)$/.exec(code)?.[1] === band
        : /^HS-(ESS|ETS|LS|PS)\d+-\d+$/.test(code);
      const target = referencePage(review, code);
      if (!valid || !target || referenceTopic(source, code) !== label || target.href !== pdf + '#page=' + target.page) return '';
      if (!pages.has(target.page)) pages.set(target.page, []);
      pages.get(target.page).push(code);
    }
    lines.push('', label);
    for (const [number, entries] of pages) {
      lines.push(entries.join(', ') + ' · PDF page ' + number, pdf + '#page=' + number);
    }
  }
  return lines.join('\n');
}

// Only expose the guide for a complete read-only page map. Search narrows
// results, while changing topic still offers every page for that topic.
export function referenceGuide(review, { topic = '', page = 0, query = '', pinned = [] } = {}) {
  const source = review?.publication;
  if (!source?.reference_pages || !['unavailable', 'national_fallback'].includes(review.status)) return null;
  const all = comparisonGroups(review);
  const distinct = new Set(all.flatMap(group => group.codes));
  if (!distinct.size || distinct.size !== source.expected
      || !all.some(group => group.label !== 'Published state codes')
      || [...distinct].some(code => !referencePage(review, code))) return null;

  const preview = referencePreview(review);
  const topics = all.map(({ label, codes }) => ({ label, count: codes.length }));
  const selected = topic ? all.filter(group => group.label === topic) : all;
  const pages = new Set(selected.flatMap(group => group.codes.map(code => source.reference_pages[code])));
  const term = query.trim().toLowerCase();
  const codeOrder = new Intl.Collator('en', { numeric: true });
  const groups = selected.flatMap(({ label, codes }) => {
    const matchesTopic = label !== 'Published state codes' && label.toLowerCase().includes(term);
    const matches = codes.filter(code => (!page || source.reference_pages[code] === page)
      && (matchesTopic || code.toLowerCase().includes(term) || preview?.titles[code].toLowerCase().includes(term)));
    // Follow the PDF within a topic, including item 2 before item 10.
    matches.sort((a, b) => source.reference_pages[a] - source.reference_pages[b] || codeOrder.compare(a, b));
    return matches.length ? [{ label, codes: matches }] : [];
  });
  // A temporary clipboard list can span multiple searches. Only the pinned PDF
  // edition for this class can contribute codes, even if an old pin is passed in.
  const wanted = new Set(preview ? pinned : []);
  const pinGroups = all.map(({ label, codes }) => ({ label, codes: codes.filter(code => wanted.has(code)) }))
    .filter(group => group.codes.length);
  return { pins: pinGroups.flatMap(group => group.codes), pinText: referenceText(review, pinGroups),
    total: distinct.size, topics, pages: [...pages].sort((a, b) => a - b), groups,
    preview, copyText: referenceText(review, groups) };
}

// A code can have more than one issue. Keep each reason visible and preserve printed punctuation.
export function comparisonGroups(review, query = '') {
  if (['national_fallback', 'unavailable'].includes(review?.status)) {
    const source = review.publication;
    if (!source?.id || !sourceLink(source.source_url) || !Array.isArray(source.missing)
        || source.matched !== 0 || source.expected !== source.missing.length) return [];
    const term = query.trim().toLowerCase();
    const topics = new Map();
    for (const code of source.missing) {
      if (typeof code !== 'string' || !code.trim()) continue;
      const topic = referenceTopic(source, code);
      if (!code.toLowerCase().includes(term) && !topic?.toLowerCase().includes(term)) continue;
      const label = topic || 'Published state codes';
      if (!topics.has(label)) topics.set(label, []);
      topics.get(label).push(code);
    }
    return Array.from(topics, ([label, codes], i) => ({ label, codes,
      ...(i === 0 ? { note: 'For reference only. These codes are not selected or available for automatic planning.' } : {}),
    }));
  }
  if (!['ambiguous', 'unverified'].includes(review?.status)) return [];
  const groups = [['Conflicting entries', review.conflicting_codes]];
  if (publicationLine(review)) {
    const source = review.publication;
    groups.push(
      ['State publications disagree', source.source_disagreements],
      ['Check the printed example or code', source.source_review],
      ['Different wording', source.different_wording],
      ['Published codes missing from this list', source.missing],
      ['Local codes absent from this publication', source.unexpected],
      ['Choices based on the publication', review.source_matches,
        'The publication helped select an entry. Check any wording differences before teaching. The edition still needs review.'],
    );
  }
  const term = query.trim().toLowerCase();
  return groups.flatMap(([label, values, note]) => {
    if (!Array.isArray(values)) return [];
    const codes = values.filter(value => typeof value === 'string' && value.trim() && value.toLowerCase().includes(term));
    return codes.length ? [{ label, codes, note }] : [];
  });
}
