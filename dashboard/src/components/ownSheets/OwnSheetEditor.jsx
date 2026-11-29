'use client';
// Check a teacher's own worksheet before it prints with codes (Phase 103): the box where students
// write their name (whited out before a scan reaches the AI) and the key Lulia wrote or read.
import { useRef, useState } from 'react';
import { AlertTriangle, Loader2, Plus, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { boxFromDrag, editRows, needsLook, nextNumber, pointIn, problem, questionsForSave } from '@/lib/ownSheets.mjs';

const input = 'px-2 py-1 rounded-lg text-[12.5px] outline-none';
const inputStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const pill = 'px-3 py-1.5 rounded-xl text-[12px] font-extrabold';
const quiet = { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' };
const KIND_WORDS = { choice: 'Pick one', short: 'Short answer', open: 'Open answer', matching: 'Matching', drawing: 'Drawing', other: 'Other' };

function NameBox({ preview, box, onBox }) {
  const area = useRef(null);
  const [start, setStart] = useState(null);
  const [drag, setDrag] = useState(null);
  const shown = drag || (Array.isArray(box) ? box : null);
  const at = (e) => pointIn(area.current.getBoundingClientRect(), e.clientX, e.clientY);
  return (
    <div ref={area} className="relative select-none touch-none rounded-lg overflow-hidden cursor-crosshair"
      style={{ border: '1px solid var(--border)', background: 'white' }}
      onPointerDown={(e) => { e.preventDefault(); area.current.setPointerCapture?.(e.pointerId); const p = at(e); setStart(p); setDrag(null); }}
      onPointerMove={(e) => { if (start) setDrag(boxFromDrag(start, at(e)) || null); }}
      onPointerUp={(e) => { if (start) { const b = boxFromDrag(start, at(e)); if (b) onBox(b); } setStart(null); setDrag(null); }}>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={preview} alt="Page 1 of the worksheet" className="block w-full" draggable={false} />
      {shown && (
        <div aria-label="Name box" className="absolute pointer-events-none" style={{
          left: `${shown[0] * 100}%`, top: `${shown[1] * 100}%`, width: `${(shown[2] - shown[0]) * 100}%`,
          height: `${(shown[3] - shown[1]) * 100}%`, background: 'rgba(216,108,82,0.18)', border: '2px solid var(--coral)',
        }}>
          <span className={`absolute left-0 whitespace-nowrap text-[9.5px] font-extrabold px-1.5 rounded ${shown[1] < 0.06 ? 'top-full mt-0.5' : '-top-[18px]'}`}
            style={{ background: 'var(--coral)', color: 'white' }}>
            Name: hidden from the AI
          </span>
        </div>
      )}
    </div>
  );
}

export default function OwnSheetEditor({ sheet, onSaved }) {
  const [title, setTitle] = useState(sheet.title || '');
  const [rows, setRows] = useState(() => editRows(sheet.questions));
  const [box, setBox] = useState(sheet.name_box ?? null);
  const [noName, setNoName] = useState(sheet.name_box === 'none');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [saved, setSaved] = useState(false);
  const [drawn, setDrawn] = useState(false);
  const guessed = sheet.name_from === 'reader' && !noName && !drawn;
  const look = rows.filter(needsLook).length;

  const set = (key, patch) => { setSaved(false); setRows((all) => all.map((r) => (r.key === key ? { ...r, ...patch } : r))); };

  async function save() {
    const { questions, error: wrong } = questionsForSave(rows);
    if (wrong) { setError(wrong); return; }
    const nameBox = noName ? 'none' : box;
    if (!nameBox) { setError('Draw a box on the page around where students write their name, or tick "No place for a name".'); return; }
    setSaving(true); setError(null);
    try {
      const next = await apiFetch(`/api/v1/own-sheets/${sheet.assignment_id}`, {
        method: 'PUT', body: JSON.stringify({ title, questions, name_box: nameBox }),
      });
      setRows(editRows(next.questions));
      setBox(next.name_box);
      setSaved(true);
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
            : !Array.isArray(box) ? 'Lulia could not find where students write their name. Drag a box over it on the page, then save.'
              : guessed ? 'Lulia guessed this spot. Drag a box over the Name line to fix it, then save.'
                : 'Lulia whites this out before the AI reads a scanned copy. Drag a new box to move it.'}
        </p>
        {sheet.preview
          ? <NameBox preview={sheet.preview} box={noName ? null : box} onBox={(b) => { setSaved(false); setDrawn(true); setBox(b); setNoName(false); }} />
          : <p className="text-[12px]" style={{ color: 'var(--red)' }}>The page could not be shown. Upload the sheet again.</p>}
        <label className="flex items-center gap-2 mt-2 text-[12.5px]" style={{ color: 'var(--text-dark)' }}>
          <input type="checkbox" checked={noName} onChange={(e) => { setSaved(false); setNoName(e.target.checked); }} />
          No place for a name on this sheet
        </label>
        <p className="text-[11.5px] mt-1" style={{ color: 'var(--text-light)' }}>
          {sheet.pages} {sheet.pages === 1 ? 'page' : 'pages'}. It prints a little smaller, with Lulia&rsquo;s code at the top.
        </p>
      </section>

      <section className="min-w-0">
        <label className="block text-[11px] font-extrabold uppercase tracking-wider mb-1" style={{ color: 'var(--text-light)' }} htmlFor="own-title">Title</label>
        <input id="own-title" value={title} onChange={(e) => { setSaved(false); setTitle(e.target.value); }} maxLength={200}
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
                <button type="button" aria-label={`Remove question ${r.number}`} onClick={() => { setSaved(false); setRows((all) => all.filter((x) => x.key !== r.key)); }}
                  className="p-1" style={{ color: 'var(--text-light)' }}><X className="w-4 h-4" /></button>
              </div>
            </li>
          ))}
        </ul>
        <button type="button" className={`${pill} mt-2 inline-flex items-center gap-1`} style={quiet}
          onClick={() => { const n = nextNumber(rows); setSaved(false); setRows((all) => [...all, { key: `new${Date.now()}`, number: String(n), text: '', kind: 'short', answer: '', alternatives: '', points: '1', uses_picture: false, check: null, unsure: null }]); }}>
          <Plus className="w-3.5 h-3.5" /> Add a question
        </button>
        {error && <p className="text-[12.5px] mt-2" style={{ color: 'var(--red)' }}>{error}</p>}
        <div className="flex flex-wrap items-center gap-2 mt-3">
          <button type="button" disabled={saving} onClick={save} className="action-primary px-4 py-2 rounded-xl text-[13px] font-extrabold inline-flex items-center gap-1.5">
            {saving && <Loader2 className="w-4 h-4 animate-spin" />}Save the key
          </button>
          {saved && <span className="text-[12px]" style={{ color: 'var(--text-light)' }}>Saved.</span>}
        </div>
      </section>
    </div>
  );
}
