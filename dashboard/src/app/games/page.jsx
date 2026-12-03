'use client';
// Games (Phase 152): a quick game for the class that is open. The grade and subject are the class's own, the questions
// come from its own sheets or from a topic the teacher types, and it is played from the teacher's laptop or on paper.
// Nothing here is shown in another class, and no score reaches the gradebook.
import { useEffect, useMemo, useState } from 'react';
import Image from 'next/image';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ChevronRight, Laptop, Loader2, Printer, RefreshCw, Sparkles, Trash2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { plainError } from '@/lib/plainError.mjs';
import {
  COUNTS, DEFAULT_COUNT, SOURCES, WAYS, canMake, gameLine, readyFrom, sheetReady, shortDay,
} from '@/lib/classGames.mjs';

const FIRST_SHEETS = 6;
const WAY_ICONS = { laptop: Laptop, paper: Printer };

function Choice({ on, onClick, label, line, icon: Icon, disabled }) {
  return (
    <button type="button" role="radio" aria-checked={on} disabled={disabled} onClick={onClick}
      className="text-left rounded-2xl px-4 py-3 flex gap-3 items-start disabled:opacity-60"
      style={on ? { background: 'white', border: '2px solid var(--action-terracotta)' }
        : { background: 'white', border: '2px solid var(--border)' }}>
      {Icon && <Icon className="w-5 h-5 mt-0.5 shrink-0" aria-hidden="true" style={{ color: on ? 'var(--action-terracotta)' : 'var(--text-light)' }} />}
      <span>
        <span className="block text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>{label}</span>
        <span className="block text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{line}</span>
      </span>
    </button>
  );
}

