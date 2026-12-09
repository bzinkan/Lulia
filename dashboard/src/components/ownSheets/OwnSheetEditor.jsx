'use client';
// Check a teacher's own worksheet before it prints with codes (Phase 103): every box where a name is
// written, on every page (whited out before a scan reaches the AI), and the key Lulia wrote or read.
import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Loader2, Plus, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { addBox, boxFromDrag, editRows, namesForSave, needsLook, nextNumber, pointIn, problem, questionsForSave } from '@/lib/ownSheets.mjs';

const input = 'px-2 py-1 rounded-lg text-[12.5px] outline-none';
const inputStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const pill = 'px-3 py-1.5 rounded-xl text-[12px] font-extrabold';
const quiet = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' };
const KIND_WORDS = { choice: 'Pick one', short: 'Short answer', open: 'Open answer', matching: 'Matching', drawing: 'Drawing', other: 'Other' };

const boxStyle = (b) => ({
  left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%`,
  background: 'rgba(216,108,82,0.18)', border: '2px solid var(--coral)',
});

/** One page of the sheet with its name boxes: drag to add one, or tap its x to take it off. */
function NamePage({ preview, page, boxes, onBox, onRemove }) {
  const area = useRef(null);
  const [start, setStart] = useState(null);
  const [drag, setDrag] = useState(null);
  const at = (e) => pointIn(area.current.getBoundingClientRect(), e.clientX, e.clientY);
  return (
    <div ref={area} className="relative select-none touch-none rounded-lg overflow-hidden cursor-crosshair"
      style={{ border: '1px solid var(--border)', background: 'white' }}
      onPointerDown={(e) => { e.preventDefault(); area.current.setPointerCapture?.(e.pointerId); const p = at(e); setStart(p); setDrag(null); }}
      onPointerMove={(e) => { if (start) setDrag(boxFromDrag(start, at(e)) || null); }}
      onPointerUp={(e) => { if (start) { const b = boxFromDrag(start, at(e)); if (b) onBox(b); } setStart(null); setDrag(null); }}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={preview} alt={`Page ${page} of the worksheet`} className="block w-full" draggable={false} />
      {boxes.map(({ box }) => (
        <div key={box.join()} aria-label={`Name box on page ${page}`} className="absolute pointer-events-none" style={boxStyle(box)}>
          <span className={`absolute left-0 whitespace-nowrap text-[9.5px] font-extrabold px-1.5 rounded ${box[1] < 0.06 ? 'top-full mt-0.5' : '-top-[18px]'}`}
            style={{ background: 'var(--coral)', color: 'white' }}>
            Name: hidden from the AI
          </span>
          <button type="button" aria-label={`Remove this name box on page ${page}`} onPointerDown={(e) => e.stopPropagation()} onClick={() => onRemove(box)}
            className="absolute -right-[9px] -top-[9px] w-[18px] h-[18px] rounded-full flex items-center justify-center pointer-events-auto cursor-pointer"
            style={{ background: 'var(--coral)', color: 'white' }}><X className="w-3 h-3" /></button>
        </div>
      ))}
      {drag && <div className="absolute pointer-events-none" style={boxStyle(drag)} />}
    </div>
  );
}

/** `onUnsaved` hears whether the key or the name boxes were changed since they were last saved, for a window that asks
 * before it closes. */
export default function OwnSheetEditor({ sheet, onSaved, onUnsaved }) {
  const [title, setTitle] = useState(sheet.title || '');
  const [rows, setRows] = useState(() => editRows(sheet.questions));
  const [boxes, setBoxes] = useState(sheet.name_boxes || []);
  const [noName, setNoName] = useState(!!sheet.names_settled && !sheet.name_boxes?.length);
  const [checked, setChecked] = useState(false);   // "I looked at every page"
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);
  const [edited, setEdited] = useState(false);    // changed since it was opened or last saved
  const [drawn, setDrawn] = useState(false);
  const guessed = !sheet.names_settled && !noName && !drawn;
  const pages = sheet.pages || 1;
  const previews = sheet.previews || [];
  const mustCheck = pages > 1 && !sheet.names_settled;
  const look = rows.filter(needsLook).length;

  useEffect(() => { onUnsaved?.(edited); }, [edited]); // eslint-disable-line react-hooks/exhaustive-deps
  const touch = () => { setSaved(false); setEdited(true); };
  const set = (key, patch) => { touch(); setRows((all) => all.map((r) => (r.key === key ? { ...r, ...patch } : r))); };

  const changeBoxes = (change) => { touch(); setDrawn(true); setNoName(false); setBoxes((all) => change(noName ? [] : all)); };

  async function save() {
    const { questions, error: wrong } = questionsForSave(rows);
    if (wrong) { setError(wrong); return; }
    const { names, error: noBox, wait } = namesForSave({ boxes, noName, pages, settled: sheet.names_settled, checked });
    if (noBox) { setError(noBox); return; }
    setSaving(true); setError(null);
    try {
      const next = await apiFetch(`/api/v1/own-sheets/${sheet.assignment_id}`, {
        method: 'PUT', body: JSON.stringify(wait ? { title, questions } : { title, questions, name_boxes: names }),
      });
      setRows(editRows(next.questions));
      if (!wait) { setBoxes(next.name_boxes); setDrawn(false); }
      setSaved(true);
      setEdited(false);
      onSaved?.(next);
    } catch (e) { setError(problem(e, 'The sheet could not be saved. Try again.')); }
    setSaving(false);
  }

  return (
    <div className="grid gap-5 lg:grid-cols-[minmax(260px,380px)_1fr]">
      <section>
        <h4 className="text-[11px] font-extrabold uppercase tracking-wider mb-1" style={{ color: 'var(--text-light)' }}>Where students write their name</h4>
        <p className="text-[12px] mb-2" style={{ color: 'var(--text-mid)' }}>
          {noName ? 'Students write no name on this sheet. A class set prints each name in the code strip.'
            : !boxes.length ? `Lulia could not find where students write their name. Drag a box over it${pages > 1 ? ' on each page that has one' : ' on the page'}, then save.`
              : guessed ? `Lulia covers these on the copy the AI reads; you still see every name. It guessed ${boxes.length === 1 ? 'this spot' : 'these spots'}. ${pages > 1 ? `Look at all ${pages} pages: drag a box over every place a name is written` : 'Drag a box over the Name line to fix it'}, then save.`
                : 'You still see every name. Lulia only whites these out on the copy the AI reads. Drag to add a box, or tap its x to remove it.'}
        </p>
        {previews.length === 0 && <p className="text-[12px]" style={{ color: 'var(--red)' }}>The pages could not be shown. Upload the sheet again.</p>}
        <div className="grid gap-3">
          {previews.map((preview, i) => (
            <figure key={i}>
              {pages > 1 && (
                <figcaption className="text-[11.5px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>
                  Page {i + 1} of {pages}{noName ? '' : ` · ${boxes.filter((b) => b.page === i + 1).length || 'no'} name ${boxes.filter((b) => b.page === i + 1).length === 1 ? 'box' : 'boxes'}`}
                </figcaption>
              )}
              <NamePage preview={preview} page={i + 1} boxes={noName ? [] : boxes.filter((b) => b.page === i + 1)}
                onBox={(b) => changeBoxes((all) => addBox(all, i + 1, b))}
                onRemove={(b) => changeBoxes((all) => all.filter((x) => x.page !== i + 1 || x.box !== b))} />
            </figure>
          ))}
        </div>
        {mustCheck && (
          <label className="flex items-start gap-2 mt-2 text-[12.5px] font-bold rounded-lg px-2.5 py-2" style={{ background: 'var(--amber-bg)', color: 'var(--text-dark)' }}>
            <input type="checkbox" className="mt-0.5" checked={checked} onChange={(e) => { touch(); setChecked(e.target.checked); }} />
            I looked at all {pages} pages. Every place a name is written has a box.
          </label>
        )}
        <label className="flex items-center gap-2 mt-2 text-[12.5px]" style={{ color: 'var(--text-dark)' }}>
          <input type="checkbox" checked={noName} onChange={(e) => { touch(); setNoName(e.target.checked); }} />
          No place for a name {pages > 1 ? 'on any page' : 'on this sheet'}
        </label>
        <p className="text-[11.5px] mt-1" style={{ color: 'var(--text-light)' }}>
          {sheet.pages} {sheet.pages === 1 ? 'page' : 'pages'}. It prints a little smaller, with Lulia&rsquo;s code at the top.
        </p>
      </section>

      <section className="min-w-0">
        <label className="block text-[11px] font-extrabold uppercase tracking-wider mb-1" style={{ color: 'var(--text-light)' }} htmlFor="own-title">Title</label>
        <input id="own-title" value={title} onChange={(e) => { touch(); setTitle(e.target.value); }} maxLength={200}
          className={`${input} w-full mb-3 text-[14px]`} style={inputStyle} />
        <div className="flex items-baseline justify-between gap-2 mb-1">
          <h4 className="text-[11px] font-extrabold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>
            Answer key{sheet.key_from === 'teacher' ? ', from your key' : ', written by Lulia'}
          </h4>
          {look > 0 && <span className="text-[11.5px] font-bold" style={{ color: '#B7791F' }}>{look} to look at</span>}
        </div>
        <ul className="rounded-xl overflow-hidden" style={{ border: '1px solid var(--border)', background: 'white' }}>
          {rows.map((r, i) => (
            <li key={r.key} className="px-3 py-2" style={{ borderTop: i ? '1px solid #F1E8DC' : undefined, background: needsLook(r) ? '#FFF9EA' : undefined }}>
              <div className="flex items-start gap-2">
                <input aria-label="Question number" value={r.number} onChange={(e) => set(r.key, { number: e.target.value })}
                  className={`${input} w-[46px] text-center font-bold`} style={inputStyle} />
                <div className="flex-1 min-w-0">
                  <p className="text-[12.5px] leading-snug" style={{ color: 'var(--text-dark)' }}>
                    {r.text || <i style={{ color: 'var(--text-light)' }}>No question text</i>}
                    <span className="ml-1.5 text-[10.5px] font-bold" style={{ color: 'var(--text-light)' }}>{KIND_WORDS[r.kind] || 'Other'}{r.uses_picture ? ' · uses a picture' : ''}</span>
                  </p>
                  <div className="flex flex-wrap items-center gap-1.5 mt-1">
                    <input aria-label={`Answer for question ${r.number}`} value={r.answer} placeholder={r.kind === 'open' ? 'What a full answer includes' : 'Answer'}
                      onChange={(e) => set(r.key, { answer: e.target.value, check: null, unsure: null })}
                      className={`${input} flex-1 min-w-[140px]`} style={inputStyle} />
                    <input aria-label={`Points for question ${r.number}`} value={r.points} inputMode="decimal" onChange={(e) => set(r.key, { points: e.target.value })}
                      className={`${input} w-[54px] text-right`} style={inputStyle} />
                    <span className="text-[11px]" style={{ color: 'var(--text-light)' }}>pt</span>
                  </div>
                  <input aria-label={`Other right answers for question ${r.number}`} value={r.alternatives} placeholder="Other right answers, split with |"
                    onChange={(e) => set(r.key, { alternatives: e.target.value })} className={`${input} w-full mt-1 text-[11.5px]`} style={inputStyle} />
                  {(r.check || r.unsure || !r.answer.trim()) && (
                    <p className="flex items-start gap-1 text-[11.5px] mt-1" style={{ color: '#8A6515' }}>
                      <AlertTriangle className="w-3.5 h-3.5 mt-[1px] shrink-0" />
                      <span>
                        {r.check ? r.check.issue : r.unsure || 'No answer yet. Papers will wait for you on this question.'}
                        {r.check?.suggested && (
                          <button type="button" className="ml-1.5 font-extrabold underline" style={{ color: 'var(--coral)' }}
                            onClick={() => set(r.key, { answer: r.check.suggested, check: null })}>Use {r.check.suggested}</button>
                        )}
                      </span>
                    </p>
                  )}
                </div>
                <button type="button" aria-label={`Remove question ${r.number}`} onClick={() => { touch(); setRows((all) => all.filter((x) => x.key !== r.key)); }}
                  className="p-1" style={{ color: 'var(--text-light)' }}><X className="w-4 h-4" /></button>
              </div>
            </li>
          ))}
        </ul>
        <button type="button" className={`${pill} mt-2 inline-flex items-center gap-1`} style={quiet}
          onClick={() => { const n = nextNumber(rows); touch(); setRows((all) => [...all, { key: `new${Date.now()}`, number: String(n), text: '', kind: 'short', answer: '', alternatives: '', points: '1', uses_picture: false, check: null, unsure: null }]); }}>
          <Plus className="w-3.5 h-3.5" /> Add a question
        </button>
        {error && <p className="text-[12.5px] mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
        <div className="flex flex-wrap items-center gap-2 mt-3">
          <button type="button" disabled={saving} onClick={save} className="action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}Save the key
          </button>
          {saved && <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>
            {mustCheck && !checked ? 'Saved. Tick "I looked at all the pages" and save again before you print.' : 'Saved.'}
          </span>}
        </div>
      </section>
    </div>
  );
}
