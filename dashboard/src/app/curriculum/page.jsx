'use client';

import { Suspense, useState, useEffect, useRef } from 'react';
import Image from 'next/image';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { ArrowDown, ArrowUp, BookOpen, Loader2, ChevronDown, ChevronRight, Check, Pencil, SkipForward, Plus, Sparkles } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { useAuth } from '@/components/AuthContext';
import OwnUnitsDialog, { gradeLabel } from '@/components/OwnUnitsDialog';
import HmhShelf from '@/components/curriculum/HmhShelf';
import OwnStandards from '@/components/curriculum/OwnStandards';
import StateStandards from '@/components/curriculum/StateStandards';
import PacingMap from '@/components/curriculum/PacingMap';
import { latestFor } from '@/lib/latestFor.mjs';
import { stateFor, stateKey } from '@/lib/standardsShelf.mjs';
import { stateName } from '@/lib/usStates';

const STATES = ['AL','AK','AZ','AR','CA','CO','CT','DE','DC','FL','GA','HI','ID','IL','IN','IA','KS','KY','LA','ME','MD','MA','MI','MN','MS','MO','MT','NE','NV','NH','NJ','NM','NY','NC','ND','OH','OK','OR','PA','RI','SC','SD','TN','TX','UT','VT','VA','WA','WV','WI','WY'];

function plainError(error) {
  const fallback = "Lulia couldn't do that. Check your connection and try again.";
  const match = String(error?.message || '').match(/^API \d+: ([\s\S]*)$/);
  if (!match) return fallback;
  try {
    const body = JSON.parse(match[1]);
    const message = body.error || body.detail;
    return typeof message === 'string' ? message : fallback;
  } catch {
    return fallback;
  }
}

