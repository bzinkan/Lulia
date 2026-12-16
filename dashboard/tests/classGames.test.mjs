import assert from 'node:assert/strict';
import test from 'node:test';
import {
  GAMES, MAX_TEAMS, adjust, award, bingoLine, bingoSize, boardRows, canMake, cardCount, clampCards, cleanState, doneIds,
  freshCount, gameLine, gameName, gameOf, lastMove, leaders, left, loopCards, loopShare, playAgain, readyFrom, renameTeam,
  resultLine, roomCards, scores, setTeamCount, sheetReady, shortDay, shownGames, stageWords, startState, stripCount,
  teamLabel, topUp, totalWith, undo, wayLabel, partnerBoardCount, COUNTS,
} from '../src/lib/classGames.mjs';
import { shownTopic } from '../src/lib/materialView.mjs';

const QUESTIONS = [
  { id: 'q1', text: '3/4 + 1/4', answer: '1', points: 100 },
  { id: 'q2', text: '2/3 of 12', answer: '8', points: 200 },
  { id: 'q3', text: '5/6 - 1/2', answer: '1/3', points: 200 },
  { id: 'q4', text: '1 1/2 × 4', answer: '6', points: 300 },
];

test('a game starts with two teams and no score', () => {
  const state = startState();
  assert.deepEqual(state.teams, ['Team 1', 'Team 2']);
  assert.deepEqual(scores(state), [0, 0]);
  assert.equal(leaders(state), null);
  assert.equal(resultLine(state), 'No points yet.');
  assert.equal(startState(9).teams.length, MAX_TEAMS);
});

test('every team that got it gets the points, and the question is done', () => {
  let state = startState(3);
  state = award(state, QUESTIONS[1], [0, 2]);
  assert.deepEqual(scores(state), [200, 0, 200]);
  assert.deepEqual([...doneIds(state)], ['q2']);
  assert.equal(left(QUESTIONS, state), 3);
  // A second tap on the same question changes nothing.
  assert.equal(award(state, QUESTIONS[1], [1]), state);
});

test('nobody getting it still finishes the question', () => {
  const state = award(startState(), QUESTIONS[0], []);
  assert.deepEqual(scores(state), [0, 0]);
  assert.equal(left(QUESTIONS, state), 3);
  assert.equal(lastMove(state, QUESTIONS), 'the 100: nobody');
});

test('a mis-tap is taken back, and the question is open again', () => {
  let state = award(startState(), QUESTIONS[3], [1]);
  assert.equal(lastMove(state, QUESTIONS), 'the 300: Team 2');
  state = undo(state);
  assert.deepEqual(scores(state), [0, 0]);
  assert.equal(doneIds(state).size, 0);
  assert.equal(undo(state), state);
  assert.equal(lastMove(state, QUESTIONS), null);
});

test('points by hand count, and are taken back like any other tap', () => {
  let state = adjust(startState(), 0, 100);
  state = adjust(state, 1, -50);
  assert.deepEqual(scores(state), [100, -50]);
  assert.equal(lastMove(state), '−50 for Team 2');
  assert.deepEqual(scores(undo(state)), [100, 0]);
  assert.equal(adjust(state, 7, 100), state, 'no such team');
  assert.equal(adjust(state, 0, 0), state);
});

test('teams are renamed, and an emptied name still shows on the scoreboard', () => {
  let state = renameTeam(startState(), 0, 'The Fraction Sharks and their very long name');
  assert.equal(state.teams[0].length, 24);
  state = renameTeam(state, 1, '');
  assert.equal(teamLabel(state, 1), 'Team 2');
  assert.equal(renameTeam(state, 5, 'x'), state);
});

test('a team with points is never taken away', () => {
  let state = startState(4);
  state = award(state, QUESTIONS[0], [3]);
  state = setTeamCount(state, 2);
  assert.equal(state.teams.length, 4, 'Team 4 scored');
  state = setTeamCount(undo(state), 2);
  assert.equal(state.teams.length, 2);
  assert.equal(setTeamCount(state, 5).teams[4], 'Team 5');
  assert.equal(setTeamCount(state, 1).teams.length, 2, 'never fewer than two');
});

test('the board has a row for each point value, lowest first', () => {
  const rows = boardRows(QUESTIONS);
  assert.deepEqual(rows.map((r) => r.points), [100, 200, 300]);
  assert.deepEqual(rows[1].tiles.map((q) => q.id), ['q2', 'q3']);
  assert.deepEqual(boardRows([]), []);
});

