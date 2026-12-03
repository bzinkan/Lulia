'use client';
// Games (Phase 152; the shelf is Phase 153): a quick game for the class that is open. The teacher picks a game from
// the shelf, then where its questions come from: the class's own sheets, the words on them, or a topic Lulia writes.
// When the class's own are too few, Lulia can write only the rest. The grade and subject are the class's own, nothing
// here is shown in another class, and no score reaches the gradebook.
import { useEffect, useMemo, useState } from 'react';
import Image from 'next/image';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { ChevronRight, Laptop, Loader2, Printer, RefreshCw, Sparkles, Trash2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { GamePreview, GameThumb } from '@/components/games/GameShelf';
import { plainError } from '@/lib/plainError.mjs';
import {
  COUNTS, DEFAULT_COUNT, FILTERS, SOURCES, bingoSize, canMake, counted, freshCount, gameInfo, gameLine, loopCards,
  loopShare, readyFrom, roomCards, sheetReady, shortDay, shortOf, shownGames, topUp, totalWith,
} from '@/lib/classGames.mjs';

const FIRST_SHEETS = 6;
const WAY_ICONS = { laptop: Laptop, paper: Printer };
const white = (on) => ({ background: 'white', border: `2px solid ${on ? 'var(--action-terracotta)' : 'var(--border)'}` });

function Choice({ on, onClick, label, line }) {
  return (
    <button type="button" role="radio" aria-checked={on} onClick={onClick} className="text-left rounded-2xl px-4 py-3" style={white(on)}>
      <span className="block text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>{label}</span>
      <span className="block text-[12.5px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{line}</span>
    </button>
  );
}

function Chip({ on, onClick, children, pressed = false }) {
  const state = pressed ? { 'aria-pressed': on } : { role: 'radio', 'aria-checked': on };
  return (
    <button type="button" {...state} onClick={onClick} className="rounded-full px-3 py-1.5 text-[12.5px] font-bold"
      style={on ? { background: 'var(--action-terracotta)', color: 'white', border: '1px solid var(--action-terracotta)' }
        : { background: 'white', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
      {children}
    </button>
  );
}

function Tag({ children, tone }) {
  const tones = { paper: { background: '#E3F0E9', color: '#2F5E4C' }, laptop: { background: '#E0EEF0', color: '#275D63' } };
  return (
    <span className="rounded-md px-1.5 py-0.5 text-[11px] font-bold whitespace-nowrap" style={tones[tone] || { background: '#F4E9DC', color: 'var(--text-mid)' }}>
      {children}
    </span>
  );
}

function GameCard({ game, on, onClick }) {
  return (
    <button type="button" role="radio" aria-checked={on} onClick={onClick}
      className="text-left rounded-2xl p-2.5 pb-3 flex flex-col gap-1.5"
      style={{ ...white(on), boxShadow: on ? '0 0 0 3px rgba(178, 78, 57, 0.12)' : 'none' }}>
      <GameThumb id={game.id} />
      <span className="text-[15px] font-extrabold px-0.5" style={{ color: 'var(--text-dark)' }}>{game.name}</span>
      <span className="text-[12.5px] flex-1 px-0.5" style={{ color: 'var(--text-mid)' }}>{game.line}</span>
      <span className="flex flex-wrap gap-1 px-0.5">
        <Tag tone={game.way}>{game.way === 'paper' ? 'No screen' : 'Your laptop'}</Tag>
        {game.tags.map((t) => <Tag key={t}>{t}</Tag>)}
      </span>
    </button>
  );
}

function Step({ n, children }) {
  return (
    <span className="inline-flex items-center gap-2.5 text-[13.5px] font-extrabold" style={{ color: 'var(--text-dark)' }}>
      <span aria-hidden="true" className="inline-flex items-center justify-center rounded-full text-[12px] text-white" style={{ width: 22, height: 22, background: 'var(--text-dark)' }}>{n}</span>
      {children}
    </span>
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

/** The class's own are too few, or could be more: keep them and let Lulia write the rest. */
function TopUp({ game, source, have, more, on, onTopUp, wordsReady, onUseWords }) {
  const g = gameInfo(game);
  if (on) {
    return (
      <div role="status" className="mt-2.5 rounded-2xl px-3.5 py-3 flex flex-wrap items-center gap-2.5" style={{ background: '#E3F0E9', border: '1px solid #BFDCCD' }}>
        <p className="flex-1 min-w-[240px] text-[13.5px]" style={{ color: 'var(--text-dark)' }}>
          <b>Lulia will write {more} more to go with your {have}.</b>
          <span className="block text-[12px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
            About a minute when you make the game. They are checked like any sheet and count as one of today’s new sheets.
          </span>
        </p>
        <button type="button" onClick={() => onTopUp(false)} className="action-secondary rounded-xl px-3.5 py-2 text-[13px] font-bold">Undo</button>
      </div>
    );
  }
  if (have < g.need) {
    return (
      <div className="mt-2.5 rounded-2xl px-3.5 py-3 flex flex-wrap items-center gap-2.5" style={{ background: 'var(--amber-bg)', border: '1px solid #F2D58A' }}>
        <p className="flex-1 min-w-[240px] text-[13.5px]" style={{ color: 'var(--text-dark)' }}>
          <b>{shortOf(game, have, source)}</b>
          <span className="block text-[12px] mt-0.5" style={{ color: 'var(--text-mid)' }}>Keep what you have and let Lulia write the rest, on the same topic.</span>
        </p>
        <button type="button" onClick={() => onTopUp(true)} className="action-secondary rounded-xl px-3.5 py-2 text-[13px] font-bold">
          Keep {have === 1 ? 'this 1' : `these ${have}`} and let Lulia write {more} more
        </button>
        {source === 'sheets' && wordsReady >= g.need && (
          <button type="button" onClick={onUseWords} className="text-[12.5px] font-bold underline" style={{ color: 'var(--action-terracotta)' }}>
            Or use this class’s words: {wordsReady} ready now
          </button>
        )}
      </div>
    );
  }
  if (g.id !== 'board' && more > 0) {
    return (
      <p className="mt-2 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
        {counted(have, g.unit)} ready.{' '}
        <button type="button" onClick={() => onTopUp(true)} className="font-bold underline" style={{ color: 'var(--action-terracotta)' }}>
          Let Lulia write {more} more for a fuller game
        </button>
      </p>
    );
  }
  return null;
}

export default function GamesPage() {
  const router = useRouter();
  const { activeClassId, activeClass } = useClassContext();
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [game, setGame] = useState('board');
  const [filter, setFilter] = useState('all');
  const [source, setSource] = useState('sheets');
  const [picked, setPicked] = useState([]);
  const [words, setWords] = useState([]);
  const [topic, setTopic] = useState('');
  const [count, setCount] = useState(DEFAULT_COUNT);
  const [topup, setTopup] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [showAllWords, setShowAllWords] = useState(false);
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
        const lists = r.word_lists || [];
        setData(r);
        setPicked(sheets.filter((s) => s.suggested).map((s) => s.assignment_id));
        setWords(lists.filter((l) => l.suggested).flatMap((l) => l.words.map((w) => w.id)));
        setSource(sheets.some((s) => s.ready > 0) ? 'sheets' : lists.length ? 'words' : 'fresh');
        setTopic(r.teaching?.topic || '');
        setTopup(false); setShowAll(false); setShowAllWords(false);
      })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [activeClassId, tries]);

  const g = gameInfo(game);
  const roster = Number(data?.roster) || 0;
  const sheets = data?.sheets || [];
  const lists = useMemo(() => data?.word_lists || [], [data]);
  const allWords = useMemo(() => lists.flatMap((l) => l.words), [lists]);
  const gives = (s) => readyFrom([s], [s.assignment_id], game);
  const chosen = picked.filter((id) => sheets.some((s) => s.assignment_id === id && gives(s) > 0));
  const ticked = allWords.filter((w) => words.includes(w.id));
  const have = source === 'sheets' ? readyFrom(sheets, chosen, game) : source === 'words' ? ticked.length : null;
  const more = have === null ? 0 : topUp(game, have, count);
  const topped = topup && more > 0 && have > 0;
  const total = have === null ? 0 : totalWith(game, have, topped, count);
  const check = canMake({ source, game, sheets, picked: chosen, words: ticked.length, topic, topup: topped });

  function pickGame(id) { setGame(id); setTopup(false); setError(''); }
  function pickSource(id) { setSource(id); setTopup(false); setError(''); }
  function toggleSheet(id) {
    setTopup(false);
    setPicked((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  }
  function toggleWord(id) {
    setTopup(false);
    setWords((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  }
  function tickList(list, on) {
    const ids = list.words.map((w) => w.id);
    setTopup(false);
    setWords((now) => (on ? [...new Set([...now, ...ids])] : now.filter((id) => !ids.includes(id))));
  }

  async function make() {
    if (!check.ok || making) return;
    setMaking(true); setError('');
    try {
      const body = { game, source, count: game === 'board' ? count : null, topup: topped };
      if (source === 'sheets') body.assignment_ids = chosen;
      else if (source === 'words') body.word_ids = ticked.map((w) => w.id);
      else body.topic = topic.trim();
      const made = await apiFetch(`/api/v1/class-games/classes/${activeClassId}`, { method: 'POST', body: JSON.stringify(body) });
      router.push(`/games/${made.game_id}`);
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

  const cls = data?.class || activeClass;
  const help = { color: 'var(--text-mid)' };
  const lastPicked = sheets.reduce((last, s, i) => (picked.includes(s.assignment_id) ? i : last), -1);
  const listed = showAll ? sheets : sheets.slice(0, Math.max(FIRST_SHEETS, lastPicked + 1));
  const shownLists = showAllWords ? lists : lists.filter((l) => l.suggested || l.words.some((w) => words.includes(w.id)));
  const usableSheets = sheets.filter((s) => gives(s) > 0).length;

  let cards = null;         // step 3 for a paper game
  if (game === 'bingo') {
    const size = bingoSize(total);
    cards = (source === 'fresh' ? 'Lulia writes 16 questions, for 4 by 4 cards. '
      : size ? `${total} answers make ${size} cards. ` : '8 answers make 3 by 3 cards, 16 make 4 by 4, and 24 make 5 by 5. ')
      + (roster > 0 ? `You print ${roster + 2} cards: one for each of this class’s ${roster} students and two spare.`
        : 'You choose how many cards when you print.');
  } else if (game === 'loop') {
    const n = source === 'fresh' ? freshCount('loop', count, roster) : loopCards(total, roster);
    cards = `${source === 'fresh' ? `Lulia writes ${n} questions, one to a card. ` : ''}`
      + `${n >= g.need ? loopShare(n, roster) : 'A loop needs at least 8 cards.'} Every card has to be held, or the loop breaks.`;
  } else if (game === 'room') {
    const n = source === 'fresh' ? freshCount('room') : roomCards(total);
    cards = (source === 'fresh' ? 'Lulia writes 12 questions, one to a card. ' : '')
      + (n >= g.need ? `${n} cards for the walls, two to a page, and a recording strip for ${roster > 0 ? `each of this class’s ${roster} students` : 'every student'}.`
        : 'The walls need at least 8 cards.')
      + (source !== 'fresh' && total > n ? ` Lulia uses ${n} of your ${total}, so a pair can finish in one class.` : '');
  }

  return (
    <div className="max-w-[1010px] mx-auto space-y-6">
      <div className="flex items-center gap-4">
        <Image src="/icons/gamepad.png" alt="" width={52} height={52} />
        <div>
          <h1 className="font-serif text-[28px] leading-tight" style={{ color: 'var(--text-dark)' }}>Games</h1>
          <p className="text-[14px]" style={help}>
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
          <section aria-labelledby="new-game" className="rounded-card p-5 sm:p-6 space-y-6" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
            <h2 id="new-game" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Make a game</h2>

            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-2.5">
                <Step n={1}>Pick a game</Step>
                <div role="group" aria-label="Which games to show" className="flex flex-wrap gap-1.5">
                  {FILTERS.map((f) => <Chip key={f.id} pressed on={filter === f.id} onClick={() => setFilter(f.id)}>{f.label}</Chip>)}
                </div>
              </div>
              <div role="radiogroup" aria-label="Pick a game" className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                {shownGames(filter).map((item) => <GameCard key={item.id} game={item} on={game === item.id} onClick={() => pickGame(item.id)} />)}
              </div>

              <div className="mt-3.5 rounded-2xl px-4 py-4 grid gap-5 md:grid-cols-[0.8fr_1.2fr]" style={{ background: 'white', border: '1px solid var(--border)' }}>
                <div>
                  <h3 className="font-serif text-[17px] mb-1.5" style={{ color: 'var(--text-dark)' }}>{g.name}</h3>
                  <ol className="list-decimal pl-5 space-y-1 text-[13.5px]" style={{ color: 'var(--text-dark)' }}>
                    {g.steps.map((s) => <li key={s}>{s}</li>)}
                  </ol>
                  <p className="text-[12.5px] mt-2.5" style={help}>
                    <b style={{ color: 'var(--text-dark)' }}>{g.way === 'paper' ? 'You print: ' : 'You need: '}</b>
                    {g.way === 'paper' ? g.prints : 'your laptop. Nothing to print, and it opens on your screen only.'}
                  </p>
                </div>
                <div>
                  <p className="text-[11px] font-extrabold uppercase tracking-wider mb-2" style={{ color: '#756A5F' }}>
                    {g.way === 'paper' ? 'What it looks like on paper' : 'What it looks like on your screen'}
                  </p>
                  <GamePreview id={game} words={source === 'words' ? ticked : null} />
                  <p className="text-[12px] mt-2" style={help}>
                    {source === 'words' && ticked.length >= 8 ? 'An example with this class’s words.' : 'An example. Your game has your questions.'}
                  </p>
                </div>
              </div>
            </div>

            <div>
              <div className="mb-2.5"><Step n={2}>What is it about?</Step></div>
              <div role="radiogroup" aria-label="What is it about?" className="grid sm:grid-cols-3 gap-3">
                {SOURCES.map((s) => <Choice key={s.id} on={source === s.id} onClick={() => pickSource(s.id)} label={s.label} line={s.line} />)}
              </div>

              {source === 'sheets' && (
                <div className="mt-3">
                  {sheets.length === 0 ? (
                    <p className="text-[13.5px] rounded-xl px-4 py-3" style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                      This class has no finished sheets yet. Let Lulia write the questions, and the game is ready in about a minute.
                    </p>
                  ) : (
                    <>
                      <p className="text-[12.5px] mb-2" style={help}>
                        {usableSheets > 0
                          ? 'The sheets this class has been doing are ticked. Lulia uses only questions that can be read aloud and have a short answer.'
                          : `None of these sheets has a question ${g.name.toLowerCase()} can use. Use this class’s words, or let Lulia write the questions.`}
                      </p>
                      <ul className="space-y-1.5">
                        {listed.map((s) => {
                          const usable = gives(s) > 0;
                          const on = usable && picked.includes(s.assignment_id);
                          const row = (
                            <>
                              <input type="checkbox" checked={on} disabled={!usable} onChange={() => toggleSheet(s.assignment_id)} className="w-4 h-4 accent-[#B24E39] shrink-0"
                                aria-label={usable ? undefined : `${s.title}: nothing this game can use`} />
                              <span className="flex-1 min-w-0">
                                <span className="block text-[13.5px] font-bold truncate" style={{ color: usable ? 'var(--text-dark)' : '#756A5F' }}>{s.title}</span>
                                <span className="block text-[12px]" style={help}>
                                  {s.label}{shortDay(s.day || s.made) ? ` · ${shortDay(s.day || s.made)}` : ''}
                                </span>
                              </span>
                              <span className={`text-[12px] font-bold ${usable ? 'whitespace-nowrap' : 'text-right max-w-[50%]'}`} style={{ color: usable ? '#2E6F79' : '#756A5F' }}>{sheetReady(s, game)}</span>
                            </>
                          );
                          return (
                            <li key={s.assignment_id}>
                              {usable ? (
                                <label className="flex items-center gap-3 rounded-xl px-3 py-2 cursor-pointer" style={{ background: 'white', border: `1px solid ${on ? 'var(--action-terracotta)' : 'var(--border)'}` }}>{row}</label>
                              ) : (
                                <div className="flex items-center gap-3 rounded-xl px-3 py-2" style={{ border: '1px dashed #D9CEBF' }}>{row}</div>
                              )}
                            </li>
                          );
                        })}
                      </ul>
                      {sheets.length > listed.length && (
                        <button type="button" onClick={() => setShowAll(true)} className="text-[13px] font-bold mt-2 underline" style={{ color: 'var(--action-terracotta)' }}>
                          Show all {sheets.length} sheets
                        </button>
                      )}
                      {chosen.length > 0 && (
                        <TopUp game={game} source="sheets" have={have} more={more} on={topped} onTopUp={setTopup}
                          wordsReady={allWords.length} onUseWords={() => { setWords(allWords.map((w) => w.id)); pickSource('words'); }} />
                      )}
                    </>
                  )}
                </div>
              )}

              {source === 'words' && (
                <div className="mt-3">
                  {lists.length === 0 ? (
                    <p className="text-[13.5px] rounded-xl px-4 py-3" style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-mid)' }}>
                      This class’s sheets have no word lists yet. Lulia puts one on a sheet when its lesson has new words. Until then, use the sheets’ questions or let Lulia write them.
                    </p>
                  ) : (
                    <>
                      <p className="text-[12.5px]" style={help}>
                        {ticked.length} of {allWords.length} words ticked. They come from the word lists already on these sheets, so nothing new is written and the game is ready at once.
                      </p>
                      {shownLists.map((list) => {
                        const all = list.words.every((w) => words.includes(w.id));
                        return (
                          <div key={list.assignment_id} className="mt-3">
                            <div className="flex flex-wrap items-baseline gap-x-3 mb-1.5">
                              <span className="text-[12.5px] font-extrabold" style={{ color: 'var(--text-dark)' }}>{list.title}</span>
                              <span className="text-[12px]" style={help}>{shortDay(list.day)}</span>
                              <button type="button" onClick={() => tickList(list, !all)} className="text-[12px] font-bold underline" style={{ color: 'var(--action-terracotta)' }}>
                                {all ? 'Untick all' : 'Tick all'}
                              </button>
                            </div>
                            <div className="grid sm:grid-cols-2 gap-1.5">
                              {list.words.map((w) => {
                                const on = words.includes(w.id);
                                return (
                                  <label key={w.id} className="flex items-start gap-2.5 rounded-[10px] px-2.5 py-1.5 cursor-pointer" style={{ background: 'white', border: `1px solid ${on ? '#D9B8AE' : 'var(--border)'}` }}>
                                    <input type="checkbox" checked={on} onChange={() => toggleWord(w.id)} className="w-[15px] h-[15px] mt-[3px] accent-[#B24E39] shrink-0" />
                                    <span className="min-w-0">
                                      <b className="text-[13px]" style={{ color: 'var(--text-dark)' }}>{w.word}</b>
                                      <span className="block text-[12px] leading-snug" style={help}>{w.meaning}</span>
                                    </span>
                                  </label>
                                );
                              })}
                            </div>
                          </div>
                        );
                      })}
                      {lists.length > shownLists.length && (
                        <button type="button" onClick={() => setShowAllWords(true)} className="text-[13px] font-bold mt-2.5 underline" style={{ color: 'var(--action-terracotta)' }}>
                          Show the words on all {lists.length} sheets
                        </button>
                      )}
                      {ticked.length > 0 && <TopUp game={game} source="words" have={have} more={more} on={topped} onTopUp={setTopup} />}
                    </>
                  )}
                </div>
              )}

              {source === 'fresh' && (
                <div className="mt-3">
                  <label htmlFor="game-topic" className="block text-[12.5px] mb-1.5" style={help}>
                    A topic or a standard, in your own words. It is written at Grade {cls?.grade_level}.
                    {data.teaching?.title && <> This class is on <strong style={{ color: 'var(--text-dark)' }}>{data.teaching.title}</strong>.</>}
                  </label>
                  <input id="game-topic" type="text" value={topic} maxLength={300} onChange={(e) => setTopic(e.target.value)}
                    placeholder="adding fractions with unlike denominators"
                    className="w-full rounded-xl px-3 py-2.5 text-[14px] outline-none focus:ring-2 focus:ring-[#275D63]"
                    style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }} />
                  <p className="text-[12px] mt-1.5" style={help}>
                    Leave student names out. The questions are also kept as task cards in this class’s Materials, and count as one of today’s new sheets.
                  </p>
                </div>
              )}
            </div>

            <div>
              <div className="mb-2"><Step n={3}>{game === 'board' ? 'How many questions?' : 'The cards'}</Step></div>
              {game === 'board' ? (
                <div role="radiogroup" aria-label="How many questions?" className="flex flex-wrap items-center gap-1.5">
                  {COUNTS.map((n) => <Chip key={n} on={count === n} onClick={() => { setCount(n); setTopup(false); }}>{n}</Chip>)}
                  {have !== null && have > 0 && (
                    <span className="text-[12.5px] ml-2" style={help}>{total} ready{total < count ? ', so the game has that many' : ''}.</span>
                  )}
                </div>
              ) : (
                <p className="text-[12.5px]" style={help}>{cards}</p>
              )}
            </div>

            <div>
              {error && <p role="alert" className="text-[13px] mb-2 rounded-lg px-3 py-2" style={{ background: 'var(--red-bg)', color: '#991B1B' }}>{error}</p>}
              {/* Short of questions, the bar above already says so and offers the top-up. */}
              {!check.ok && !error && !(have > 0) && <p className="text-[12.5px] mb-2" style={help}>{check.why}</p>}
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
              <p className="text-[13.5px]" style={help}>None yet. A game you make stays here, so you can play it again.</p>
            ) : (
              <ul className="space-y-2">
                {data.games.map((item) => (
                  <GameRow key={item.game_id} game={item} onRemoved={(id) => setData((d) => ({ ...d, games: d.games.filter((x) => x.game_id !== id) }))} />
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
