import assert from 'node:assert/strict';
import test from 'node:test';
import {
  MAX_TEAMS, adjust, award, bingoLine, boardRows, canMake, cardCount, clampCards, cleanState, doneIds, gameLine, lastMove,
  leaders, left, playAgain, readyFrom, renameTeam, resultLine, scores, setTeamCount, sheetReady, shortDay, stageWords,
  startState, teamLabel, undo, wayLabel,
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

test('what the ticked sheets offer is counted for the way the game is played', () => {
  assert.equal(readyFrom(SHEETS, ['a', 'b'], 'laptop'), 12);
  assert.equal(readyFrom(SHEETS, ['a', 'b'], 'paper'), 8);
  assert.equal(readyFrom(SHEETS, ['zzz'], 'laptop'), 0, 'a sheet that is not this class\'s counts for nothing');
  assert.equal(sheetReady(SHEETS[0], 'laptop'), '9 questions');
  assert.equal(sheetReady(SHEETS[1], 'paper'), '3 bingo squares');
  assert.equal(sheetReady(SHEETS[2], 'laptop'), 'nothing to read aloud');
  assert.equal(sheetReady({ ready: 1, squares: 1 }, 'paper'), '1 bingo square');
});

test('Make waits for something to make a game from, and says what is missing', () => {
  assert.deepEqual(canMake({ source: 'sheets', way: 'laptop', sheets: SHEETS, picked: ['a'] }), { ok: true, why: '' });
  assert.equal(canMake({ source: 'sheets', way: 'laptop', sheets: SHEETS, picked: [] }).why, 'Tick at least one sheet.');
  assert.match(canMake({ source: 'sheets', way: 'laptop', sheets: SHEETS, picked: ['b'] }).why, /needs 4 questions.*have 3/);
  assert.match(canMake({ source: 'sheets', way: 'paper', sheets: SHEETS, picked: ['a'] }).why, /Bingo needs 8.*have 5/);
  assert.equal(canMake({ source: 'sheets', way: 'paper', sheets: SHEETS, picked: ['a', 'b'] }).ok, true);
  assert.equal(canMake({ source: 'fresh', way: 'paper', topic: '  ' }).ok, false);
  assert.equal(canMake({ source: 'fresh', way: 'paper', topic: 'ratios' }).ok, true, 'Lulia writes it: no sheet is needed');
});

test('a game is one plain line in the class\'s list', () => {
  assert.equal(gameLine({ way: 'laptop', status: 'ready', count: 12, from: 'sheets', sheets: 2 }), 'On my laptop · 12 questions · from 2 sheets');
  assert.equal(gameLine({ way: 'paper', status: 'ready', count: 16, from: 'fresh' }), 'On paper · 16 questions · written by Lulia');
  assert.equal(gameLine({ way: 'paper', status: 'writing' }), 'On paper · Lulia is writing the questions');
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
  assert.equal(shownTopic('dividing fractions'), 'dividing fractions');
});
