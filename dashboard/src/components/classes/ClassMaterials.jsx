'use client';
import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { AlertTriangle, ChevronDown, ChevronRight, Printer, Search } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { localDay } from '@/lib/printShelf.mjs';
import {
  cardStatus, countWords, dayRange, filterCards, filtersFor, isToday, mainPrint, materialName, materialNote, printLabel,
  sections, shortDay,
} from '@/lib/classMaterials.mjs';
import { useClassContext } from '@/components/ClassContext';
import { studioMaterialLabel } from '@/lib/studio.mjs';
import MaterialBadge from '@/components/MaterialBadge';
import PrintDialog from '@/components/PrintDialog';

// A class's materials as lessons (Phase 154): a card a teaching day, in the week's order, with every material of the
// lesson in it in the order it is used, named in words with its own icon. A sheet prints from its row; anything else
// opens. Brian, 2026-12-03: "i need a better way of organizing this ... I also cant tell between warm up and worksheet".

const panel = { background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' };
const TONES = {
  waiting: { background: 'var(--amber-bg)', color: 'var(--amber)' },
  print: { background: 'var(--cream)', color: 'var(--coral-dark)', border: '1px solid var(--border)' },
  done: { background: 'var(--green-bg)', color: 'var(--green-text)' },
};
const UNDATED_SHOWN = 6;

function MaterialRow({ m, card, roster, today, hrefFor, onPrint, first, main }) {
  const name = materialName(m, card);
  const note = materialNote(m, card, roster, today);
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1.5 px-4 py-2" style={first ? undefined : { borderTop: '1px solid var(--border)' }}>
      <MaterialBadge kind={m.kind} size={30} />
      <div className="flex-1 min-w-[180px]">
        <Link href={hrefFor(m)} title={`Open ${m.title}`} className="text-[14px] font-bold hover:underline" style={{ color: 'var(--text-dark)' }}>
          {name}
        </Link>
        {note && <p className="text-[12px] leading-snug" style={{ color: 'var(--text-light)' }}>{note}</p>}
      </div>
      {m.printable ? (
        <button type="button" onClick={() => onPrint(m)} aria-label={`Print ${name}: ${m.title}`}
          title={m.printed_at ? 'Print it again' : 'Print it for the class'}
          className={`flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-bold ${main ? 'action-primary' : ''}`}
          style={main ? undefined : { background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
          <Printer className="w-3.5 h-3.5" aria-hidden="true" /> {main ? printLabel(m, today) : 'Print'}
        </button>
      ) : (
        <Link href={hrefFor(m)} aria-label={`Open ${name}: ${m.title}`}
          className="flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[12px] font-bold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
          Open <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
        </Link>
      )}
    </li>
  );
}

function LessonCard({ card, roster, today, hrefFor, onPrint }) {
  const now = isToday(card, today);
  const status = cardStatus(card, today);
  const main = mainPrint(card, today);
  const days = card.days?.length || 0;
  const when = days ? dayRange(card) : card.made ? `Made ${shortDay(card.made)}` : 'No day';
  return (
    <article className="rounded-card overflow-hidden" aria-label={card.title || when}
      style={{ ...panel, ...(now ? { border: '1.5px solid var(--coral)' } : null) }}>
      <header className="flex flex-wrap items-start gap-x-3 gap-y-1 px-4 pt-3 pb-2">
        <div className="flex-1 min-w-[200px]">
          <p className="flex flex-wrap items-center gap-1.5 text-[11.5px] font-extrabold uppercase tracking-wider"
            style={{ color: now ? 'var(--coral)' : 'var(--text-light)' }}>
            {when}{days > 1 ? ` · ${days}-day lesson` : ''}
            {now && <span className="rounded-full px-1.5 py-[1px] text-[10.5px] normal-case tracking-normal text-white" style={{ background: 'var(--coral)' }}>Today</span>}
          </p>
          <h4 className="font-serif text-[17px] leading-snug" style={{ color: 'var(--text-dark)' }}>
            {card.title || 'No lesson on the calendar'}
          </h4>
        </div>
        {status && <span className="rounded-full px-2.5 py-0.5 text-[12px] font-bold" style={TONES[status.tone]}>{status.text}</span>}
      </header>
      <ul className="pb-1">
        {card.materials.map((m, i) => (
          <MaterialRow key={m.assignment_id} m={m} card={card} roster={roster} today={today} hrefFor={hrefFor} onPrint={onPrint} first={i === 0} main={m.assignment_id === main} />
        ))}
      </ul>
    </article>
  );
}

function Heading({ children, aside }) {
  return (
    <h3 className="flex flex-wrap items-baseline gap-x-2 text-[12px] font-extrabold uppercase tracking-wider mb-2" style={{ color: 'var(--text-light)' }}>
      {children}{aside && <span className="normal-case tracking-normal font-semibold">{aside}</span>}
    </h3>
  );
}

/**
 * `hrefFor(material)` is where a material opens. `reload` is a number the page raises when the class's materials
 * changed some other way (a worksheet of the teacher's own was uploaded).
 */
export default function ClassMaterials({ classId, hrefFor, reload = 0 }) {
  const { environment } = useClassContext();
  const studio = environment === 'high_school';
  const [result, setData] = useState(null);
  const data = useMemo(() => {
    if (!studio || !result) return result;
    return { ...result, lessons: result.lessons.map(lesson => ({ ...lesson, materials: lesson.materials.map(m => (
      { ...m, label: studioMaterialLabel(m.kind, m.label, m.output_template_id) }
    )) })) };
  }, [studio, result]);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState('');
  const [group, setGroup] = useState('all');
  const [openWeeks, setOpenWeeks] = useState(() => new Set());
  const [allUndated, setAllUndated] = useState(false);
  const [printing, setPrinting] = useState(null);
  const today = localDay();

  const load = useCallback(() => {
    setError(null);
    apiFetch(`/api/v1/class-folders/${encodeURIComponent(classId)}/lessons`)
      .then(setData)
      .catch((e) => setError(plainError(e, "Lulia couldn't load this class's materials. Try again in a moment.")));
  }, [classId]);
  useEffect(() => { setData(null); }, [classId]);
  useEffect(() => { load(); }, [load, reload]);     // a print or an upload reads the list again without blanking it

  const filters = useMemo(() => filtersFor(data?.lessons), [data]);
  const shown = useMemo(() => filterCards(data?.lessons, group, query, data?.roster || 0), [data, group, query]);
  const parts = useMemo(() => sections(shown, today), [shown, today]);

  // A list that did not load is never shown as an empty one (Phase 141).
  if (error && !data) {
    return (
      <p role="alert" className="text-sm flex flex-wrap items-center gap-x-2 gap-y-1" style={{ color: 'var(--red)' }}>
        <AlertTriangle className="w-4 h-4 shrink-0" aria-hidden="true" /> {error}
        <button type="button" onClick={load} className="font-bold underline underline-offset-2">Try again</button>
      </p>
    );
  }
  if (!data) return <p className="text-sm py-6" style={{ color: 'var(--text-light)' }}>Loading this class&rsquo;s materials…</p>;
  if (!data.lessons.length) {
    return (
      <div className="rounded-card p-10 text-center" style={panel}>
        <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
          Nothing made for this class yet. <Link href="/create" className="font-bold" style={{ color: 'var(--coral)' }}>Make something on Create</Link>, plan a week on Week Plan, or upload a worksheet of your own.
        </p>
      </div>
    );
  }

  const searching = !!query.trim() || group !== 'all';
  const roster = data.roster || 0;
  const card = (c) => <LessonCard key={`${c.day || 'none'}-${c.title}-${c.materials[0]?.assignment_id}`} card={c} roster={roster} today={today} hrefFor={hrefFor} onPrint={setPrinting} />;
  const toggleWeek = (monday) => setOpenWeeks((was) => {
    const next = new Set(was);
    if (next.has(monday)) next.delete(monday); else next.add(monday);
    return next;
  });
  const undated = allUndated || searching ? parts.undated : parts.undated.slice(0, UNDATED_SHOWN);

  return (
    <div className="space-y-4">
      <div className="space-y-2.5">
        <label className="flex items-center gap-2 rounded-xl px-3 py-2" style={{ border: '1px solid var(--border)', background: 'white' }}>
          <Search className="w-4 h-4 shrink-0" style={{ color: 'var(--text-light)' }} aria-hidden="true" />
          <span className="sr-only">Find a material</span>
          <input type="search" value={query} onChange={(e) => setQuery(e.target.value)}
            placeholder={studio ? 'Find a lesson, problem set or bell ringer' : 'Find a lesson or a sheet: fractions, warm-up, Tuesday, not printed'}
            className="flex-1 min-w-0 text-sm outline-none bg-transparent" style={{ color: 'var(--text-dark)' }} />
        </label>
        {filters.length > 1 && (
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Show">
            {[{ id: 'all', label: 'All' }, ...filters].map((f) => (
              <button key={f.id} type="button" onClick={() => setGroup(f.id)} aria-pressed={group === f.id}
                className="px-3 py-1 rounded-full text-[12.5px] font-bold"
                style={group === f.id ? { background: 'var(--teal)', color: 'white' } : { background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                {studio ? ({ worksheet: 'Problem sets', warm_up: 'Bell ringers' }[f.id] || f.label) : f.label}
              </button>
            ))}
          </div>
        )}
      </div>

      {!shown.length && <p className="text-sm" style={{ color: 'var(--text-mid)' }}>Nothing here matches{query.trim() ? <> &ldquo;{query.trim()}&rdquo;</> : ''}.</p>}

      {parts.week.cards.length > 0 && (
        <section aria-label="This week">
          <Heading aside={parts.week.range}>This week</Heading>
          <div className="space-y-2.5">{parts.week.cards.map(card)}</div>
        </section>
      )}

      {(parts.ahead.length > 0 || (parts.nextWeek.open && !searching)) && (
        <section aria-label="Coming up">
          <Heading>Coming up</Heading>
          <div className="space-y-2.5">
            {parts.ahead.map(card)}
            {parts.nextWeek.open && !searching && (
              <p className="flex flex-wrap items-center gap-x-2 rounded-xl px-4 py-2.5 text-[13px]" style={{ border: '1px dashed var(--border)', color: 'var(--text-mid)' }}>
                <span><b style={{ color: 'var(--text-dark)' }}>Week of {shortDay(parts.nextWeek.monday)}</b> · nothing made yet</span>
                <Link href={`/next-week?week=${parts.nextWeek.monday}`} className="ml-auto font-bold" style={{ color: 'var(--coral)' }}>Plan next week &rsaquo;</Link>
              </p>
            )}
          </div>
        </section>
      )}

      {parts.earlier.length > 0 && (
        <section aria-label="Earlier">
          <Heading>Earlier</Heading>
          <div className="space-y-2">
            {parts.earlier.map((week) => {
              const open = searching || openWeeks.has(week.monday);
              return (
                <div key={week.monday}>
                  <button type="button" onClick={() => toggleWeek(week.monday)} aria-expanded={open}
                    className="w-full flex items-center gap-2 rounded-xl px-4 py-2.5 text-left text-[13px]"
                    style={{ ...panel, boxShadow: 'none', color: 'var(--text-mid)' }}>
                    {open ? <ChevronDown className="w-4 h-4" aria-hidden="true" /> : <ChevronRight className="w-4 h-4" aria-hidden="true" />}
                    <b style={{ color: 'var(--text-dark)' }}>{week.label}</b> · {countWords(week.cards)}
                  </button>
                  {open && <div className="space-y-2.5 mt-2">{week.cards.map(card)}</div>}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {parts.undated.length > 0 && (
        <section aria-label="Not on the calendar">
          <Heading aside="made on Create or uploaded, with no day">Not on the calendar</Heading>
          <div className="space-y-2.5">{undated.map(card)}</div>
          {undated.length < parts.undated.length && (
            <button type="button" className="text-[13px] font-bold mt-2" style={{ color: 'var(--coral)' }} onClick={() => setAllUndated(true)}>
              Show {parts.undated.length - undated.length} more
            </button>
          )}
        </section>
      )}

      {printing && (
        <PrintDialog assignmentId={printing.assignment_id} title={printing.title} defaultClassId={printing.class_id || classId}
          onClose={() => setPrinting(null)} onPrinted={load} />
      )}
    </div>
  );
}
