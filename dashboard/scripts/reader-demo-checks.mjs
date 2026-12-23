import assert from 'node:assert/strict';
import { clips } from '../src/lib/readerDemos.mjs';

// Exercise the same practice controls with a keyboard and a touch screen.
export async function checkDemos(page, touch) {
  const section = page.locator('#try-reader');
  const panel = section.locator('#reader-practice');
  const button = name => panel.getByRole('button', { name, exact: true });
  const check = name => panel.getByRole('checkbox', { name });
  const text = () => panel.innerText();
  async function fits() {
    const overflow = await panel.evaluate(node => [document.documentElement, node.closest('section'), node]
      .filter(el => el.scrollWidth > el.clientWidth + 1).map(el => el.id || el.tagName));
    assert.deepEqual(overflow, [], 'Horizontal overflow at ' + await panel.locator('h3').innerText());
  }
  async function activate(control) {
    assert.ok(await control.isEnabled(), 'Expected an enabled button: ' + await control.innerText());
    if (touch) await control.tap();
    else await control.press('Enter');
    await panel.locator('h3:focus').waitFor();
    await fits();
  }
  async function start(name) {
    const choice = section.getByRole('button', { name, exact: true, pressed: false });
    await activate(choice);
    assert.equal(await section.getByRole('button', { pressed: true }).innerText(), name);
  }
  async function steps(...names) {
    for (const name of names) await activate(button(name));
  }
  async function choose(name, index) {
    const field = panel.getByRole('combobox', { name });
    if (touch) await field.selectOption({ index });
    else {
      await field.press('Home');
      for (let i = 0; i < index; i++) await field.press('ArrowDown');
    }
    assert.equal(await field.evaluate(el => el.selectedIndex), index);
    await fits();
  }
  async function toggle(name) {
    const input = check(name);
    const before = await input.isChecked();
    if (touch) await input.tap();
    else await input.press('Space');
    assert.equal(await input.isChecked(), !before);
    await fits();
  }

  assert.equal(await section.getByRole('button', { pressed: true }).innerText(), 'Video quiz');
  await fits();
  await steps('Open Reader');
  await choose('Video', 1);
  await steps('Quiz', 'Make quiz');
  assert.equal(await panel.locator('h3').innerText(), clips[1].title);
  assert.ok((await text()).includes(clips[1].questions[0][1]));
  await steps('Restart', 'Open Reader');
  assert.equal(await panel.getByRole('combobox', { name: 'Video' }).inputValue(), '0');

  await start('Article or PDF');
  await steps('Open Reader', 'Reading check');
  await toggle(/Roots take/);
  await toggle(/Water vapor/);
  assert.ok(await button('Review in Lulia').isDisabled());
  await toggle(/Water vapor/);
  await steps('Review in Lulia', 'Create material');
  assert.match(await text(), /during transpiration/);
  assert.doesNotMatch(await text(), /reach a leaf/);
  await steps('Try again');
  await choose('Source', 1);
  await steps('Open Reader', 'Quiz');
  await toggle(/Page 2/);
  await steps('Review text', 'Create material');
  assert.match(await text(), /reach a leaf/);
  assert.doesNotMatch(await text(), /during transpiration/);

  await start('Textbook lesson');
  await choose('Lesson', 1);
  await steps('Open Reader', 'Exit ticket', 'Create material');
  assert.match(await text(), /Grow toward the light/);

  await start('Import scores');
  assert.deepEqual(await panel.getByRole('columnheader').allTextContents(), ['Student', 'Plant systems quiz', 'Water cycle quiz']);
  assert.deepEqual(await panel.getByRole('row', { name: /Sam/ }).getByRole('cell').allTextContents(), ['0/10', '6/10']);
  assert.deepEqual(await panel.getByRole('row', { name: /Lee/ }).getByRole('cell').allTextContents(), ['Blank', '10/10']);
  await steps('Open Reader');
  await choose('Assignment', 1);
  await steps('Import scores', 'Review in Lulia');
  const classroom = 'Import into this Lulia class';
  assert.ok(await button('Review scores').isDisabled());
  await choose(classroom, 2);
  assert.match(await text(), /No students match/);
  assert.ok(await button('Review scores').isDisabled());
  await choose(classroom, 1);
  await steps('Review scores');
  assert.match(await text(), /Water cycle quiz/);
  await steps('Import 1 assignment');
  assert.match(await text(), /3 scores would import/);

  await start('Reteach a skill');
  await steps('Open Reader', 'Reteach');
  assert.match(await text(), /1 of 3 below 70% · Sam/);
  const cutoff = panel.getByRole('slider');
  if (touch) await cutoff.tap();
  else await cutoff.press('ArrowRight');
  assert.match(await text(), /2 of 3 below 75% · Ari, Sam/);
  await steps('Reteach a skill');
  await choose('Skill to reteach', 1);
  await steps('Make practice in Create');
  assert.match(await text(), /Write 3\/4 in eighths/);

  await start('OptionC grades');
  await steps('Import grades', 'Open Reader', 'Review in Lulia');
  await choose(classroom, 1);
  await steps('Review scores');
  assert.equal(await panel.getByRole('table').count(), 2);
  await toggle('Water cycle quiz');
  const row = name => panel.getByRole('row', { name });
  assert.match(await row(/Sam/).innerText(), /0\/10\s+Matched/);
  assert.match(await row(/Lee/).innerText(), /Skip · Blank/);
  assert.match(await row(/Kit/).innerText(), /Skip · No match/);
  await toggle('Plant systems quiz');
  assert.ok(await button('Import 0 assignments').isDisabled());
  await toggle('Plant systems quiz');
  await toggle('Water cycle quiz');
  await steps('Import 2 assignments');
  assert.match(await text(), /5 scores would import/);
  assert.match(await text(), /OptionC stays unchanged/);

  await steps('Try again');
  await choose('Direction', 1);
  await steps('Send scores', 'Copy for Reader');
  await choose('OptionC assignment', 1);
  const preview = ['Fill grades', 'Paste sample scores', 'Preview grades'];
  await steps(...preview);
  assert.match(await text(), /point totals differ/);
  assert.ok(await button('Review changes').isDisabled());
  await steps('Back', 'Back', 'Back');
  await choose('OptionC assignment', 0);
  await steps(...preview);
  await toggle('Use this class');
  assert.ok(await button('Review changes').isDisabled());
  await toggle('Use this assignment once');
  await steps('Review changes');
  assert.equal(await panel.getByRole('checkbox').count(), 3);
  assert.ok(await check(/Ari/).isChecked());
  assert.equal(await check(/Sam/).isChecked(), false);
  assert.equal(await check(/Lee/).isChecked(), false);
  assert.match(await text(), /Skip · Missing flag/);
  assert.match(await text(), /Skip · Same score/);
  await toggle(/Ari/);
  assert.ok(await button('Apply selected scores').isDisabled());
  await toggle(/Sam/);
  await steps('Apply selected scores');
  assert.match(await text(), /Sam 0\/10/);
  assert.doesNotMatch(await text(), /Ari|Lee|Kit|Jo/);
  assert.match(await text(), /Reader never presses Save/);
  assert.equal(await button('Save Grades').count(), 0);
  await steps('Restart');
  assert.equal(await panel.getByRole('combobox', { name: 'Direction' }).inputValue(), '0');
}