test('the result names the winner, or every team in a tie', () => {
  let state = startState(3);
  state = award(state, QUESTIONS[1], [0, 1]);
  assert.equal(resultLine(state), 'A tie at 200: Team 1 and Team 2.');
  state = award(state, QUESTIONS[0], [1]);
  assert.equal(resultLine(state), 'Team 2 wins with 300.');
});

test('playing again keeps the teams and clears the score', () => {
  let state = renameTeam(startState(), 0, 'Sharks');
  state = award(state, QUESTIONS[0], [0]);
  const again = playAgain(state);
  assert.deepEqual(again.teams, ['Sharks', 'Team 2']);
  assert.deepEqual(scores(again), [0, 0]);
});

test('whatever was stored opens as a game', () => {
  assert.deepEqual(cleanState(null), { teams: ['Team 1', 'Team 2'], log: [] });
  const state = cleanState({
    teams: ['A', 7, 'B', 'C', 'D', 'E', 'F', 'G'],
    log: [{ q: 'q1', teams: [0], points: 100 }, { q: 'q2' }, 'x', { team: 1, by: 50 }, { team: 'x', by: 1 }],
  });
  assert.equal(state.teams.length, MAX_TEAMS);
  assert.equal(state.log.length, 2);
  assert.deepEqual(scores(state).slice(0, 2), [100, 50]);
});

test('bingo cards: one a student and two spare, a class set when there is no list', () => {
  assert.equal(cardCount(24), 26);
  assert.equal(cardCount(0), 30);
  assert.equal(cardCount(80), 60);
  assert.equal(clampCards('0'), 1);
  assert.equal(clampCards(500), 60);
  assert.equal(wayLabel('paper'), 'On paper');
  assert.equal(wayLabel('else'), 'Game');
});

// --- The words of the Games page -------------------------------------------------------------------------------------
const SHEETS = [
  { assignment_id: 'a', ready: 9, squares: 5 },
  { assignment_id: 'b', ready: 3, squares: 3 },
  { assignment_id: 'c', ready: 0, squares: 0 },
];

test('the shelf has two laptop and four printable games', () => {
  assert.deepEqual(GAMES.map((g) => g.id), ['board', 'clock', 'bingo', 'loop', 'room', 'four']);
  assert.deepEqual(shownGames('paper').map((g) => g.id), ['bingo', 'loop', 'room', 'four']);
  assert.deepEqual(shownGames('laptop').map((g) => g.id), ['board', 'clock']);
  assert.deepEqual(shownGames('moving').map((g) => g.id), ['room']);
  assert.equal(shownGames('all').length, 6);
  for (const g of GAMES) assert.ok(g.steps.length === 3 && g.line && g.tags.length && g.prints && g.need >= 4, g.id);
  // A game from before the shelf names only how it was played.
  assert.equal(gameOf({ way: 'paper' }), 'bingo');
  assert.equal(gameOf({ game: 'room', way: 'paper' }), 'room');
  assert.equal(gameOf('laptop'), 'board');
  assert.equal(gameOf('chess'), 'board');
  assert.equal(gameName({ game: 'loop' }), 'Loop cards');
});

test('equivalent answers from two sheets cannot falsely enable paper games', () => {
  const sheets = [
    { assignment_id: 'a', ready: 4, squares: 4, question_keys: [0, 1, 2, 3], paper_keys: [[0, 0], [1, 1], [2, 2], [3, 3]] },
    { assignment_id: 'b', ready: 5, squares: 5, question_keys: [0, 4, 5, 6, 7], paper_keys: [[0, 8], [4, 3], [5, 4], [6, 5], [7, 6]] },
  ];
  const picked = ['a', 'b'];
  for (const game of ['bingo', 'four', 'loop', 'room']) {
    assert.equal(readyFrom(sheets, picked, game), 7);
    assert.equal(canMake({ game, source: 'sheets', sheets, picked }).ok, false);
  }
  for (const game of ['clock', 'board']) assert.equal(readyFrom(sheets, picked, game), 8);
});

test('short rounds, cooperative clock and partner board sizes match the API', () => {
  assert.equal(COUNTS[0], 4);
  assert.equal(totalWith('board', 3, true, 4), 4);
  assert.equal(totalWith('clock', 12, false), 4);
  assert.equal(topUp('clock', 1), 4);
  assert.equal(freshCount('clock', 20), 12);
  assert.equal(totalWith('four', 15, true), 16);
  assert.deepEqual([0, 1, 22, 25, 130].map(partnerBoardCount), [15, 1, 11, 13, 60]);
});

