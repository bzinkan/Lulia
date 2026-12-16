import assert from 'node:assert/strict';
import test from 'node:test';
import { assessmentLabel, assessmentLink, assessmentPlan, lessonSkills, PURPOSES, taughtSkills, toggleFormat } from '../src/lib/assessmentPlan.mjs';
import { choiceTurn, makeHref, makeTurn } from '../src/lib/makeChoices.mjs';

test('all thirteen grades get separate defaults by purpose, including imported grade labels', () => {
  for (let n = 0; n <= 12; n++) {
    const expected = n <= 2 ? [5, 10, 15] : n <= 5 ? [6, 12, 20] : n <= 8 ? [7, 16, 25] : [8, 20, 30];
    const grade = n || 'K';
    for (const [i, { id: purpose }] of PURPOSES.entries()) {
      const result = assessmentPlan({ purpose }, { grade });
      assert.equal(result.plan.question_count, expected[i]);
      assert.equal(result.plan.total_points, Math.ceil(expected[i] * [1, 1.5, 2][i]));
      assert.equal(result.error, '');
    }
  }
  for (const grade of ['Grade 9', '9th Grade', '12th', 'Grade 12']) {
    assert.equal(assessmentPlan({ purpose: 'exam' }, { grade }).plan.question_count, 30);
  }
  assert.equal(assessmentPlan(null, { grade: 'Grade 1' }).plan.question_count, 5);
  assert.equal(assessmentPlan(null, { grade: 'Grade 6' }).plan.question_count, 7);
});

test('a wide plan warns about time and sessions without silently cutting questions', () => {
  const { plan, sessions, estimated, error } = assessmentPlan({
    purpose: 'unit_test', minutes: '20', question_count: '50', total_points: '100', level: 'challenge',
    formats: ['multiple_choice', 'open_response'], format_counts: { multiple_choice: '40' },
  }, { grade: 'K', level: 'easier' });
  assert.equal(error, '');
  assert.equal(plan.level, 'challenge');
  assert.equal(plan.minutes, 20);
  assert.equal(estimated, 120);
  assert.equal(sessions, true);
  assert.equal(plan.question_count, 50);
  assert.deepEqual(plan.format_counts, { multiple_choice: 40, open_response: 10 });
});

test('the skill plan honors question counts and point weights, splitting only unfilled cells', () => {
  const draft = {
    purpose: 'unit_test', question_count: '8', total_points: '14',
    skills: [{ name: 'Identify materials', question_count: 3, points: 4 },
      { name: 'Test fairly', question_count: 3, points: 5 }, { name: 'Model particles' }],
  };
  const { plan, error } = assessmentPlan(draft, { level: 'easier' });
  assert.equal(error, '');
  assert.equal(plan.level, 'easier');
  assert.deepEqual(plan.skills.map(s => [s.question_count, s.points]), [[3, 4], [3, 5], [2, 5]]);
  assert.equal(draft.skills[2].points, undefined);
  assert.deepEqual(assessmentPlan(plan).plan, plan, 'reopening preserves the same numbers');
  const week = { grade: '7', quizCount: 12 };
  assert.equal(assessmentPlan(null, week).plan.question_count, 12);
  assert.equal(assessmentPlan({ purpose: 'exam' }, week).plan.question_count, 25);
  assert.equal(assessmentLabel('exam'), 'Cumulative exam');
});

test('a request cannot contradict itself or exceed the service limits', () => {
  for (const invalid of [
    { minutes: 0 }, { minutes: 241 }, { question_count: 51 }, { question_count: 2.5 },
    { total_points: 501 }, { total_points: 3 }, { skills: [{ name: '  ' }] },
    { skills: [{ name: 'Graph' }, { name: 'graph ' }] },
    { skills: [{ name: 'Graph', question_count: 1 }] },
    { skills: [{ name: 'Graph', points: 1 }] },
    { question_count: 1, skills: [{ name: 'Graph' }, { name: 'Compare' }] },
    { formats: ['short_answer', 'multiple_choice'], format_counts: { short_answer: 6 } },
    { formats: ['open_response'], format_counts: { open_response: 2 } },
  ]) assert.ok(assessmentPlan(invalid, { grade: 4 }).error, JSON.stringify(invalid));
});

test('format counts drop with the format and allow a return to automatic choice', () => {
  const draft = toggleFormat(null, 'performance');
  assert.equal(assessmentPlan(draft, { grade: 3 }).estimated, 18);
  const restored = toggleFormat({ ...draft, format_counts: { performance: 6 } }, 'performance');
  assert.deepEqual(restored.format_counts, {});
  assert.deepEqual(assessmentPlan(restored).plan.formats, []);
});

test('only confirmed taught standards are offered, with no linked assignments or student data', () => {
  assert.deepEqual(taughtSkills({ standards: {
    a: { code: 'S.3', taught: true, description: 'Compare evidence', sheets: ['private'] },
    b: { code: 'S.4', taught: false, description: 'Not taught' },
    c: { code: 'S.1', taught: true, description: null },
    d: { code: 'S.2', covered: true, sheets_count: 5 },
  } }), [{ code: 'S.1', name: 'S.1' }, { code: 'S.3', name: 'Compare evidence' }]);
});

test('recent lessons are optional, newest first, and only a usable skill enters the request', () => {
  assert.deepEqual(lessonSkills(null), []);
  const { name } = taughtSkills({ standards: [{ code: 'S.1', taught: true, description: 'a'.repeat(240) }] })[0];
  assert.equal(name.length, 180);
  const options = lessonSkills({ skills: [
    { name: '  Observe   a change ', lesson: 'New lab', private: 'ignored' },
    { name: 'Observe a change', lesson: 'Old lab' }, { name: ' ' }, { name: 'Model', lesson: 'Old lab' },
  ] });
  assert.deepEqual(options, [{ name: 'Observe a change', lesson: 'New lab' }, { name: 'Model', lesson: 'Old lab' }]);
  const result = assessmentPlan({ skills: [options[0], { name, code: 'S.1' }] });
  assert.equal(result.error, '');
  assert.deepEqual(Object.keys(result.plan.skills[0]), ['name', 'question_count', 'points']);
});

test('Curriculum and lesson links carry purpose separately from delivery and leave the plan in Create', () => {
  const classes = [{ class_id: 'c1' }];
  for (const target of [{ standard: 'X' }, { lesson: '2.3' }, { day: '2026-12-17' }]) {
    for (const purpose of ['quiz', 'unit_test', 'exam']) {
      for (const file of ['pdf', 'docx', 'doc', 'form']) {
        const params = new URLSearchParams(makeHref('c1', target, 'quiz_test', file, 'reading', purpose).split('?')[1]);
        const turn = makeTurn(params);
        const choice = assessmentLink(turn, params.get('purpose'), classes);
        assert.equal(choice.plan.purpose, purpose);
        assert.equal(choice.source.action, turn.action);
        assert.equal(choice.source.class_id, 'c1');
        assert.deepEqual({ ...choice.source, ...choiceTurn(choice, true) }, turn);
        assert.equal(assessmentLink(turn, purpose, [{ class_id: 'c2' }]), null);
        assert.equal(assessmentLink(turn, 'unknown', classes), null);
        assert.equal(params.has('skills'), false);
      }
    }
  }
  assert.equal(makeHref('c1', { day: '2026-12-17' }, 'worksheet', 'pdf', '', 'exam').includes('purpose'), false);
  assert.equal(choiceTurn({ kind: 'quiz_test', file: 'form' }, false), null);
});
