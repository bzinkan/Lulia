// Typing straight onto the student slides in Lulia's preview (Phase 186), as plain functions so the rules are
// tested without a page. The preview marks every word the teacher may change with a key (`data-lulia-edit`), and the
// server sends each key's stored words in `texts`; `edits` holds what the teacher has typed, by the same keys.

const squash = (value) => String(value ?? '').split(/\s+/).filter(Boolean).join(' ');

/** The words a key shows now: what the teacher typed, else what is stored. */
export function wordsOf(texts, edits, key) {
  return key in (edits || {}) ? edits[key] : (texts || {})[key] ?? '';
}

/** The typed words that read differently from the stored ones, by key. Spacing alone is no change. */
export function changedWords(texts, edits) {
  const out = {};
  for (const [key, value] of Object.entries(edits || {})) {
    if (key in (texts || {}) && squash(value) !== squash(texts[key])) out[key] = value;
  }
  return out;
}

/** How many places on the slides have words to save. */
export function changeCount(texts, edits) {
  return Object.keys(changedWords(texts, edits)).length;
}

/** What the page sends to the sheet's edit route: the sheet as the editor holds it, with the typed words in their
 *  places. Questions keep their order, answers, choices and drawings: words on the slides change words only. */
export function slidePayload(editor, texts, edits) {
  const typed = changedWords(texts, edits);
  const pick = (key, stored) => (key in typed ? typed[key] : stored);
  const slideText = Object.fromEntries(
    Object.entries(typed).filter(([key]) => key === 'word_bank' || key.startsWith('lesson:')),
  );
  return {
    title: pick('title', editor?.title ?? ''),
    instructions: pick('instructions', editor?.instructions ?? ''),
    questions: (editor?.questions || []).map((q) => ({
      from: q.from,
      question_text: pick(`q:${q.from}`, q.question_text),
      answer: q.answer,
      choices: q.choices ?? null,
      drop_drawing: false,
      ...(q.evidence_refs ? { evidence_refs: q.evidence_refs } : {}),
    })),
    lulia_adds: 0,
    ...(Object.keys(slideText).length ? { slide_text: slideText } : {}),
    on_slides: true,
  };
}

/** The page without the marks, for the HTML a teacher downloads: the preview's marks are for this page only. */
export function stripMarks(html) {
  return String(html ?? '')
    .replace(/<span data-lulia-edit="[^"]*">([\s\S]*?)<\/span>/g, '$1')
    .replace(/ data-lulia-(?:edit|part)="[^"]*"/g, '');
}
