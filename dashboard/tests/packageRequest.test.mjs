import test from 'node:test';
import assert from 'node:assert/strict';
import { detectPackage, packageDraft, previewRequest, packageDefaults, reschedulePackage } from '../src/lib/packageRequest.mjs';

const now = new Date(2027, 0, 13, 10);
test('retry a shorter holiday week without dropping selected formats, style or quiz timing', () => {
  const original = {mode:'unit', formats:['worksheet','quiz_test'], profiles:['gifted_enriched'], quiz_day:'fri', illustrated:true};
  const days = ['2027-01-12','2027-01-14','2027-01-15'];
  const update = reschedulePackage(original, days);
  assert.deepEqual(update,{days:3,expected_dates:days,package_request:original});
  assert.throws(() => reschedulePackage(original, days.slice(0,2)), /quiz day/);
  assert.equal(reschedulePackage(original, days.slice(-1)).package_request.mode,'lesson');
});
const topic = 'Create a five-day fifth-grade unit on ecosystems with illustrated worksheets, teaching slides, vocabulary activities, differentiated assignments and a Friday quiz.';

test('a single natural language request gives an explicit, dated package without publishing', () => {
  assert.equal(detectPackage(topic), 'unit');
  const draft = packageDraft(topic, {}, now);
  const request = previewRequest('class', topic, draft);
  assert.equal(request.week_start, '2027-01-18');
  assert.deepEqual(request.expected_dates, ['2027-01-18','2027-01-19','2027-01-20','2027-01-21','2027-01-22']);
  assert.equal(request.note, topic);
  assert.equal(request.package_request.formats.length, 12);
  assert.equal(request.package_request.quiz_day, 'fri');
  assert.equal(request.package_request.illustrated, true);
  assert.equal(request.sync_to_classroom, undefined);
  assert.equal(request.teacher_id, undefined);
  assert.equal(draft.suggestSupport, true);
  assert.deepEqual(request.package_request.profiles, []);
});

test('avoid sending ordinary worksheets and assessment prompts to Week Plan', () => {
  for (const prompt of ['Practice unit rates', 'Make a unit test on fractions', 'A worksheet for my lesson on heat', 'Complete the unit rate table', 'Quiz on our unit about bees', 'The lesson plan rubric']) {
    assert.equal(detectPackage(prompt), null, prompt);
  }
  assert.equal(detectPackage('Create a complete lesson on different ways to make 10.'), 'lesson');
  assert.equal(detectPackage('Plan a three-day unit on the moon'), 'unit');
  assert.equal(detectPackage('Create an instructional package about motion'), 'lesson');
  assert.equal(detectPackage('Build a lesson with slides, an exit ticket and a student worksheet'), 'lesson');
});

test('negative lists and a teacher-chosen lesson date cannot add work or hidden restrictions', () => {
  const limited = packageDraft('Plan a full unit with no gifted support, homework or quizzes. Include student slides.',{},now);
  assert.deepEqual(limited.profiles, []);
  assert.ok(!limited.formats.includes('quiz_test') && !limited.formats.includes('homework_packet'));
  assert.ok(limited.formats.includes('student_slides'));
  const lesson = packageDraft('A complete lesson without homework or quizzes with gifted support',{},now);
  assert.deepEqual(lesson.profiles,['gifted_enriched']);
  assert.ok(!lesson.formats.includes('quiz_test'));
  const manual = packageDraft(topic,{mode:'lesson', date:'2027-01-11',quizDay:'fri'}, now);
  assert.equal(manual.issue,'');
  assert.equal(manual.quizDay,null);
});

test('explicit overrides beat inferred choices, including disabled drawings and class-only settings', () => {
  const draft = packageDraft('A full lesson with no illustrations, no homework and no quiz, ink saver', {}, now);
  const req = previewRequest('class','A full lesson',draft);
  assert.deepEqual(req.expected_dates, ['2027-01-13']);
  assert.equal(req.package_request.illustrated,false);
  assert.equal(req.print_look,'ink_saver');
  assert.ok(!req.package_request.formats.includes('homework_packet'));
  assert.ok(!req.package_request.formats.includes('quiz_test'));
  const manual = packageDraft(topic,{mode:'lesson',date:'2027-01-12',formats:['worksheet'],illustrated:false},now);
  assert.equal(manual.quizDay, null);
  assert.equal(previewRequest('class',topic,manual).days,1);
  assert.equal(packageDraft('Plan a 3-day unit',{},now).days,3);
});

test('never silently shorten a request or put an assessment on a different weekday', () => {
  for (const prompt of ['Plan a 7-day unit','Make a two-week unit','Plan a three-day unit with a Friday quiz']) {
    const draft = packageDraft(prompt,{date:'2027-01-18'},now);
    assert.ok(draft.issue, prompt);
  }
  assert.ok(packageDraft(topic,{date:'2027-01-19'},now).issue);
  assert.ok(packageDraft(topic,{date:'2027-01-16'},now).issue);
});

test('suggestions bind only to actual worksheets in a reopened, unapproved package', () => {
  const day = (id,formats) => ({day:id,work_orders:formats.map(output_template_id => ({output_template_id}))});
  const preview = {day_shape:{package_request:{profiles:['ell_beginner'],illustrated:true}},daily_plans:[
    day('mon',['worksheet','quiz_test']), day('tue',['teacher_guide'])]};
  assert.deepEqual(packageDefaults(preview),{images:['mon'],copies:{'mon/worksheet':['ell_beginner']}});
  assert.deepEqual(packageDefaults({...preview,day_shape:{}}),{images:[],copies:{}});
});

