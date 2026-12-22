'use client';
// Feedback on writing a class did in Google Docs. The teacher says what to look for, lets Lulia open the Docs (Google asks
// them to choose each one), and Lulia drafts a note and a few comments a paper. Nothing reaches a student until the
// teacher has opened the paper and pressed Send.
import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, CheckCircle, ExternalLink, Loader2, MessageSquarePlus, PenLine, RefreshCw, Send, Trash2, Undo2 } from 'lucide-react';
import GoogleIcon from '@/components/GoogleIcon';
import { useLeaveGuard } from '@/components/ClassContext';
import { googleJson, googleRequest, pickGoogleFiles } from '@/lib/googleIntegrations';
import { allowedGoogleUrl, integrationError } from '@/lib/integrationHandoff.mjs';
import { chooserTip, gradeEach } from '@/lib/classroomGrading.mjs';
import {
  MAX_COMMENT, NOTICE, UNTIL_RETURNED, asSaved, choicesLine, choicesProblem, docsToChoose, draftLabel, draftedLine, newId, nextToRead,
  numbered, paperState, pieces, sendProblem, sentLine, sentenceAt, startChoices, toDraft, toSend, withKind, writingSummary,
} from '@/lib/writingFeedback.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', borderRadius: 14 };
const field = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };
const heading = { color: 'var(--text-dark)' };
const mid = { color: 'var(--text-mid)' };
const light = { color: 'var(--text-light)' };
const primary = 'action-primary inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold disabled:opacity-50';
const second = 'inline-flex items-center gap-2 px-4 py-2 rounded-xl text-[13px] font-bold disabled:opacity-50';
const secondStyle = { background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' };
const TONES = {
  amber: { background: 'var(--amber-bg)', color: 'var(--text-dark)' }, teal: { background: 'rgba(78,140,150,0.12)', color: 'var(--teal)' },
  green: { background: 'var(--green-bg)', color: 'var(--text-dark)' }, red: { background: 'var(--red-bg)', color: 'var(--text-dark)' },
  grey: { background: 'transparent', color: 'var(--text-light)' },
};

function Told({ children, tone }) {
  return children ? <p role="status" className="text-[13px] rounded-xl px-3.5 py-2.5 mb-3" style={tone ? TONES[tone] : { ...card, ...mid }}>{children}</p> : null;
}

const Spin = () => <Loader2 className="w-4 h-4 animate-spin" aria-hidden />;

function DocLink({ url, children }) {
  const safe = allowedGoogleUrl(url);
  return safe ? (
    <a href={safe} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 underline" style={{ color: 'var(--teal)' }}>
      {children} <ExternalLink className="w-3 h-3" aria-hidden />
    </a>
  ) : null;
}

// ---------------------------------------------------------------------------
// What to look for
// ---------------------------------------------------------------------------
function LookFor({ page, busy, error, onSave, onCancel, onChoose }) {
  const [choices, setChoices] = useState(() => startChoices(page));
  const [more, setMore] = useState(Boolean(page.settings?.rubric));
  const option = page.options.find((o) => o.id === choices.kind);
  const problem = choicesProblem(choices);
  const tick = (id) => setChoices((c) => ({ ...c, looks: c.looks.includes(id) ? c.looks.filter((l) => l !== id) : [...c.looks, id] }));
  return (
    <section className="p-5 mb-4" style={card} aria-labelledby="look-for">
      <h3 id="look-for" className="font-serif text-[18px]" style={heading}>What should Lulia look for?</h3>
      <div className="mt-3 flex flex-wrap gap-2" role="radiogroup" aria-label="Kind of writing">
        {page.options.map((o) => (
          <button key={o.id} type="button" role="radio" aria-checked={o.id === choices.kind} onClick={() => setChoices((c) => withKind(page.options, c, o.id))}
            className="px-3.5 py-1.5 rounded-full text-[13px] font-bold"
            style={o.id === choices.kind ? { background: 'var(--action-terracotta)', color: 'white', border: '1px solid transparent' } : secondStyle}>
            {o.label}
          </button>
        ))}
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        {(option?.looks || []).map((l) => (
          <label key={l.id} className="flex items-center gap-2 text-[14px] cursor-pointer" style={heading}>
            <input type="checkbox" className="w-4 h-4" checked={choices.looks.includes(l.id)} onChange={() => tick(l.id)} /> {l.label}
          </label>
        ))}
        {page.band !== 'k1' && (
          <label className="flex items-center gap-2 text-[14px] cursor-pointer" style={heading}>
            <input type="checkbox" className="w-4 h-4" checked={choices.spelling} onChange={(e) => setChoices((c) => ({ ...c, spelling: e.target.checked }))} />
            Spelling and grammar (one comment)
          </label>
        )}
      </div>
      <label className="block mt-4 text-[13px] font-bold" style={mid}>
        Something else to look for (optional)
        <input type="text" maxLength={200} value={choices.own} onChange={(e) => setChoices((c) => ({ ...c, own: e.target.value }))}
          placeholder="Uses two words from our word wall" className="block w-full mt-1 px-3 py-2 rounded-xl text-[14px] font-normal" style={field} />
      </label>
      {more ? (
        <label className="block mt-3 text-[13px] font-bold" style={mid}>
          Your rubric (optional). Lulia looks for what it describes and never scores.
          <textarea maxLength={4000} rows={5} value={choices.rubric} onChange={(e) => setChoices((c) => ({ ...c, rubric: e.target.value }))}
            className="block w-full mt-1 px-3 py-2 rounded-xl text-[14px] font-normal" style={field} />
        </label>
      ) : (
        <button type="button" className="mt-3 text-[13px] underline" style={{ color: 'var(--teal)' }} onClick={() => setMore(true)}>Paste a rubric</button>
      )}
      {!page.noticed && <p className="mt-4 text-[13px] rounded-xl px-3.5 py-2.5" style={TONES.amber}>{NOTICE}</p>}
      {!page.doc.opened && (
        <p className="mt-3 text-[13px]" style={mid}>
          First choose the Doc you gave the class, so Lulia knows which words are yours.
        </p>
      )}
      {error && <p role="alert" className="mt-3 text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {page.doc.opened ? (
          <button type="button" className={primary} disabled={Boolean(busy || problem)} onClick={() => onSave(choices)}>
            {busy === 'setup' ? <Spin /> : <CheckCircle className="w-4 h-4" aria-hidden />} {page.noticed ? 'Save' : 'OK, save'}
          </button>
        ) : (
          <button type="button" className={primary} disabled={Boolean(busy)} onClick={onChoose}>
            {busy === 'choose' ? <Spin /> : <GoogleIcon product="drive" size={18} onColor />} Choose the Docs
          </button>
        )}
        {onCancel && <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)} onClick={onCancel}>Cancel</button>}
        {problem && <span className="text-[13px]" style={light}>{problem}</span>}
      </div>
    </section>
  );
}