test('class review and reused sets count only the prompts the new format can use', () => {
  for (const source of ['missed', 'reuse']) {
    const review = { count: 9, squares: 6 };
    assert.equal(canMake({ source, game: 'four', review }).ok, false);
    assert.equal(canMake({ source, game: 'clock', review }).ok, true);
    assert.equal(canMake({ source, game: 'board' }).ok, false);
  }
});

test('what the ticked sheets offer is counted for the game that is picked', () => {
  assert.equal(readyFrom(SHEETS, ['a', 'b'], 'board'), 12);
  assert.equal(readyFrom(SHEETS, ['a', 'b'], 'bingo'), 8);
  assert.equal(readyFrom(SHEETS, ['a', 'b'], 'loop'), 8);
  assert.equal(readyFrom(SHEETS, ['a', 'b'], 'laptop'), 12);
  assert.equal(readyFrom(SHEETS, ['zzz'], 'board'), 0, 'a sheet that is not this class\'s counts for nothing');
  assert.equal(sheetReady(SHEETS[0], 'board'), '9 questions');
  assert.equal(sheetReady(SHEETS[1], 'bingo'), '3 bingo squares');
  assert.equal(sheetReady(SHEETS[1], 'room'), '3 cards');
  assert.equal(sheetReady({ ready: 1, squares: 1 }, 'paper'), '1 bingo square');
  // A sheet that gives a game nothing is still listed, with the reason the API gives.
  assert.equal(sheetReady({ ...SHEETS[2], why: 'its questions need the drawing' }, 'board'), 'Nothing to use: its questions need the drawing');
  assert.equal(sheetReady({ ready: 4, squares: 0 }, 'loop'), 'Nothing to use: its answers are too long for a card');
});

test('Make waits for something to make a game from, and says what is missing', () => {
  assert.deepEqual(canMake({ source: 'sheets', game: 'board', sheets: SHEETS, picked: ['a'] }), { ok: true, why: '' });
  assert.equal(canMake({ source: 'sheets', game: 'board', sheets: SHEETS, picked: [] }).why, 'Tick at least one sheet.');
  assert.match(canMake({ source: 'sheets', game: 'board', sheets: SHEETS, picked: ['b'] }).why, /have 3 questions\. A quiz board needs 4\./);
  assert.match(canMake({ source: 'sheets', game: 'bingo', sheets: SHEETS, picked: ['a'] }).why, /have 5 bingo squares\. Bingo needs 8\./);
  assert.match(canMake({ source: 'sheets', game: 'loop', sheets: SHEETS, picked: ['a'] }).why, /have 5 cards\. Loop cards need 8\./);
  assert.equal(canMake({ source: 'sheets', game: 'bingo', sheets: SHEETS, picked: ['a'], topup: true }).ok, true, 'Lulia writes the rest');
  assert.equal(canMake({ source: 'sheets', game: 'room', sheets: SHEETS, picked: ['a', 'b'] }).ok, true);
  assert.equal(canMake({ source: 'words', game: 'bingo', words: 0 }).why, 'Tick at least one word.');
  assert.match(canMake({ source: 'words', game: 'bingo', words: 5 }).why, /These words make 5 bingo squares\. Bingo needs 8\./);
  assert.equal(canMake({ source: 'words', game: 'board', words: 5 }).ok, true);
  assert.equal(canMake({ source: 'fresh', game: 'loop', topic: '  ' }).ok, false);
  assert.equal(canMake({ source: 'fresh', game: 'loop', topic: 'ratios' }).ok, true, 'Lulia writes it: no sheet is needed');
});

test('a top-up asks for the rest and never for one question, as the API counts it', () => {
  assert.deepEqual([0, 7, 13, 15, 16, 30].map((n) => topUp('bingo', n)), [16, 9, 4, 4, 0, 0]);
  assert.deepEqual([7, 16].map((n) => topUp('loop', n)), [9, 0]);
  assert.deepEqual([7, 11, 12].map((n) => topUp('room', n)), [5, 4, 0]);
  assert.deepEqual([0, 3, 11, 12].map((n) => topUp('board', n, 12)), [12, 9, 4, 0]);
  assert.equal(topUp('board', 2, 99), 18);
  assert.equal(topUp('board', 1), 11);
  assert.equal(totalWith('bingo', 7, true), 16);
  assert.equal(totalWith('bingo', 7, false), 7);
  assert.equal(totalWith('bingo', 15, true), 19);
});

