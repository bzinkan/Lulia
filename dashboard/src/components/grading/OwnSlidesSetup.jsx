'use client';
// Setting up a teacher's own Google Slides (Phase 143) or Google Form (Phase 205) for grading: let Lulia open the file
// the class was given, let it find the boxes students type in or the Form's questions and draft a key, then check the
// key. Nothing is graded until the key is saved.
import GoogleIcon from '@/components/GoogleIcon';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ExternalLink, KeyRound, Loader2, RefreshCw, Sparkles } from 'lucide-react';
import { googleJson, googleRequest, pickGoogleFiles, pickGoogleForms } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';
import { isForm, keyBoxes, keyProblem, keySummary, tickChoice } from '@/lib/classroomGrading.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', borderRadius: 14 };
const heading = { color: 'var(--text-dark)' };
const primary = 'action-primary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold disabled:opacity-50';
const field = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };

function Step({ n, title, children }) {
  return (
    <div className="p-5 mb-3" style={card}>
      <h3 className="text-[15px] font-bold mb-1" style={heading}>{n}. {title}</h3>
      {children}
    </div>
  );
}

/** The choices of a Form's question: the ones ticked are right. */
function Choices({ box, value, off, onChange }) {
  const several = box.type === 'multi' || (box.answers || []).length > 1;
  return (
    <div role="group" aria-label={`Right answer for question ${box.number}`} className="space-y-1">
      {box.options.map((option) => (
        <label key={option} className="flex items-start gap-2 text-[13px]" style={heading}>
          <input type={several ? 'checkbox' : 'radio'} name={`question-${box.number}`} className="mt-0.5" disabled={off}
            checked={value.answers.includes(option)} onChange={() => onChange({ answers: tickChoice(value.answers, option, several) })} />
          <span className={value.answers.includes(option) ? 'font-bold' : ''}>{option}</span>
        </label>
      ))}
      {box.type === 'multi' && <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>Students pick all that apply.</p>}
    </div>
  );
}

function Box({ box, value, onChange, word = 'Box' }) {
  const off = !value.graded;
  const name = `${word.toLowerCase()} ${box.number}`;
  return (
    <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_auto] gap-2 items-start py-2.5"
      style={{ borderTop: '1px dashed var(--border)', opacity: off ? 0.6 : 1 }}>
      <label className="flex items-start gap-2 text-[13px]" style={heading}>
        <input type="checkbox" checked={!off} onChange={(e) => onChange({ graded: e.target.checked })} className="mt-0.5"
          aria-label={`Grade ${name}`} />
        <span className="whitespace-pre-line"><b>{word} {box.number}</b>{box.label ? `: ${box.label}` : ''}</span>
      </label>
      <div>
        {value.answers ? <Choices box={box} value={value} off={off} onChange={onChange} /> : (
          <input value={value.answer} disabled={off} onChange={(e) => onChange({ answer: e.target.value })}
            aria-label={`Answer for ${name}`} placeholder={value.kind === 'open' ? 'What a full answer must say' : 'The answer'}
            className="w-full rounded-lg px-2.5 py-1.5 text-[13px] outline-none" style={field} />
        )}
        {!value.answers && box.alternatives?.length > 0 && !off && word === 'Question' && (
          <p className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>Also right: {box.alternatives.join(', ')}</p>
        )}
        {box.from_form && !off && <p className="text-[12px] mt-1" style={{ color: 'var(--text-light)' }}>From your Form&apos;s answer key</p>}
        {box.unsure && !off && <p className="text-[12px] mt-1" style={{ color: 'var(--amber)' }}>Lulia is not sure: {box.unsure}</p>}
        {box.why_off && off && <p className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>{box.why_off}</p>}
      </div>
      <div className="flex items-center md:justify-end gap-2 md:w-[165px] text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
        {!value.answers && (
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={value.kind === 'open'} disabled={off} onChange={(e) => onChange({ kind: e.target.checked ? 'open' : 'exact' })} />
            Sentence
          </label>
        )}
        <input type="number" min="0.5" max="100" step="0.5" value={value.points} disabled={off}
          onChange={(e) => onChange({ points: e.target.value })} aria-label={`Points for ${name}`}
          className="w-14 rounded-lg px-1.5 py-1 text-[13px] text-center outline-none" style={field} />
        pt
      </div>
    </div>
  );
}

