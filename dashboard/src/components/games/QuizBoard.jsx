'use client';
// The quiz board a teacher runs from their own laptop (Phase 152). The teacher reads a question out, teams answer on
// whiteboards or paper, and the teacher taps which teams got it. No student device and no student name: a team's score
// only. Every tap is a line in a log (lib/classGames.mjs), so the last one can always be taken back.
import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ArrowLeft, Check, Eye, EyeOff, Maximize2, Minus, Plus, RotateCcw, Undo2, X } from 'lucide-react';
import {
  MAX_TEAMS, MIN_TEAMS, NAME_LENGTH, adjust, award, boardRows, doneIds, lastMove, left, playAgain, renameTeam,
  resultLine, scores, setTeamCount, teamLabel, undo,
} from '@/lib/classGames.mjs';

const HIDE_KEY = 'lulia.games.hideAnswers';
const TEAM_COLOURS = ['#B24E39', '#4E8C96', '#6BA08A', '#B8892B', '#8C5A82', '#78503C'];
const line = { border: '1px solid #E7E5E4', background: 'white' };

function Teams({ state, onChange }) {
  const totals = scores(state);
  return (
    <div className="flex flex-wrap items-stretch gap-2">
      {state.teams.map((name, i) => (
        <div key={i} className="rounded-2xl px-3 py-2 min-w-[132px]" style={{ ...line, borderTop: `5px solid ${TEAM_COLOURS[i]}` }}>
          <input aria-label={`Name of team ${i + 1}`} value={name} maxLength={NAME_LENGTH}
            onChange={(e) => onChange(renameTeam(state, i, e.target.value))} placeholder={`Team ${i + 1}`}
            className="w-full bg-transparent text-[14px] font-bold outline-none focus:underline" style={{ color: '#44403C' }} />
          <div className="flex items-center justify-between gap-2 mt-0.5">
            <span className="text-[30px] font-extrabold leading-none tabular-nums" aria-label={`${teamLabel(state, i)}: ${totals[i]} points`} style={{ color: '#1C1917' }}>{totals[i]}</span>
            <span className="flex gap-1">
              <button type="button" aria-label={`Take 100 from ${teamLabel(state, i)}`} onClick={() => onChange(adjust(state, i, -100))} className="p-1 rounded-lg" style={line}><Minus className="w-4 h-4" /></button>
              <button type="button" aria-label={`Give 100 to ${teamLabel(state, i)}`} onClick={() => onChange(adjust(state, i, 100))} className="p-1 rounded-lg" style={line}><Plus className="w-4 h-4" /></button>
            </span>
          </div>
        </div>
      ))}
      <div className="flex flex-col justify-center gap-1 text-[12px] font-bold" style={{ color: '#78716C' }}>
        <button type="button" disabled={state.teams.length >= MAX_TEAMS} onClick={() => onChange(setTeamCount(state, state.teams.length + 1))}
          className="rounded-lg px-2.5 py-1 disabled:opacity-40" style={line}>+ team</button>
        <button type="button" disabled={setTeamCount(state, state.teams.length - 1).teams.length === state.teams.length}
          title="A team with points stays" onClick={() => onChange(setTeamCount(state, state.teams.length - 1))}
          className="rounded-lg px-2.5 py-1 disabled:opacity-40" style={line}>− team</button>
      </div>
    </div>
  );
}

