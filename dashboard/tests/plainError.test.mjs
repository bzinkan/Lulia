import assert from 'node:assert/strict';
import test from 'node:test';
import { OFFLINE, TRY_AGAIN, isServerText, plainError } from '../src/lib/plainError.mjs';
import { defaultClassName, gradeTitle } from '../src/lib/classNames.mjs';

const api = (status, body) => Object.assign(new Error(`API ${status}: ${typeof body === 'string' ? body : JSON.stringify(body)}`), { status });

test('the server\'s own sentence reaches the teacher', () => {
  assert.equal(plainError(api(400, { detail: 'Your current password is not right.' })), 'Your current password is not right.');
  assert.equal(plainError(api(404, { error: 'Class not found' })), 'Class not found');
  assert.equal(plainError(api(429, { detail: { message: 'You have made 30 fresh sheets today.' } })), 'You have made 30 fresh sheets today.');
  assert.equal(plainError(new Error('Upload 400: {"error":"That file is not a PDF."}')), 'That file is not a PDF.');
});

test('raw server text never reaches the teacher', () => {
  const said = [
    plainError(api(500, { detail: 'psycopg2.errors.UndefinedColumn: column "x" does not exist' })),
    plainError(api(502, '<html><body>502 Bad Gateway</body></html>')),
    plainError(api(404, { detail: 'Not Found' })),
    plainError(api(422, { detail: [{ loc: ['body', 'name'], msg: 'field required', type: 'value_error.missing' }] })),
    plainError(api(400, 'plain text, not JSON')),
    plainError(api(400, { detail: 'Traceback (most recent call last): File "x.py"' })),
    plainError(api(400, { detail: { code: 'no_words_here' } })),
  ];
  for (const text of said) {
    assert.equal(text, TRY_AGAIN);
    assert.equal(isServerText(text), false);
  }
});

test('a page gives its own fallback', () => {
  assert.equal(plainError(api(500, 'x'), 'Lulia couldn\'t load your papers.'), 'Lulia couldn\'t load your papers.');
  assert.equal(plainError(null, 'Nothing was saved.'), 'Nothing was saved.');
  assert.equal(plainError(undefined), TRY_AGAIN);
});

test('no connection is said as no connection', () => {
  for (const message of ['Failed to fetch', 'NetworkError when attempting to fetch resource.', 'Load failed']) {
    assert.equal(plainError(new TypeError(message)), OFFLINE);
  }
});

test('a browser\'s own error is not shown, and a sentence the page wrote is', () => {
  assert.equal(plainError(new TypeError("Cannot read properties of undefined (reading 'map')")), TRY_AGAIN);
  assert.equal(plainError(new SyntaxError('Unexpected token < in JSON at position 0')), TRY_AGAIN);
  assert.equal(plainError(Object.assign(new Error('The user aborted a request.'), { name: 'AbortError' })), TRY_AGAIN);
  assert.equal(plainError(new Error('That file has no Score Grid in it.')), 'That file has no Score Grid in it.');
  assert.equal(plainError('Generation failed.'), 'Generation failed.');
});

test('isServerText knows the text apiFetch throws', () => {
  assert.equal(isServerText('API 500: {"detail":"x"}'), true);
  assert.equal(isServerText('Upload 413: too large'), true);
  assert.equal(isServerText('Class not found'), false);
});

test('a class is named from its grade and subject', () => {
  assert.deepEqual(['K', '1', '2', '3', '4', '11', '12'].map(gradeTitle),
    ['Kindergarten', '1st Grade', '2nd Grade', '3rd Grade', '4th Grade', '11th Grade', '12th Grade']);
  assert.equal(defaultClassName('1', 'Science'), '1st Grade Science');
  assert.equal(defaultClassName('K', 'Mathematics'), 'Kindergarten Mathematics');
  assert.equal(defaultClassName('6', ''), '6th Grade');
  assert.equal(gradeTitle('Mixed'), 'Mixed');
});

test('a page that says standards names the teacher\'s own state', async () => {
  const { standardsOf } = await import('../src/lib/usStates.js');
  assert.equal(standardsOf('OH'), 'Ohio standards');
  assert.equal(standardsOf('tx'), 'Texas standards');
  assert.equal(standardsOf(null), "your state's standards");
  assert.equal(standardsOf('ZZ'), "your state's standards");
});

test('an old page\'s address opens the page that replaced it, and no other address moves', async () => {
  const { isFullOnlyRoute, launchReplacement } = await import('../src/lib/routeModes.js');
  assert.equal(launchReplacement('/planner'), '/next-week');
  assert.equal(launchReplacement('/planner/'), '/next-week');
  assert.equal(launchReplacement('/assignments/new'), '/create');
  for (const path of ['/assignments/abc', '/assignments', '/next-week', '/create', '/planner/old', '']) {
    assert.equal(launchReplacement(path), null, path);
  }
  // Replaced pages are not full-only pages: in full mode they still open.
  assert.equal(isFullOnlyRoute('/planner'), false);
});
