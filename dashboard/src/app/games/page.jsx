'use client';

import { Suspense, useEffect, useRef, useState } from 'react';
import Image from 'next/image';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import {
  BookOpen, Check, ChevronRight, CircleHelp, FileText, History, Laptop, Loader2, Play,
  Printer, RefreshCw, Sparkles, Timer, Trash2,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { GamePreview, GameThumb } from '@/components/games/GameShelf';
import { plainError } from '@/lib/plainError.mjs';
import {
  COUNTS, GAMES, SOURCES, bingoSize, canMake, cardCount, counted, freshCount, gameInfo, gameLine,
  gameName, loopCards, loopShare, partnerBoardCount, readyFrom, sheetReady, shortDay, shortOf, topUp, totalWith,
} from '@/lib/classGames.mjs';
import { clockGoal, formatClock } from '@/lib/beatTheClock.mjs';
import styles from './Games.module.css';

const WAY_ICONS = { laptop: Laptop, paper: Printer };
const ROUND_MINUTES = { 4: 5, 8: 10, 12: 20 };
const inProgress = g => g.status === 'ready' && g.started && !g.finished;
const gamePath = g => `/games/${g.game_id}${inProgress(g) ? '?resume=1' : ''}`;
const button = `action-secondary ${styles.button}`;
const toggle = (ids, id) => ids.includes(id) ? ids.filter(x => x !== id) : [...ids, id];

function Pill({ on, onClick, children }) {
  return <button type="button" aria-pressed={on} onClick={onClick} className={styles.pill}>{children}</button>;
}

function GameRow({ game, onRemoved, onReuse }) {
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
      <div className="flex items-center flex-wrap gap-3">
        <Icon className="w-5 h-5 shrink-0" aria-hidden="true" style={{ color: 'var(--teal)' }} />
        <Link href={`/games/${game.game_id}`} className="flex-1 min-w-[135px] group">
          <span className="block text-[14.5px] font-bold break-words group-hover:underline" style={{ color: 'var(--text-dark)' }}>{game.title}</span>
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
            {game.status === 'ready' && <button type="button" onClick={() => onReuse(game)} className={styles.link}>Reuse questions</button>}
            <button type="button" aria-label={`Remove ${game.title}`} onClick={() => setAsking(true)} className="p-2 rounded-lg hover:bg-[#F4E9DC]">
              <Trash2 className="w-4 h-4" style={{ color: 'var(--text-light)' }} />
            </button>
            <Link href={gamePath(game)} className="action-secondary rounded-xl px-3 py-1.5 text-[13px] font-bold inline-flex items-center gap-1">
              {game.status === 'ready' ? (inProgress(game) ? 'Resume' : game.way === 'paper' ? 'Print' : 'Open') : 'Open'} <ChevronRight className="w-4 h-4" aria-hidden="true" />
            </Link>
          </>
        )}
      </div>
      {error && <p role="alert" className="text-[12.5px] mt-2" style={{ color: '#B91C1C' }}>{error}</p>}
    </li>
  );
}


function Shelf({ game, choose, words }) {
  const [help, setHelp] = useState(false);
  return (
    <>
      <div className={styles.bar}>
        <h2 className="font-serif">Make a game</h2>
        <button type="button" className={styles.link} aria-expanded={help} onClick={() => setHelp(!help)}>
          <CircleHelp aria-hidden="true" />{help ? 'Hide directions' : 'How to play'}
        </button>
      </div>
      <div role="group" aria-label="Choose a game" className={styles.shelf}>
        {GAMES.map(g => (
          <button type="button" key={g.id} className={styles.option} aria-pressed={g.id === game.id}
            onClick={() => choose(g.id)} aria-description={g.line}>
            <GameThumb id={g.id} />
            <strong>{g.name}</strong>
            {g.tags.map(tag => <small key={tag}>{tag}</small>)}
            {g.id === game.id && <Check strokeWidth={3.5} className={styles.tick} aria-hidden="true" />}
          </button>
        ))}
      </div>
      {help && (
        <section className={styles.help}>
          <div>
            <h3 className="font-bold text-[16px]">{game.name}</h3>
            <ol className="list-decimal pl-5 space-y-1 my-2">{game.steps.map(step => <li key={step}>{step}</li>)}</ol>
            <p className={styles.muted}>{game.prints}</p>
          </div>
          <div>
            <GamePreview id={game.id} words={words} />
            <p className={`${styles.muted} mt-1.5`}>Example {game.way === 'paper' ? 'on paper' : 'on your laptop'}</p>
          </div>
        </section>
      )}
    </>
  );
}

