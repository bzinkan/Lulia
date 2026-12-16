'use client';
// A class game opens for teacher review before playing on a laptop or printing.
import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ArrowLeft, ArrowRightLeft, Loader2, Play, Printer, RefreshCw, RotateCcw } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useItemClass } from '@/components/ClassContext';
import QuizBoard from '@/components/games/QuizBoard';
import BeatTheClock from '@/components/games/BeatTheClock';
import { cleanClock, clockFinished, clockGoal, clockScore, clockStarted, formatClock } from '@/lib/beatTheClock.mjs';
import { plainError } from '@/lib/plainError.mjs';
import {
  bingoLine, cardCount, clampCards, cleanState, counted, doneIds, gameInfo, gameLine, gameOf, loopShare,
  partnerBoardCount, playAgain, scores, stageWords, stripCount, teamLabel,
} from '@/lib/classGames.mjs';

const POLL_MS = 2500;
const SAVE_MS = 600;
const card = { background: 'var(--warm-card)', border: '1px solid var(--border)' };

function Back() {
  return (
    <Link href="/games" className="inline-flex items-center gap-1.5 text-[13.5px] font-bold" style={{ color: 'var(--action-terracotta)' }}>
      <ArrowLeft className="w-4 h-4" aria-hidden="true" /> Games
    </Link>
  );
}