function shortDate(value) {
  if (!value) return '';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

// My Plan is the one plan Next Week follows; every other tab is something it can draw from (Phase 124).
const TABS = ['plan', 'hmh', 'state', 'own'];

export default function CurriculumPage() {
  return <Suspense fallback={null}><Curriculum /></Suspense>;
}

function Curriculum() {
  const { activeClassId, classes, loading: classesLoading } = useClassContext();
  const { teacher } = useAuth();
  const activeClass = classes.find(c => c.class_id === activeClassId);

  const asked = useSearchParams().get('tab');
  const [tab, setTabState] = useState(TABS.includes(asked) ? asked : 'plan');
  function setTab(next) {
    setTabState(next);
    const url = new URL(window.location.href);
    if (next === 'plan') url.searchParams.delete('tab'); else url.searchParams.set('tab', next);
    window.history.replaceState(null, '', url);      // null so the router knows this address too
  }

  // What the bookmark saved for this class, for the HMH tab and its count.
  const [hmhKept, setHmh] = useState({ classId: null, shelf: null, error: '' });
  const hmh = hmhKept.classId === activeClassId ? hmhKept : { shelf: null, error: '' };
  const latestHmh = useRef(null);
  if (!latestHmh.current) latestHmh.current = latestFor();
  latestHmh.current.open(activeClassId);

  async function loadHmh({ quiet = false } = {}) {
    const mine = latestHmh.current.start(activeClassId);
    if (!mine()) return;
    if (!quiet) setHmh({ classId: activeClassId, shelf: null, error: '' });
    try {
      const shelf = await apiFetch(`/api/v1/textbook/classes/${activeClassId}/shelf`);
      if (mine()) setHmh({ classId: activeClassId, shelf, error: '' });
    } catch (e) {
      if (mine()) setHmh((now) => ({ ...now, error: plainError(e) }));
    }
  }

  useEffect(() => {
    if (!activeClassId) return undefined;
    loadHmh();
    // The bookmark saves in another Lulia tab: coming back to this one shows what it saved.
    let last = Date.now();
    const back = () => {
      if (document.visibilityState !== 'visible' || Date.now() - last < 1000) return;      // both events come at once
      last = Date.now();
      loadHmh({ quiet: true });
    };
    window.addEventListener('focus', back);
    document.addEventListener('visibilitychange', back);
    return () => { window.removeEventListener('focus', back); document.removeEventListener('visibilitychange', back); };
  }, [activeClassId]); // eslint-disable-line react-hooks/exhaustive-deps

  // The state whose standards the tab shows: the teacher's own, or another picked for this class on this computer.
  const [picked, setPicked] = useState({ classId: null, state: null });
  useEffect(() => {
    if (!activeClassId) return;
    try { setPicked({ classId: activeClassId, state: window.localStorage.getItem(stateKey(activeClassId)) }); } catch { /* private mode */ }
  }, [activeClassId]);
  const shownState = stateFor(picked.classId === activeClassId ? picked.state : null, teacher?.state_code);
  function pickState(code) {
    setPicked({ classId: activeClassId, state: code });
    try { if (code) window.localStorage.setItem(stateKey(activeClassId), code); else window.localStorage.removeItem(stateKey(activeClassId)); } catch { /* private mode */ }
  }

  const [marks, setMarks] = useState(0);               // raised after a taught mark or a plan change, so every tab reads again
  const [planVersion, setPlanVersion] = useState(0);    // My Plan's pacing map is read again after it is made from HMH
  const [detail, setDetail] = useState(null);          // the open standard, as any tab opens it

  async function loadDetail(code) {
    try {
      const got = await apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/standard?code=${encodeURIComponent(code)}`);
      setDetail((now) => (openRef.current === code ? got : now));
    } catch (e) { if (openRef.current === code) setStandardError(plainError(e)); }
  }
  const openRef = useRef(null);
  function openPanel(code) {
    setStandardError('');
    setDetail(null);
    setOpenCode(code);
    openRef.current = code;
    loadDetail(code);
  }

  const [coverage, setCoverage] = useState(null);
  const [position, setPosition] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [expandedUnit, setExpandedUnit] = useState(null);
  // What is loaded must be for the class that is open now: a slow answer for the class before it is dropped.
  const latest = useRef(null);
  if (!latest.current) latest.current = latestFor();
  latest.current.open(activeClassId);

  // One standard: its wording, sheets and taught mark
  const [standards, setStandards] = useState({});
  const [openCode, setOpenCode] = useState(null);
  const [markingCode, setMarkingCode] = useState(null);
  const [standardError, setStandardError] = useState('');

  // The teacher's own units: null, or { mode, unit }
  const [ownUnits, setOwnUnits] = useState(null);
  const [movingUnit, setMovingUnit] = useState(null);

  // Generate form state
  const [showGenerate, setShowGenerate] = useState(false);
  const [genState, setGenState] = useState('');
  const [genScope, setGenScope] = useState('full_year');
  const [genUnitId, setGenUnitId] = useState('');
  const [unitOptions, setUnitOptions] = useState(null);
  const [unitsLoading, setUnitsLoading] = useState(false);
  const [genError, setGenError] = useState('');
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    setOpenCode(null);
    setOwnUnits(null);
    setStandardError('');
    setShowGenerate(false);
    setCoverage(null);
    setPosition(null);
    setStandards({});
    if (activeClassId) loadData();
  }, [activeClassId]);

  // The units on offer are the chosen state's own topics for this class.
  useEffect(() => {
    if (!showGenerate || !genState || !activeClassId) {
      setUnitOptions(null);
      return undefined;
    }
    let stale = false;
    setUnitsLoading(true);
    setUnitOptions(null);
    setGenError('');
    apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/units?state_code=${encodeURIComponent(genState)}`)
      .then(data => {
        if (stale) return;
        setUnitOptions(data);
        setGenUnitId(current => (data.units.some(u => u.unit_id === current) ? current : ''));
        if (!data.full_year_available) setGenScope('one_unit');
      })
      .catch(e => {
        if (!stale) setGenError(plainError(e));
      })
      .finally(() => {
        if (!stale) setUnitsLoading(false);
      });
    return () => {
      stale = true;
    };
  }, [showGenerate, genState, activeClassId]);

  async function loadData({ quiet = false } = {}) {
    const mine = latest.current.start(activeClassId);
    if (!mine()) return;
    if (!quiet) setLoading(true);
    setLoadError('');
    try {
      const [gapsData, posData] = await Promise.all([
        apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/gaps`),
        apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/position`),
      ]);
      const detail = gapsData?.has_curriculum
        ? await apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/standards`)
        : null;
      if (!mine()) return;
      setCoverage(gapsData);
      setPosition(posData);
      setStandards(detail?.standards || {});
    } catch (e) {
      console.error(e);
      if (mine()) setLoadError(plainError(e));
    } finally {
      if (mine()) setLoading(false);
    }
  }

  async function setStandardTaught(code, taught) {
    if (markingCode) return;
    setMarkingCode(code);
    setStandardError('');
    try {
      await apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/standards/taught`, {
        method: 'PUT',
        body: JSON.stringify({ code, taught }),
      });
      setMarks((n) => n + 1);        // the same mark shows on every tab
      loadHmh({ quiet: true });
      if (openRef.current === code) loadDetail(code);
      await loadData({ quiet: true });
    } catch (e) {
      setStandardError(plainError(e));
    } finally {
      setMarkingCode(null);
    }
  }

  function openGenerate() {
    setGenError('');
    setGenUnitId('');
    setGenScope(coverage?.has_curriculum ? 'one_unit' : 'full_year');
    setGenState(current => current || teacher?.state_code || '');
    setShowGenerate(true);
  }

  const unitChoices = unitOptions?.units || [];
  const chosenUnit = unitChoices.find(u => u.unit_id === genUnitId);
  const canGenerate = unitChoices.length > 0 && (
    genScope === 'full_year' ? unitOptions.full_year_available : Boolean(chosenUnit)
  );

  async function handleGenerate() {
    if (!canGenerate || generating) return;
    setGenerating(true);
    setGenError('');
    try {
      await apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/generate`, {
        method: 'POST',
        body: JSON.stringify({
          state_code: genState,
          scope: genScope,
          unit_id: genScope === 'one_unit' ? genUnitId : null,
        }),
      });
      setShowGenerate(false);
      await loadData();
    } catch (e) {
      setGenError(plainError(e));
    } finally {
      setGenerating(false);
    }
  }

  async function handleJump(calendarId) {
    try {
      await apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/jump`, {
        method: 'POST',
        body: JSON.stringify({ target_calendar_id: calendarId }),
      });
      await loadData({ quiet: true });
    } catch (e) {
      setStandardError(plainError(e));
    }
  }

  async function moveUnit(index, change) {
    const units = coverage?.units || [];
    const target = index + change;
    if (movingUnit || target < 0 || target >= units.length) return;
    const ordered = units.map(u => u.calendar_id);
    [ordered[index], ordered[target]] = [ordered[target], ordered[index]];
    setMovingUnit(units[index].calendar_id);
    setStandardError('');
    try {
      await apiFetch(`/api/v1/classes/${activeClassId}/intelligence/curriculum/own-units/order`, {
        method: 'PUT',
        body: JSON.stringify({ calendar_ids: ordered }),
      });
      await loadData({ quiet: true });
    } catch (e) {
      setStandardError(plainError(e));
    } finally {
      setMovingUnit(null);
    }
  }

  async function afterOwnUnitsSaved() {
    await loadData({ quiet: true });
    setOwnUnits(null);
  }

  if (!activeClassId && !classesLoading) {
    return (
      <div className="max-w-[900px] mx-auto text-center py-16">
        <Image src="/icons/calendar.png" alt="" width={48} height={48} className="mx-auto mb-4" style={{ opacity: 0.5 }} />
        <h2 className="font-serif text-[22px] mb-2" style={{ color: 'var(--text-dark)' }}>
          Select a class to view curriculum
        </h2>
        <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
          Choose a class from the tabs above to manage its curriculum
        </p>
      </div>
    );
  }

  if (!activeClassId) {
    return (
      <div className="flex items-center justify-center py-20" role="status" aria-label="Loading your curriculum">
        <Loader2 className="w-8 h-8 animate-spin" style={{ color: 'var(--coral)' }} />
      </div>
    );
  }

  const hasCurriculum = coverage?.has_curriculum;
  const hmhLessons = hmh.shelf?.totals.lessons || 0;
  const openStandard = openCode
    ? ((detail?.code === openCode && detail) || standards[openCode]
      || { code: openCode, description: null, taught: false, taught_at: null, sheets: [], sheets_count: 0, loading: !standardError })
    : null;
  const openUnitName = openCode
    ? (coverage?.units || []).filter(u => u.standards_list?.some(s => s.code === openCode)).map(u => u.unit_name).join(' · ')
      || (detail?.code === openCode && detail.plan?.join(' · ')) || null
    : null;

  return (
    <div className="max-w-[900px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="font-serif text-[26px]" style={{ color: 'var(--text-dark)' }}>
            Curriculum
          </h1>
          <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
            {activeClass?.name || 'Class'} — {activeClass?.subject || ''} {activeClass?.grade_level || ''}
          </p>
        </div>
        {tab === 'plan' && hasCurriculum && (
          <div className="text-right">
            <div className="text-[28px] font-serif font-bold" style={{ color: 'var(--coral)' }}>
              {coverage.year_progress_pct}%
            </div>
            <div className="text-[11px] font-semibold" style={{ color: 'var(--text-light)' }}>
              {coverage.total_covered} / {coverage.total_standards} standards taught
            </div>
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-x-1.5 mb-5" role="tablist" aria-label="Curriculum" style={{ borderBottom: '1px solid var(--border)' }}>
        {[['plan', 'My Plan'], ['hmh', 'HMH'], ['state', `${shownState ? stateName(shownState) : 'State'} Standards`], ['own', 'My Standards']].map(([id, label]) => (
          <button key={id} id={`curriculum-tab-${id}`} type="button" role="tab" aria-selected={tab === id} aria-controls={`curriculum-panel-${id}`}
            onClick={() => setTab(id)} className="px-3.5 pt-2 pb-2.5 text-[14px] font-extrabold flex items-center gap-2"
            style={{ color: tab === id ? 'var(--text-dark)' : 'var(--text-mid)', borderBottom: tab === id ? '3px solid var(--coral)' : '3px solid transparent', marginBottom: -1 }}>
            {label}
            {id === 'hmh' && hmhLessons > 0 && (
              <span className="text-[11px] font-bold px-2 py-0.5 rounded-full" style={{ background: '#E6F0EC', color: 'var(--text-dark)' }}>
                {hmhLessons}<span className="sr-only"> {hmhLessons === 1 ? 'lesson' : 'lessons'}</span>
              </span>
            )}
          </button>
        ))}
      </div>

      <div id="curriculum-panel-hmh" role="tabpanel" aria-labelledby="curriculum-tab-hmh" hidden={tab !== 'hmh'}>
        {tab === 'hmh' && (
          <HmhShelf key={activeClassId} classId={activeClassId} className={activeClass?.name} shelf={hmh.shelf} error={hmh.error} onRetry={() => loadHmh()}
            onOpen={openPanel} onPlanned={(shelf) => { setHmh({ classId: activeClassId, shelf, error: '' }); setPlanVersion(n => n + 1); setMarks(n => n + 1); }} />
        )}
      </div>

      <div id="curriculum-panel-state" role="tabpanel" aria-labelledby="curriculum-tab-state" hidden={tab !== 'state'}>
        {tab === 'state' && (
          <StateStandards key={activeClassId} classId={activeClassId} className={activeClass?.name} state={shownState} onState={pickState}
            version={marks} onOpen={openPanel} onMark={setStandardTaught} marking={markingCode} />
        )}
      </div>

      <div id="curriculum-panel-own" role="tabpanel" aria-labelledby="curriculum-tab-own" hidden={tab !== 'own'}>
        {tab === 'own' && (
          <OwnStandards key={activeClassId} classId={activeClassId} className={activeClass?.name} version={marks}
            onOpen={openPanel} onMark={setStandardTaught} marking={markingCode} />
        )}
      </div>

      {standardError && !openCode && tab !== 'plan' && (
        <p role="alert" className="mt-3 text-[13px] rounded-lg px-3 py-2" style={{ background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' }}>{standardError}</p>
      )}

      {/* My Plan stays in the page while another tab is open, so a pacing map being edited is not lost. */}
      <div id="curriculum-panel-plan" role="tabpanel" aria-labelledby="curriculum-tab-plan" hidden={tab !== 'plan'}>
      <PacingMap key={`${activeClassId}-${planVersion}`} classId={activeClassId} />

      {loading && (
        <div className="flex items-center justify-center py-12" role="status" aria-label="Loading your curriculum">
          <Loader2 className="w-8 h-8 animate-spin" style={{ color: 'var(--coral)' }} />
        </div>
      )}

      {/* A load that failed is never an empty curriculum: nothing is offered to set up over it. */}
      {loadError && (
        <div role="alert" className="rounded-card p-5 mb-4" style={{ background: 'var(--red-bg, #FEF2F2)', border: '1px solid var(--border)' }}>
          <p className="text-[14px] font-bold" style={{ color: 'var(--red, #B91C1C)' }}>
            {coverage ? 'Lulia couldn’t refresh this class’s curriculum.' : 'Lulia couldn’t load this class’s curriculum.'}
          </p>
          <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>Everything you saved is still there.</p>
          <button type="button" onClick={() => loadData({ quiet: Boolean(coverage) })} className="action-secondary mt-3 px-4 py-2 rounded-xl text-[13px] font-semibold">
            Try again
          </button>
        </div>
      )}

      {/* No curriculum — show setup options */}
      {!loading && coverage && !hasCurriculum && (
        <div
          className="rounded-card p-8 text-center"
          style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}
        >
          <Image src="/icons/calendar.png" alt="" width={56} height={56} className="mx-auto mb-4" />
          <h2 className="font-serif text-[22px] mb-2" style={{ color: 'var(--text-dark)' }}>
            Set Up Your Curriculum
          </h2>
          <p className="text-[14px] mb-6 max-w-md mx-auto" style={{ color: 'var(--text-mid)' }}>
            Add your own units, upload your school&apos;s pacing guide, or let Lulia generate one from your
            state standards. You can always edit, rearrange, and adjust later.
          </p>

          {hmhLessons > 0 && (
            <p className="text-[14px] mb-6 inline-flex items-center gap-2 rounded-xl px-4 py-2" style={{ background: '#E6F0EC', color: 'var(--text-dark)' }}>
              <BookOpen className="w-4 h-4 shrink-0" style={{ color: '#2F6B4F' }} aria-hidden="true" />
              Your {hmhLessons} HMH {hmhLessons === 1 ? 'lesson is' : 'lessons are'} saved.
              <button type="button" onClick={() => setTab('hmh')} className="font-extrabold underline underline-offset-2">See {hmhLessons === 1 ? 'it' : 'them'}</button>
            </p>
          )}

          <div className="flex flex-col sm:flex-row flex-wrap gap-4 justify-center">
            <button
              type="button"
              onClick={() => setOwnUnits({ mode: 'list', unit: null })}
              className="px-6 py-3 rounded-xl font-semibold text-[14px] text-white"
              style={{ background: 'var(--teal, #4E8C96)' }}
            >
              Add My Own Units
            </button>
            <Link
              href="/library"
              className="action-secondary px-6 py-3 rounded-xl font-semibold text-[14px]"
            >
              Upload Pacing Guide
            </Link>
            <button
              onClick={openGenerate}
              className="action-primary px-6 py-3 rounded-xl font-semibold text-[14px]"
            >
              Generate From State Standards
            </button>
          </div>

          {/* Silent coverage stats (if any) */}
          {coverage?.total_covered > 0 && (
            <div className="mt-6 pt-4" style={{ borderTop: '1px solid var(--border)' }}>
              <p className="text-[12px] font-semibold" style={{ color: 'var(--text-light)' }}>
                Even without a curriculum, Lulia keeps track of your sheets:
              </p>
              <p className="text-[14px] font-bold mt-1" style={{ color: 'var(--sage)' }}>
                {coverage.total_covered} {coverage.total_covered === 1 ? 'standard has' : 'standards have'} sheets so far this year
              </p>
            </div>
          )}
        </div>
      )}

      {/* Generate curriculum modal */}
      {showGenerate && (
        <div
          className="fixed inset-0 bg-black/40 flex items-center justify-center z-50"
          onClick={() => { if (!generating) setShowGenerate(false); }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="generate-curriculum-title"
            className="rounded-card p-6 w-full max-w-md mx-4 max-h-[90vh] overflow-y-auto"
            style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
            onClick={e => e.stopPropagation()}
          >
            <h3 id="generate-curriculum-title" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>
              Generate Curriculum
            </h3>
            <p className="text-[13px] mb-4" style={{ color: 'var(--text-mid)' }}>
              For {activeClass?.name || 'this class'}
            </p>

            <label htmlFor="curriculum-state" className="block text-[12px] font-semibold mb-1" style={{ color: 'var(--text-mid)' }}>
              State
            </label>
            <select
              id="curriculum-state"
              value={genState}
              disabled={generating}
              onChange={e => setGenState(e.target.value)}
              className="w-full rounded-xl px-3 py-2 text-[14px] mb-4"
              style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}
            >
              <option value="">Select your state...</option>
              {STATES.map(s => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>

            <div className="block text-[12px] font-semibold mb-1" style={{ color: 'var(--text-mid)' }}>
              Scope
            </div>
            <div className="flex gap-3 mb-4">
              {[
                { id: 'full_year', label: 'Full Year', desc: 'Every unit, in teaching order', off: unitOptions && !unitOptions.full_year_available },
                { id: 'one_unit', label: 'One Unit', desc: 'Choose one unit to build', off: false },
              ].map(opt => (
                <button
                  key={opt.id}
                  type="button"
                  aria-pressed={genScope === opt.id}
                  disabled={generating || opt.off}
                  onClick={() => setGenScope(opt.id)}
                  className="flex-1 p-3 rounded-xl text-left disabled:opacity-50"
                  style={{
                    border: genScope === opt.id ? '2px solid var(--coral)' : '1px solid var(--border)',
                    background: genScope === opt.id ? 'var(--cream)' : 'white',
                  }}
                >
                  <div className="text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{opt.label}</div>
                  <div className="text-[11px]" style={{ color: 'var(--text-light)' }}>{opt.desc}</div>
                </button>
              ))}
            </div>

            {unitsLoading && (
              <div className="flex items-center gap-2 text-[13px] mb-4" role="status" style={{ color: 'var(--text-mid)' }}>
                <Loader2 className="w-4 h-4 animate-spin" /> Loading {genState} units...
              </div>
            )}

            {unitOptions?.note && (
              <p className="text-[12px] rounded-lg px-3 py-2 mb-4" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
                {unitOptions.note}
              </p>
            )}

            {unitOptions && unitChoices.length === 0 && (
              <p className="text-[13px] rounded-lg px-3 py-2 mb-4" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
                Lulia doesn&apos;t have {genState} standards for this class yet. Choose another state or upload a pacing guide.
              </p>
            )}

            {unitOptions && !unitOptions.full_year_available && unitChoices.length > 0 && (
              <p className="text-[12px] mb-3" style={{ color: 'var(--text-mid)' }}>
                These standards span several courses, so build one unit at a time.
              </p>
            )}

            {genScope === 'one_unit' && unitChoices.length > 0 && (
              <fieldset className="mb-4" disabled={generating}>
                <legend className="text-[12px] font-semibold mb-1" style={{ color: 'var(--text-mid)' }}>
                  Which unit?
                </legend>
                <div className="space-y-2 max-h-[240px] overflow-y-auto pr-1">
                  {unitChoices.map(unit => {
                    const selected = unit.unit_id === genUnitId;
                    return (
                      <label
                        key={unit.unit_id}
                        className="flex items-start gap-2 p-3 rounded-xl cursor-pointer focus-within:ring-2"
                        style={{
                          border: selected ? '2px solid var(--coral)' : '1px solid var(--border)',
                          background: selected ? 'var(--cream)' : 'white',
                        }}
                      >
                        <input
                          type="radio"
                          name="curriculum-unit"
                          value={unit.unit_id}
                          checked={selected}
                          onChange={() => setGenUnitId(unit.unit_id)}
                          className="mt-0.5"
                          style={{ accentColor: 'var(--coral)' }}
                        />
                        <span className="flex-1 min-w-0">
                          <span className="block text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{unit.name}</span>
                          <span className="block text-[11px]" style={{ color: 'var(--text-light)' }}>
                            {unit.strand ? `${unit.strand} · ` : ''}{unit.standards_count} {unit.standards_count === 1 ? 'standard' : 'standards'}
                          </span>
                        </span>
                        {unit.in_curriculum && (
                          <span className="text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: 'var(--green-bg, #DCFCE7)', color: 'var(--green-text, #16A34A)' }}>
                            Added
                          </span>
                        )}
                      </label>
                    );
                  })}
                </div>
                {chosenUnit?.in_curriculum && (
                  <p className="text-[12px] mt-2" style={{ color: 'var(--text-mid)' }}>
                    This rebuilds the unit you already have. Your progress stays.
                  </p>
                )}
              </fieldset>
            )}

            {genScope === 'full_year' && coverage?.has_curriculum && (
              <p className="text-[12px] rounded-lg px-3 py-2 mb-4" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
                This replaces the units Lulia built for this class. Anything you uploaded and your standards progress stay.
              </p>
            )}

            {genError && (
              <p role="alert" className="text-[13px] rounded-lg px-3 py-2 mb-4" style={{ background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' }}>
                {genError}
              </p>
            )}

            <div className="flex gap-3">
              <button
                type="button"
                onClick={handleGenerate}
                disabled={!canGenerate || generating}
                className="action-primary flex-1 py-2.5 rounded-xl font-semibold text-[14px]"
              >
                {generating ? (
                  <span className="flex items-center justify-center gap-2">
                    <Loader2 className="w-4 h-4 animate-spin" /> {genScope === 'full_year' ? 'Building your year...' : 'Building your unit...'}
                  </span>
                ) : 'Generate'}
              </button>
              <button
                type="button"
                disabled={generating}
                onClick={() => setShowGenerate(false)}
                className="px-4 py-2.5 rounded-xl font-semibold text-[14px] disabled:opacity-50"
                style={{ color: 'var(--text-mid)', border: '1px solid var(--border)' }}
              >
                Cancel
              </button>
            </div>
            {generating && (
              <p role="status" className="text-[12px] text-center mt-2" style={{ color: 'var(--text-light)' }}>
                This can take up to a minute.
              </p>
            )}
          </div>
        </div>
      )}

      {/* Curriculum units list */}
      {!loading && hasCurriculum && coverage.units && (
        <div className="space-y-3">
          {standardError && !openCode && (
            <p role="alert" className="text-[13px] rounded-lg px-3 py-2" style={{ background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' }}>
              {standardError}
            </p>
          )}
          {coverage.units.map((unit, i) => {
            const isExpanded = expandedUnit === unit.calendar_id;
            const isCurrent = position?.has_curriculum &&
              position?.current_calendar_id === unit.calendar_id;
            const isComplete = unit.pct === 100;

            return (
              <div
                key={unit.calendar_id}
                className="rounded-card overflow-hidden"
                style={{
                  background: 'var(--warm-card)',
                  border: isCurrent
                    ? '2px solid var(--coral)'
                    : '1px solid var(--border)',
                  boxShadow: isCurrent ? '0 4px 16px rgba(216,108,82,0.15)' : '0 2px 8px var(--shadow)',
                }}
              >
                {/* Unit header */}
                <button
                  onClick={() => setExpandedUnit(isExpanded ? null : unit.calendar_id)}
                  className="w-full flex items-center gap-3 p-4 text-left"
                  style={{ background: 'transparent', border: 'none', cursor: 'pointer' }}
                >
                  {/* Status icon */}
                  <div
                    className="w-8 h-8 rounded-lg flex items-center justify-center flex-shrink-0"
                    style={{
                      background: isComplete ? 'var(--green-bg, #DCFCE7)' : isCurrent ? 'rgba(216,108,82,0.12)' : 'var(--cream)',
                    }}
                  >
                    {isComplete ? (
                      <Check className="w-4 h-4" style={{ color: 'var(--green-text, #16A34A)' }} />
                    ) : (
                      <span className="text-[12px] font-bold" style={{ color: isCurrent ? 'var(--coral)' : 'var(--text-light)' }}>
                        {unit.unit_number}
                      </span>
                    )}
                  </div>

                  {/* Unit info */}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-[14px] font-bold truncate" style={{ color: 'var(--text-dark)' }}>
                        {unit.unit_name}
                      </span>
                      {isCurrent && (
                        <span
                          className="text-[9px] font-bold px-2 py-0.5 rounded-full"
                          style={{ background: 'rgba(216,108,82,0.12)', color: 'var(--coral)' }}
                        >
                          CURRENT
                        </span>
                      )}
                      {unit.unit_status === 'skipped' && (
                        <span
                          className="text-[9px] font-bold px-2 py-0.5 rounded-full"
                          style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--amber, #D97706)' }}
                        >
                          SKIPPED
                        </span>
                      )}
                    </div>
                    {unit.topic && (
                      <div className="text-[12px] truncate" style={{ color: 'var(--text-light)' }}>
                        {unit.topic}
                      </div>
                    )}
                  </div>

                  {/* Progress */}
                  <div className="flex items-center gap-3 flex-shrink-0">
                    <div className="text-right">
                      <div className="text-[13px] font-bold" style={{
                        color: isComplete ? 'var(--green-text, #16A34A)' : 'var(--text-dark)'
                      }}>
                        {unit.standards_covered}/{unit.standards_total} taught
                      </div>
                    </div>
                    <div className="w-[60px] h-2 rounded-full overflow-hidden" style={{ background: 'var(--border)' }}>
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${unit.pct}%`,
                          background: isComplete ? 'var(--green-text, #16A34A)' : 'var(--coral)',
                        }}
                      />
                    </div>
                    {isExpanded ? (
                      <ChevronDown className="w-4 h-4" style={{ color: 'var(--text-light)' }} />
                    ) : (
                      <ChevronRight className="w-4 h-4" style={{ color: 'var(--text-light)' }} />
                    )}
                  </div>
                </button>

                {/* Expanded: individual standards */}
                {isExpanded && (
                  <div className="px-4 pb-4" style={{ borderTop: '1px solid var(--border)' }}>
                    <div className="space-y-2 mt-3">
                      {unit.standards_list?.map(std => {
                        const detail = standards[std.code];
                        const sheetCount = detail?.sheets_count || 0;
                        const alsoIn = coverage.units
                          .filter(u => u.calendar_id !== unit.calendar_id && u.standards_list?.some(s => s.code === std.code))
                          .map(u => u.unit_name);
                        return (
                          <div key={std.code} className="flex items-center gap-2">
                            <button
                              type="button"
                              role="checkbox"
                              aria-checked={std.covered}
                              aria-label={std.covered ? `Mark ${std.code} as not taught` : `Mark ${std.code} as taught`}
                              title={std.covered ? 'Taught. Click to undo.' : 'Mark as taught'}
                              disabled={markingCode === std.code}
                              onClick={() => setStandardTaught(std.code, !std.covered)}
                              className="w-6 h-6 rounded-full flex items-center justify-center flex-shrink-0 disabled:opacity-50"
                              style={{
                                background: std.covered ? 'var(--green-bg, #DCFCE7)' : 'var(--cream)',
                                border: std.covered ? 'none' : '1px solid var(--border)',
                              }}
                            >
                              {std.covered && (
                                <Check className="w-3.5 h-3.5" style={{ color: 'var(--green-text, #16A34A)' }} />
                              )}
                            </button>
                            <button
                              type="button"
                              onClick={() => openPanel(std.code)}
                              aria-label={`Open ${std.code}`}
                              className="flex-1 min-w-0 flex items-center gap-2 text-left rounded-lg px-1.5 py-1 transition-colors hover:bg-black/5"
                            >
                              <span
                                className="text-[11px] font-mono font-bold px-1.5 py-0.5 rounded flex-shrink-0"
                                style={{
                                  background: std.covered ? 'var(--green-bg, #DCFCE7)' : 'var(--cream)',
                                  color: std.covered ? 'var(--green-text, #16A34A)' : 'var(--text-mid)',
                                }}
                              >
                                {std.code}
                              </span>
                              <span className="flex-1 min-w-0 text-[13px] truncate" style={{ color: 'var(--text-mid)' }}>
                                {detail?.description || ''}
                              </span>
                              {detail?.other_grade && (
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
                                  {gradeLabel(detail.grade_level)}
                                </span>
                              )}
                              {alsoIn.length > 0 && (
                                <span className="text-[11px] flex-shrink-0 max-w-[150px] truncate" title={`Also in ${alsoIn.join(', ')}`} style={{ color: 'var(--text-light)' }}>
                                  Also in {alsoIn.join(', ')}
                                </span>
                              )}
                              {sheetCount > 0 && (
                                <span className="text-[11px] flex-shrink-0" style={{ color: 'var(--text-light)' }}>
                                  {sheetCount} {sheetCount === 1 ? 'sheet' : 'sheets'}
                                </span>
                              )}
                              <ChevronRight className="w-4 h-4 flex-shrink-0" style={{ color: 'var(--text-light)' }} />
                            </button>
                          </div>
                        );
                      })}
                    </div>

                    {/* Unit actions */}
                    <div className="flex flex-wrap gap-2 mt-3 pt-3" style={{ borderTop: '1px solid var(--border)' }}>
                      {!isCurrent && (
                        <button
                          type="button"
                          onClick={() => handleJump(unit.calendar_id)}
                          className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-semibold"
                          style={{ background: 'var(--cream)', color: 'var(--coral)', border: '1px solid var(--border)' }}
                        >
                          <SkipForward className="w-3.5 h-3.5" /> Teaching this now
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => setOwnUnits({ mode: 'one', unit })}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-semibold"
                        style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}
                      >
                        <Pencil className="w-3.5 h-3.5" /> Edit
                      </button>
                      <button
                        type="button"
                        disabled={i === 0 || Boolean(movingUnit)}
                        onClick={() => moveUnit(i, -1)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-semibold disabled:opacity-40"
                        style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}
                      >
                        <ArrowUp className="w-3.5 h-3.5" /> Move up
                      </button>
                      <button
                        type="button"
                        disabled={i === coverage.units.length - 1 || Boolean(movingUnit)}
                        onClick={() => moveUnit(i, 1)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-[12px] font-semibold disabled:opacity-40"
                        style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}
                      >
                        <ArrowDown className="w-3.5 h-3.5" /> Move down
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}

          {/* Add unit / generate next */}
          <div className="flex flex-wrap gap-3 mt-4">
            <button
              type="button"
              onClick={() => setOwnUnits({ mode: 'one', unit: null })}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl text-[13px] font-semibold"
              style={{ background: 'var(--cream)', color: 'var(--coral)', border: '1px solid var(--border)' }}
            >
              <Plus className="w-4 h-4" /> Add my own unit
            </button>
            <button
              type="button"
              onClick={openGenerate}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl text-[13px] font-semibold"
              style={{ background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}
            >
              <Sparkles className="w-4 h-4" /> Generate from state standards
            </button>
          </div>
        </div>
      )}

      {ownUnits && (
        <OwnUnitsDialog
          key={ownUnits.unit?.calendar_id || ownUnits.mode}
          classId={activeClassId}
          classLabel={activeClass?.name}
          startMode={ownUnits.mode}
          unit={ownUnits.unit}
          knownStandards={standards}
          onClose={() => setOwnUnits(null)}
          onSaved={afterOwnUnitsSaved}
        />
      )}
      </div>

      {/* One standard: what it says, its sheets, and whether it is taught */}
      {openStandard && (
        <div
          className="fixed inset-0 bg-black/40 flex items-center justify-center z-50"
          onClick={() => setOpenCode(null)}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="standard-title"
            className="rounded-card p-6 w-full max-w-lg mx-4 max-h-[90vh] overflow-y-auto"
            style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
            onClick={e => e.stopPropagation()}
          >
            <div className="flex items-center gap-2 mb-3">
              <span
                className="text-[12px] font-mono font-bold px-2 py-0.5 rounded"
                style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}
              >
                {openStandard.code}
              </span>
              {openUnitName && (
                <span className="text-[12px] truncate" style={{ color: 'var(--text-light)' }}>{openUnitName}</span>
              )}
              {openStandard.other_grade && (
                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
                  {gradeLabel(openStandard.grade_level)}
                </span>
              )}
            </div>
            <h3 id="standard-title" className="font-serif text-[19px] leading-snug mb-5" style={{ color: 'var(--text-dark)' }}>
              {openStandard.loading ? 'Loading…' : openStandard.description || "Lulia doesn't have the wording for this standard yet."}
            </h3>

            {openStandard.taught ? (
              <div
                className="flex items-center gap-2 rounded-xl px-3 py-2.5 mb-5"
                style={{ background: 'var(--green-bg, #DCFCE7)' }}
              >
                <Check className="w-4 h-4 flex-shrink-0" style={{ color: 'var(--green-text, #16A34A)' }} />
                <span className="flex-1 text-[13px] font-semibold" style={{ color: 'var(--green-text, #16A34A)' }}>
                  Taught {shortDate(openStandard.taught_at)}
                </span>
                <button
                  type="button"
                  disabled={markingCode === openStandard.code}
                  onClick={() => setStandardTaught(openStandard.code, false)}
                  className="text-[12px] font-semibold underline disabled:opacity-50"
                  style={{ color: 'var(--text-mid)' }}
                >
                  Undo
                </button>
              </div>
            ) : (
              <button
                type="button"
                disabled={markingCode === openStandard.code}
                onClick={() => setStandardTaught(openStandard.code, true)}
                className="w-full flex items-center justify-center gap-2 py-2.5 rounded-xl font-semibold text-[14px] text-white mb-5 disabled:opacity-50"
                style={{ background: 'var(--sage)' }}
              >
                {markingCode === openStandard.code
                  ? <Loader2 className="w-4 h-4 animate-spin" />
                  : <Check className="w-4 h-4" />}
                Mark as taught
              </button>
            )}

            <div className="text-[12px] font-semibold mb-2" style={{ color: 'var(--text-mid)' }}>
              Sheets for this standard
            </div>
            {openStandard.sheets.length > 0 ? (
              <div className="space-y-2 mb-5">
                {openStandard.sheets.map(sheet => (
                  <Link
                    key={sheet.assignment_id}
                    href={`/assignments/${sheet.assignment_id}`}
                    className="flex items-center gap-2 rounded-xl px-3 py-2"
                    style={{ background: 'white', border: '1px solid var(--border)' }}
                  >
                    <span className="flex-1 min-w-0">
                      <span className="block text-[13px] font-bold truncate" style={{ color: 'var(--text-dark)' }}>{sheet.title}</span>
                      <span className="block text-[11px]" style={{ color: 'var(--text-light)' }}>
                        {[sheet.template_label, shortDate(sheet.created_at)].filter(Boolean).join(' · ')}
                      </span>
                    </span>
                    <ChevronRight className="w-4 h-4 flex-shrink-0" style={{ color: 'var(--text-light)' }} />
                  </Link>
                ))}
                {openStandard.sheets_count > openStandard.sheets.length && (
                  <p className="text-[12px]" style={{ color: 'var(--text-light)' }}>
                    And {openStandard.sheets_count - openStandard.sheets.length} more
                  </p>
                )}
              </div>
            ) : (
              <p className="text-[13px] mb-5" style={{ color: 'var(--text-light)' }}>No sheets yet.</p>
            )}

            {openStandard.hmh?.length > 0 && (
              <p className="text-[13px] mb-5" style={{ color: 'var(--text-mid)' }}>
                <b style={{ color: 'var(--text-dark)' }}>In HMH:</b>{' '}
                {openStandard.hmh.slice(0, 6).map(h => [h.unit, h.label, h.title].filter(Boolean).join(' · ')).join('; ')}
                {openStandard.hmh.length > 6 && ` and ${openStandard.hmh.length - 6} more`}
              </p>
            )}

            {standardError && (
              <p role="alert" className="text-[13px] rounded-lg px-3 py-2 mb-4" style={{ background: 'var(--red-bg, #FEF2F2)', color: 'var(--red, #B91C1C)' }}>
                {standardError}
              </p>
            )}

            <div className="flex gap-3">
              <Link
                href={`/create?class=${encodeURIComponent(activeClassId)}&standard=${encodeURIComponent(openStandard.code)}`}
                className="action-primary flex-1 py-2.5 rounded-xl font-semibold text-[14px] text-center"
              >
                Make a sheet
              </Link>
              <button
                type="button"
                onClick={() => setOpenCode(null)}
                className="px-4 py-2.5 rounded-xl font-semibold text-[14px]"
                style={{ color: 'var(--text-mid)', border: '1px solid var(--border)' }}
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