function WordList({ list, words, onChange }) {
  const ids = list.words.map(w => w.id);
  const all = ids.every(id => words.includes(id));
  return (
    <div className="space-y-1">
      <div className={styles.bar}>
        <span className={styles.flex}>
          <b>{list.title}</b>
          <span className={styles.muted}> · {list.key_terms ? 'Key terms' : 'Vocabulary'} · {shortDay(list.day)}</span>
        </span>
        <button type="button" className={styles.link} onClick={() => onChange(all
          ? words.filter(id => !ids.includes(id)) : [...new Set([...words, ...ids])])}>{all ? 'Clear list' : 'Select list'}</button>
      </div>
      <div className="grid sm:grid-cols-2 gap-1.5">
        {list.words.map(w => (
          <label key={w.id} className={`${styles.line} ${styles.pick}`}>
            <input type="checkbox" checked={words.includes(w.id)} onChange={() => onChange(toggle(words, w.id))} />
            <span className={styles.flex}><b>{w.word}</b><span className={`${styles.muted} block`}>{w.meaning}</span></span>
          </label>
        ))}
      </div>
    </div>
  );
}

function Materials({ game, items, isWords, ids, update }) {
  const earlier = items.filter(s => !s.upcoming);
  const upcoming = items.filter(s => s.upcoming);
  function show(s) {
    const id = s.assignment_id;
    if (isWords) return <WordList key={id} list={s} words={ids} onChange={update} />;
    const usable = readyFrom([s], [id], game) > 0;
    return (
      <label key={id} className={`${styles.line} ${styles.pick}`}>
        <input type="checkbox" disabled={!usable} checked={usable && ids.includes(id)} onChange={() => update(toggle(ids, id))} />
        <span className={styles.flex}><b>{s.title}</b>
          <span className={`${styles.muted} block`}>{s.label} · {shortDay(s.day || s.made)}</span>
        </span>
        <span className={usable ? styles.available : styles.muted}>{sheetReady(s, game)}</span>
      </label>
    );
  }
  const limit = isWords ? 2 : 6;
  return (
    <div className="space-y-2">
      {!earlier.length && <p>{isWords ? 'This class has no earlier words or key terms.' : 'This class has no earlier sheets.'} Choose New topic to write questions.</p>}
      {earlier.slice(0, limit).map(show)}
      {earlier.length > limit && <details><summary>Older material ({earlier.length - limit})</summary>
        <div className="space-y-2">{earlier.slice(limit).map(show)}</div>
      </details>}
      {upcoming.length > 0 && <details><summary>Upcoming material ({upcoming.length})</summary>
        <div className="space-y-2">{upcoming.map(show)}</div>
      </details>}
    </div>
  );
}

function summary(source, rows, review, count) {
  if (source === 'fresh') return ['New topic', 'Lulia writes and checks the questions.'];
  if (source === 'reuse') return [review?.title || 'Choose a saved game', review ? `Saved ${gameName(review)} · A new copy keeps the original intact.` : ''];
  if (source === 'missed') return ['Review what we missed', 'Questions missed by at least two students on approved work in this class.'];
  const words = source === 'words';
  if (!rows.length) return [words ? 'Choose words or key terms' : 'Choose class sheets', ''];
  const names = [...new Set(rows.map(r => r.topic || r.title))];
  const days = [...new Set(rows.map(r => r.day || r.made).filter(Boolean))].sort();
  const dates = days.length > 1 ? `${shortDay(days[0])} – ${shortDay(days.at(-1))}` : shortDay(days[0]);
  const topic = names.length > 1 ? `${names[0]} + ${names.length - 1} more` : names[0];
  return [topic, [words ? counted(count, 'word') : counted(rows.length, 'class sheet'), dates,
    rows.some(r => r.upcoming) && 'Includes upcoming material'].filter(Boolean).join(' · ')];
}

function prep(id, n, roster) {
  if (id === 'loop') return loopShare(n, roster);
  if (id === 'room') return `${n} wall cards and recording strips for the class.`;
  if (id === 'four') return `${n} questions · ${counted(partnerBoardCount(roster), 'partner board')} and your key.`;
  return `${bingoSize(n)} Bingo · ${cardCount(roster)} cards and your calling sheet.`;
}

