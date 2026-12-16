'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Check, Eye, Flag, Pause, Play, RotateCcw, SkipForward, Timer, Trophy, Undo2, X } from 'lucide-react';
import {
  CLOCK_MS, clockFinished, clockGoal, clockRemaining, clockScore, clockStarted, formatClock, moveClock,
} from '@/lib/beatTheClock.mjs';
import styles from './BeatTheClock.module.css';

const CHECKPOINT_MS = 10000;

function Countdown({ ms }) {
  return (
    <div className={styles.time} role="timer" aria-label="Time remaining" data-urgent={ms <= 30000}>
      <svg viewBox="0 0 100 100" aria-hidden="true">
        <circle cx="50" cy="50" r="46" stroke="currentColor" opacity=".17" />
        <circle cx="50" cy="50" r="46" stroke="currentColor" pathLength="100"
          strokeDasharray={`${100 * ms / CLOCK_MS} 100`} transform="rotate(-90 50 50)" />
      </svg>
      {formatClock(ms)}
    </div>
  );
}

export default function BeatTheClock({ game, state, onChange, onClose, saveFailed }) {
  const { questions } = game;
  const dialog = useRef(null);
  // One synchronous source for taps, the timer and navigation events, even
  // if two events arrive before React commits the previous render.
  const round = useRef({ ...state, deadline: null });
  const [running, setRunning] = useState(false);
  const [ms, setMs] = useState(state.remaining_ms);
  const finished = clockFinished(state, questions);
  const question = questions[state.log.length];
  const goal = clockGoal(questions.length);
  const score = clockScore(state);
  const won = score >= goal;

  const act = useCallback((action, questionId) => {
    const next = moveClock(round.current, questions, action, performance.now(), questionId);
    if (round.current === next) return;
    round.current = next;
    const { deadline, ...snapshot } = next;
    setMs(snapshot.remaining_ms);
    setRunning(deadline != null);
    // A reopened game always waits for the teacher, even on a different laptop.
    if (action !== 'start') onChange(snapshot, true);
  }, [questions, onChange]);

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    const pause = () => act('pause');
    const hidden = () => { if (document.hidden) pause(); };
    // The countdown for a new game begins when its first question is on screen.
    const first = requestAnimationFrame(() => {
      if (!clockStarted(round.current) && !document.hidden) act('start');
    });
    document.addEventListener('visibilitychange', hidden);
    window.addEventListener('pagehide', pause);
    return () => {
      cancelAnimationFrame(first);
      document.removeEventListener('visibilitychange', hidden);
      window.removeEventListener('pagehide', pause);
      pause();
      node.close();
    };
  }, [act]);

  useEffect(() => {
    if (!running) return undefined;
    const id = setInterval(() => {
      const left = clockRemaining(round.current, performance.now());
      if (!left || round.current.remaining_ms - left >= CHECKPOINT_MS) act('save');
      else setMs(left);
    }, 200);
    return () => clearInterval(id);
  }, [act, running]);

  // The previous control can disappear on pause, expiry or replay. Keep
  // keyboard users on the next action instead of the dialog's close button.
  useEffect(() => {
    dialog.current.querySelector('.action-primary')?.focus({ preventScroll: true });
  }, [running, finished]);

  function close() {
    act('pause');
    onClose();
  }

  return createPortal(
    <dialog ref={dialog} aria-label="Beat the Clock" className={styles.game}
      onCancel={(e) => { e.preventDefault(); close(); }}>
      <div className={styles.shell}>
        <header className={styles.header}>
          <div className={styles.title}>
            <h2><Timer size={26} aria-hidden="true" /> Beat the Clock</h2>
            <p>{game.title}</p>
          </div>
          {running && (
            <button type="button" className="action-secondary" onClick={() => act('pause')}>
              <Pause size={18} aria-hidden="true" /> Pause
            </button>
          )}
          <button type="button" className="action-secondary" aria-label="Close the game" onClick={close}>
            <X size={19} aria-hidden="true" />
          </button>
        </header>

        <section className={styles.stage}>
          {saveFailed && <p role="status" className={styles.warning}>Your progress is on this screen. Lulia couldn’t save it yet.</p>}
          <div className={styles.status}>
            <Countdown ms={ms} />
            <span className="sr-only" role="status">{running && ms <= 30000 ? 'Less than thirty seconds left.' : ''}</span>
            <div className={styles.score}>
              <b aria-live="polite">{score} correct</b>
              <span>Class goal · {goal} of {questions.length}</span>
              <div className={styles.steps} aria-hidden="true">
                {questions.map((q, i) => (
                  <span key={q.id} data-correct={state.log[i]?.correct}>
                    {state.log[i] && (state.log[i].correct ? <Check size={14} /> : <X size={14} />)}
                  </span>
                ))}
              </div>
            </div>
          </div>

          <div className={styles.panel}>
            {finished ? (
              <>
                {won ? <Trophy size={50} color="#A66B1C" aria-hidden="true" /> : <Flag size={42} aria-hidden="true" />}
                <div role="status">
                  <h3>{won ? 'You beat the clock!' : !ms ? 'Time’s up!' : 'Round complete'}</h3>
                  <p>The class got {score} of {questions.length} correct. The goal was {goal}.</p>
                </div>
                <button type="button" className="action-primary" onClick={() => act('replay')}>
                  <RotateCcw size={19} aria-hidden="true" /> Play again
                </button>
              </>
            ) : !running ? (
              <>
                <div role="status">
                  <h3>{clockStarted(state) ? 'Clock paused' : 'Ready to play?'}</h3>
                  <p>Question {state.log.length + 1} of {questions.length}</p>
                </div>
                <button type="button" className="action-primary" onClick={() => act('start')}>
                  <Play size={19} aria-hidden="true" /> {clockStarted(state) ? 'Resume clock' : 'Start clock'}
                </button>
              </>
            ) : (
              <>
                <div aria-live="polite" aria-atomic="true">
                  <p>Read aloud · {state.log.length + 1} of {questions.length}</p>
                  <h3>{question.text}</h3>
                  {state.revealed && <div className={styles.answer}>Answer <strong>{question.answer}</strong></div>}
                </div>
                <div className={styles.actions}>
                  <button type="button" className="action-secondary" onClick={() => act('skip', question.id)}>
                    <SkipForward size={18} aria-hidden="true" /> {state.revealed ? 'Missed it' : 'Skip'}
                  </button>
                  <button type="button" className="action-primary"
                    onClick={() => act(state.revealed ? 'correct' : 'reveal', question.id)}>
                    {state.revealed ? <Check size={20} aria-hidden="true" /> : <Eye size={20} aria-hidden="true" />}
                    {state.revealed ? 'Got it' : 'Show answer'}
                  </button>
                </div>
              </>
            )}
          </div>
          <div className={styles.footer}>
            <span>One class score · No grades</span>
            {state.log.length > 0 && ms > 0 && (
              <button className="action-secondary" type="button" onClick={() => act('undo')}>
                <Undo2 size={17} aria-hidden="true" /> Undo last answer
              </button>
            )}
          </div>
        </section>
      </div>
    </dialog>,
    document.body,
  );
}
