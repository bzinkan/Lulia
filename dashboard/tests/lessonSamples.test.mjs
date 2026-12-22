import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { lessons, formats, nextTab, sampleComparison, sampleDescription, waterActivity } from '../src/lib/lessonSamples.mjs';
import { sampleCounter } from '../src/lib/sampleCounts.mjs';

test('water reading view preserves the numbered diagram and keeps the key out of student prompts', () => {
  const answers = ['evaporation', 'condensation', 'precipitation', 'runoff', 'collection'];
  assert.deepEqual(waterActivity('key'), { prompts: answers, terms: [] });
  for (const format of ['student', 'support', 'ink']) {
    const { prompts, terms } = waterActivity(format);
    assert.deepEqual(prompts, ['Rising water', 'Cloud', 'Falling rain', 'River', 'Lake']);
    assert.deepEqual(terms, [...answers].sort());
    assert.notDeepEqual(terms, answers);
  }
});

test('every sample slide has its own spoken position and title without revealing the key', () => {
  for (const lesson of lessons) {
    const descriptions = lesson.slides.map(([title], i) => {
      const description = sampleDescription(lesson, 'slides', i);
      assert.equal(description, `${lesson.grade} ${lesson.subject}. ${lesson.title}. Teaching slides. `
        + `Slide ${i + 1} of ${lesson.slides.length}. ${title}`);
      return description;
    });
    assert.equal(new Set(descriptions).size, lesson.slides.length);
    for (const [format, label] of formats) {
      if (format === 'slides') continue;
      assert.equal(sampleDescription(lesson, format, 2),
        `${lesson.grade} ${lesson.subject}. ${lesson.title}. ${label}.`);
    }
  }
});

const post = (event, site = 'same-origin', body) => new Request('https://example.test/sample-events', {
  method: 'POST', headers: { 'sec-fetch-site': site, 'x-lulia-sample': event }, body,
});

test('four lesson folders have complete, timed plans, three slides, exit answers and supports', () => {
  assert.deepEqual(lessons.map(l => l.band), ['K–2', '3–5', '6–8', '9–12']);
  assert.deepEqual(formats.map(([id]) => id), ['plan', 'student', 'key', 'slides', 'exit', 'ink', 'support']);
  for (const l of lessons) {
    assert.equal(l.slides.length, 3);
    assert.equal(l.plan.length, 3);
    assert.ok(l.plan.every(([minutes, instruction]) => minutes > 0 && instruction));
    assert.ok(l.slides.every(([title, text]) => title && text));
    assert.ok(l.objective && l.exit && l.answer && l.support);
  }
});

test('public diagrams are the approved versions, including the ink copy', () => {
  for (const file of ['plant_cell.png', 'plant_cell.colour.png', 'water_cycle.colour.png']) {
    assert.deepEqual(readFileSync(new URL('../public/samples/' + file, import.meta.url)),
      readFileSync(new URL('../../src/lms_agents/assets/diagrams/' + file, import.meta.url)));
  }
});

test('arrow navigation wraps and ordinary keys can leave the tab list', () => {
  assert.equal(nextTab('ArrowRight', 3, 4), 0);
  assert.equal(nextTab('ArrowLeft', 0, 4), 3);
  assert.equal(nextTab('Home', 2, 4), 0);
  assert.equal(nextTab('End', 2, 4), 3);
  assert.equal(nextTab('Tab', 3, 4), null);
});

test('aggregate event counts reject other origins, extra fields, unknown events and arbitrary bodies', () => {
  const counter = sampleCounter();
  for (const event of ['visit', 'register_click', 'register_view', 'onboarding']) assert.ok(counter.count(post(event)));
  for (const lesson of lessons) for (const [format] of formats) {
    for (const action of ['preview', 'enlarge']) {
      assert.ok(counter.count(post([action, lesson.id, format].join('.'))));
    }
  }
  assert.equal(counter.count(post('enlarge.water.student.name')), false);
  assert.equal(counter.count(post('visit', 'cross-site')), false);
  assert.equal(counter.count(post('__proto__')), false);
  assert.equal(counter.count(post('visit', 'same-origin', 'extra')), false);
  assert.equal(Object.keys(counter.flush()).length, 60);
  assert.deepEqual(counter.flush(), {});
});

test('a burst is bounded until the next aggregate window', () => {
  const counter = sampleCounter();
  const request = post('visit');
  for (let i = 0; i < 1300; i++) counter.count(request);
  assert.deepEqual(counter.flush(), { visit: 1200 });
  assert.ok(counter.count(request));
});

test('worksheet comparisons never include a teacher key, even after changing views', () => {
  const allowed = ['student', 'support', 'ink'];
  for (const [format] of formats) {
    for (const selected of [null, ...formats.map(([id]) => id)]) {
      for (const wide of [true, false]) {
        const pair = sampleComparison(format, selected, wide);
        if (!allowed.includes(format)) {
          assert.equal(pair, null);
          continue;
        }
        assert.equal(pair.length, wide ? 2 : 1);
        assert.ok(pair.every(id => allowed.includes(id)));
        assert.equal(new Set(pair).size, pair.length);
        if (wide) assert.equal(pair[0], 'student');
      }
    }
  }
});

test('worksheet previews open the selected variant and reflow to one copy on narrow screens', () => {
  assert.deepEqual(sampleComparison('student', null, true), ['student', 'support']);
  assert.deepEqual(sampleComparison('support', 'ink', true), ['student', 'ink']);
  assert.deepEqual(sampleComparison('ink', null, false), ['ink']);
  assert.deepEqual(sampleComparison('ink', 'support', false), ['support']);
  assert.deepEqual(sampleComparison('ink', 'student', false), ['student']);
  assert.deepEqual(sampleComparison('ink', 'student', true), ['student', 'ink']);
  assert.deepEqual(sampleComparison('support', 'key', true), ['student', 'support']);
});