/** The whole setup for one Classroom assignment made from the teacher's own slides or Form. */
export default function OwnSlidesSetup({ path, classId, onSaved, saveLabel = '', onShown }) {
  const [state, setState] = useState(null);
  const [edits, setEdits] = useState({});
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const live = useRef(true);
  const shown = useRef(onShown);
  shown.current = onShown;

  const load = useCallback(async () => {
    const d = await googleRequest(`${path}/own?class_id=${encodeURIComponent(classId)}`);
    if (live.current) { setState(d); setEdits({}); }
    return d;
  }, [path, classId]);

  useEffect(() => {
    live.current = true;
    load()
      .then(() => { if (live.current) requestAnimationFrame(() => shown.current?.()); })
      .catch((e) => { if (live.current) setError(integrationError(e).message); });
    return () => { live.current = false; };
  }, [load]);

  async function run(name, work) {
    setBusy(name); setError('');
    try { await work(); } catch (e) { if (live.current) setError(integrationError(e).message); }
    if (live.current) setBusy('');
  }

  const form = isForm(state);
  const choose = () => run('choose', async () => {
    let picked;
    try {
      picked = form
        ? await pickGoogleForms(`Select ${state.file.title ? `“${state.file.title}”` : 'your Form'}, then press Select`, state.file.id ? [state.file.id] : [])
        : await pickGoogleFiles([state.file.id], 'Select your slides, then press Select');
    } catch (e) {
      if (e?.status) throw e;
      if (live.current) setError('Google’s chooser did not open. Try again.');
      return;
    }
    if (!picked.length) return;
    if (form) {          // Lulia reads the Form that fits this assignment, whichever were chosen
      await googleJson(`${path}/own`, 'POST', { class_id: classId, file_ids: picked.slice(0, 40) });
      await load();
      return;
    }
    const after = await load();
    if (!after.opened && live.current) setError('Lulia still cannot open these slides. Select them in the chooser, then press Select.');
  });

  const start = () => run('start', async () => { await googleJson(`${path}/own`, 'POST', { class_id: classId }); await load(); });
  // Before the key is saved, the slides can be read again: for slides changed since, or a draft that missed something.
  const readAgain = () => run('again', async () => {
    await googleJson(`${path}/own`, 'POST', { class_id: classId, again: true });
    await load();
  });

  const boxes = state?.setup ? keyBoxes(state.setup, edits) : [];
  const problem = state?.setup ? keyProblem(boxes, state.kind) : '';
  const save = () => run('save', async () => {
    await googleJson(`${path}/own`, 'PUT', { class_id: classId, boxes });
    onSaved();
  });

  if (!state) {
    return error ? <p className="text-[13px] rounded-xl px-3.5 py-2.5" style={{ background: 'var(--amber-bg)', color: 'var(--red)' }}>{error}</p> : (
      <p className="py-12 flex items-center justify-center gap-2 text-[14px]" style={{ color: 'var(--text-mid)' }}>
        <Loader2 className="w-5 h-5 animate-spin" aria-hidden /> Opening the setup…
      </p>
    );
  }
  const slidesUrl = allowedGoogleUrl(state.file?.url);
  const change = (number, patch) => setEdits((prev) => ({ ...prev, [number]: { ...(prev[number] || {}), ...patch } }));

  return (
    <div>
      <div className="p-5 mb-3" style={card}>
        <h2 className="font-serif text-[20px] leading-tight" style={heading}>{state.title}</h2>
        <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
          {form ? 'This is your own Google Form, so Lulia needs its questions and key once before it can grade it.'
            : 'These are your own slides, so Lulia needs to learn them once before it can grade them.'}
          {slidesUrl && <> <a href={slidesUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline" style={{ color: 'var(--teal)' }}><GoogleIcon product={form ? 'forms' : 'slides'} size={16} /> {form ? 'Open the Form' : 'Open the slides'} <ExternalLink className="w-3 h-3" aria-hidden /></a></>}
        </p>
      </div>
      {error && <p role="status" className="text-[13px] rounded-xl px-3.5 py-2.5 mb-3" style={{ background: 'var(--amber-bg)', color: 'var(--red)' }}>{error}</p>}

      {!state.opened && !state.setup && (
        <Step n={1} title={form ? 'Choose your Form' : 'Let Lulia open your slides'}>
          <p className="text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
            {form
              ? <>Google lets Lulia open a Form only after you choose it. Select {state.file.title ? <b>{state.file.title}</b> : 'the Form this assignment gives your class'} in the chooser, then press Select. Lulia then reads its questions and answer key, for you to check.</>
              : 'Google lets Lulia open a file only after you choose it. The chooser opens on just this file: select it, then press Select.'}
          </p>
          <button type="button" className={primary} disabled={!!busy} onClick={choose}>
            {busy === 'choose' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <GoogleIcon product={form ? 'forms' : 'slides'} size={18} onColor />} {form ? 'Choose my Form' : 'Choose my slides'}
          </button>
        </Step>
      )}

      {state.opened && !state.setup && (
        <Step n={form ? 1 : 2} title={form ? 'Read the questions' : 'Find the answer boxes'}>
          <p className="text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
            {form
              ? 'Lulia reads the Form’s questions and answer key, and drafts an answer where the Form has none. You check it next.'
              : 'Lulia finds every box students type in and drafts an answer for each from the slides’ own words. You check it next. Boxes for a name are left out.'}
          </p>
          <button type="button" className={primary} disabled={!!busy} onClick={start}>
            {busy === 'start' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <Sparkles className="w-4 h-4" aria-hidden />}
            {form ? (busy === 'start' ? 'Reading your Form…' : 'Read the questions') : (busy === 'start' ? 'Reading your slides…' : 'Find the boxes')}
          </button>
        </Step>
      )}

      {state.setup && (
        <>
          <div className="p-5 mb-3" style={card}>
            <h3 className="text-[15px] font-bold mb-1" style={heading}>{state.setup.checked ? 'The key' : `${form ? 2 : 3}. Check the key`}</h3>
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              {state.setup.checked
                ? 'Change an answer or points and save. Papers graded before are marked again when you grade them next.'
                : form ? 'These are your Form’s answers and points. Lulia drafted an answer where the Form had none. Correct any that are wrong, and untick a question you do not want graded.'
                  : 'Lulia drafted these answers. Correct any that are wrong, set the points, and untick a box you do not want graded.'}
              {' '}Tick Sentence for an answer that is explained in words, so it is judged on what it says.
            </p>
            {state.setup.as_assigned && (
              <p className="text-[13px] mt-2" style={{ color: 'var(--text-mid)' }}>
                Boxes on your slides were filled in after you assigned them, so Lulia read the slides as they were on{' '}
                {new Date(state.setup.as_assigned).toLocaleDateString(undefined, { month: 'long', day: 'numeric' })}.
              </p>
            )}
            {state.setup.changed_after && (
              <p className="text-[13px] mt-2 rounded-xl px-3.5 py-2.5" style={{ background: 'var(--amber-bg)', color: 'var(--text-dark)' }}>
                Your slides were changed after you assigned them, and Google would not give Lulia the version your class got,
                so boxes filled in since then are missing here. Clear the answers typed into your slides, then Read the slides again.
              </p>
            )}
            {!state.setup.checked && (
              <button type="button" disabled={!!busy} onClick={readAgain}
                className="mt-2 inline-flex items-center gap-1.5 text-[12.5px] underline disabled:opacity-50" style={{ color: 'var(--teal)' }}>
                {busy === 'again' ? <Loader2 className="w-3.5 h-3.5 animate-spin" aria-hidden /> : <RefreshCw className="w-3.5 h-3.5" aria-hidden />}
                {form ? (busy === 'again' ? 'Reading your Form again…' : 'Read the Form again') : (busy === 'again' ? 'Reading your slides again…' : 'Read the slides again')}
              </button>
            )}
          </div>
          {state.setup.slides.map((slide) => (
            <div key={slide.slide} className="px-5 py-3 mb-3" style={card}>
              {(!form || state.setup.slides.length > 1) && (
                <p className="text-[12px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>{form ? 'Section' : 'Slide'} {slide.slide}</p>
              )}
              <p className="text-[12.5px] mb-1 line-clamp-3" style={{ color: 'var(--text-mid)' }}>{slide.words.join(' · ')}</p>
              {slide.boxes.map((box) => (
                <Box key={box.number} box={box} word={form ? 'Question' : 'Box'} value={boxes.find((b) => b.number === box.number)} onChange={(patch) => change(box.number, patch)} />
              ))}
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-3 mb-6">
            <button type="button" className={primary} disabled={!!busy || !!problem} onClick={save}>
              {busy === 'save' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <KeyRound className="w-4 h-4" aria-hidden />}
              {saveLabel || (state.setup.checked ? 'Save the key' : 'Save the key and start grading')}
            </button>
            <span className="text-[12.5px]" style={{ color: problem ? 'var(--red)' : 'var(--text-mid)' }}>{problem || keySummary(boxes, state.kind)}</span>
          </div>
        </>
      )}
    </div>
  );
}
