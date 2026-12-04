'use client';
// One game of a class (Phase 152; loop cards and around the room are Phase 157): its questions with their answers,
// Play for the quiz board, the cards to print for a paper game. The teacher sees every question before the class
// does and can take any out.
import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ArrowLeft, Loader2, Play, Printer, RefreshCw, RotateCcw } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useItemClass } from '@/components/ClassContext';
import QuizBoard from '@/components/games/QuizBoard';
import { plainError } from '@/lib/plainError.mjs';
import {
  bingoLine, cardCount, clampCards, cleanState, counted, gameLine, gameOf, loopShare, playAgain, scores, stageWords,
  stripCount, teamLabel,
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

function Questions({ game, onTakeOut, busyId, error }) {
  return (
    <section aria-labelledby="game-questions">
      <h2 id="game-questions" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>The questions</h2>
      <p className="text-[12.5px] mb-3" style={{ color: 'var(--text-mid)' }}>
        Read them through before you play. Take out any you don’t want; the sheet it came from is not changed.
      </p>
      {error && <p role="alert" className="text-[13px] mb-2 rounded-lg px-3 py-2" style={{ background: 'var(--red-bg)', color: '#991B1B' }}>{error}</p>}
      <ol className="space-y-2">
        {game.questions.map((q) => (
          <li key={q.id} className="rounded-2xl px-4 py-3 flex gap-3 items-start" style={{ background: 'white', border: '1px solid var(--border)' }}>
            {game.way === 'laptop' && (
              <span className="rounded-full px-2.5 py-0.5 text-[12px] font-extrabold tabular-nums shrink-0 mt-0.5" style={{ background: 'var(--amber-bg)', color: '#78350F' }}>{q.points}</span>
            )}
            <div className="flex-1 min-w-0">
              <p className="text-[14px]" style={{ color: 'var(--text-dark)' }}>{q.text}</p>
              <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{q.kind === 'word' ? 'The word' : 'Answer'}: <strong style={{ color: 'var(--text-dark)' }}>{q.answer}</strong></p>
            </div>
            <button type="button" disabled={!!busyId} onClick={() => onTakeOut(q.id)}
              className="action-secondary rounded-lg px-2.5 py-1 text-[12.5px] font-bold shrink-0">
              {busyId === q.id ? 'Taking out…' : 'Take out'}
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
}

// What each paper game prints, in the words of its card on this page.
const PRINTS = {
  bingo: { title: 'Bingo cards', count: 'Cards', button: 'Print the cards' },
  loop: { title: 'Loop cards', count: null, button: 'Print the cards' },
  room: { title: 'Wall cards and recording strips', count: 'Recording strips', button: 'Print the cards and strips' },
};

function Cards({ game }) {
  const kind = gameOf(game);
  const words = PRINTS[kind] || PRINTS.bingo;
  const [cards, setCards] = useState(() => (kind === 'room' ? stripCount(game.roster) : cardCount(game.roster)));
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
        <button type="button" onClick={print} disabled={busy} className="action-primary rounded-xl px-5 py-2.5 text-[14.5px] font-bold inline-flex items-center gap-2">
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
  const [game, setGame] = useState(null);
  const [problem, setProblem] = useState(null);         // 'gone' | 'failed'
  const [state, setState] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [saveFailed, setSaveFailed] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [listError, setListError] = useState('');
  const [tries, setTries] = useState(0);
  const timer = useRef(null);
  const waiting = useRef(null);                          // a score not yet sent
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
        if (g.way === 'laptop' && g.status === 'ready') setState((now) => now || cleanState(g.state));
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

  const send = useCallback((next) => {
    waiting.current = null;
    return apiFetch(`/api/v1/class-games/${id}/state`, { method: 'PUT', body: JSON.stringify({ state: next }), keepalive: true })
      .then(() => setSaveFailed(false))
      .catch(() => { waiting.current = next; setSaveFailed(true); });
  }, [id]);

  const change = useCallback((next) => {
    setState(next);
    waiting.current = next;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => send(next), SAVE_MS);
  }, [send]);

  // A score still waiting goes when the board closes or the page is left.
  const flush = useCallback(() => {
    clearTimeout(timer.current);
    return waiting.current ? send(waiting.current) : Promise.resolve();
  }, [send]);
  useEffect(() => () => { flush(); }, [flush]);

  async function takeOut(questionId) {
    setBusyId(questionId); setListError('');
    try {
      await flush();          // the score as it stands first, so the two never cross
      const g = await apiFetch(`/api/v1/class-games/${id}/questions/${encodeURIComponent(questionId)}`, { method: 'DELETE' });
      setGame((now) => ({ ...now, ...g }));
      if (g.way === 'laptop') setState(cleanState(g.state));
    } catch (e) {
      setListError(plainError(e, 'Lulia couldn’t take that question out. Try again.'));
    }
    setBusyId(null);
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

  const started = !!state?.log?.length;
  const totals = state ? scores(state) : [];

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
            <button type="button" onClick={() => setPlaying(true)} className="action-primary rounded-xl px-6 py-3 text-[16px] font-bold inline-flex items-center gap-2">
              <Play className="w-5 h-5" aria-hidden="true" /> {started ? 'Carry on' : 'Play'}
            </button>
            {started && (
              <button type="button" onClick={() => change(playAgain(state))} className="action-secondary rounded-xl px-4 py-2.5 text-[14px] font-bold inline-flex items-center gap-2">
                <RotateCcw className="w-4 h-4" aria-hidden="true" /> Start over
              </button>
            )}
            {started && (
              <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>
                {state.teams.map((_, i) => `${teamLabel(state, i)} ${totals[i]}`).join(' · ')}
              </p>
            )}
          </div>
          <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
            It opens on this screen only. Split the class into teams, read each question out, and tap the teams that got it. Teams answer on whiteboards or scrap paper.
          </p>
          {saveFailed && <p role="status" className="text-[12.5px] font-bold" style={{ color: '#B45309' }}>The score isn’t saved yet. It is still right on this screen.</p>}
        </section>
      )}

      {game.status === 'ready' && game.note && (
        <p role="status" className="rounded-xl px-4 py-3 text-[13.5px]" style={{ background: 'var(--amber-bg)', border: '1px solid #F2D58A', color: 'var(--text-dark)' }}>{game.note}</p>
      )}

      {game.status === 'ready' && game.way === 'paper' && <Cards game={game} />}

      {game.status === 'ready' && (
        <>
          <Questions game={game} onTakeOut={takeOut} busyId={busyId} error={listError} />
          {game.sheet_id && !game.note && (
            <p className="text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
              {game.from === 'fresh' ? 'Lulia also kept these as task cards in this class’s Materials. ' : 'Lulia kept the questions it wrote as task cards in this class’s Materials. '}<Link href={`/assignments/${game.sheet_id}`} className="font-bold underline" style={{ color: 'var(--action-terracotta)' }}>Open the task cards</Link>
            </p>
          )}
        </>
      )}

      {playing && state && (
        <QuizBoard game={game} state={state} onChange={change} saveFailed={saveFailed} onClose={() => { flush(); setPlaying(false); }} />
      )}
    </div>
  );
}
