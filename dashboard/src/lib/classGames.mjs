// A class's games (Phase 152; the shelf of games, words and the top-up are Phase 157): the quiz board a teacher runs
// from their own laptop, the games on the shelf, and the words the Games page uses.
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

// The games on the shelf (Phase 157; `GAMES` in tools/class_games.py). `need` is the fewest questions a game can be
// played with and `best` what a top-up fills a paper game to: the same numbers as the API's, change both or neither.
export const GAMES = [
  {
    id: 'board', way: 'laptop', name: 'Quiz board', need: 4, unit: 'question',
    line: 'You read each question out. Teams answer on whiteboards, and you tap who got it.',
    tags: ['Teams · No print', '5–20 min'],
    steps: [
      'Split the class into teams.',
      'Tap a tile and read the question out. Teams write on whiteboards or scrap paper.',
      'Tap the teams that got it. Undo takes back a mis-tap.',
    ],
    prints: 'Nothing to print. It opens on your screen only.',
  },
  {
    id: 'clock', way: 'laptop', name: 'Beat the Clock', need: 4, unit: 'question', needs: 'Beat the Clock needs',
    line: 'The class tries to reach one goal together in five minutes.',
    tags: ['Class · No print', '5 min'],
    steps: [
      'Read each question aloud. Everyone works it out, then the class agrees on one answer.',
      'Reveal the answer and mark it correct or pass. Pause the clock for a discussion.',
      'Get three out of four right before time runs out. With more questions, aim for the same share.',
    ],
    prints: 'Your laptop and a way for everyone to work out an answer. Nothing to print.',
  },
  {
    id: 'bingo', way: 'paper', name: 'Bingo', need: 8, best: 16, unit: 'bingo square', needs: 'Bingo needs',
    line: 'A different card for every student, and a sheet for you to call from.',
    tags: ['Print cards', '15 min'],
    steps: [
      'Give every student a card. Each card is different.',
      'Read a question out and tick it on your sheet. Students cover the answer if they have it.',
      'The first full line calls “Bingo”. Check it against your ticks.',
    ],
    prints: 'Your calling sheet, and the cards two to a page.',
  },
  {
    id: 'loop', way: 'paper', name: 'Loop cards', need: 8, best: 16, unit: 'card', needs: 'Loop cards need',
    line: 'Every student holds a card. Each answer calls the next question, round the room, against the clock.',
    tags: ['Print & cut', '5–10 min'],
    steps: [
      'Hand out every card. The student with the star reads their question out.',
      'Whoever holds the answer says “I have …”, then reads their own question out.',
      'The loop ends back at the star. Time it, then play again to beat the class’s time.',
    ],
    prints: 'A page for you with the loop in order, and the cards eight to a page.',
  },
  {
    id: 'room', way: 'paper', name: 'Around the room', need: 8, best: 12, unit: 'card', needs: 'Around the room needs', moving: true,
    line: 'Cards on the walls. Each answer sends a pair to their next card, so it checks itself.',
    tags: ['Pairs · Post cards', '20 min'],
    steps: [
      'Tape the cards around the room in any order. Pairs start at any card.',
      'They answer the card’s question, then find the card with that answer at the top. That card has their next question.',
      'Back at their first card, they are done. An answer that is on no card is wrong, so they try again.',
    ],
    prints: 'Your key with the order of letters, the wall cards two to a page, and recording strips four to a page.',
  },
  {
    id: 'four', way: 'paper', name: 'Four in a Row', need: 8, best: 16, unit: 'question', needs: 'Four in a Row needs',
    line: 'Partners solve questions to claim squares on a board.',
    tags: ['Pairs · Print', '15 min'],
    steps: [
      'Give each pair a board and the matching questions. One partner plays X, the other O.',
      'Pick an empty square. Both partners solve its numbered question and compare. A correct answer claims just that square.',
      'Take turns until one partner has four across, down or diagonally. Use your key to settle disagreements.',
    ],
    prints: 'A teacher key and a board with questions for each pair. Some numbers repeat with fewer than 16 questions.',
  },
];

export const FILTERS = [
  { id: 'all', label: 'All games' },
  { id: 'paper', label: 'No screen' },
  { id: 'laptop', label: 'On my laptop' },
  { id: 'moving', label: 'Out of their seats' },
];

/** Which game this is: an id, a stored game, or the way an older game was played. */
export function gameOf(game) {
  const id = game && typeof game === 'object' ? (game.game || game.way) : game;
  if (id === 'laptop') return 'board';
  if (id === 'paper') return 'bingo';
  return GAMES.some((g) => g.id === id) ? id : 'board';
}

export function gameInfo(game) {
  const id = gameOf(game);
  return GAMES.find((g) => g.id === id);
}

export function gameName(game) {
  return gameInfo(game).name;
}