function RoundLength({ clock, count, onChange }) {
  return (
    <div className={styles.cluster} role="group" aria-label="Round length">
      {COUNTS.filter(c => ROUND_MINUTES[c]).map(c => (
        <Pill key={c} on={count === c} onClick={() => onChange(c)}>
          {clock ? counted(c, 'question') : `${ROUND_MINUTES[c]} min`}
        </Pill>
      ))}
      {!clock && (
        <select className={styles.longer} aria-label="Longer quiz board" value={count > 12 ? count : ''}
          onChange={e => onChange(Number(e.target.value))}>
          <option value="" disabled>More</option>
          {COUNTS.filter(c => c > 12).map(c => <option key={c} value={c}>{counted(c, 'question')}</option>)}
        </select>
      )}
    </div>
  );
}

function Builder({ data, reuse, onReuse, ready, missing }) {
  const router = useRouter();
  const { sheets, word_lists: lists, roster, teaching } = data;
  const [game, setGame] = useState(reuse && reuse.game === 'board' ? 'clock' : 'board');
  const [picked, setPicked] = useState(() => sheets.filter(s => s.suggested && !s.upcoming).map(s => s.assignment_id));
  const [words, setWords] = useState(() => lists.filter(s => s.suggested && !s.upcoming).flatMap(s => s.words.map(w => w.id)));
  const [source, setSource] = useState(reuse ? 'reuse' : picked.length ? 'sheets' : words.length ? 'words' : 'fresh');
  const [editing, setEditing] = useState(false);
  const [topic, setTopic] = useState(teaching?.topic || '');
  const [count, setCount] = useState(4);
  const [topup, setTopup] = useState(false);
  const [making, setMaking] = useState(false);
  const [error, setError] = useState('');
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => { live.current = false; };
  }, []);

  const g = gameInfo(game);
  const laptop = g.way === 'laptop';
  const usable = new Set(sheets.filter(s => laptop ? s.ready : s.squares).map(s => s.assignment_id));
  const chosen = picked.filter(id => usable.has(id));
  const wordLists = lists.filter(l => l.words.some(w => words.includes(w.id)));
  const ticked = wordLists.flatMap(l => l.words.filter(w => words.includes(w.id)));
  const rows = source === 'words' ? wordLists : sheets.filter(s => (chosen.length ? chosen : picked).includes(s.assignment_id));
  const review = source === 'missed' ? data.missed : reuse;
  const fresh = source === 'fresh';
  const available = format => source === 'sheets' ? readyFrom(sheets, picked, format)
    : source === 'words' ? ticked.length : Number(gameInfo(format).way === 'paper' ? review?.squares : review?.count) || 0;
  const have = fresh ? 0 : available(game);
  const more = have && (source === 'sheets' || source === 'words') ? topUp(game, have, count) : 0;
  const topped = topup && more > 0;
  const generating = fresh || topped;
  const total = fresh ? freshCount(game, count, roster) : totalWith(game, have, topped, count);
  const n = game === 'loop' ? loopCards(total, roster) : total;
  const [title, description] = summary(source, rows, review, have);
  const check = canMake({ source, game, sheets, picked: chosen, words: have, topic, topup: topped, review });
  const tooFew = !fresh && have < g.need && !topped;
  const canBoard = !laptop && !fresh && available('board') >= 4;
  function change(set, value) { set(value); setTopup(false); setError(''); }
  function choose(id) {
    change(setGame, id);
    if (id === 'clock') setCount(4);
  }

  async function make() {
    if (!check.ok || making) return;
    setMaking(true); setError('');
    try {
      const body = { game, source, count: laptop ? count : null, topup: topped };
      if (source === 'sheets') body.assignment_ids = chosen;
      if (source === 'words') body.word_ids = words;
      if (source === 'reuse') body.reuse_id = reuse.game_id;
      if (fresh) body.topic = topic.trim();
      const made = await apiFetch(`/api/v1/class-games/classes/${data.class.class_id}`, { method: 'POST', body: JSON.stringify(body) });
      if (live.current) router.push(`/games/${made.game_id}`);
    } catch (e) {
      setError(plainError(e, 'Lulia couldn’t make that game. Try again.'));
      setMaking(false);
    }
  }

  return (
    <section className={styles.panel} aria-label="Make a game">
      <fieldset disabled={making} className="min-w-0">
        <Shelf game={g} choose={choose} words={source === 'words' ? ticked : null} />
        {missing && <p role="alert" className={styles.alert}>That game isn’t available in this class. Choose other material below.</p>}
        <div className={`${styles.line} ${styles.source}`}>
          <BookOpen aria-hidden="true" size={30} color="var(--teal)" />
          <div className={styles.flex}><strong>{title}</strong><p className={styles.muted}>{description}</p></div>
          <button type="button" aria-expanded={editing} className={styles.link} onClick={() => setEditing(!editing)}>
            {editing ? 'Done' : 'Change'}
          </button>
        </div>

        {editing && (
          <div className={`${styles.picker} space-y-3`}>
            <div className={styles.cluster} role="group" aria-label="Question source">
              {SOURCES.map(s => <Pill key={s.id} on={source === s.id} onClick={() => change(setSource, s.id)}>{s.label}</Pill>)}
            </div>
            {source === 'sheets' && <Materials game={game} items={sheets} ids={picked} update={ids => change(setPicked, ids)} />}
            {source === 'words' && <Materials key="words" game={game} items={lists} isWords ids={words} update={ids => change(setWords, ids)} />}
            {source === 'missed' && <p className={styles.muted}>{counted(data.missed?.count || 0, 'question')} from approved papers. Only the questions and answers go into the game.</p>}
            {source === 'reuse' && (ready.length ? <label className="block font-bold">Use questions from
              <select className={styles.topic} value={reuse?.game_id || ''} onChange={e => change(onReuse, ready.find(r => r.game_id === e.target.value))}>
                <option value="">Choose a game</option>
                {ready.map(r => <option key={r.game_id} value={r.game_id}>{r.title} · {gameName(r)} · {r.count} questions · {shortDay(r.created_at)}</option>)}
              </select>
            </label> : <p>Make a game first. You can reuse its questions here.</p>)}
            <button type="button" className={button} onClick={() => setEditing(false)}>Use selection</button>
          </div>
        )}

        {fresh && <div className="mb-4">
          <label className="font-bold">Topic or standard for grade {data.class.grade_level}
            <input className={styles.topic} value={topic} maxLength={300} placeholder="Adding fractions with unlike denominators"
              onChange={e => change(setTopic, e.target.value)} />
          </label>
          <p className={styles.muted}>Leave student names out. The questions will also be saved as task cards in this class’s Materials.</p>
        </div>}

        {(tooFew || topped || more > 0 && (!laptop || have < count && count > 4)) && (
          <div className={styles.notice}>
            <p role="status">
              {topped ? `Lulia will write ${more} more to go with your ${have}.`
                : !laptop ? `${counted(have, 'different short answer')} available. ${tooFew ? g.needs + ' 8.' : ''}`
                  : !tooFew ? `${have} questions available.`
                    : more ? shortOf(game, have, source) : check.why}
            </p>
            <div className={styles.line}>
              {!!more && <button type="button" onClick={() => setTopup(!topped)} className={styles.link}>
                {topped ? 'Undo' : `Keep these and let Lulia write ${more} more`}</button>}
              {tooFew && canBoard && <button type="button" className={styles.link} onClick={() => choose('board')}>Use Quiz board now</button>}
              {tooFew && !editing && <button type="button" className={styles.link} onClick={() => setEditing(true)}>Choose other material</button>}
            </div>
          </div>
        )}

        {error && <p role="alert" className={styles.alert}>{error}</p>}
        <div className={styles.bar}>
          <div className={styles.flex} aria-live="polite">
            {laptop && <RoundLength clock={game === 'clock'} count={count} onChange={value => change(setCount, value)} />}
            <div className={styles.muted}>
              {generating && <p className="mt-2">About a minute · Uses one of today’s new sheets.</p>}
              {check.ok && !laptop && <p>{prep(game, n, roster)}</p>}
              {check.ok && game === 'clock' && <p className="mt-2">5 minutes · Class goal of {clockGoal(n)} out of {n}</p>}
              {check.ok && generating && game === 'board' && <p>{counted(n, 'question')} to review</p>}
              {!check.ok && fresh && check.why}
            </div>
          </div>
          <button type="button" disabled={!check.ok || making} onClick={make} className={`action-primary ${styles.button} ${styles.make}`}>
            {making ? <><Loader2 className="animate-spin" /> Making the game…</> : generating
              ? <><Sparkles aria-hidden="true" /> Write questions</>
              : <>{check.ok ? `Review ${n} questions` : 'Review questions'} <ChevronRight aria-hidden="true" /></>}
          </button>
        </div>
      </fieldset>
    </section>
  );
}

