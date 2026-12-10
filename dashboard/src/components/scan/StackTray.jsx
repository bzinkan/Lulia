'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import Link from 'next/link';
import { AlertTriangle, CheckCircle, FileQuestion, FileText, Lightbulb, Loader2, Trash2, Upload, X } from 'lucide-react';
import { apiFetch, apiUpload } from '@/lib/api';
import OwnSheetEditor from '@/components/ownSheets/OwnSheetEditor';
import { useCloseGuard } from '@/components/CloseGuard';
import {
  NOT_LULIA, PAGE_KINDS, SIDES, canGrade, fileLine, gradeBlock, headline, kindSheets, pagesWords, papersToGrade, readingLine,
  scanTip, sheetGroups, showNotLulia, startingClass, startingKind, uncodedLine, whyNotYet,
} from '@/lib/scanCheck.mjs';

// The stack on its way to being graded (Phase 133). Scans are added one after another, as many as it
// takes (a one-sided scanner gives a PDF a side), and each time Lulia says whose papers are here and
// what is missing. Nothing is graded until Grade is pressed.

const TONE = {
  good: { background: 'rgba(107,160,138,0.12)', border: '1px solid rgba(107,160,138,0.4)', color: 'var(--green-text)', Icon: CheckCircle },
  wait: { background: 'var(--amber-bg)', border: '1px solid rgba(217,119,6,0.3)', color: 'var(--amber)', Icon: AlertTriangle },
  bad: { background: 'var(--red-bg)', border: '1px solid rgba(239,68,68,0.3)', color: 'var(--red)', Icon: AlertTriangle },
};
const button = 'inline-flex items-center justify-center gap-1.5 rounded-xl px-3.5 py-[9px] text-[13px] font-bold';

// One scan goes straight to storage through a signed address, so a large PDF
// never passes through the API. If storage cannot be reached from this browser,
// the same file is sent through the API instead, and the unused place is given back.
async function sendScan(batchId, file) {
  let slot = null;
  try {
    slot = await apiFetch(`/api/v1/scan-batches/${batchId}/uploads`, {
      method: 'POST',
      body: JSON.stringify({ filename: file.name, content_type: file.type || 'application/octet-stream' }),
    });
    const put = await fetch(slot.upload_url, { method: 'PUT', headers: slot.upload_headers || {}, body: file });
    if (!put.ok) throw new Error(`Upload ${put.status}`);
  } catch {
    const form = new FormData();
    form.append('file', file);
    await apiUpload(`/api/v1/scan-batches/${batchId}/files`, form);
    if (slot) await apiFetch(`/api/v1/scan-batches/${batchId}/files/${slot.file_id}`, { method: 'DELETE' }).catch(() => {});
  }
}

function Lines({ title, items, limit = 6 }) {
  const [all, setAll] = useState(false);
  if (!items.length) return null;
  const shown = all ? items : items.slice(0, limit);
  return (
    <div className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
      <p className="font-bold" style={{ color: 'var(--text-dark)' }}>{title}</p>
      <ul className="mt-0.5 space-y-0.5">{shown.map((text, i) => <li key={`${i}-${text}`}>{text}</li>)}</ul>
      {items.length > limit && !all && (
        <button type="button" className="font-bold mt-0.5" style={{ color: 'var(--coral)' }} onClick={() => setAll(true)}>Show all {items.length}</button>
      )}
    </div>
  );
}

function Sides({ sides, onChoose, busy }) {
  const [how, setHow] = useState(sides.chosen || sides.offers[0]);
  return (
    <div className="rounded-xl p-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>How did the second side come out?</p>
      <div role="radiogroup" aria-label="How did the second side come out?" className="grid sm:grid-cols-2 gap-2 my-2">
        {sides.offers.map((key) => (
          <button
            key={key} type="button" role="radio" aria-checked={how === key} onClick={() => setHow(key)}
            className="text-left rounded-xl px-3 py-2"
            style={{ border: `1.5px solid ${how === key ? 'var(--teal)' : 'var(--border)'}`, background: how === key ? 'rgba(78,140,150,0.08)' : 'white' }}
          >
            <span className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{SIDES[key][0]}</span>
            <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>{SIDES[key][1]}</span>
          </button>
        ))}
      </div>
      <button type="button" className={`action-primary ${button}`} disabled={busy} onClick={() => onChoose(how)}>Put the sides together</button>
    </div>
  );
}