/** The games a filter leaves on the shelf. */
export function shownGames(filter = 'all') {
  if (filter === 'moving') return GAMES.filter((g) => g.moving);
  if (filter === 'paper' || filter === 'laptop') return GAMES.filter((g) => g.way === filter);
  return GAMES;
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

export function partnerBoardCount(studentCount) {
  return studentCount > 0 ? clampCards(Math.ceil(studentCount / 2)) : 15;
}

// ---------------------------------------------------------------------------
// The words of the Games page
// ---------------------------------------------------------------------------
export const SOURCES = [
  { id: 'sheets', label: 'Class sheets' },
  { id: 'words', label: 'Words & key terms' },
  { id: 'missed', label: 'Review what we missed' },
  { id: 'reuse', label: 'Saved questions' },
  { id: 'fresh', label: 'New topic' },
];

export const COUNTS = [4, 8, 12, 16, 20];
export const DEFAULT_COUNT = 12;
export const MIN_QUESTIONS = 4;
export const MIN_SQUARES = 8;
const MIN_TOPUP = 4;
const MOST_TOPUP = 20;
const MOST_LOOP = 30;
const MOST_ROOM = 12;

/** A count and its noun: "1 card", "3 bingo squares". */
export function counted(n, noun) {
  return `${n} ${noun}${n === 1 ? '' : 's'}`;
}

/** What a sheet gives this game: questions to read aloud for the board, different short answers for a paper game. */
function gives(sheet, game) {
  return Number(gameInfo(game).way === 'laptop' ? sheet?.ready : sheet?.squares) || 0;
}

/** How many of the ticked sheets' questions this game can use. */
export function readyFrom(sheets = [], picked = [], game = 'board') {
  // The API supplies opaque equivalence classes so that numeric spelling and units use the
  // same rules as the printable game. Keep the order submitted to the server for conflicting keys.
  const byId = new Map(sheets.map(s => [s.assignment_id, s]));
  const chosen = [...new Set(picked)].map(id => byId.get(id)).filter(Boolean);
  const paper = gameInfo(game).way === 'paper';
  const field = paper ? 'paper_keys' : 'question_keys';
  if (chosen.some(s => !Array.isArray(s[field]))) return chosen.reduce((sum, s) => sum + gives(s, game), 0);
  if (!paper) return new Set(chosen.flatMap(s => s.question_keys)).size;
  const prompts = new Map();
  for (const s of chosen) {
    for (const [question, answer] of s.paper_keys) if (!prompts.has(question)) prompts.set(question, answer);
  }
  return new Set(prompts.values()).size;
}

/** What a sheet offers a game, in a few words; when it offers nothing, why. */
export function sheetReady(sheet, game = 'board') {
  const n = gives(sheet, game);
  if (n) return counted(n, gameInfo(game).unit);
  if (Number(sheet?.ready) > 0) return 'Nothing to use: its answers are too long for a card';
  return `Nothing to use: ${sheet?.why || 'its questions need the page in front of you'}`;
}

/**
 * How many questions a top-up asks Lulia for, or 0 when the game is as full as a top-up makes it.
 * (`topup_count` in tools/class_games.py says how many are written: change both or neither.)
 */
export function topUp(game, have, count) {
  const g = gameInfo(game);
  const target = g.way === 'laptop'
    ? freshCount(game, count)
    : g.best;
  if (have >= target) return 0;
  return Math.min(Math.max(target - have, MIN_TOPUP), MOST_TOPUP);
}

/** How many a game has when it is made: its own, and a top-up's with them. */
export function totalWith(game, have, topup, count) {
  const total = topup ? have + topUp(game, have, count) : have;
  if (gameInfo(game).way === 'laptop') return Math.min(total, freshCount(game, count));
  return Math.min(total, { room: MOST_ROOM, four: 16 }[gameOf(game)] || 30);
}

/** What this game is short of, in a sentence: "These sheets have 7 bingo squares. Bingo needs 8." */
export function shortOf(game, have, source = 'sheets') {
  const g = gameInfo(game);
  const these = source === 'words' ? 'These words make' : 'These sheets have';
  const needs = g.id === 'board' ? 'A quiz board needs' : g.needs;
  return `${these} ${counted(have, g.unit)}. ${needs} ${g.need}.`;
}

/** { ok, why }: whether Make can be pressed, and the sentence under it when it cannot. */
export function canMake({ source, game = 'board', sheets = [], picked = [], words = 0, topic = '', topup = false, review } = {}) {
  if (source === 'reuse' || source === 'missed') {
    if (source === 'reuse' && !review) return { ok: false, why: 'Choose a saved game.' };
    const g = gameInfo(game);
    const n = Number(g.way === 'paper' ? review?.squares : review?.count) || 0;
    const unit = g.way === 'paper' ? 'different short answer' : 'question';
    return n >= g.need ? { ok: true, why: '' }
      : { ok: false, why: `${counted(n, unit)} available. ${g.name} needs ${g.need}.` };
  }
  if (source === 'fresh') {
    return String(topic).trim().length >= 3 ? { ok: true, why: '' } : { ok: false, why: 'Type what the game is about.' };
  }
  if (source === 'words' && !words) return { ok: false, why: 'Tick at least one word.' };
  if (source !== 'words' && !picked.length) return { ok: false, why: 'Tick at least one sheet.' };
  const have = source === 'words' ? Number(words) || 0 : readyFrom(sheets, picked, game);
  if (have >= gameInfo(game).need || topup) return { ok: true, why: '' };
  return { ok: false, why: `${shortOf(game, have, source)} Keep them and let Lulia write the rest, or tick more.` };
}

/** How many loop cards a game has: a card a student when there are that many (`loop_size` in tools/class_games.py). */
export function loopCards(have, students = 0) {
  const most = students >= MIN_SQUARES && students <= MOST_LOOP ? students : MOST_LOOP;
  return Math.min(Number(have) || 0, most);
}

/** How many wall cards a game has. */
export function roomCards(have) {
  return Math.min(Number(have) || 0, MOST_ROOM);
}

/** Who holds the loop cards, in a sentence. */
export function loopShare(cards, students = 0) {
  if (!students) return `${counted(cards, 'card')}. With more students than cards, pairs share one.`;
  if (cards === students) return `One card each for this class’s ${students} students.`;
  if (cards > students) {
    const extra = cards - students;
    return `${cards} cards for ${counted(students, 'student')}, so ${extra === 1 ? '1 student holds' : `${extra} students hold`} two.`;
  }
  if (students > cards * 2) return `${cards} cards for ${students} students, so students share a card in small groups.`;
  const pairs = students - cards;
  return `${cards} cards for ${students} students, so ${pairs === 1 ? '1 pair shares' : `${pairs} pairs share`} a card.`;
}

/** How many questions Lulia writes for a whole game (`fresh_count` in tools/class_games.py). */
export function freshCount(game, count, students = 0) {
  const id = gameOf(game);
  if (id === 'bingo' || id === 'four') return 16;
  if (id === 'clock') return Math.min(Math.max(Number(count) || MIN_QUESTIONS, MIN_QUESTIONS), 12);
  if (id === 'loop') return Math.min(Math.max(Number(students) || 16, 12), 20);
  if (id === 'room') return MOST_ROOM;
  return Math.min(Math.max(Number(count) || DEFAULT_COUNT, MIN_QUESTIONS), 20);
}

/** How many recording strips to print for around the room: one a student, or a class set when there is no list. */
export function stripCount(studentCount) {
  const n = Number(studentCount) || 0;
  return n > 0 ? Math.min(n, 60) : 30;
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

/** Where a game's questions came from, in a few words. */
function fromWords(game) {
  if (game.from === 'reuse') return 'from a saved game';
  if (game.from === 'missed') return 'from approved class work';
  if (game.from === 'fresh') return 'written by Lulia';
  const own = game.from === 'words' ? 'from this class’s words' : game.sheets > 1 ? `from ${game.sheets} sheets` : 'from 1 sheet';
  return game.topup > 0 && game.kept >= 0 && !game.note ? `${own}, and more Lulia wrote` : own;
}

/** A game in one line, for the class's list. */
export function gameLine(game) {
  if (!game) return '';
  const g = gameInfo(game);
  if (game.status === 'writing') {
    return game.topup > 0 ? `${g.name} · Lulia is writing ${counted(game.topup, 'more question')}` : `${g.name} · Lulia is writing the questions`;
  }
  if (game.status === 'failed') return `${g.name} · the questions could not be written`;
  const noun = g.id === 'loop' || g.id === 'room' ? 'card' : 'question';
  return `${g.name} · ${counted(game.count, noun)} · ${fromWords(game)}`;
}

/** The cards of a bingo game, in words. */
export function bingoLine(bingo) {
  if (!bingo?.size) return '';
  const free = bingo.size % 2 ? ', with a free square in the middle' : '';
  return `${bingo.size} by ${bingo.size} cards${free}. ${bingo.calls} question${bingo.calls === 1 ? '' : 's'} to call.`;
}

/** What bingo cards a number of different answers makes: "4 by 4", or '' when there are too few. */
export function bingoSize(answers) {
  const size = answers >= 24 ? 5 : answers >= 16 ? 4 : answers >= 8 ? 3 : 0;
  return size ? `${size} by ${size}` : '';
}

/** A sheet's day or the day it was made, short: "Dec 2". */
export function shortDay(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
  if (!m) return '';
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return `${months[Number(m[2]) - 1]} ${Number(m[3])}`;
}