function Chip({ on, onClick, children }) {
  return (
    <button type="button" role="radio" aria-checked={on} onClick={onClick}
      className="rounded-full px-3 py-1.5 text-[12.5px] font-bold"
      style={on ? { background: 'var(--action-terracotta)', color: 'white', border: '1px solid var(--action-terracotta)' }
        : { background: 'white', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
      {children}
    </button>
  );
}

function GameRow({ game, onRemoved }) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const Icon = WAY_ICONS[game.way] || Laptop;

  async function remove() {
    setBusy(true); setError('');
    try {
      await apiFetch(`/api/v1/class-games/${game.game_id}`, { method: 'DELETE' });
      onRemoved(game.game_id);
    } catch (e) {
      setError(plainError(e, 'Lulia couldn’t remove that game. Try again.'));
      setBusy(false);
    }
  }

  return (
    <li className="rounded-2xl px-4 py-3" style={{ background: 'white', border: '1px solid var(--border)' }}>
      <div className="flex items-center gap-3">
        <Icon className="w-5 h-5 shrink-0" aria-hidden="true" style={{ color: 'var(--teal)' }} />
        <Link href={`/games/${game.game_id}`} className="flex-1 min-w-0 group">
          <span className="block text-[14.5px] font-bold truncate group-hover:underline" style={{ color: 'var(--text-dark)' }}>{game.title}</span>
          <span className="block text-[12.5px]" style={{ color: game.status === 'failed' ? '#B91C1C' : 'var(--text-mid)' }}>
            {gameLine(game)}{game.created_at ? ` · ${shortDay(game.created_at)}` : ''}
          </span>
        </Link>
        {asking ? (
          <span className="flex items-center gap-2 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
            Remove it?
            <button type="button" disabled={busy} onClick={remove} className="action-primary rounded-lg px-2.5 py-1 font-bold">
              {busy ? 'Removing…' : 'Remove'}
            </button>
            <button type="button" disabled={busy} onClick={() => setAsking(false)} className="action-secondary rounded-lg px-2.5 py-1 font-bold">Keep</button>
          </span>
        ) : (
          <>
            <button type="button" aria-label={`Remove ${game.title}`} onClick={() => setAsking(true)} className="p-2 rounded-lg hover:bg-[#F4E9DC]">
              <Trash2 className="w-4 h-4" style={{ color: 'var(--text-light)' }} />
            </button>
            <Link href={`/games/${game.game_id}`} className="action-secondary rounded-xl px-3 py-1.5 text-[13px] font-bold inline-flex items-center gap-1">
              {game.status === 'ready' ? (game.way === 'paper' ? 'Print' : 'Play') : 'Open'} <ChevronRight className="w-4 h-4" aria-hidden="true" />
            </Link>
          </>
        )}
      </div>
      {error && <p role="alert" className="text-[12.5px] mt-2" style={{ color: '#B91C1C' }}>{error}</p>}
    </li>
  );
}

export default function GamesPage() {
  const router = useRouter();
  const { activeClassId, activeClass } = useClassContext();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [source, setSource] = useState('sheets');
  const [way, setWay] = useState('laptop');
  const [picked, setPicked] = useState([]);
  const [topic, setTopic] = useState('');
  const [count, setCount] = useState(DEFAULT_COUNT);
  const [showAll, setShowAll] = useState(false);
  const [making, setMaking] = useState(false);
  const [error, setError] = useState('');
  const [tries, setTries] = useState(0);

  useEffect(() => {
    if (!activeClassId) return undefined;
    let live = true;            // an answer for the class before is dropped
    setData(null); setFailed(false); setError('');
    apiFetch(`/api/v1/class-games/classes/${activeClassId}`)
      .then((r) => {
        if (!live) return;
        const sheets = r.sheets || [];
        setData(r);
        setPicked(sheets.filter((s) => s.suggested).map((s) => s.assignment_id));
        setSource(sheets.some((s) => s.ready > 0) ? 'sheets' : 'fresh');
        setTopic(r.teaching?.topic || '');
        setShowAll(false);
      })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [activeClassId, tries]);

  const sheets = data?.sheets || [];
  const usable = useMemo(() => sheets.filter((s) => (way === 'paper' ? s.squares : s.ready) > 0), [sheets, way]);
  const listed = showAll ? usable : usable.slice(0, Math.max(FIRST_SHEETS, usable.filter((s) => picked.includes(s.assignment_id)).length));
  const chosen = picked.filter((id) => usable.some((s) => s.assignment_id === id));
  const ready = readyFrom(sheets, chosen, way);
  const check = canMake({ source, way, sheets, picked: chosen, topic });

  function toggle(id) {
    setPicked((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  }

  async function make() {
    if (!check.ok || making) return;
    setMaking(true); setError('');
    try {
      const body = source === 'sheets'
        ? { way, source, assignment_ids: chosen, count: way === 'laptop' ? count : null }
        : { way, source, topic: topic.trim(), count: way === 'laptop' ? count : null };
      const game = await apiFetch(`/api/v1/class-games/classes/${activeClassId}`, { method: 'POST', body: JSON.stringify(body) });
      router.push(`/games/${game.game_id}`);
    } catch (e) {
      setError(plainError(e, 'Lulia couldn’t make that game. Nothing was changed. Try again.'));
      setMaking(false);
    }
  }

  if (!activeClassId) {
    return (
      <div className="max-w-[900px] mx-auto text-center py-16">
        <Image src="/icons/gamepad.png" alt="" width={56} height={56} className="mx-auto mb-4" />
        <h1 className="font-serif text-[24px]" style={{ color: 'var(--text-dark)' }}>Choose a class</h1>
        <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>A game is made for one class at a time, at its grade and on what it is learning.</p>
      </div>
    );
  }

  const label = 'text-[13px] font-bold mb-2';
  const cls = data?.class || activeClass;

  return (
    <div className="max-w-[980px] mx-auto space-y-6">
      <div className="flex items-center gap-4">
        <Image src="/icons/gamepad.png" alt="" width={52} height={52} />
        <div>
          <h1 className="font-serif text-[28px] leading-tight" style={{ color: 'var(--text-dark)' }}>Games</h1>
          <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
            {cls ? `${cls.name} · Grade ${cls.grade_level} · ${cls.subject}` : 'This class'}. A break from the lesson that still practices it.
          </p>
        </div>
      </div>

      {failed && (
        <div role="alert" className="rounded-card p-5 flex flex-wrap items-center gap-3" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <p className="flex-1 text-[14px]" style={{ color: 'var(--text-dark)' }}>Lulia couldn’t load this class’s games. Nothing is lost.</p>
          <button type="button" onClick={() => setTries((n) => n + 1)} className="action-secondary rounded-xl px-4 py-2 text-[13.5px] font-bold inline-flex items-center gap-2">
            <RefreshCw className="w-4 h-4" aria-hidden="true" /> Try again
          </button>
        </div>
      )}

      {!failed && !data && (
        <div role="status" className="rounded-card p-8 flex items-center justify-center gap-3 text-[14px]" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
          <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" /> Opening this class’s games…
        </div>
      )}

      {data && (
        <>
          <section aria-labelledby="new-game" className="rounded-card p-5 sm:p-6 space-y-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
            <h2 id="new-game" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Make a game</h2>

            <div>
              <p className={label} style={{ color: 'var(--text-dark)' }}>How will you play?</p>
              <div role="radiogroup" aria-label="How will you play?" className="grid sm:grid-cols-2 gap-3">
                {WAYS.map((w) => (
                  <Choice key={w.id} on={way === w.id} onClick={() => setWay(w.id)} label={w.label} line={w.line} icon={WAY_ICONS[w.id]} />
                ))}
              </div>
            </div>

            <div>
              <p className={label} style={{ color: 'var(--text-dark)' }}>What is it about?</p>
              <div role="radiogroup" aria-label="What is it about?" className="grid sm:grid-cols-2 gap-3">
                {SOURCES.map((s) => (
                  <Choice key={s.id} on={source === s.id} onClick={() => setSource(s.id)} label={s.label} line={s.line} />
                ))}
              </div>
            </div>

            {source === 'sheets' && (
              <div>
                {usable.length === 0 ? (
                  <p className="text-[13.5px] rounded-xl px-4 py-3" style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                    {sheets.length === 0
                      ? 'This class has no finished sheets yet. Let Lulia write the questions, and the game is ready in about a minute.'
                      : way === 'paper'
                        ? 'This class’s sheets have too few short answers for bingo squares. Play on your laptop, or let Lulia write the questions.'
                        : 'This class’s sheets have no questions that can be read aloud (they need the page: a drawing, a passage, a table). Let Lulia write the questions.'}
                  </p>
                ) : (
                  <>
                    <p className="text-[12.5px] mb-2" style={{ color: 'var(--text-mid)' }}>
                      The sheets this class has been doing are ticked. Lulia uses only questions that can be read aloud and have a short answer.
                    </p>
                    <ul className="space-y-1.5">
                      {listed.map((s) => {
                        const on = picked.includes(s.assignment_id);
                        return (
                          <li key={s.assignment_id}>
                            <label className="flex items-center gap-3 rounded-xl px-3 py-2 cursor-pointer" style={{ background: 'white', border: `1px solid ${on ? 'var(--action-terracotta)' : 'var(--border)'}` }}>
                              <input type="checkbox" checked={on} onChange={() => toggle(s.assignment_id)} className="w-4 h-4 accent-[#B24E39]" />
                              <span className="flex-1 min-w-0">
                                <span className="block text-[13.5px] font-bold truncate" style={{ color: 'var(--text-dark)' }}>{s.title}</span>
                                <span className="block text-[12px]" style={{ color: 'var(--text-mid)' }}>
                                  {s.label}{shortDay(s.day || s.made) ? ` · ${shortDay(s.day || s.made)}` : ''}
                                </span>
                              </span>
                              <span className="text-[12px] font-bold whitespace-nowrap" style={{ color: 'var(--teal)' }}>{sheetReady(s, way)}</span>
                            </label>
                          </li>
                        );
                      })}
                    </ul>
                    {usable.length > listed.length && (
                      <button type="button" onClick={() => setShowAll(true)} className="text-[13px] font-bold mt-2 underline" style={{ color: 'var(--action-terracotta)' }}>
                        Show all {usable.length} sheets
                      </button>
                    )}
                  </>
                )}
              </div>
            )}

            {source === 'fresh' && (
              <div>
                <label htmlFor="game-topic" className="block text-[12.5px] mb-1.5" style={{ color: 'var(--text-mid)' }}>
                  A topic or a standard, in your own words. It is written at Grade {cls?.grade_level}.
                  {data.teaching?.title && <> This class is on <strong style={{ color: 'var(--text-dark)' }}>{data.teaching.title}</strong>.</>}
                </label>
                <input id="game-topic" type="text" value={topic} maxLength={300} onChange={(e) => setTopic(e.target.value)}
                  placeholder="adding fractions with unlike denominators"
                  className="w-full rounded-xl px-3 py-2.5 text-[14px] outline-none focus:ring-2 focus:ring-[#275D63]"
                  style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }} />
                <p className="text-[12px] mt-1.5" style={{ color: 'var(--text-mid)' }}>
                  Leave student names out. The questions are also kept as task cards in this class’s Materials, and count as one of today’s new sheets.
                </p>
              </div>
            )}

            {way === 'laptop' && (
              <div>
                <p className={label} style={{ color: 'var(--text-dark)' }}>How many questions?</p>
                <div role="radiogroup" aria-label="How many questions?" className="flex flex-wrap items-center gap-1.5">
                  {COUNTS.map((n) => <Chip key={n} on={count === n} onClick={() => setCount(n)}>{n}</Chip>)}
                  {source === 'sheets' && chosen.length > 0 && (
                    <span className="text-[12.5px] ml-2" style={{ color: 'var(--text-mid)' }}>{ready} ready in the ticked sheets{ready < count ? ', so the game has that many' : ''}.</span>
                  )}
                </div>
              </div>
            )}

            {way === 'paper' && (
              <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                {source === 'sheets'
                  ? `Bingo uses every question with a short answer of its own${chosen.length ? `: up to ${ready} in the ticked sheets` : ''}. 8 make 3 by 3 cards, 16 make 4 by 4, 24 make 5 by 5.`
                  : 'Lulia writes 16 questions, for 4 by 4 cards.'}
              </p>
            )}

            <div>
              {error && <p role="alert" className="text-[13px] mb-2 rounded-lg px-3 py-2" style={{ background: 'var(--red-bg)', color: '#991B1B' }}>{error}</p>}
              {!check.ok && !error && <p className="text-[12.5px] mb-2" style={{ color: 'var(--text-mid)' }}>{check.why}</p>}
              <button type="button" onClick={make} disabled={!check.ok || making}
                className="action-primary rounded-xl px-5 py-2.5 text-[14.5px] font-bold inline-flex items-center gap-2">
                {making ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <Sparkles className="w-4 h-4" aria-hidden="true" />}
                {making ? 'Making the game…' : 'Make the game'}
              </button>
            </div>
          </section>

          <section aria-labelledby="class-games">
            <h2 id="class-games" className="font-serif text-[20px] mb-3" style={{ color: 'var(--text-dark)' }}>This class’s games</h2>
            {data.games.length === 0 ? (
              <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>None yet. A game you make stays here, so you can play it again.</p>
            ) : (
              <ul className="space-y-2">
                {data.games.map((g) => (
                  <GameRow key={g.game_id} game={g} onRemoved={(id) => setData((d) => ({ ...d, games: d.games.filter((x) => x.game_id !== id) }))} />
                ))}
              </ul>
            )}
            <p className="text-[12px] mt-4" style={{ color: 'var(--text-light)' }}>
              A game’s score is a team’s. It is never a grade and never goes in the gradebook. Today’s lesson stays where it is on your Calendar.
            </p>
          </section>
        </>
      )}
    </div>
  );
}