const field = 'mt-1 w-full rounded-xl px-2.5 py-2 text-[13px] outline-none';
const fieldStyle = { border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' };

// A worksheet of the teacher's own, chosen for a stack's pages with no code, before any page is read (Phase 189):
// the key Lulia wrote and every place a name is written, the same check an uploaded worksheet gets. Opened from
// the stack so the teacher never leaves it. `onReady` runs when the sheet can be graded from a scan.
function SheetCheck({ assignmentId, made, onClose, onReady }) {
  const [sheet, setSheet] = useState(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    setFailed(false);
    try {
      setSheet(await apiFetch(`/api/v1/own-sheets/${assignmentId}`));
    } catch {
      setFailed(true);
    }
  }, [assignmentId]);
  useEffect(() => { load(); }, [load]);
  const [keyUnsaved, setKeyUnsaved] = useState(false);
  const { requestClose, guard } = useCloseGuard(keyUnsaved, onClose, { what: 'your changes to the key' });
  if (typeof document === 'undefined') return null;
  return createPortal(
    <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-[70]" onClick={requestClose}>
      <div
        className="rounded-card w-full max-w-5xl mx-4 max-h-[92vh] overflow-y-auto p-5" role="dialog" aria-modal="true" aria-label="Check this worksheet"
        style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }} onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 mb-3">
          <div>
            <h3 className="font-serif text-[21px] leading-tight" style={{ color: 'var(--text-dark)' }}>Check this worksheet</h3>
            <p className="text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
              {made
                ? 'This is your worksheet as Lulia took it from the stack: the print every copy shares, so nobody’s writing is on it. Check the answer key it wrote, and drag a box over every place students write their name.'
                : 'Check its answer key, and drag a box over every place students write their name.'}
              {' '}Names are covered before any page is graded.
            </p>
          </div>
          <button type="button" onClick={requestClose} aria-label="Close" style={{ color: 'var(--text-light)' }}><X className="w-5 h-5" /></button>
        </div>
        {guard}
        {!sheet && !failed && (
          <p className="text-[13px] flex items-center gap-2" style={{ color: 'var(--text-mid)' }}><Loader2 className="w-4 h-4 animate-spin" /> Opening the worksheet…</p>
        )}
        {failed && (
          <p className="text-[13px]" style={{ color: 'var(--red)' }} role="alert">
            The worksheet could not be opened.{' '}
            <button type="button" className="font-bold underline" onClick={load}>Try again</button>
          </p>
        )}
        {sheet && (
          <>
            <OwnSheetEditor sheet={sheet} onSaved={setSheet} onUnsaved={setKeyUnsaved} />
            <div className="flex flex-wrap items-center gap-3 mt-4 pt-4" style={{ borderTop: '1px solid var(--border)' }}>
              <button type="button" className={`action-primary ${button}`} disabled={!sheet.ready} onClick={onReady}>
                Line the pages up with it
              </button>
              {!sheet.ready && <span className="text-[12px]" style={{ color: '#B7791F' }}>{sheet.reason}</span>}
            </div>
          </>
        )}
      </div>
    </div>,
    document.body,
  );
}