function Question({ question, state, hideAnswers, onDone, onBack }) {
  const [who, setWho] = useState([]);
  const [shown, setShown] = useState(!hideAnswers);
  const names = who.map((i) => teamLabel(state, i));
  return (
    <div className="h-full flex flex-col max-w-[1100px] mx-auto w-full">
      <div className="flex items-center justify-between gap-3">
        <span className="rounded-full px-4 py-1.5 text-[18px] font-extrabold" style={{ background: '#FEF3C7', color: '#78350F' }}>{question.points} points</span>
        <button type="button" onClick={onBack} className="rounded-xl px-3 py-2 text-[14px] font-bold inline-flex items-center gap-2" style={line}>
          <ArrowLeft className="w-4 h-4" aria-hidden="true" /> Back to the board
        </button>
      </div>

      <div className="flex-1 min-h-0 flex flex-col justify-center py-4">
        <p className="text-[13px] font-bold uppercase tracking-wider" style={{ color: '#78716C' }}>
          {question.kind === 'word' ? 'Read this meaning out. Which word is it?' : 'Read this out'}
        </p>
        <p className="font-bold leading-snug mt-1" style={{ color: '#1C1917', fontSize: question.text.length > 140 ? 30 : 40 }}>{question.text}</p>
        <div className="mt-6 rounded-2xl px-5 py-4" style={{ background: '#F0F7F4', border: '1px solid #CFE3DA' }}>
          <p className="text-[13px] font-bold uppercase tracking-wider" style={{ color: '#3F6B5B' }}>Answer</p>
          {shown
            ? <p className="text-[34px] font-extrabold leading-tight" style={{ color: '#1C1917' }}>{question.answer}</p>
            : <button type="button" onClick={() => setShown(true)} className="mt-1 rounded-xl px-4 py-2 text-[16px] font-bold inline-flex items-center gap-2" style={line}><Eye className="w-5 h-5" aria-hidden="true" /> Show the answer</button>}
        </div>
      </div>

      <div className="pb-2">
        <p className="text-[15px] font-bold mb-2" style={{ color: '#44403C' }}>Who got it?</p>
        <div className="flex flex-wrap gap-2" role="group" aria-label="Who got it?">
          {state.teams.map((_, i) => {
            const on = who.includes(i);
            return (
              <button key={i} type="button" aria-pressed={on} onClick={() => setWho((now) => (on ? now.filter((x) => x !== i) : [...now, i]))}
                className="rounded-2xl px-5 py-3 text-[18px] font-bold inline-flex items-center gap-2"
                style={on ? { background: TEAM_COLOURS[i], color: 'white', border: `2px solid ${TEAM_COLOURS[i]}` } : { background: 'white', color: '#1C1917', border: `2px solid ${TEAM_COLOURS[i]}` }}>
                {on && <Check className="w-5 h-5" aria-hidden="true" />}{teamLabel(state, i)}
              </button>
            );
          })}
        </div>
        <button type="button" onClick={() => onDone(who)} className="action-primary mt-4 rounded-2xl px-6 py-3 text-[18px] font-bold">
          {names.length ? `Done: ${question.points} to ${names.join(', ')}` : 'Done: nobody got it'}
        </button>
      </div>
    </div>
  );
}

/**
 * game: { title, questions: [{ id, text, answer, points }] }; state: { teams, log }; onChange(next) keeps it.
 * saveFailed: the score could not be kept on the server (it is still right on this screen).
 */
