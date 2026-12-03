// A class's games (Phase 152): the quiz board a teacher runs from their own laptop, and the words the Games page uses.
// The score is worked out from a log of what happened, so one mis-tap can be taken back and a page opened again
// shows the same game. Teams only: nothing here knows a student, and nothing here is a grade.

export const MIN_TEAMS = 2;
export const MAX_TEAMS = 6;
export const NAME_LENGTH = 24;
const LOG_LIMIT = 400;

export const WAYS = [
  { id: 'laptop', label: 'On my laptop', line: 'You read each question out. Teams answer on whiteboards or paper, and you tap who got it.' },
  { id: 'paper', label: 'On paper', line: 'Bingo. Lulia makes a different card for every student and a sheet for you to call from.' },
];

export function wayLabel(way) {
  return (WAYS.find((w) => w.id === way) || {}).label || 'Game';
}

function teamNames(count) {
  const n = Math.min(Math.max(Number(count) || MIN_TEAMS, MIN_TEAMS), MAX_TEAMS);
  return Array.from({ length: n }, (_, i) => `Team ${i + 1}`);
}

export function startState(teamCount = MIN_TEAMS) {
  return { teams: teamNames(teamCount), log: [] };
}

/** Whatever was stored, as a state this page can play: a game never fails to open over its score. */
export function cleanState(state) {
  const teams = Array.isArray(state?.teams)
    ? state.teams.filter((t) => typeof t === 'string').slice(0, MAX_TEAMS)
    : [];
  while (teams.length < MIN_TEAMS) teams.push(`Team ${teams.length + 1}`);
  const log = (Array.isArray(state?.log) ? state.log : []).filter((entry) => {
    if (!entry || typeof entry !== 'object') return false;
    if (entry.q != null) return Array.isArray(entry.teams) && Number.isFinite(Number(entry.points));
    return Number.isInteger(entry.team) && Number.isFinite(Number(entry.by));
  }).slice(-LOG_LIMIT);
  return { teams, log };
}

export function renameTeam(state, index, name) {
  const teams = state.teams.slice();
  if (index < 0 || index >= teams.length) return state;
  teams[index] = String(name || '').slice(0, NAME_LENGTH);
  return { ...state, teams };
}

/** A team's name as shown: an emptied box still has a name on the scoreboard. */
export function teamLabel(state, index) {
  return (state.teams[index] || '').trim() || `Team ${index + 1}`;
}

/** More or fewer teams. A team that has points, or was marked on a question, is never taken away. */
export function setTeamCount(state, count) {
  const want = Math.min(Math.max(Number(count) || MIN_TEAMS, MIN_TEAMS), MAX_TEAMS);
  const used = state.log.reduce((most, entry) => (
    Math.max(most, entry.q != null ? Math.max(-1, ...entry.teams) : entry.team)
  ), -1);
  const keep = Math.max(want, used + 1);
  const teams = state.teams.slice(0, keep);
  while (teams.length < keep) teams.push(`Team ${teams.length + 1}`);
  return { ...state, teams };
}

/** The question is done, and every team named gets its points. No team named: nobody got it. */
export function award(state, question, teamIndexes = []) {
  if (!question || doneIds(state).has(question.id)) return state;
  const teams = [...new Set(teamIndexes)].filter((i) => Number.isInteger(i) && i >= 0 && i < state.teams.length).sort((a, b) => a - b);
  return { ...state, log: [...state.log, { q: question.id, teams, points: Number(question.points) || 0 }] };
}

/** Points given or taken by hand, for the answer a teacher decides to count after all. */
export function adjust(state, teamIndex, by) {
  if (!Number.isInteger(teamIndex) || teamIndex < 0 || teamIndex >= state.teams.length || !Number(by)) return state;
  return { ...state, log: [...state.log, { team: teamIndex, by: Number(by) }] };
}

export function undo(state) {
  return state.log.length ? { ...state, log: state.log.slice(0, -1) } : state;
}

export function playAgain(state) {
  return { teams: state.teams.slice(), log: [] };
}

export function scores(state) {
  const totals = state.teams.map(() => 0);
  for (const entry of state.log) {
    if (entry.q != null) {
      for (const i of entry.teams) if (i < totals.length) totals[i] += Number(entry.points) || 0;
    } else if (entry.team < totals.length) {
      totals[entry.team] += Number(entry.by) || 0;
    }
  }
  return totals;
}

export function doneIds(state) {
  return new Set(state.log.filter((entry) => entry.q != null).map((entry) => entry.q));
}

/** What the last tap did, in words, for the Undo button. */
export function lastMove(state, questions = []) {
  const entry = state.log[state.log.length - 1];
  if (!entry) return null;
  if (entry.q == null) return `${entry.by > 0 ? '+' : '−'}${Math.abs(entry.by)} for ${teamLabel(state, entry.team)}`;
  const tile = questions.find((q) => q.id === entry.q);
  const what = tile ? `the ${tile.points}` : 'the last question';
  if (!entry.teams.length) return `${what}: nobody`;
  return `${what}: ${entry.teams.map((i) => teamLabel(state, i)).join(', ')}`;
}