// Pages with no Lulia code (Phase 181): copies printed without codes, or a sheet Lulia did not make. The card
// asks one thing first, "What are these pages?", because that is what a teacher knows. A sheet made in Lulia is
// picked from a list; one that is not is graded from the stack itself (Phase 189), and the card says how in three
// steps. The page never asks a teacher to "make" a sheet: they scanned papers to have them graded. Lulia lines
// each page up with the sheet's own pages, with no AI, and grades what lines up exactly.
function Uncoded({ batchId, uncoded, openClassId, busy, onChosen, errorText, said }) {
  const line = uncodedLine(uncoded);
  const chosen = uncoded.chosen;
  const [editing, setEditing] = useState(!chosen);
  const [choices, setChoices] = useState(null);
  const [failed, setFailed] = useState(false);
  const [sheetId, setSheetId] = useState(chosen?.assignment_id || '');
  const [kind, setKind] = useState(() => startingKind({ chosen, sheets: null, said }));     // 'lulia', 'other' or '' (not said yet)
  const [kindPicked, setKindPicked] = useState(false);
  const [classId, setClassId] = useState('');
  const [classPicked, setClassPicked] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [looking, setLooking] = useState(false);       // the chosen worksheet's key and name box, open to check

  const load = useCallback(async () => {
    setFailed(false);
    try {
      const near = openClassId ? `?class_id=${encodeURIComponent(openClassId)}` : '';
      setChoices(await apiFetch(`/api/v1/scan-batches/${batchId}/plain-sheets${near}`));
    } catch {
      setFailed(true);
    }
  }, [batchId, openClassId]);
  useEffect(() => { if (editing && !choices) load(); }, [editing, choices, load]);

  const sheets = choices?.sheets || [];
  const classes = choices?.classes || [];
  const sheet = sheets.find((s) => s.assignment_id === sheetId) || null;
  // The question opens on what was chosen before, or on the only answer there can be, until the teacher answers.
  useEffect(() => {
    if (!choices || kindPicked) return;
    setKind(startingKind({ chosen, sheets: choices.sheets || [], said }));
  }, [choices, chosen, kindPicked, said]);
  function pickKind(next) {
    setKind(next); setKindPicked(true); setError(null);
    if (!kindSheets(sheets, next).some((s) => s.assignment_id === sheetId)) setSheetId('');
  }
  // The class follows the sheet until the teacher picks one.
  useEffect(() => {
    if (!choices || classPicked) return;
    setClassId(startingClass({ chosen, sheet, openClassId, classes }));
  }, [choices, sheet, chosen, openClassId, classes, classPicked]);

  async function choose(assignmentId) {
    setSaving(true); setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batchId}/plain`, {
        method: 'PUT',
        body: JSON.stringify({ assignment_id: assignmentId || null, class_id: assignmentId ? classId || null : null }),
      });
      setEditing(false);
      onChosen();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setSaving(false);
    }
  }

  // A worksheet Lulia did not make, with no blank copy to upload (Phase 189): what every copy in the stack has in
  // common is the worksheet, so Lulia takes it from these pages, reads it, and chooses it for them.
  async function make() {
    setSaving(true); setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batchId}/plain/make-sheet`, { method: 'POST', body: JSON.stringify({ class_id: classId || null }) });
      setEditing(false);
      onChosen();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setSaving(false);
    }
  }

  // The teacher checked the chosen worksheet's key and name box: line the pages up with it now.
  async function lineUp() {
    setLooking(false); setSaving(true); setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batchId}/plain`, {
        method: 'PUT',
        body: JSON.stringify({ assignment_id: chosen.assignment_id, class_id: chosen.class_id || null }),
      });
      onChosen();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setSaving(false);
    }
  }

  if (!line) return null;
  const offered = kindSheets(sheets, kind);          // the sheets this answer can be: Lulia's, or the teacher's own
  const blocked = offered.filter((s) => !s.ready);
  const materials = classId || openClassId ? `/classes/${classId || openClassId}?tab=materials` : '/classes';
  const fresh = kind === 'other' && !sheetId;       // a worksheet Lulia has not seen: taken from the stack first
  const why = whyNotYet({ kind, sheet, sheetId, classId, classes: choices ? classes : null });
  const none = kind === 'lulia' && !offered.length;       // nothing made in Lulia to pick: no class or button to show
  const picker = (label, first) => (
    <label className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
      {label}
      <select aria-label={label} value={sheetId} onChange={(e) => setSheetId(e.target.value)} className={field} style={fieldStyle}>
        <option value="">{first}</option>
        {sheetGroups(offered).map((g) => (
          <optgroup key={g.label} label={g.label}>
            {g.sheets.map((s) => (
              <option key={s.assignment_id} value={s.assignment_id} disabled={!s.ready} title={s.reason || undefined}>
                {s.title}{s.ready ? '' : ' (cannot be graded from a scan)'}
              </option>
            ))}
          </optgroup>
        ))}
      </select>
    </label>
  );
  return (
    <div className="rounded-xl p-3 space-y-2.5" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <div className="flex gap-2.5">
        <FileQuestion className="w-5 h-5 shrink-0 mt-0.5" style={{ color: 'var(--teal)' }} />
        <div>
          <p className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>{line.title}</p>
          <p className="text-[13px]" style={{ color: line.failed ? 'var(--red)' : 'var(--text-mid)' }} role={line.failed ? 'alert' : undefined}>{line.detail}</p>
        </div>
      </div>

      {chosen && !editing && (
        <div className="flex flex-wrap items-center gap-3 pl-7">
          {line.setup && (
            <button type="button" className={`action-primary ${button}`} disabled={busy || saving} onClick={() => setLooking(true)}>
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              Check the key and the name
            </button>
          )}
          <button type="button" className="text-[13px] font-bold" style={{ color: 'var(--coral)' }} disabled={busy || saving} onClick={() => setEditing(true)}>{chosen.made ? 'Change my answer' : 'Change the sheet'}</button>
          <button type="button" className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }} disabled={busy || saving} onClick={() => choose(null)}>Don’t grade these pages</button>
        </div>
      )}
      {chosen && !editing && error && <p className="pl-7 text-[13px]" style={{ color: 'var(--red)' }} role="alert">{error}</p>}
      {looking && chosen && <SheetCheck assignmentId={chosen.assignment_id} made={!!chosen.made} onClose={() => setLooking(false)} onReady={lineUp} />}

      {editing && (
        <div className="pl-7 space-y-2.5">
          {!choices && !failed && (
            <p className="text-[13px] flex items-center gap-2" style={{ color: 'var(--text-mid)' }}><Loader2 className="w-4 h-4 animate-spin" /> Finding your sheets…</p>
          )}
          {failed && (
            <p className="text-[13px]" style={{ color: 'var(--red)' }} role="alert">
              Your sheets could not be loaded.{' '}
              <button type="button" className="font-bold underline" onClick={load}>Try again</button>
            </p>
          )}
          {choices && (
            <>
              <div>
                <p className="text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>What are these pages?</p>
                <div role="radiogroup" aria-label="What are these pages?" className="grid sm:grid-cols-2 gap-2 mt-1">
                  {Object.entries(PAGE_KINDS).map(([key, [name, about]]) => (
                    <button
                      key={key} type="button" role="radio" aria-checked={kind === key} disabled={busy || saving} onClick={() => pickKind(key)}
                      className="text-left rounded-xl px-3 py-2"
                      style={{ border: `1.5px solid ${kind === key ? 'var(--teal)' : 'var(--border)'}`, background: kind === key ? 'rgba(78,140,150,0.08)' : 'white' }}
                    >
                      <span className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{name}</span>
                      <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>{about}</span>
                    </button>
                  ))}
                </div>
              </div>

              {kind === 'lulia' && (offered.length > 0
                ? picker('Which sheet are they?', 'Choose a sheet')
                : <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>You have no finished sheets made in Lulia yet. If these are a publisher’s or your own, choose Not a Lulia sheet.</p>)}
              {/* A worksheet of the teacher's own that Lulia already has (uploaded, or graded from a stack before) is
                  picked here, so the same quiz scanned again is not kept twice. */}
              {kind === 'other' && offered.length > 0 && picker('Has Lulia seen this worksheet before?', 'No, this is the first time')}
              {kind && <Lines title="Greyed out, and why" items={blocked.map((s) => `${s.title}: ${s.reason}`)} limit={3} />}

              {fresh && (
                <div className="rounded-xl p-3" style={{ background: 'var(--cream)' }}>
                  <p className="text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>How Lulia grades a sheet it did not make</p>
                  <ol className="mt-1 space-y-1 pl-5 list-decimal text-[13px]" style={{ color: 'var(--text-mid)' }}>
                    <li>It takes the blank worksheet from your copies: the print every copy shares, with nobody’s writing. About a minute, and it needs at least 6 copies.</li>
                    <li>It reads the questions and writes an answer key. You check the key and show where students write their name.</li>
                    <li>It grades every paper you scanned. Nothing new is made for students.</li>
                  </ol>
                  <p className="text-[12px] mt-1.5" style={{ color: 'var(--text-mid)' }}>
                    Have a clean blank copy? <Link href={materials} className="font-bold" style={{ color: 'var(--coral)' }}>Upload it in Materials</Link> instead, then pick it here.
                  </p>
                </div>
              )}

              {/* The class is asked with or without a sheet to choose: a worksheet taken from these pages needs it too. */}
              {kind && !none && classes.length > 0 && (
                <label className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>
                  Which class are they from?
                  <select aria-label="Which class the pages with no code are from" value={classId} onChange={(e) => { setClassId(e.target.value); setClassPicked(true); }} className={field} style={fieldStyle}>
                    <option value="">Choose a class</option>
                    {classes.map((c) => <option key={c.class_id} value={c.class_id}>{c.name}</option>)}
                  </select>
                </label>
              )}
              {kind && !none && classes.length > 1 && (
                <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
                  Papers from two of your classes in this stack? Choose either class. {uncoded.reads_names
                    ? 'A paper goes to the class of the student whose name is on it, and you can change any name after grading.'
                    : 'After grading, you say whose each paper is from any of your classes, and it goes to that student’s class.'}
                  {' '}A page of a different sheet is not read.
                </p>
              )}
              {error && <p className="text-[13px]" style={{ color: 'var(--red)' }} role="alert">{error}</p>}
              <div className="flex flex-wrap items-center gap-3">
                {kind && !none && (
                  <button type="button" className={`action-primary ${button}`} disabled={busy || saving || !!why} onClick={() => (fresh ? make() : choose(sheetId))}>
                    {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                    {fresh ? 'Grade these papers' : 'Line them up with this sheet'}
                  </button>
                )}
                {/* A grey button says why: with no reason beside it, it reads as something broken. */}
                {kind && !none && why && !saving && <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>{why}</span>}
                {chosen && (
                  <button type="button" className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }} disabled={saving} onClick={() => setEditing(false)}>Keep “{chosen.title}”</button>
                )}
              </div>
              {kind && !none && (
                <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>
                  No AI reads anything to line pages up. A page that does not line up exactly is not read. Names are covered before any page is graded
                  {uncoded.reads_names ? '. Only the picture of the name line is read, to find the student, and you check it.' : ', and you say whose each paper is.'}
                </p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

function Report({ check, only, setOnly, onSides, busy, plain }) {
  const line = headline(check);
  const tone = TONE[line.tone];
  const said = line.tone === 'bad' && check.problems?.length === 1 && line.detail === check.problems[0].note;
  const problems = (said ? [] : check.problems || [])
    .filter((p) => !(p.status === 'needs_pairing' && check.sides?.waiting));      // the question above says it
  const wholeSide = check.sheets?.some((s) => s.missing_from_all.length) && check.incomplete.length === check.papers;
  return (
    <div className="space-y-3">
      {!line.card && (
        <div className="rounded-xl p-3 flex gap-2.5" style={{ background: tone.background, border: tone.border }} role="status">
          <tone.Icon className="w-5 h-5 shrink-0 mt-0.5" style={{ color: tone.color }} />
          <div>
            <p className="text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>{line.title}</p>
            {line.detail && <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>{line.detail}</p>}
          </div>
        </div>
      )}

      {check.sides?.waiting > 0 && <Sides sides={check.sides} onChoose={onSides} busy={busy} />}

      {uncodedLine(check.uncoded) && <Uncoded key={check.uncoded.chosen?.assignment_id || 'none'} uncoded={check.uncoded} busy={busy} {...plain} />}

      {scanTip(check) && (
        <p className="text-[13px] rounded-xl px-3 py-2 flex gap-2" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
          <Lightbulb className="w-4 h-4 shrink-0 mt-0.5" style={{ color: 'var(--mustard)' }} />
          <span>{scanTip(check)}</span>
        </p>
      )}

      {check.sheets?.length > 0 && (
        <div className="space-y-1">
          {check.sheets.map((s) => (
            <p key={s.assignment_id} className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              <b style={{ color: 'var(--text-dark)' }}>{s.title}</b>
              {s.classes.length ? ` · ${s.classes.join(', ')}` : ''} · {s.papers} {s.papers === 1 ? 'paper' : 'papers'}
            </p>
          ))}
        </div>
      )}
      {check.sheets?.length > 1 && (
        <label className="block text-[13px]" style={{ color: 'var(--text-mid)' }}>
          This stack has {check.sheets.length} different sheets. Grade
          <select
            aria-label="Which sheets to grade" value={only} onChange={(e) => setOnly(e.target.value)}
            className="ml-2 rounded-xl px-2 py-1.5 text-[13px] outline-none max-w-full" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
          >
            <option value="">all of them</option>
            {check.sheets.map((s) => <option key={s.assignment_id} value={s.assignment_id}>only {s.title}</option>)}
          </select>
        </label>
      )}

      <Lines title="Missing a page" items={wholeSide ? [] : (check.incomplete || []).map((p) => `${p.label}: ${pagesWords(p.missing)}`)} />
      <Lines title="Look at these after grading" items={(check.look_at || []).map((p) => `${p.label}: ${p.notes.join(' ')}`)} />
      {(check.absent || []).map((a) => (
        <p key={`${a.assignment_id}-${a.class}`} className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
          <b style={{ color: 'var(--text-dark)' }}>Not in this stack{a.class ? ` (${a.class})` : ''}:</b> {a.students.join(', ')}
        </p>
      ))}
      {problems.length > 0 && (
        <div className="rounded-xl p-3 space-y-1.5" style={{ background: 'var(--amber-bg)' }}>
          {problems.map((p) => (
            <p key={`${p.status}-${p.note}`} className="text-[13px]" style={{ color: 'var(--text-dark)' }}>
              <AlertTriangle className="w-3.5 h-3.5 inline mr-1" style={{ color: 'var(--amber)' }} />
              <b>{p.count} {p.count === 1 ? 'page' : 'pages'}:</b> {p.note}{p.where ? <span style={{ color: 'var(--text-mid)' }}> ({p.where})</span> : null}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

export default function StackTray({ batch, onBatch, onGrading, startOver, errorText, openClassId }) {
  const [sending, setSending] = useState('');           // what is being uploaded, '' when nothing is
  const [error, setError] = useState(null);
  const [over, setOver] = useState(false);
  const [only, setOnly] = useState('');
  const [starting, setStarting] = useState(false);
  // The teacher's word that this stack is not Lulia sheets, said before a file is added or while it is read.
  const [notLulia, setNotLulia] = useState(!!batch?.no_codes);
  const [saying, setSaying] = useState(false);
  const input = useRef(null);
  const timer = useRef(null);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; clearTimeout(timer.current); };
  }, []);

  const refresh = useCallback(async (batchId) => {
    const d = await apiFetch(`/api/v1/scan-batches/${batchId}`);
    if (mounted.current) onBatch(d);
    return d;
  }, [onBatch]);

  // Ask for a check (or, with post false, wait for one already asked for), then look until it is done.
  // A file that arrived as the last check ended is checked too.
  const check = useCallback(async (batchId, body, tries = 0, post = true) => {
    if (post) await apiFetch(`/api/v1/scan-batches/${batchId}/check`, { method: 'POST', body: JSON.stringify(body || {}) });
    const look = async () => {
      let d = null;
      try { d = await refresh(batchId); } catch { /* a missed look is tried again */ }
      if (!mounted.current) return;
      if (d && d.status !== 'checking') {
        if (d.status === 'open' && tries < 2 && (d.file_list || []).some((f) => !f.read)) check(batchId, null, tries + 1).catch(() => {});
        return;
      }
      clearTimeout(timer.current);
      timer.current = setTimeout(look, 1200);
    };
    await look();
  }, [refresh]);

  // Opened again from its address before it was graded: carry on where it was.
  const resumed = useRef(false);
  useEffect(() => {
    if (resumed.current || !batch) return;
    resumed.current = true;
    if (batch.status === 'checking' || (batch.files > 0 && !batch.checked)) check(batch.batch_id).catch((e) => setError(errorText(e)));
  }, [batch, check, errorText]);

  const stackId = batch?.batch_id;
  const kept = batch?.no_codes;
  useEffect(() => { if (stackId) setNotLulia(!!kept); }, [stackId, kept]);

  // Say the stack is not Lulia sheets, or take it back. With no stack yet it is kept for the first file; with one,
  // the reader is told at once, and the pages it has not reached get the quick look.
  async function say(value) {
    setNotLulia(value); setError(null);
    if (!stackId) return;
    setSaying(true);
    try {
      const was = batch.status;
      const d = await apiFetch(`/api/v1/scan-batches/${stackId}/no-codes`, { method: 'PUT', body: JSON.stringify({ no_codes: value }) });
      // Taken back after a quick look: the files are read again in full, so wait for that as for any check.
      if (d.status === 'checking' && was !== 'checking') await check(stackId, null, 0, false);
      else await refresh(stackId);
    } catch (e) {
      if (mounted.current) { setNotLulia(!value); setError(errorText(e)); }
    } finally {
      if (mounted.current) setSaying(false);
    }
  }

  async function add(files) {
    const chosen = files.filter((f) => f.type === 'application/pdf' || f.type.startsWith('image/') || /\.(pdf|jpe?g|png)$/i.test(f.name));
    if (!chosen.length) {
      if (files.length) setError('Add a PDF, or pictures of the pages (JPEG or PNG).');
      return;
    }
    setError(null);
    resumed.current = true;
    let id = batch?.batch_id;
    try {
      setSending('Getting ready');
      if (!id) id = (await apiFetch('/api/v1/scan-batches', { method: 'POST', body: JSON.stringify(notLulia ? { no_codes: true } : {}) })).batch_id;
      const ordered = [...chosen].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
      for (let i = 0; i < ordered.length; i += 1) {
        setSending(ordered.length > 1 ? `Sending ${i + 1} of ${ordered.length}` : `Sending ${ordered[i].name}`);
        await sendScan(id, ordered[i]);
      }
      setSending('');
      await check(id);
    } catch (e) {
      setError(errorText(e));
      setSending('');
      if (id) refresh(id).catch(() => {});
    }
    if (input.current) input.current.value = '';
  }

  async function remove(fileId) {
    setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/files/${fileId}`, { method: 'DELETE' });
      const d = await refresh(batch.batch_id);
      if (d.files) await check(batch.batch_id);
    } catch (e) { setError(errorText(e)); }
  }

  async function grade() {
    setStarting(true); setError(null);
    try {
      await apiFetch(`/api/v1/scan-batches/${batch.batch_id}/complete`, { method: 'POST', body: JSON.stringify(only ? { assignment_id: only } : {}) });
      onGrading(batch.batch_id);
    } catch (e) { setError(errorText(e)); setStarting(false); }
  }

  const files = batch?.file_list || [];
  const report = batch?.checked;
  const infos = Object.fromEntries((report?.files || []).map((f) => [f.file_id, f]));
  const reading = batch?.status === 'checking' || !!sending;
  const lining = batch?.status === 'checking' && batch?.plain?.assignment_id;
  const making = batch?.status === 'checking' && !!batch?.plain?.making;      // the worksheet is being taken from the stack
  const codeReading = batch?.status === 'checking' && !sending && !making && !lining;     // the look for codes is running
  const count = report ? papersToGrade(report, only) : 0;
  const line = report ? headline(report) : null;
  const all = line?.tone === 'good';

  return (
    <div className="space-y-3">
      <input ref={input} type="file" accept="image/*,.pdf" multiple className="hidden" onChange={(e) => add(Array.from(e.target.files || []))} />
      <button
        type="button" onClick={() => !sending && input.current?.click()} disabled={!!sending}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); if (!sending) add(Array.from(e.dataTransfer.files || [])); }}
        className={`w-full rounded-2xl text-center transition-colors ${files.length ? 'p-4' : 'p-8'}`}
        style={{ border: `2px dashed ${over ? 'var(--coral)' : 'var(--coral-light)'}`, background: over ? 'var(--cream)' : 'white' }}
      >
        <span className="flex flex-col items-center">
          {sending ? <Loader2 className="w-7 h-7 animate-spin mb-2" style={{ color: 'var(--coral)' }} /> : <Upload className="w-7 h-7 mb-2" style={{ color: 'var(--coral)' }} />}
          <span className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>
            {sending || (files.length ? 'Add another scan' : 'Drop your scans here, or click to choose')}
          </span>
          <span className="text-xs mt-1" style={{ color: 'var(--text-light)' }}>
            {files.length ? 'The other side, or more pages. Nothing is graded until you press Grade.' : 'PDF, JPEG or PNG. Add as many files as you need; nothing is graded until you press Grade.'}
          </span>
        </span>
      </button>

      {/* A teacher who knows these are a publisher's or their own says so, and Lulia does not hunt for its codes. */}
      {showNotLulia({ said: notLulia, files: files.length, sending, codeReading }) && (
        <label className="flex items-start gap-2.5 px-1 cursor-pointer">
          <input
            type="checkbox" className="mt-1 shrink-0" checked={notLulia} disabled={saying || starting || making || !!lining}
            onChange={(e) => say(e.target.checked)}
          />
          <span>
            <span className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{NOT_LULIA.label}</span>
            <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>{NOT_LULIA.about}</span>
          </span>
        </label>
      )}

      {files.length > 0 && (
        <ul className="rounded-xl overflow-hidden" style={{ border: '1px solid var(--border)', background: 'white' }}>
          {files.map((f, i) => (
            <li key={f.file_id} className="flex items-center gap-2.5 px-3 py-2" style={i ? { borderTop: '1px solid var(--border)' } : undefined}>
              <FileText className="w-4 h-4 shrink-0" style={{ color: 'var(--coral)' }} />
              <span className="flex-1 min-w-0">
                <span className="block text-[13.5px] font-semibold truncate" style={{ color: 'var(--text-dark)' }}>{f.filename || `Scan ${i + 1}`}</span>
                <span className="block text-[12px]" style={{ color: 'var(--text-light)' }}>
                  {infos[f.file_id] ? fileLine(infos[f.file_id]) : reading ? 'Reading the pages…' : 'Not read yet'}
                </span>
              </span>
              <button type="button" aria-label={`Remove ${f.filename || `scan ${i + 1}`}`} disabled={reading || starting} onClick={() => remove(f.file_id)} className="p-1.5 rounded-lg disabled:opacity-40" style={{ color: 'var(--text-light)' }}>
                <Trash2 className="w-4 h-4" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {batch?.status === 'checking' && !sending && !making && (
        <p className="text-[13px] flex flex-wrap items-center gap-x-2 gap-y-1" style={{ color: 'var(--text-mid)' }}>
          <Loader2 className="w-4 h-4 animate-spin shrink-0" />
          <span>{readingLine({ lining, said: notLulia })} No AI is used, and nothing is graded yet.</span>
          {codeReading && !notLulia && (
            <button type="button" className="font-bold underline" style={{ color: 'var(--coral)' }} disabled={saying} onClick={() => say(true)}>{NOT_LULIA.skip}</button>
          )}
        </p>
      )}
      {making && !sending && (
        <p className="text-[13px] flex items-center gap-2" style={{ color: 'var(--text-mid)' }}><Loader2 className="w-4 h-4 animate-spin shrink-0" /> Step 1 of 3: taking the blank worksheet from your copies, then reading its questions and writing an answer key. About a minute. Nobody’s writing is kept on it, and nothing is graded yet.</p>
      )}
      {report && !reading && files.length > 0 && (
        <Report
          check={report} only={only} setOnly={setOnly} busy={reading || starting}
          onSides={(sides) => check(batch.batch_id, { sides }).catch((e) => setError(errorText(e)))}
          plain={{ batchId: batch.batch_id, openClassId, errorText, said: notLulia, onChosen: () => check(batch.batch_id, null, 0, false).catch(() => {}) }}
        />
      )}
      {error && <p className="text-sm" style={{ color: 'var(--red)' }} role="alert">{error}</p>}

      {files.length > 0 && (
        <div className="space-y-1.5">
          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button" className={`${all ? 'action-primary' : 'action-secondary'} ${button}`}
              disabled={reading || starting || !canGrade(report, only)} onClick={grade}
            >
              {starting ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
              {all ? `Grade ${count} ${count === 1 ? 'paper' : 'papers'}` : `Grade what is here${count ? ` (${count})` : ''}`}
            </button>
            {!reading && !starting && (
              <button type="button" className="text-[13px] font-bold" style={{ color: 'var(--text-mid)' }} onClick={startOver}>Start over</button>
            )}
          </div>
          {/* Why Grade is grey, when the page has not said so already. */}
          {!reading && !starting && gradeBlock(report, only) && (
            <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>{gradeBlock(report, only)}</p>
          )}
        </div>
      )}
    </div>
  );
}