export default function QuizBoard({ game, state, onChange, onClose, saveFailed = false }) {
  const panel = useRef(null);
  const [mounted, setMounted] = useState(false);
  const [open, setOpen] = useState(null);                  // the question on show
  const [hideAnswers, setHideAnswers] = useState(false);
  useEffect(() => {
    setMounted(true);
    try { setHideAnswers(window.localStorage.getItem(HIDE_KEY) === '1'); } catch { /* private mode */ }
  }, []);

  useEffect(() => {
    const onKey = (event) => {
      if (event.key !== 'Escape') return;
      if (open) setOpen(null); else onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!mounted) return null;
  const done = doneIds(state);
  const remaining = left(game.questions, state);
  const last = lastMove(state, game.questions);
  const question = open && game.questions.find((q) => q.id === open);

  function toggleAnswers() {
    const next = !hideAnswers;
    setHideAnswers(next);
    try { window.localStorage.setItem(HIDE_KEY, next ? '1' : '0'); } catch { /* private mode */ }
  }

  // Drawn on the page's body so the app's menu never sits on top of it.
  return createPortal(
    <div ref={panel} role="dialog" aria-modal="true" aria-label={`${game.title}: quiz board`}
      className="fixed inset-0 flex flex-col p-4 sm:p-6 gap-4 overflow-auto" style={{ background: '#FFFDF9', color: '#1C1917', zIndex: 2147483000 }}>
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="flex-1 min-w-[200px] font-serif text-[24px] leading-tight truncate">{game.title}</h2>
        {saveFailed && <span role="status" className="text-[12.5px] font-bold" style={{ color: '#B45309' }}>The score isn’t saved yet. It is still right on this screen.</span>}
        <button type="button" disabled={!last} onClick={() => onChange(undo(state))} title={last ? `Take back ${last}` : 'Nothing to take back'}
          className="rounded-xl px-3 py-2 text-[13.5px] font-bold inline-flex items-center gap-2 disabled:opacity-40" style={line}>
          <Undo2 className="w-4 h-4" aria-hidden="true" /> Undo{last ? ` (${last})` : ''}
        </button>
        <button type="button" onClick={toggleAnswers} aria-pressed={hideAnswers} title="For when students can see this screen"
          className="rounded-xl px-3 py-2 text-[13.5px] font-bold inline-flex items-center gap-2" style={line}>
          {hideAnswers ? <EyeOff className="w-4 h-4" aria-hidden="true" /> : <Eye className="w-4 h-4" aria-hidden="true" />}
          {hideAnswers ? 'Answers hidden until tapped' : 'Answers shown'}
        </button>
        <button type="button" aria-label="Full screen" onClick={() => panel.current?.requestFullscreen?.()} className="p-2 rounded-xl" style={line}><Maximize2 className="w-5 h-5" /></button>
        <button type="button" aria-label="Close the game" onClick={onClose} className="p-2 rounded-xl" style={line}><X className="w-5 h-5" /></button>
      </div>

      <Teams state={state} onChange={onChange} />

      <div className="flex-1 min-h-[280px]">
        {question ? (
          <Question key={question.id} question={question} state={state} hideAnswers={hideAnswers}
            onBack={() => setOpen(null)} onDone={(who) => { onChange(award(state, question, who)); setOpen(null); }} />
        ) : (
          <div className="h-full flex flex-col gap-3">
            {remaining === 0 && (
              <div role="status" className="rounded-2xl px-5 py-4 flex flex-wrap items-center gap-3" style={{ background: '#FEF3C7', border: '1px solid #FDE68A' }}>
                <p className="flex-1 text-[22px] font-extrabold" style={{ color: '#78350F' }}>{resultLine(state)}</p>
                <button type="button" onClick={() => onChange(playAgain(state))} className="rounded-xl px-4 py-2 text-[14px] font-bold inline-flex items-center gap-2" style={line}>
                  <RotateCcw className="w-4 h-4" aria-hidden="true" /> Play again
                </button>
              </div>
            )}
            {boardRows(game.questions).map((row) => (
              <div key={row.points} className="flex-1 min-h-[72px] grid gap-3" style={{ gridTemplateColumns: `repeat(${Math.min(row.tiles.length, 6)}, minmax(0, 1fr))` }}>
                {row.tiles.map((tile) => {
                  const used = done.has(tile.id);
                  return (
                    <button key={tile.id} type="button" disabled={used} onClick={() => setOpen(tile.id)}
                      aria-label={used ? `${tile.points} points, done` : `${tile.points} points`}
                      className="rounded-2xl font-extrabold tabular-nums flex items-center justify-center min-h-[72px]"
                      style={used ? { background: '#F5F5F4', color: '#A8A29E', border: '2px solid #E7E5E4', fontSize: 26 }
                        : { background: '#275D63', color: 'white', border: '2px solid #275D63', fontSize: 34 }}>
                      {used ? <Check className="w-7 h-7" aria-hidden="true" /> : tile.points}
                    </button>
                  );
                })}
              </div>
            ))}
            <p className="text-[13px]" style={{ color: '#78716C' }}>
              {remaining === 0 ? 'Every question is done.' : `${remaining} question${remaining === 1 ? '' : 's'} left. Tap one, read it out, then tap the teams that got it.`}
            </p>
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}