// ---------------------------------------------------------------------------
// One paper: the writing and its comments
// ---------------------------------------------------------------------------
/** Where in a line the browser's selection starts or ends: each piece of a line knows where it begins. */
function placeOf(node, offset) {
  const element = node?.nodeType === 3 ? node.parentElement : node;
  const piece = element?.closest?.('[data-start]');
  const line = element?.closest?.('[data-line]');
  if (!line) return null;
  return { line: Number(line.dataset.line), at: piece && node.nodeType === 3 ? Number(piece.dataset.start) + offset : null };
}

function Writing({ passages, items, numbers, picked, active, locked, onPick, onActive }) {
  const pick = (e, passage) => {
    if (locked) return;
    const chosen = window.getSelection();
    if (!chosen?.anchorNode) return;
    const a = placeOf(chosen.anchorNode, chosen.anchorOffset);
    const b = placeOf(chosen.focusNode, chosen.focusOffset);
    if (chosen.isCollapsed) {
      const on = e.target.closest?.('[data-ids]')?.dataset.ids;
      if (on) { onActive(on.split(' ')[0]); return; }
      if (a?.line === passage.n && a.at != null) onPick(passage.n, sentenceAt(passage.text, a.at));
      return;
    }
    // A drag that ran out of this line keeps the part that is in it.
    const ends = [a, b].map((x) => (x?.line === passage.n && x.at != null ? x.at : null));
    const known = ends.filter((x) => x != null);
    if (!known.length) return;
    const [start, end] = known.length === 2 ? [Math.min(...known), Math.max(...known)]
      : (a?.line ?? 0) < passage.n || (b?.line ?? 0) < passage.n ? [0, known[0]] : [known[0], passage.text.length];
    if (end > start) onPick(passage.n, [start, end]);
  };
  return (
    <div className="space-y-3 text-[15px] leading-[1.75]" style={heading}>
      {passages.map((passage) => (passage.given ? (
        <p key={passage.n} className="text-[13px] leading-[1.6] pl-3" style={{ ...light, borderLeft: '3px solid var(--border)' }}>{passage.text}</p>
      ) : (
        <div key={passage.n} className="group relative pr-8">
          {/* eslint-disable-next-line jsx-a11y/no-static-element-interactions, jsx-a11y/click-events-have-key-events */}
          <p data-line={passage.n} onMouseUp={(e) => pick(e, passage)} style={{ cursor: locked ? 'auto' : 'text', overflowWrap: 'anywhere' }}>
            {pieces(passage.text, passage.n, picked?.p === passage.n ? [...items, { id: 'picked', ...picked }] : items).map((piece) => {
              const mine = piece.ids.filter((id) => id !== 'picked');
              const lit = piece.ids.includes('picked') || mine.includes(active);
              return piece.ids.length ? (
                <mark key={piece.start} data-start={piece.start} data-ids={mine.join(' ') || undefined}
                  title={mine.length ? `Comment ${mine.map((id) => numbers[id]).join(' and ')}` : undefined}
                  style={{ background: lit ? 'var(--mustard-light)' : 'rgba(242,205,118,0.42)', color: 'inherit', borderRadius: 3, cursor: mine.length ? 'pointer' : 'text' }}>
                  {piece.text}
                </mark>
              ) : <span key={piece.start} data-start={piece.start}>{piece.text}</span>;
            })}
          </p>
          {!locked && (
            <button type="button" aria-label={`Comment on paragraph ${passage.n}`} title="Comment on this paragraph" onClick={() => onPick(passage.n, [0, passage.text.length])}
              className="absolute right-0 top-0.5 p-1 rounded-lg opacity-40 hover:opacity-100 focus:opacity-100" style={mid}>
              <MessageSquarePlus className="w-4 h-4" aria-hidden />
            </button>
          )}
        </div>
      )))}
    </div>
  );
}