function Questions({ game, state, onEdit, busy, error }) {
  const kind = gameOf(game);
  const locked = kind === 'clock' && clockStarted(state);
  const played = state ? doneIds(state) : new Set();
  const canSwap = game.can_swap && !locked;
  const minimum = gameInfo(game).need;
  const canRemove = game.questions.length > minimum;
  return (
    <section aria-labelledby="game-questions">
      <div className="flex items-center justify-between gap-2 flex-wrap mb-1">
        <h2 id="game-questions" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Review questions</h2>
        {!busy && (
          <Link href={`/games?reuse=${game.game_id}`} className="inline-flex items-center gap-1.5 text-[13.5px] font-bold py-2" style={{ color: 'var(--action-terracotta)' }}>
            <ArrowRightLeft size={16} aria-hidden="true" /> Use in another game
          </Link>
        )}
      </div>
      <p className="text-[12.5px] mb-3" style={{ color: 'var(--text-mid)' }}>
        {locked ? 'Questions stay the same once the clock starts. Start over to change them.'
          : canSwap ? 'Swap a question for another from the same selection. Only this game changes.'
            : canRemove ? 'Changes apply to this game only.'
              : `This game needs at least ${minimum} questions.`}
      </p>
      {error && <p role="alert" className="text-[13px] mb-2 rounded-lg px-3 py-2" style={{ background: 'var(--red-bg)', color: '#991B1B' }}>{error}</p>}
      <ol className="space-y-2">
        {game.questions.map((q, index) => {
          const editable = !locked && !played.has(q.id);
          return (
            <li key={q.id} className="rounded-2xl px-3 sm:px-4 py-3 flex flex-wrap gap-2 sm:gap-3 items-center" style={{ background: 'white', border: '1px solid var(--border)' }}>
              <div className="flex flex-[1_1_300px] gap-3 items-start min-w-0">
                <span className="rounded-full px-2.5 py-1 text-[12px] font-extrabold tabular-nums shrink-0"
                  style={kind === 'board' ? { background: 'var(--amber-bg)', color: '#78350F' } : { background: '#E3F0E9', color: '#275D63' }}>
                  {kind === 'board' ? q.points : index + 1}
                </span>
                <div className="min-w-0 [overflow-wrap:anywhere]">
                  <p className="text-[14px]" style={{ color: 'var(--text-dark)' }}>{q.text}</p>
                  <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{q.kind === 'word' ? 'The word' : 'Answer'}: <strong style={{ color: 'var(--text-dark)' }}>{q.answer}</strong></p>
                </div>
              </div>
              {editable && (canSwap || canRemove) && (
                <div className="flex gap-2 ml-auto text-[13px]">
                  {canSwap && (
                    <button type="button" disabled={!!busy} onClick={() => onEdit(q.id, 'swap')}
                      aria-label={`Swap question ${index + 1}`} className="action-secondary rounded-lg px-3 py-2 font-bold">
                      {busy?.id === q.id && busy.action === 'swap' ? 'Swapping…' : 'Swap'}
                    </button>
                  )}
                  {canRemove && (
                    <button type="button" disabled={!!busy} onClick={() => onEdit(q.id, 'remove')}
                      aria-label={`Take out question ${index + 1}`} className="action-secondary rounded-lg px-3 py-2 font-bold">
                      {busy?.id === q.id && busy.action === 'remove' ? 'Taking out…' : 'Take out'}
                    </button>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

// What each paper game prints, in the words of its card on this page.
const PRINTS = {
  bingo: { title: 'Bingo cards', count: 'Cards', button: 'Print the cards' },
  loop: { title: 'Loop cards', count: null, button: 'Print the cards' },
  room: { title: 'Wall cards and recording strips', count: 'Recording strips', button: 'Print the cards and strips' },
  four: { title: 'Four in a Row', count: 'Partner boards', button: 'Print boards and questions' },
};

function Cards({ game, editing }) {
  const kind = gameOf(game);
  const words = PRINTS[kind] || PRINTS.bingo;
  const [cards, setCards] = useState(() => {
    if (kind === 'four') return partnerBoardCount(game.roster);
    return kind === 'room' ? stripCount(game.roster) : cardCount(game.roster);
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const students = game.roster > 0 ? `This class has ${counted(game.roster, 'student')}` : '';

  async function print() {
    setBusy(true); setError('');
    // Opened during the click, so a pop-up blocker lets the PDF through after the wait.
    const tab = window.open('about:blank', '_blank');
    try {
      const body = words.count ? { cards: clampCards(cards) } : {};
      const r = await apiFetch(`/api/v1/class-games/${game.game_id}/print`, { method: 'POST', body: JSON.stringify(body) });
      if (tab) { tab.opener = null; tab.location.href = r.pdf_url; } else window.location.href = r.pdf_url;
    } catch (e) {
      if (tab) tab.close();
      setError(plainError(e, 'Lulia couldn’t make the cards to print. Try again.'));
    }
    setBusy(false);
  }

  return (
    <section aria-labelledby="game-cards" className="rounded-card p-5 space-y-3" style={card}>
      <h2 id="game-cards" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>{words.title}</h2>
      <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
        {kind === 'loop' && `${counted(game.count, 'card')}, eight to a page with lines to cut on. The first page is yours: the loop in order, so you can follow along and help a student who is stuck, with a line for the class’s time.`}
        {kind === 'room' && `${counted(game.count, 'card')} for the walls, two to a page, with letters so they can go up in any order. The first page is yours: the order of the letters, so one look at a strip tells you whether a pair stayed on the loop.`}
        {kind === 'bingo' && `${bingoLine(game.bingo)} Every card is different. The first page is yours: the questions to read out, with their answers and a box to tick.`}
        {kind === 'four' && 'Partners take turns choosing an open square and solving the matching question. Both check their work. A correct answer claims that square with an X or O. The first player to get four in a row wins.'}
      </p>
      <div className="flex flex-wrap items-end gap-3">
        {words.count && (
          <label className="text-[12.5px] font-bold" style={{ color: 'var(--text-dark)' }}>
            {words.count}
            <input type="number" min={1} max={60} value={cards} onChange={(e) => setCards(e.target.value)} onBlur={() => setCards(clampCards(cards))}
              className="block mt-1 w-24 rounded-xl px-3 py-2 text-[14px] outline-none focus:ring-2 focus:ring-[#275D63]"
              style={{ background: 'white', border: '1px solid var(--border)', color: 'var(--text-dark)' }} />
          </label>
        )}
        <button type="button" onClick={print} disabled={busy || editing} className="action-primary rounded-xl px-5 py-2.5 text-[14.5px] font-bold inline-flex items-center gap-2">
          {busy ? <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" /> : <Printer className="w-4 h-4" aria-hidden="true" />}
          {busy ? 'Making the pages…' : words.button}
        </button>
      </div>
      <p className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
        {kind === 'bingo' && (
          <>
            {students ? `${students}: one card each and two spare. ` : 'This class has no class list, so this is a class set. '}
            Two cards print on a page, with a line to cut on. Students cover or cross out an answer; nothing is handed in.
          </>
        )}
        {kind === 'loop' && `${loopShare(game.count, game.roster)} Every card has to be held, or the loop breaks. Nothing is handed in.`}
        {kind === 'four' && (
          <>
            {students && `${students}. `}Print one board per pair. Your key comes first, followed by the boards and questions.
            {game.count < 16 && ' Some question numbers appear twice. Claim only the square you chose.'}
          </>
        )}
        {kind === 'room' && (
          <>
            {students ? `${students}: a strip each, or half as many when they work in pairs. ` : 'This class has no class list, so this is a class set of strips. '}
            Strips print four to a page. Nothing is handed in.
          </>
        )}
      </p>
      {error && <p role="alert" className="text-[13px] rounded-lg px-3 py-2" style={{ background: 'var(--red-bg)', color: '#991B1B' }}>{error}</p>}
    </section>
  );
}

export default function GamePage() {
  const { id } = useParams();
  return <GameDetails key={id} id={id} />;
}

function savedState(game) {
  return gameOf(game) === 'clock' ? cleanClock(game.state, game.questions) : cleanState(game.state);
}

function GameDetails({ id }) {
  const [game, setGame] = useState(null);
  const [problem, setProblem] = useState(null);         // 'gone' | 'failed'
  const [state, setState] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
  const [busy, setBusy] = useState(null);
  const [listError, setListError] = useState('');
  const [tries, setTries] = useState(0);
  const timer = useRef(null);
  const waiting = useRef(null);                          // a score not yet sent
  const saving = useRef(null);
  const lastStatus = useRef(null);

  useItemClass(game?.class_id);                          // a game opens in its own class

  useEffect(() => {
    let live = true;
    let poll = null;
    async function load() {
      try {
        const g = await apiFetch(`/api/v1/class-games/${id}`);
        if (!live) return;
        setGame(g); setProblem(null);
        lastStatus.current = g.status;
        if (g.way === 'laptop' && g.status === 'ready') {
          setState(savedState(g));
          if (g.started && !g.finished && new URLSearchParams(window.location.search).get('resume') === '1') {
            setPlaying(true);
          }
        }
        if (g.status === 'writing') poll = setTimeout(load, POLL_MS);
      } catch (e) {
        if (!live) return;
        if (e?.status === 404) setProblem('gone');
        else if (lastStatus.current === 'writing') poll = setTimeout(load, POLL_MS * 2);     // a blip while waiting: ask again
        else setProblem('failed');
      }
    }
    load();
    return () => { live = false; clearTimeout(poll); };
  }, [id, tries]);

  // Serialize writes. A slow earlier save must never put time back on the
  // clock, undo a later answer, or arrive after a question was changed.
  const send = useCallback((next) => {
    waiting.current = null;
    const put = () => apiFetch(`/api/v1/class-games/${id}/state`, { method: 'PUT', body: JSON.stringify({ state: next }), keepalive: true });
    const request = saving.current ? saving.current.then(put) : put();
    const result = request.then(() => true, () => false).then((ok) => {
      if (saving.current === result) {
        saving.current = null;
        if (!ok && !waiting.current) waiting.current = next;
        setSaveFailed(!ok);
      }
      return ok;
    });
    saving.current = result;
    return result;
  }, [id]);

  const change = useCallback((next, immediate = false) => {
    setState(next);
    clearTimeout(timer.current);
    if (immediate) send(next);
    else {
      waiting.current = next;
      timer.current = setTimeout(() => send(next), SAVE_MS);
    }
  }, [send]);

  // A score still waiting goes when the board closes or the page is left.
  const flush = useCallback(() => {
    clearTimeout(timer.current);
    return waiting.current ? send(waiting.current) : saving.current || Promise.resolve(true);
  }, [send]);
  useEffect(() => () => { flush(); }, [flush]);

  async function editQuestion(questionId, action) {
    setBusy({ id: questionId, action }); setListError('');
    const swap = action === 'swap';
    try {
      if (!await flush()) {
        setListError('Save the round before changing the questions.');
        return;
      }
      const path = `/api/v1/class-games/${id}/questions/${encodeURIComponent(questionId)}`;
      const g = await apiFetch(swap ? `${path}/swap` : path, { method: swap ? 'POST' : 'DELETE' });
      setGame((now) => ({ ...now, ...g }));
      if (g.way === 'laptop') setState(savedState(g));
    } catch (e) {
      setListError(plainError(e, swap ? 'Lulia couldn’t swap that question. Try again.' : 'Lulia couldn’t take that question out. Try again.'));
    } finally {
      setBusy(null);
    }
  }

  if (problem === 'gone') {
    return (
      <div className="max-w-[820px] mx-auto space-y-4">
        <Back />
        <p className="text-[15px]" style={{ color: 'var(--text-dark)' }}>This game is not here any more.</p>
      </div>
    );
  }
  if (problem === 'failed') {
    return (
      <div className="max-w-[820px] mx-auto space-y-4">
        <Back />
        <div role="alert" className="rounded-card p-5 flex flex-wrap items-center gap-3" style={card}>
          <p className="flex-1 text-[14px]" style={{ color: 'var(--text-dark)' }}>Lulia couldn’t open this game. Nothing is lost.</p>
          <button type="button" onClick={() => setTries((n) => n + 1)} className="action-secondary rounded-xl px-4 py-2 text-[13.5px] font-bold inline-flex items-center gap-2">
            <RefreshCw className="w-4 h-4" aria-hidden="true" /> Try again
          </button>
        </div>
      </div>
    );
  }
  if (!game) {
    return (
      <div role="status" className="max-w-[820px] mx-auto py-16 flex items-center justify-center gap-3 text-[14px]" style={{ color: 'var(--text-mid)' }}>
        <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" /> Opening the game…
      </div>
    );
  }

  const clock = gameOf(game) === 'clock';
  const started = !!state && (clock ? clockStarted(state) : state.log.length > 0);
  const finished = !!state && (clock ? clockFinished(state, game.questions) : doneIds(state).size === game.questions.length);
  const totals = state && !clock ? scores(state) : [];
  const Player = clock ? BeatTheClock : QuizBoard;

  return (
    <div className="max-w-[820px] mx-auto space-y-6">
      <Back />
      <div>
        <h1 className="font-serif text-[28px] leading-tight" style={{ color: 'var(--text-dark)' }}>{game.title}</h1>
        <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
          {game.class_name ? `${game.class_name} · ` : ''}{gameLine(game)}
        </p>
      </div>

      {game.status === 'writing' && (
        <div role="status" className="rounded-card p-6 space-y-2" style={card}>
          <p className="flex items-center gap-3 text-[16px] font-bold" style={{ color: 'var(--text-dark)' }}>
            <Loader2 className="w-5 h-5 animate-spin" aria-hidden="true" /> {stageWords(game.stage)}…
          </p>
          <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
            {game.topup > 0
              ? `About a minute. Lulia is writing ${counted(game.topup, 'more question')} to go with the ${game.kept} you chose, and checks every answer as it does for a sheet. `
              : 'About a minute. Lulia writes the questions and checks every answer, as it does for a sheet. '}
            You can leave this page: the game will be in this class’s list.
          </p>
        </div>
      )}

      {game.status === 'failed' && (
        <div role="alert" className="rounded-card p-5 space-y-3" style={card}>
          <p className="text-[14.5px]" style={{ color: 'var(--text-dark)' }}>{game.error || 'Lulia couldn’t write the questions for this game. Try again.'}</p>
          <Link href="/games" className="action-primary inline-flex rounded-xl px-4 py-2 text-[14px] font-bold">Make another game</Link>
        </div>
      )}

      {game.status === 'ready' && game.way === 'laptop' && state && (
        <section className="rounded-card p-5 space-y-3" style={card}>
          <div className="flex flex-wrap items-center gap-3">
            <button type="button" disabled={!!busy} onClick={() => setPlaying(true)} className="action-primary rounded-xl px-5 py-3 text-[16px] font-bold inline-flex items-center gap-2">
              <Play className="w-5 h-5 shrink-0" aria-hidden="true" />
              {finished ? 'View results' : started ? 'Resume' : clock ? 'Start 5-minute round' : 'Play Quiz board'}
            </button>
            {started && (
              <button type="button" disabled={!!busy} onClick={() => change(clock ? cleanClock(null, game.questions) : playAgain(state), true)} className="action-secondary rounded-xl px-4 py-2.5 text-[14px] font-bold inline-flex items-center gap-2">
                <RotateCcw className="w-4 h-4" aria-hidden="true" /> Start over
              </button>
            )}
            {started && (
              <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
                {clock ? `${clockScore(state)} correct · ${formatClock(state.remaining_ms)} left`
                  : state.teams.map((_, i) => `${teamLabel(state, i)} ${totals[i]}`).join(' · ')}
              </p>
            )}
          </div>
          <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
            {clock ? `Read each question aloud and check the class’s answer. The class needs ${clockGoal(game.count)} of ${game.count} correct in five minutes. Pause anytime for discussion.`
              : 'It opens on this screen only. Split the class into teams, read each question out, and tap the teams that got it. Teams answer on whiteboards or scrap paper.'}
          </p>
          {saveFailed && (
            <p role="status" className="text-[13px] font-bold" style={{ color: '#954315' }}>
              Progress hasn’t saved yet. <button className="underline" type="button" onClick={flush}>Try again</button>
            </p>
          )}
        </section>
      )}

      {game.status === 'ready' && game.note && (
        <p role="status" className="rounded-xl px-4 py-3 text-[13.5px]" style={{ background: 'var(--amber-bg)', border: '1px solid #F2D58A', color: 'var(--text-dark)' }}>{game.note}</p>
      )}

      {game.status === 'ready' && game.way === 'paper' && <Cards game={game} editing={!!busy} />}

      {game.status === 'ready' && (
        <>
          <Questions game={game} state={state} onEdit={editQuestion} busy={busy} error={listError} />
          {game.sheet_id && !game.note && (
            <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
              {game.from === 'fresh' ? 'Lulia also kept these as task cards in this class’s Materials. ' : 'Lulia kept the questions it wrote as task cards in this class’s Materials. '}<Link href={`/assignments/${game.sheet_id}`} className="font-bold underline" style={{ color: 'var(--action-terracotta)' }}>Open the task cards</Link>
            </p>
          )}
        </>
      )}

      {playing && state && (
        <Player game={game} state={state} onChange={change} saveFailed={saveFailed} onClose={() => { flush(); setPlaying(false); }} />
      )}
    </div>
  );
}
