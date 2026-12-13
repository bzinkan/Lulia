'use client';
// Setting up a teacher's own Google Slides for grading (Phase 143): let Lulia open the file the class was given, let it
// find the boxes students type in and draft a key, then check the key. Nothing is graded until the key is saved.
import GoogleIcon from '@/components/GoogleIcon';
import { useCallback, useEffect, useRef, useState } from 'react';
import { ExternalLink, KeyRound, Loader2, RefreshCw, Sparkles } from 'lucide-react';
import { googleJson, googleRequest, pickGoogleFiles } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';
import { keyBoxes, keyProblem, keySummary } from '@/lib/classroomGrading.mjs';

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

function Box({ box, value, onChange }) {
  const off = !value.graded;
  return (
    <div className="grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_auto] gap-2 items-start py-2.5"
      style={{ borderTop: '1px dashed var(--border)', opacity: off ? 0.6 : 1 }}>
      <label className="flex items-start gap-2 text-[13px]" style={heading}>
        <input type="checkbox" checked={!off} onChange={(e) => onChange({ graded: e.target.checked })} className="mt-0.5"
          aria-label={`Grade box ${box.number}`} />
        <span><b>Box {box.number}</b>{box.label ? `: ${box.label}` : ''}</span>
      </label>
      <div>
        <input value={value.answer} disabled={off} onChange={(e) => onChange({ answer: e.target.value })}
          aria-label={`Answer for box ${box.number}`} placeholder={value.kind === 'open' ? 'What a full answer must say' : 'The answer'}
          className="w-full rounded-lg px-2.5 py-1.5 text-[13px] outline-none" style={field} />
        {box.unsure && !off && <p className="text-[12px] mt-1" style={{ color: 'var(--amber)' }}>Lulia is not sure: {box.unsure}</p>}
        {box.why_off && off && <p className="text-[12px] mt-1" style={{ color: 'var(--text-mid)' }}>{box.why_off}</p>}
      </div>
      <div className="flex items-center gap-2 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
        <label className="flex items-center gap-1">
          <input type="checkbox" checked={value.kind === 'open'} disabled={off} onChange={(e) => onChange({ kind: e.target.checked ? 'open' : 'exact' })} />
          Sentence
        </label>
        <input type="number" min="0.5" max="100" step="0.5" value={value.points} disabled={off}
          onChange={(e) => onChange({ points: e.target.value })} aria-label={`Points for box ${box.number}`}
          className="w-14 rounded-lg px-1.5 py-1 text-[13px] text-center outline-none" style={field} />
        pt
      </div>
    </div>
  );
}

/** The whole setup for one Classroom assignment made from the teacher's own slides. */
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

  const choose = () => run('choose', async () => {
    let picked;
    try {
      picked = await pickGoogleFiles([state.file.id], 'Select your slides, then press Select');
    } catch (e) {
      throw e?.status ? e : new Error('Google’s chooser did not open. Try again.');
    }
    if (!picked.length) return;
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
  const problem = state?.setup ? keyProblem(boxes) : '';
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
          These are your own slides, so Lulia needs to learn them once before it can grade them.
          {slidesUrl && <> <a href={slidesUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline" style={{ color: 'var(--teal)' }}><GoogleIcon product="slides" size={16} /> Open the slides <ExternalLink className="w-3 h-3" aria-hidden /></a></>}
        </p>
      </div>
      {error && <p role="status" className="text-[13px] rounded-xl px-3.5 py-2.5 mb-3" style={{ background: 'var(--amber-bg)', color: 'var(--red)' }}>{error}</p>}

      {!state.opened && !state.setup && (
        <Step n={1} title="Let Lulia open your slides">
          <p className="text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
            Google lets Lulia open a file only after you choose it. The chooser opens on just this file: select it, then press Select.
          </p>
          <button type="button" className={primary} disabled={!!busy} onClick={choose}>
            {busy === 'choose' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <GoogleIcon product="slides" size={18} onColor />} Choose my slides
          </button>
        </Step>
      )}

      {state.opened && !state.setup && (
        <Step n={2} title="Find the answer boxes">
          <p className="text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
            Lulia finds every box students type in and drafts an answer for each from the slides&apos;
            own words. You check it next. Boxes for a name are left out.
          </p>
          <button type="button" className={primary} disabled={!!busy} onClick={start}>
            {busy === 'start' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <Sparkles className="w-4 h-4" aria-hidden />}
            {busy === 'start' ? 'Reading your slides…' : 'Find the boxes'}
          </button>
        </Step>
      )}

      {state.setup && (
        <>
          <div className="p-5 mb-3" style={card}>
            <h3 className="text-[15px] font-bold mb-1" style={heading}>{state.setup.checked ? 'The key' : '3. Check the key'}</h3>
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              {state.setup.checked
                ? 'Change an answer or points and save. Papers graded before are marked again when you grade them next.'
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
                {busy === 'again' ? 'Reading your slides again…' : 'Read the slides again'}
              </button>
            )}
          </div>
          {state.setup.slides.map((slide) => (
            <div key={slide.slide} className="px-5 py-3 mb-3" style={card}>
              <p className="text-[12px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>Slide {slide.slide}</p>
              <p className="text-[12.5px] mb-1 line-clamp-3" style={{ color: 'var(--text-mid)' }}>{slide.words.join(' · ')}</p>
              {slide.boxes.map((box) => (
                <Box key={box.number} box={box} value={boxes.find((b) => b.number === box.number)} onChange={(patch) => change(box.number, patch)} />
              ))}
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-3 mb-6">
            <button type="button" className={primary} disabled={!!busy || !!problem} onClick={save}>
              {busy === 'save' ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden /> : <KeyRound className="w-4 h-4" aria-hidden />}
              {saveLabel || (state.setup.checked ? 'Save the key' : 'Save the key and start grading')}
            </button>
            <span className="text-[12.5px]" style={{ color: problem ? 'var(--red)' : 'var(--text-mid)' }}>{problem || keySummary(boxes)}</span>
          </div>
        </>
      )}
    </div>
  );
}