function Grow({ value, onChange, label, disabled, placeholder, autoFocus }) {
  const box = useRef(null);
  useEffect(() => {
    if (!box.current) return;
    box.current.style.height = 'auto';
    box.current.style.height = `${box.current.scrollHeight + 2}px`;
  }, [value]);
  return (
    // eslint-disable-next-line jsx-a11y/no-autofocus
    <textarea ref={box} rows={2} value={value} maxLength={MAX_COMMENT} disabled={disabled} aria-label={label} placeholder={placeholder} autoFocus={autoFocus}
      onChange={(e) => onChange(e.target.value)} className="block w-full px-2.5 py-2 rounded-lg text-[14px] resize-none overflow-hidden disabled:opacity-80" style={field} />
  );
}

function Comment({ item, number, label, name, saysNote, active, placing, locked, onText, onRemove, onPlace, onTick, onActive }) {
  const off = locked || item.sent;
  const sayIt = item.note && saysNote;
  return (
    <li id={`comment-${item.id}`} className="p-3 rounded-xl" onFocus={() => onActive(item.id)}
      style={{ background: 'white', border: `1px solid ${active || placing ? 'var(--teal)' : 'var(--border)'}` }}>
      <div className="flex items-center gap-2 mb-1.5 text-[12px]" style={light}>
        {number && <span className="inline-flex items-center justify-center w-5 h-5 rounded-full text-[11px] font-bold" style={{ background: 'var(--mustard-light)', color: 'var(--text-dark)' }}>{number}</span>}
        <span className="font-bold" style={mid}>{sayIt ? `Say this to ${name.split(' ')[0]}` : item.note ? 'Note on the whole piece' : label || 'Your comment'}</span>
        {item.sent && <span style={{ color: 'var(--teal)' }}>Sent</span>}
        {!off && !item.note && (
          <button type="button" className="ml-auto p-1" aria-label="Remove this comment" title="Remove" onClick={onRemove}><Trash2 className="w-4 h-4" aria-hidden /></button>
        )}
      </div>
      {item.quote && <p className="text-[12.5px] mb-1.5 italic" style={mid}>“{item.quote.length > 110 ? `${item.quote.slice(0, 110)}…` : item.quote}”</p>}
      <Grow value={item.text} disabled={off} label={item.note ? 'The note' : `Comment ${number || ''}`} onChange={onText} />
      {item.why && !item.sent && <p className="mt-1.5 text-[12.5px]" style={{ color: 'var(--red)' }}>{item.why}</p>}
      {!item.note && !item.at && !off && !item.why && <p className="mt-1.5 text-[12.5px]" style={{ color: 'var(--red)' }}>Lulia could not find one place for this comment.</p>}
      {!item.note && !off && (!item.at || item.why || placing) && (
        <button type="button" className="mt-1 text-[13px] underline" style={{ color: 'var(--teal)' }} onClick={onPlace}>
          {placing ? 'Click a sentence in the writing, or press here to stop' : 'Choose its place'}
        </button>
      )}
      {item.note && !off && (
        <label className="mt-2 flex items-center gap-2 text-[12.5px] cursor-pointer" style={mid}>
          <input type="checkbox" checked={item.on !== false} onChange={(e) => onTick(e.target.checked)} />
          {sayIt ? 'Also put it on the Doc' : 'Send this note, on the first sentence'}
        </label>
      )}
    </li>
  );
}