test('one classroom request previews a full package with the selected class and local school dates', () => {
  for (const prompt of [
    'Create a complete five-day 4th grade science unit on the water cycle',
    'Could you plan a complete five‑day fourth grade earth science unit about the water cycle?',
    'Please put together a 5–day 4th grade English language arts unit on folklore.',
    'I need a full Grade 10 Spanish II conversation unit for a school festival.',
    'Can you build a week-long unit for my fourth graders about habitats?',
    'A complete Grade 5 science unit on weather, with a Friday quiz',
    'A full week of lessons on equivalent fractions for Grade 4',
  ]) {
    const draft = packageDraft(prompt, {}, now);
    assert.equal(draft?.mode, 'unit', prompt);
    assert.equal(draft.issue, '');
    const body = previewRequest('current-class', prompt, draft);
    assert.equal(body.class_id, 'current-class');
    assert.equal(body.note, prompt);
    assert.equal(body.package_request.mode, 'unit');
    assert.equal(body.days, 5);
    assert.deepEqual(body.expected_dates, ['2027-01-18','2027-01-19','2027-01-20','2027-01-21','2027-01-22']);
    assert.equal(body.package_request.formats.length, 12);
    assert.equal(body.approve, undefined);
    assert.equal(body.sync_to_classroom, undefined);
  }
});

test('shorter packages keep duration, quiz timing, explicit supports and omissions across punctuation', () => {
  const text = 'Please plan a three‑day Grade 4 life science unit with a Friday quiz.\n'
    + 'Use black‑and‑white worksheets with supports for beginning English learners and gifted learners. No homework.';
  const draft = packageDraft(text, {}, now);
  assert.equal(draft.days, 3);
  assert.equal(draft.issue, '');
  const body = previewRequest('class', text, draft);
  assert.equal(body.note, text);
  assert.equal(body.week_start, '2027-01-11');
  assert.deepEqual(body.expected_dates, ['2027-01-13','2027-01-14','2027-01-15']);
  assert.equal(body.package_request.quiz_day, 'fri');
  assert.equal(body.print_look, 'ink_saver');
  assert.deepEqual(body.package_request.profiles, ['ell_beginner','gifted_enriched']);
  assert.ok(!body.package_request.formats.includes('homework_packet'));
  const lesson = packageDraft('Make a complete first grade English language arts lesson on short vowels',{},now);
  assert.equal(lesson?.mode, 'lesson');
  assert.equal(lesson.date,'2027-01-13');
  assert.equal(lesson.days,1);
  assert.equal(packageDraft('A complete 2—day unit on heat',{},now)?.days,2);
  assert.ok(packageDraft('A complete 8‑day unit on heat',{},now)?.issue);
});

test('a unit mentioned as context cannot turn one resource into a package', () => {
  for (const prompt of [
    'Please make a worksheet for our complete five-day unit on the water cycle',
    'Create a short quiz about our full science unit on habitats',
    'Give me slides for a complete fourth grade science lesson on weather',
    'A full unit rates worksheet with a worked example',
    'Create a full unit fractions worksheet',
    'Create a lesson plan on unit conversions',
    'Create a complete lesson plan for Tuesday',
    'Do not create a full unit on weather. Just give me one question.',
    'Make an exit ticket for the last day of a five-day unit',
  ]) assert.equal(detectPackage(prompt), null, prompt);
  assert.equal(packageDraft('Create a complete unit on climates', {mode:'off'},now), null);
});

test('default dates advance only when the requested span no longer fits, including year boundaries', () => {
  const prompt = 'Plan a complete 5-day 4th grade math unit on equivalent fractions';
  for (const [start,expected] of [
    [new Date(2026,11,28,14,59),'2026-12-28'],
    [new Date(2026,11,28,15),'2027-01-04'],
    [new Date(2027,0,1,16),'2027-01-04'],
    [new Date(2027,0,3,10),'2027-01-04'],
  ]) {
    const draft = packageDraft(prompt, {}, start);
    assert.equal(draft.date, expected);
    assert.equal(draft.issue, '');
    assert.equal(previewRequest('selected', prompt, draft).week_start, expected);
  }
  const next = packageDraft(prompt + ' next week', {}, new Date(2026,11,28,9));
  assert.equal(next.date,'2027-01-04');
});

test('supports are chosen from the request or explicit teacher settings, never from a vague label', () => {
  const request = 'A full 4th grade unit on clouds with ELL beginners, 504 extended time and reduced reading';
  const draft = packageDraft(request, {}, now);
  assert.deepEqual(draft.profiles,['ell_beginner','iep_reading_reduced','504_extended_time']);
  assert.deepEqual(packageDraft(request,{profiles:[]},now).profiles,[]);
  assert.deepEqual(packageDraft(request,{formats:['student_slides']},now).profiles,[]);
  assert.deepEqual(packageDraft('Plan a complete unit for multilingual learners', {}, now).profiles,[]);
});

test('a named assessment weekday survives possessive punctuation even when it is the default last day', () => {
  for (const wording of ['Friday’s quiz', "Friday's quiz", 'quiz on Friday', 'Friday quiz']) {
    const prompt = 'Create a complete five-day math unit on area. Use the garden table every day, including ' + wording + '.';
    const draft = packageDraft(prompt, {}, new Date(2027,0,9,10));
    const body = previewRequest('selected',prompt,draft);
    assert.equal(body.package_request.quiz_day, 'fri', wording);
    assert.equal(body.week_start, '2027-01-11');
    assert.equal(body.expected_dates[4], '2027-01-15');
  }
});

test('an omitted Friday quiz stays out of a natural package request', () => {
  const request = "Plan a complete unit on local history. Skip Friday’s quiz and no homework.";
  const draft = packageDraft(request, {}, now);
  assert.ok(!draft.formats.includes('quiz_test'));
  assert.ok(!draft.formats.includes('homework_packet'));
  assert.equal(draft.quizDay, null);
});