function ClassGames({ classId, initialId }) {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [saved, setSaved] = useState(false);
  const [reuse, setReuse] = useState(null);
  const [missing, setMissing] = useState(false);
  const [tries, setTries] = useState(0);

  useEffect(() => {
    let live = true;
    setFailed(false);
    apiFetch(`/api/v1/class-games/classes/${classId}`)
      .then(r => {
        const from = initialId && r.games.find(g => g.game_id === initialId && g.status === 'ready');
        if (!live) return;
        setReuse(from || null);
        setMissing(!!initialId && !from);
        setData(r);
      })
      .catch(() => { if (live) setFailed(true); });
    return () => { live = false; };
  }, [classId, initialId, tries]);

  if (failed) return <div role="alert" className={styles.line}>Lulia couldn’t load this class’s games.
    <button type="button" className={button} onClick={() => setTries(t => t + 1)}><RefreshCw aria-hidden="true" />Try again</button>
  </div>;
  if (!data) return <div role="status" className={styles.line}><Loader2 className="animate-spin" />Opening this class’s games…</div>;
  const ready = data.games.filter(g => g.status === 'ready');
  const last = ready.filter(inProgress).sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at)))[0];
  function remove(id) {
    setData(now => ({ ...now, games: now.games.filter(g => g.game_id !== id) }));
    if (reuse?.game_id === id) setReuse(null);
  }
  return (
    <div className={styles.page}>
      <div className={`${styles.line} ${styles.header}`}>
        <Image src="/icons/gamepad.png" alt="" width={48} height={48} />
        <div className={styles.flex}>
          <h1 className="font-serif">Games</h1>
          <p className={styles.muted}>{data.class.name}</p>
        </div>
        <button type="button" className={button} onClick={() => setSaved(!saved)}>
          {saved ? <><FileText aria-hidden="true" />Make a game</> : <><History aria-hidden="true" />Saved games ({data.games.length})</>}
        </button>
      </div>
      {saved ? (
        <section className="space-y-3">
          <h2 className="font-serif">Saved games</h2>
          {data.games.length ? <ul className="space-y-2">{data.games.map(item => (
            <GameRow key={item.game_id} game={item} onRemoved={remove}
              onReuse={g => { setReuse(g); setMissing(false); setSaved(false); }} />
          ))}</ul> : <p>Games you make for {data.class.name} will appear here.</p>}
        </section>
      ) : (
        <>
          {last && <section aria-label="Continue playing" className={`${styles.line} ${styles.resume}`}>
            {last.game === 'clock' ? <Timer size={30} aria-hidden="true" /> : <Laptop size={30} aria-hidden="true" />}
            <div className={styles.flex}>
              <strong>{last.title}</strong>
              <p className={styles.muted}>{gameName(last)} · {last.game === 'clock' ? formatClock(last.remaining_ms) : counted(last.teams, 'team')} · {counted(last.remaining, 'question')} left</p>
            </div>
            <Link className={button} href={gamePath(last)}><Play aria-hidden="true" />Resume</Link>
          </section>}
          <Builder data={data} reuse={reuse} onReuse={setReuse} ready={ready} missing={missing} />
        </>
      )}
      <p className={styles.note}>Scores stay in this game. They don’t change grades or the calendar.</p>
    </div>
  );
}

function Games() {
  const { activeClassId, loading } = useClassContext();
  const params = useSearchParams();
  const initialId = params.get('reuse');
  if (loading) return null;
  if (!activeClassId) return (
    <div className="text-center py-16">
      <Image src="/icons/gamepad.png" alt="" width={56} height={56} className="mx-auto mb-4" />
      <h1 className="font-serif text-[24px]">Choose a class</h1>
      <p className={styles.muted}>Choose a class to make a game from its lessons.</p>
    </div>
  );
  return <ClassGames key={`${activeClassId}-${initialId}`} classId={activeClassId} initialId={initialId} />;
}

export default function GamesPage() {
  return <Suspense fallback={null}><Games /></Suspense>;
}