function Review({ classId, paper, page, next, onBack, onNext, onDraftAgain, onChanged }) {
  const url = `/classroom/work/writing/feedback/${encodeURIComponent(paper.feedback.id)}`;
  const [view, setView] = useState(null);
  const [items, setItems] = useState([]);
  const [error, setError] = useState('');
  const [told, setTold] = useState('');
  const [busy, setBusy] = useState('');
  const [active, setActive] = useState('');
  const [placing, setPlacing] = useState('');
  const [picked, setPicked] = useState(null);           // { p, at, quote } the teacher selected for a new comment
  const [fresh, setFresh] = useState('');
  const [band, setBand] = useState(paper.feedback.band);
  const [unsaved, setUnsaved] = useState(false);
  const live = useRef(true);
  const latest = useRef([]);
  const dirty = useRef(false);
  const timer = useRef(null);
  const chain = useRef(Promise.resolve());

  const show = useCallback((v) => { setView(v); setItems(v.items); latest.current = v.items; }, []);

  // Every change is saved as the teacher works; Send waits for the last one.
  const save = useCallback(() => {
    clearTimeout(timer.current);
    if (!dirty.current) return chain.current;
    dirty.current = false;
    chain.current = chain.current.then(async () => {
      try {
        const saved = await googleJson(url, 'PUT', { class_id: classId, items: asSaved(latest.current) });
        if (!live.current || dirty.current) return;
        const known = Object.fromEntries(saved.items.map((i) => [i.id, i]));
        // The words stay as typed; the server may have moved a place to whole words.
        latest.current = latest.current.map((i) => (known[i.id] ? { ...known[i.id], text: i.text } : i));
        setItems(latest.current); setUnsaved(false); setError('');
      } catch (e) {
        dirty.current = true;
        if (live.current) setError(integrationError(e).message);
      }
    });
    return chain.current;
  }, [url, classId]);

  const change = (next_) => {
    latest.current = typeof next_ === 'function' ? next_(latest.current) : next_;
    dirty.current = true;
    setItems(latest.current); setUnsaved(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(save, 800);
  };

  useEffect(() => {
    live.current = true;
    googleRequest(`${url}?class_id=${encodeURIComponent(classId)}`)
      .then((v) => { if (live.current) { show(v); onChanged(paper.id, v); } })
      .catch((e) => { if (live.current) setError(integrationError(e).message); });
    return () => { live.current = false; save(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one paper a mount: the parent gives each its own key
  }, [url]);
  useLeaveGuard(unsaved, async () => { await save(); return !dirty.current || window.confirm('Leave without saving your last change?'); });

  async function run(name, work) {
    setBusy(name); setError(''); setTold('');
    try { await work(); } catch (e) { if (live.current) setError(integrationError(e).message); }
    if (live.current) setBusy('');
  }

  const send = () => run('send', async () => {
    await save();
    if (dirty.current) return;                           // the last change could not be saved, and it says why
    const v = await googleJson(`${url}/send`, 'POST', { class_id: classId });
    if (!live.current) return;
    show(v); onChanged(paper.id, v);
    setTold(v.left_now ? `${v.sent_now} sent. ${v.left_now} not sent: see below.` : `Sent. ${paper.turned_in && !paper.returned ? UNTIL_RETURNED : `${paper.name.split(' ')[0]} can see the comments in the Doc now.`}`);
  });

  const takeBack = () => run('back', async () => {
    let v;
    try {
      v = await googleJson(`${url}/take-back`, 'POST', { class_id: classId });
    } catch (e) {
      const { code, message } = integrationError(e);
      if (code !== 'replied') throw e;
      if (!window.confirm(`${message} Take them back?`)) return;
      v = await googleJson(`${url}/take-back`, 'POST', { class_id: classId, confirm: true });
    }
    if (!live.current) return;
    show(v); onChanged(paper.id, v);
    setTold('Taken back. The comments are off the Doc and still here.');
  });

  const top = (
    <button type="button" onClick={onBack} className="inline-flex items-center gap-1 text-[13px] mb-3" style={mid}>
      <ArrowLeft className="w-4 h-4" aria-hidden /> All students
    </button>
  );
  if (!view) {
    return <>{top}{error ? <Told tone="amber">{error}</Told> : <p className="py-12 flex justify-center items-center gap-2 text-[14px]" style={mid}><Spin /> Opening…</p>}</>;
  }

  const numbers = numbered(items);
  const locked = Boolean(busy) || view.forgotten || view.state === 'unsure';
  const waiting = items.filter((i) => !i.sent && i.on !== false && i.text.trim()).length;
  const problem = view.state === 'unsure' ? '' : sendProblem(items);
  const sorted = [...items].sort((a, b) => (a.note ? -1 : b.note ? 1 : (numbers[a.id] || 99) - (numbers[b.id] || 99)));
  const pickPlace = (p, at) => {
    const quote = view.passages.find((x) => x.n === p).text.slice(...at);
    if (!/[\p{L}\p{N}]/u.test(quote)) return;
    if (placing) {
      change((all) => all.map((i) => (i.id === placing ? { ...i, p, at, quote, why: undefined } : i)));
      setActive(placing); setPlacing('');
    } else setPicked({ p, at, quote });
    window.getSelection()?.removeAllRanges();
  };
  const add = () => {
    const id = newId();
    change((all) => [...all, { id, text: fresh.trim(), ...picked, about: '' }]);
    setPicked(null); setFresh(''); setActive(id);
  };
  return (
    <>
      {top}
      <div className="p-4 mb-3 flex flex-wrap items-center gap-3" style={card}>
        <div className="flex-1 min-w-[220px]">
          <h2 className="font-serif text-[20px] leading-tight" style={heading}>{paper.name}</h2>
          <p className="text-[13px] mt-0.5" style={mid}>
            {page.title} · <DocLink url={view.url}>Open the Doc</DocLink>{unsaved ? ' · Saving…' : ''}
          </p>
        </div>
        {view.sent > 0 && (
          <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)} onClick={takeBack}>
            {busy === 'back' ? <Spin /> : <Undo2 className="w-4 h-4" aria-hidden />} Take back
          </button>
        )}
        {(waiting > 0 || view.state === 'unsure') && !view.forgotten && (
          <button type="button" className={primary} disabled={Boolean(busy || problem)} title={problem || undefined} onClick={send}>
            {busy === 'send' ? <Spin /> : <Send className="w-4 h-4" aria-hidden />} {view.state === 'unsure' ? 'Finish sending' : `Send ${waiting === 1 ? '1 comment' : `${waiting} comments`}`}
          </button>
        )}
        {next && (
          <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)} onClick={onNext}>Next paper <ArrowRight className="w-4 h-4" aria-hidden /></button>
        )}
      </div>
      <Told tone="green">{told}</Told>
      <Told tone="amber">{error}</Told>
      {view.forgotten && <Told>Lulia keeps a student&apos;s writing for two weeks. Draft feedback again to change or add comments.</Told>}
      {problem && waiting > 0 && !told && <Told>{problem}</Told>}
      {!told && waiting > 0 && !problem && paper.turned_in && !paper.returned && <p className="text-[12.5px] mb-3" style={light}>{UNTIL_RETURNED}</p>}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] items-start">
        <section aria-label="The writing" className="p-5" style={{ ...card, background: 'white' }}>
          {!locked && <p className="text-[12.5px] mb-3" style={light}>{placing ? 'Click the sentence this comment is about, or drag over the words.' : 'Click a sentence, or drag over some words, to comment on it.'}</p>}
          <Writing passages={view.passages} items={items} numbers={numbers} picked={picked} active={active || placing} locked={locked} onPick={pickPlace}
            onActive={(id) => { setActive(id); document.getElementById(`comment-${id}`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }} />
        </section>
        <section aria-label="Comments" className="lg:sticky lg:top-4">
          <ul className="space-y-2.5">
            {picked && (
              <li className="p-3 rounded-xl" style={{ background: 'white', border: '2px solid var(--teal)' }}>
                <p className="text-[12.5px] mb-1.5 italic" style={mid}>“{picked.quote.length > 110 ? `${picked.quote.slice(0, 110)}…` : picked.quote}”</p>
                <Grow value={fresh} onChange={setFresh} label="Your comment" placeholder="Your comment" autoFocus />
                <div className="mt-2 flex gap-2">
                  <button type="button" className={primary} disabled={!fresh.trim()} onClick={add}>Add</button>
                  <button type="button" className={second} style={secondStyle} onClick={() => { setPicked(null); setFresh(''); }}>Cancel</button>
                </div>
              </li>
            )}
            {sorted.map((item) => (
              <Comment key={item.id} item={item} number={numbers[item.id]} label={view.labels[item.about]} name={paper.name} saysNote={view.says_note}
                active={active === item.id} placing={placing === item.id} locked={locked} onActive={setActive}
                onText={(text) => change((all) => all.map((i) => (i.id === item.id ? { ...i, text } : i)))}
                onTick={(on) => change((all) => all.map((i) => (i.id === item.id ? { ...i, on } : i)))}
                onRemove={() => change((all) => all.filter((i) => i.id !== item.id))}
                onPlace={() => { setPicked(null); setPlacing((was) => (was === item.id ? '' : item.id)); }} />
            ))}
          </ul>
          {!items.length && !picked && <p className="text-[13px]" style={mid}>Lulia has no comment for this one. Click a sentence to add your own, or draft again.</p>}
          {!page.waiting && (
            <div className="mt-4 flex flex-wrap items-center gap-2 text-[13px]" style={mid}>
              <label className="flex items-center gap-2">Read it as grades
                <select value={band} onChange={(e) => setBand(e.target.value)} className="px-2 py-1 rounded-lg" style={field}>
                  {page.bands.map((b) => <option key={b.id} value={b.id}>{b.label}</option>)}
                </select>
              </label>
              <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)}
                onClick={() => { if (window.confirm('Draft again? The comments here that you have not sent are replaced.')) { dirty.current = false; clearTimeout(timer.current); onDraftAgain(paper, band); } }}>
                <RefreshCw className="w-4 h-4" aria-hidden /> Draft again
              </button>
            </div>
          )}
        </section>
      </div>
    </>
  );
}

