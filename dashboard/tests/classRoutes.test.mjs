import assert from 'node:assert/strict';
import test from 'node:test';
import { classAddress, keepsItsPlace } from '../src/lib/classRoutes.mjs';
import { fromCalendar, fromClassFolder, fromNextWeek } from '../src/lib/materialView.mjs';

const MATH = '11111111-1111-4111-8111-111111111111';
const SCIENCE = '22222222-2222-4222-8222-222222222222';
const SHEET = '/assignments/d8457dbc-63ab-4a89-a389-de0ee85d9548';

test('a class clicked from a sheet leaves the sheet', () => {
  // The case Brian hit: a 5 Mathematics sheet stayed on the screen under the 5th Grade Science tab.
  assert.equal(classAddress(SHEET, fromNextWeek('2026-11-30'), SCIENCE), '/next-week?week=2026-11-30');
  assert.equal(classAddress(SHEET, fromCalendar('2026-11-30'), SCIENCE), '/calendar?week=2026-11-30');
  assert.equal(classAddress(SHEET, fromClassFolder(MATH, 'materials'), SCIENCE), `/classes/${SCIENCE}?tab=materials`);
  assert.equal(classAddress(SHEET, `?from=library&class=${MATH}&unit=unassigned`, SCIENCE), '/library');
  assert.equal(classAddress('/library', '?unit=unassigned', SCIENCE), '/library');
  assert.equal(classAddress(SHEET, '', SCIENCE), '/dashboard', 'where it was opened from is not known: the class itself');
  assert.equal(classAddress(SHEET, '?export=student-slides', SCIENCE), '/dashboard');
});

test('a class clicked from a paper, a stack or one Classroom assignment leaves it', () => {
  assert.equal(classAddress('/grades/7f1b', '', SCIENCE), '/grades');
  assert.equal(classAddress('/grading/scan', '?batch=abc', SCIENCE), '/grading/scan');
  assert.equal(classAddress('/grades/classroom', '?course=1&work=2', SCIENCE), '/grades/classroom');
});

test('a class clicked during a game leaves the game for that class\'s own games', () => {
  assert.equal(classAddress('/games/0b6c2f6e-6a51-4a0e-9d57-0a8f6f0f3a11', '', SCIENCE), '/games');
  assert.equal(classAddress('/games', '?made=1', SCIENCE), '/games');
  assert.equal(keepsItsPlace('/games'), false);
});

test('the same part of the page opens in the new class, and nothing that names the class before', () => {
  assert.equal(classAddress('/curriculum', '?tab=hmh', SCIENCE), '/curriculum?tab=hmh');
  assert.equal(classAddress('/grades', '?view=gradebook&filter=review', SCIENCE), '/grades?view=gradebook');
  assert.equal(classAddress('/grades', '?view=review', SCIENCE), '/grades?view=review');
  assert.equal(classAddress('/grades', '?view=review&filter=all&summary=old-sheet', SCIENCE), '/grades?view=review');
  assert.equal(classAddress('/next-week', '?week=2026-12-07', SCIENCE), '/next-week?week=2026-12-07');
  assert.equal(classAddress('/calendar', '?view=month&week=2026-12-14&drive_calendar=x', SCIENCE), '/calendar?week=2026-12-14&view=month');
  assert.equal(classAddress('/library/worksheets', '?standard_code=3-ESS3-1&grade_level=3', SCIENCE), '/library/worksheets');
  assert.equal(classAddress('/dashboard', `?browser=1&class=${MATH}&coaching=z`, SCIENCE), '/dashboard');
});

test('the address of a class folder is the class that was clicked', () => {
  assert.equal(classAddress(`/classes/${MATH}`, '?tab=grades&receipt=r1', SCIENCE), `/classes/${SCIENCE}?tab=grades`);
  assert.equal(classAddress('/classes', '', SCIENCE), `/classes/${SCIENCE}`);
  assert.equal(classAddress('/dashboard/growth-reports', `?class=${MATH}&report=9`, SCIENCE), `/dashboard/growth-reports?class=${SCIENCE}`);
});

test('a page with a live line to another tab, and Create, stay and follow the class', () => {
  for (const [path, search] of [['/curriculum/hmh', `?class=${MATH}`], ['/grades/ixl', ''], ['/create', '?upload=1']]) {
    assert.equal(keepsItsPlace(path), true, path);
    assert.equal(classAddress(path, search, SCIENCE), path + search);
  }
  for (const path of ['/curriculum', '/grades', '/grades/classroom', SHEET, '/classes']) assert.equal(keepsItsPlace(path), false, path);
});