/** The board: a row for each point value, the lowest first, each row in the game's own order. */
export function boardRows(questions = []) {
  const rows = new Map();
  for (const q of questions) {
    const points = Number(q.points) || 0;
    if (!rows.has(points)) rows.set(points, []);
    rows.get(points).push(q);
  }
  return [...rows.entries()].sort((a, b) => a[0] - b[0]).map(([points, tiles]) => ({ points, tiles }));
}

export function left(questions, state) {
  const done = doneIds(state);
  return questions.filter((q) => !done.has(q.id)).length;
}

/** { best, names } for the teams in front, or null while nobody has a point. A tie names every team in it. */
export function leaders(state) {
  const totals = scores(state);
  const best = Math.max(0, ...totals);
  if (best <= 0) return null;
  return { best, names: totals.map((score, i) => (score === best ? teamLabel(state, i) : null)).filter(Boolean) };
}

export function resultLine(state) {
  const top = leaders(state);
  if (!top) return 'No points yet.';
  if (top.names.length === 1) return `${top.names[0]} wins with ${top.best}.`;
  return `A tie at ${top.best}: ${top.names.join(' and ')}.`;
}

/** How many bingo cards to print: one for each student and two spare, or a class set when there is no list. */
export function cardCount(studentCount) {
  const n = Number(studentCount) || 0;
  return n > 0 ? Math.min(n + 2, 60) : 30;
}

export function clampCards(value) {
  const n = Math.round(Number(value) || 0);
  return Math.min(Math.max(n, 1), 60);
}

// ---------------------------------------------------------------------------
// The words of the Games page
// ---------------------------------------------------------------------------
export const SOURCES = [
  { id: 'sheets', label: 'From sheets we’ve done', line: 'Ready right away, from the questions and answer keys this class already has.' },
  { id: 'fresh', label: 'Lulia writes the questions', line: 'About a minute. Type the topic or a standard; they are checked like any sheet.' },
];

export const COUNTS = [8, 12, 16, 20];
export const DEFAULT_COUNT = 12;
export const MIN_QUESTIONS = 4;
export const MIN_SQUARES = 8;

/** How many of the ticked sheets' questions a game can use: read-aloud questions on a laptop, bingo squares on paper. */
export function readyFrom(sheets = [], picked = [], way = 'laptop') {
  const chosen = new Set(picked);
  return sheets.filter((s) => chosen.has(s.assignment_id))
    .reduce((sum, s) => sum + (Number(way === 'paper' ? s.squares : s.ready) || 0), 0);
}

/** What a sheet offers a game, in a few words. */
export function sheetReady(sheet, way = 'laptop') {
  const n = Number(way === 'paper' ? sheet?.squares : sheet?.ready) || 0;
  if (!n) return way === 'paper' ? 'no bingo squares' : 'nothing to read aloud';
  if (way === 'paper') return `${n} bingo square${n === 1 ? '' : 's'}`;
  return `${n} question${n === 1 ? '' : 's'}`;
}

/** { ok, why }: whether Make can be pressed, and the sentence under it when it cannot. */
export function canMake({ source, way, sheets = [], picked = [], topic = '' } = {}) {
  if (source === 'fresh') {
    return String(topic).trim().length >= 3 ? { ok: true, why: '' } : { ok: false, why: 'Type what the game is about.' };
  }
  if (!picked.length) return { ok: false, why: 'Tick at least one sheet.' };
  const ready = readyFrom(sheets, picked, way);
  if (way === 'paper' && ready < MIN_SQUARES) {
    return { ok: false, why: `Bingo needs ${MIN_SQUARES} questions with different short answers. These sheets have ${ready}. Tick another, or let Lulia write them.` };
  }
  if (way !== 'paper' && ready < MIN_QUESTIONS) {
    return { ok: false, why: `A game needs ${MIN_QUESTIONS} questions that can be read aloud. These sheets have ${ready}. Tick another, or let Lulia write them.` };
  }
  return { ok: true, why: '' };
}

const STAGE_WORDS = {
  brief: 'Planning the questions',
  writing: 'Writing the questions',
  checking: 'Checking the answers',
  rendering: 'Almost done',
};

/** What Lulia is doing while it writes a game's questions. */
export function stageWords(stage) {
  return STAGE_WORDS[stage] || 'Starting';
}

/** A game in one line, for the class's list. */
export function gameLine(game) {
  if (!game) return '';
  if (game.status === 'writing') return `${wayLabel(game.way)} · Lulia is writing the questions`;
  if (game.status === 'failed') return `${wayLabel(game.way)} · the questions could not be written`;
  const from = game.from === 'fresh' ? 'written by Lulia'
    : game.sheets > 1 ? `from ${game.sheets} sheets` : 'from 1 sheet';
  return `${wayLabel(game.way)} · ${game.count} question${game.count === 1 ? '' : 's'} · ${from}`;
}

/** The cards of a paper game, in words. */
export function bingoLine(bingo) {
  if (!bingo?.size) return '';
  const free = bingo.size % 2 ? ', with a free square in the middle' : '';
  return `${bingo.size} by ${bingo.size} cards${free}. ${bingo.calls} question${bingo.calls === 1 ? '' : 's'} to call.`;
}

/** A sheet's day or the day it was made, short: "Dec 2". */
export function shortDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
  if (!m) return '';
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return `${months[Number(m[2]) - 1]} ${Number(m[3])}`;
}