// ---------------------------------------------------------------------------
// The assignment
// ---------------------------------------------------------------------------
export default function WritingFeedback({ path, classId, back, onProblem }) {
  const [page, setPage] = useState(null);
  const [error, setError] = useState('');
  const [told, setTold] = useState('');
  const [busy, setBusy] = useState('');
  const [results, setResults] = useState({});
  const [editing, setEditing] = useState(false);
  const [open, setOpen] = useState('');
  const live = useRef(true);
  const stop = useRef(false);
  const problem = useRef(onProblem);
  problem.current = onProblem;

  const load = useCallback(async () => {
    const p = await googleRequest(`${path}/writing?class_id=${encodeURIComponent(classId)}`);
    if (live.current) setPage(p);
    return p;
  }, [path, classId]);

  useEffect(() => {
    live.current = true;
    load().catch((e) => {
      if (!live.current) return;
      const known = integrationError(e);
      if (!problem.current?.(known)) setError(known.message);
    });
    return () => { live.current = false; stop.current = true; };
  }, [load]);

  async function run(name, work) {
    setBusy(name); setError(''); setTold('');
    try { await work(); } catch (e) { if (live.current) setError(integrationError(e).message); }
    if (live.current) setBusy('');
  }

  const choose = (ids) => run('choose', async () => {
    let chosen;
    try {
      chosen = await pickGoogleFiles(ids, 'Select every Doc, then press Select');
    } catch (e) {
      if (live.current) setError(e?.status ? integrationError(e).message : 'Google’s chooser did not open. Try again.');
      return;
    }
    if (!chosen.length) return;
    const left = docsToChoose(await load()).filter((id) => ids.includes(id)).length;
    if (live.current) setTold(left ? `${left} ${left === 1 ? 'Doc is' : 'Docs are'} still to choose.` : 'Lulia can open the Docs.');
  });

  const setUp = (settings) => run('setup', async () => {
    await googleJson(`${path}/writing`, 'PUT', { class_id: classId, settings, notice: true });
    await load();
    if (live.current) setEditing(false);
  });

  const working = (text) => (id, result) => {
    if (live.current) setResults((prev) => ({ ...prev, [id]: result.state === 'grading' ? { state: 'working', text } : result }));
  };
  const keepFailures = (out) => Object.fromEntries(Object.entries(out).filter(([, r]) => r.state === 'failed'));

  const draft = (papers, band) => run('draft', async () => {
    stop.current = false;
    setResults({});
    const out = await gradeEach(papers, {
      grade: async (p) => ({ feedback: await googleJson(`${path}/writing/papers/${encodeURIComponent(p.id)}/draft`, 'POST', { class_id: classId, ...(band ? { band } : {}) }) }),
      readError: integrationError, stopped: () => stop.current, report: working('Reading…'),
    });
    if (!live.current) return;
    setResults(keepFailures(out.results));
    setTold(draftedLine(out));
    await load();
  });

  const sendAll = (papers) => run('send', async () => {
    stop.current = false;
    setResults({});
    const out = await gradeEach(papers, {
      grade: async (p) => {
        const { sent_now, left_now } = await googleJson(`/classroom/work/writing/feedback/${encodeURIComponent(p.feedback.id)}/send`, 'POST', { class_id: classId });
        return { sent_now, left_now };
      },
      readError: integrationError, stopped: () => stop.current, report: working('Sending…'),
    });
    if (!live.current) return;
    setResults(keepFailures(out.results));
    setTold(sentLine(out.results));
    await load();
  });

  if (!page) {
    return (
      <>
        {back}
        {error ? <Told tone="amber">{error}</Told> : (
          <p className="py-12 flex items-center justify-center gap-2 text-[14px]" style={mid}><Spin /> Looking at the class&apos;s Docs…</p>
        )}
      </>
    );
  }

  const paper = page.papers.find((p) => p.id === open);
  if (paper?.feedback && paper.feedback.state !== 'read_yourself') {
    const next = nextToRead(page.papers, paper.id);
    return (
      <Review key={paper.feedback.id} classId={classId} paper={paper} page={page} next={next} onNext={() => setOpen(next.id)}
        onBack={() => { setOpen(''); load().catch(() => {}); }}
        onChanged={(id, v) => setPage((was) => ({ ...was, papers: was.papers.map((p) => (p.id === id ? { ...p, changed: v.sent_now ? false : p.changed, feedback: { ...p.feedback, ...v, comments: v.items.filter((i) => !i.note).length } } : p)) }))}
        onDraftAgain={(p, band) => { setOpen(''); draft([p], band); }} />
    );
  }

  const docs = docsToChoose(page);
  const drafting = toDraft(page.papers);
  const sending = toSend(page.papers);
  const forming = !page.waiting && page.options.length > 0 && (editing || !page.ready);
  return (
    <>
      {back}
      <div className="p-5 mb-4" style={card}>
        <div className="flex flex-wrap items-start gap-3">
          <div className="flex-1 min-w-[240px]">
            <h2 className="font-serif text-[20px] leading-tight" style={heading}>{page.title}</h2>
            <p className="text-[13px] mt-1" style={mid}>{page.course} · <DocLink url={page.url}>Open in Classroom</DocLink></p>
            <p className="text-[13px] mt-1" style={mid}>{writingSummary(page.papers)}</p>
            {page.ready && !forming && <p className="text-[13px] mt-1" style={mid}>{choicesLine(page)}</p>}
            {page.elsewhere > 0 && (
              <p className="text-[12.5px] mt-1" style={light}>
                {page.elsewhere} {page.elsewhere === 1 ? 'student' : 'students'} in this course {page.elsewhere === 1 ? 'is' : 'are'} not on this class&apos;s list.
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            {page.ready && !page.waiting && !forming && (
              <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)} onClick={() => setEditing(true)}><PenLine className="w-4 h-4" aria-hidden /> What to look for</button>
            )}
            <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)} onClick={() => run('reload', async () => { setResults({}); await load(); })}>
              <RefreshCw className={`w-4 h-4 ${busy === 'reload' ? 'animate-spin' : ''}`} aria-hidden /> Check again
            </button>
          </div>
        </div>
        {page.ready && !page.waiting && !forming && (
          <div className="mt-4 flex flex-wrap items-center gap-2">
            {docs.length > 0 && (
              <button type="button" className={primary} disabled={Boolean(busy)} onClick={() => choose(docs)}>
                {busy === 'choose' ? <Spin /> : <GoogleIcon product="drive" size={18} onColor />} Choose {docs.length === 1 ? 'the Doc' : `the ${docs.length} Docs`}
              </button>
            )}
            {drafting.length > 0 && (
              <button type="button" className={docs.length ? second : primary} style={docs.length ? secondStyle : undefined} disabled={Boolean(busy)} onClick={() => draft(drafting)}>
                {busy === 'draft' ? <Spin /> : <PenLine className="w-4 h-4" aria-hidden />} {draftLabel(drafting)}
              </button>
            )}
            {busy === 'draft' && <button type="button" className={second} style={secondStyle} onClick={() => { stop.current = true; }}>Stop</button>}
            {sending.length > 0 && (
              <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)} onClick={() => sendAll(sending)}>
                {busy === 'send' ? <Spin /> : <Send className="w-4 h-4" aria-hidden />} Send the {sending.length} I have read
              </button>
            )}
            {docs.length > 1 && <p className="w-full text-[12.5px]" style={light}>{chooserTip(docs.length)}</p>}
          </div>
        )}
      </div>
      {page.waiting && <Told tone="amber">{page.waiting}</Told>}
      {forming && (
        <LookFor key={page.settings?.kind || 'new'} page={page} busy={busy} error={error} onSave={setUp} onCancel={page.ready ? () => { setEditing(false); setError(''); } : null} onChoose={() => choose(docs)} />
      )}
      {!forming && <Told tone="amber">{error}</Told>}
      <Told>{told}</Told>
      <ul className="space-y-2">
        {page.papers.map((p) => {
          const state = paperState(p, results[p.id]);
          const f = p.feedback;
          const readIt = f && !['read_yourself', 'drafting', 'stopped', 'sending'].includes(f.state);
          const canDraft = page.ready && !page.waiting && p.matched !== false && p.status === 'ready' && !readIt && f?.state !== 'read_yourself';
          return (
            <li key={p.id} className="p-3.5 flex flex-wrap items-center gap-3" style={card}>
              <span className="flex-1 min-w-[180px]">
                <span className="block text-[15px] font-bold" style={heading}>{p.name}</span>
                <span className="block text-[12.5px]" style={light}>
                  {p.late ? 'Late · ' : ''}{!p.turned_in && f ? 'Not turned in yet · ' : ''}{p.url ? <DocLink url={p.url}>Open the Doc</DocLink> : 'No Doc'}
                </span>
              </span>
              <span className="text-[13px] px-2.5 py-1 rounded-lg max-w-[340px]" style={TONES[state.tone]}>{state.text}</span>
              {readIt && (
                <button type="button" className={f.opened ? second : primary} style={f.opened ? secondStyle : undefined} disabled={Boolean(busy)} onClick={() => { setTold(''); setOpen(p.id); }}>
                  {f.opened ? 'Open' : 'Read'}
                </button>
              )}
              {canDraft && (
                <button type="button" className={second} style={secondStyle} disabled={Boolean(busy)} onClick={() => draft([p])}>Draft feedback</button>
              )}
            </li>
          );
        })}
      </ul>
      {!page.papers.length && <Told>No student of this class is in the course yet.</Told>}
    </>
  );
}