test('the cards of a paper game are counted for the class', () => {
  assert.deepEqual([[30, 24], [16, 24], [40, 0], [40, 3], [40, 99], [8, 8]].map(([n, s]) => loopCards(n, s)), [24, 16, 30, 30, 30, 8]);
  assert.equal(roomCards(20), 12);
  assert.equal(roomCards(9), 9);
  assert.equal(loopShare(16, 24), '16 cards for 24 students, so 8 pairs share a card.');
  assert.equal(loopShare(23, 24), '23 cards for 24 students, so 1 pair shares a card.');
  assert.equal(loopShare(24, 24), 'One card each for this class’s 24 students.');
  assert.equal(loopShare(26, 24), '26 cards for 24 students, so 2 students hold two.');
  assert.equal(loopShare(8, 30), '8 cards for 30 students, so students share a card in small groups.');
  assert.match(loopShare(16, 0), /^16 cards\. With more students than cards/);
  assert.deepEqual([24, 0, 99].map(stripCount), [24, 30, 60]);
  assert.deepEqual([freshCount('bingo'), freshCount('loop', null, 24), freshCount('loop', null, 0), freshCount('loop', null, 9),
    freshCount('room'), freshCount('board', 8), freshCount('board', 99)], [16, 20, 16, 12, 12, 8, 20]);
  assert.deepEqual([7, 8, 16, 24].map(bingoSize), ['', '3 by 3', '4 by 4', '5 by 5']);
});

test('a game is one plain line in the class\'s list', () => {
  assert.equal(gameLine({ way: 'laptop', status: 'ready', count: 12, from: 'sheets', sheets: 2 }), 'Quiz board · 12 questions · from 2 sheets');
  assert.equal(gameLine({ way: 'paper', status: 'ready', count: 16, from: 'fresh' }), 'Bingo · 16 questions · written by Lulia');
  assert.equal(gameLine({ game: 'loop', way: 'paper', status: 'ready', count: 16, from: 'words', sheets: 3 }), 'Loop cards · 16 cards · from this class’s words');
  assert.equal(gameLine({ game: 'room', status: 'ready', count: 12, from: 'sheets', sheets: 1, kept: 7, topup: 5 }),
    'Around the room · 12 cards · from 1 sheet, and more Lulia wrote');
  assert.equal(gameLine({ game: 'bingo', status: 'ready', count: 10, from: 'sheets', sheets: 1, kept: 10, topup: 6, note: 'Lulia couldn’t' }),
    'Bingo · 10 questions · from 1 sheet', 'the extra questions were never written');
  assert.equal(gameLine({ way: 'paper', status: 'writing' }), 'Bingo · Lulia is writing the questions');
  assert.equal(gameLine({ game: 'loop', status: 'writing', topup: 9, kept: 7 }), 'Loop cards · Lulia is writing 9 more questions');
  assert.match(gameLine({ way: 'laptop', status: 'failed' }), /could not be written/);
  assert.equal(bingoLine({ size: 5, answers: 24, calls: 26 }), '5 by 5 cards, with a free square in the middle. 26 questions to call.');
  assert.equal(bingoLine({ size: 4, answers: 16, calls: 16 }), '4 by 4 cards. 16 questions to call.');
  assert.equal(bingoLine({ size: 0 }), '');
  assert.equal(stageWords('checking'), 'Checking the answers');
  assert.equal(stageWords(undefined), 'Starting');
  assert.equal(shortDay('2026-12-03'), 'Dec 3');
  assert.equal(shortDay('2026-12-03T14:02:11+00:00'), 'Dec 3');
  assert.equal(shortDay(null), '');
});

test('the note to the writer never shows on a topic line', () => {
  const note = '(a quick class game: the teacher reads each question aloud and teams answer in under a minute, so every '
    + 'question has one short answer, a number, a word or a short phrase, and no two questions share an answer; '
    + 'no drawing, table, passage or explain-your-thinking question)';
  assert.equal(shownTopic(`dividing fractions ${note}`), 'dividing fractions');
  // A top-up names the answers that are taken inside the same brackets.
  assert.equal(shownTopic(`Cell Theory ${note.slice(0, -1)}; none of these may be an answer again: 1400; nucleus)`), 'Cell Theory');
  assert.equal(shownTopic('dividing fractions'), 'dividing fractions');
});
