// Chrome serializes this function into its isolated world on the attached main frame.
// The page's option values and control references stay in that document.
export function practicePage(origin, command, input, fingerprint) {
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {safetyChanged:true};
  const fail = error => ({error});
  if (location.origin !== origin || window !== window.top) return fail('Reattach the original teaching tab.');
  const clean = value => String(value || '').replace(/\s+/g, ' ').trim();
  const visible = el => !el.closest('[hidden],[inert],[aria-hidden="true"]') &&
    el.getClientRects().length > 0 && getComputedStyle(el).visibility === 'visible' && getComputedStyle(el).opacity !== '0';
  const learnerLabel = /^(?:(?:select|choose) (?:a |an )?)?(?:student|learner)(?: name)?$/i;
  const practiceLabel = /^(?:(?:select|choose) (?:a |an )?)?(?:skill|activity|practice|practice activity|activity pack)(?: name| title)?$/i;
  const assigned = /^(?:assigned|suggested)$/i;
  const normalizedLabel = value => clean(value).replace(/[\s:*]+$/g, '');
  function assignmentRows() {
    const matching = [];
    for (const table of document.querySelectorAll('table')) {
      if (!visible(table)) continue;
      const headers = [...(table.rows[0]?.cells || [])];
      if (!headers.length || headers.some(c => c.tagName !== 'TH' || !visible(c) || c.colSpan !== 1 || c.rowSpan !== 1)) continue;
      const names = headers.map(c => normalizedLabel(c.innerText));
      const index = re => names.filter(v => re.test(v)).length === 1 ? names.findIndex(v => re.test(v)) : -1;
      const student = index(learnerLabel), activity = index(practiceLabel), status = index(/^(?:assignment )?status$/i);
      if (Math.min(student, activity, status) < 0) continue;
      const rows = [];
      for (const tr of [...table.rows].slice(1)) {
        if (!visible(tr)) continue;
        const cells = [...tr.cells];
        if (cells.length === 1 && cells[0].colSpan === headers.length && /^(?:no assignments(?: yet)?|no assigned practice)\.?$/i.test(clean(cells[0].innerText))) continue;
        if (cells.length !== headers.length || cells.some(c => c.tagName !== 'TD' || !visible(c) || c.colSpan !== 1 || c.rowSpan !== 1)) return null;
        rows.push([student,activity,status].map(i => clean(cells[i].innerText)));
      }
      matching.push(rows);
    }
    return matching.length === 1 ? matching[0] : null;
  }
  function matches(rows, student, practice, verb) {
    const expected = verb.startsWith('Suggest') ? 'suggested' : 'assigned';
    return rows?.filter(([s,p,status]) => s === student && p === practice && status.toLowerCase() === expected).length;
  }
  if (command === 'readback') {
    const rows = assignmentRows();
    return {verified:input.baseline && performance.getEntriesByType('navigation')[0]?.type === 'navigate' &&
      document.referrer === input.referrer && matches(rows,input.student,input.practice,input.verb) === 1};
  }
  const key = '__luliaPracticeReview';
  function controls() {
    const candidates = [];
    let assignmentForms = 0;
    for (const form of document.forms) {
      if (form.method.toLowerCase() !== 'post' || !visible(form)) continue;
      const fields = [...form.elements].filter(e => !e.matches(':disabled'));
      const buttons = fields.filter(e => e.type === 'submit');
      const caption = e => clean(e.tagName === 'INPUT' ? e.value : e.innerText);
      if (buttons.some(b => visible(b) && /^(?:assign|suggest)\b/i.test(caption(b)))) assignmentForms++;
      const selects = fields.filter(e => e.tagName === 'SELECT');
      if (selects.length !== 2 || selects.some(e => e.multiple || !e.name || !visible(e))) continue;
      const label = e => normalizedLabel(e.getAttribute('aria-label') || [...e.labels].map(l => {
        const copy = l.cloneNode(true);
        copy.querySelectorAll('select,input,button').forEach(n => n.remove());
        return copy.textContent;
      }).join(' '));
      const student = selects.find(e => learnerLabel.test(label(e)));
      const practice = selects.find(e => practiceLabel.test(label(e)));
      if (!student || !practice || student.name === practice.name) continue;
      if (buttons.length !== 1 || !visible(buttons[0])) continue;
      const button = buttons[0];
      const buttonText = caption(button);
      if (!/^(?:assign|suggest)(?: (?:skill|activity|practice|activity pack))?$/i.test(buttonText)) continue;
      if (button.name && (!/^(?:action|operation|submit)$/i.test(button.name) ||
          !/^(?:assign|suggest)(?:[ _-](?:skill|activity|practice|activity pack))?$/i.test(button.value))) continue;
      const verb = /^suggest/i.test(buttonText) ? 'Suggest' : 'Assign';
      const url = new URL(form.action);
      if (fingerprint && !globalThis.__luliaSchoolSafety?.permitsURL(url.href)) continue;
      if (url.origin !== origin || url.username || url.password || url.search || url.hash ||
          !/(?:^|[/_-])(?:assign(?:ment)?s?|suggest(?:ion)?s?)(?:$|[/_.-])/i.test(url.pathname) ||
          /(?:delete|remove|grades?|bulk|batch|unassign|reset)/i.test(url.pathname)) continue;
      if ((form.target && form.target.toLowerCase() !== '_self') || document.querySelector('base[target]') ||
          ['formaction','formtarget','formmethod','formnovalidate','formenctype'].some(attr => button.hasAttribute(attr)) ||
          fields.some(e => ![student,practice,button].includes(e) &&
            !(e.type === 'hidden' && /^(?:csrf(?:middleware)?token|_?csrf(?:_token)?|authenticity_token|sesskey|__requestverificationtoken)$/i.test(e.name)))) continue;
      const signature = JSON.stringify([student.name,practice.name,button.name,button.value,buttonText,form.enctype]);
      candidates.push({form,student,practice,button,verb,url:url.href,signature});
    }
    return candidates.length === 1 && assignmentForms === 1 ? candidates[0] : null;
  }
  const found = controls();
  if (!found) return fail('Open a page with one supported assignment form for an individual student and skill or activity.');
  function options(select) {
    function offered(option) {
      if (!option.value || option.disabled || option.closest('optgroup[disabled],[hidden],[inert],[aria-hidden="true"]')) return false;
      for (let n = option; n && n !== select; n = n.parentElement) {
        const style = getComputedStyle(n);
        if (style.display === 'none' || style.visibility !== 'visible' || style.opacity === '0') return false;
      }
      return true;
    }
    const choices = [...select.options].filter(offered);
    if (!choices.length || choices.length > 500) return null;
    const values = choices.map(o => o.value), labels = choices.map(o => clean(o.label));
    const collective = /^(?:\*|all|any|everyone|everybody|entire|whole|group|class|section|team|cohort|multiple|selected students)(?:$|[\s:_-])/i;
    if (new Set(values).size !== values.length || new Set(labels.map(l => l.toLowerCase())).size !== labels.length ||
        labels.some(l => !l || l.length > 160 || /^(?:select|choose)\b/i.test(l)) ||
        (select === found.student && choices.some((o,i) => collective.test(labels[i]) || collective.test(o.value)))) return null;
    return choices.map((node,i) => ({node,value:values[i],label:labels[i]}));
  }
  if (command === 'inspect') {
    const students = options(found.student), activities = options(found.practice);
    if (!students || !activities) return fail('This form has ambiguous choices or an unsupported roster or catalog.');
    globalThis[key] = {...found,students,activities,nonce:input.nonce,href:location.href};
    const clear = () => { if (globalThis[key]?.nonce === input.nonce) delete globalThis[key]; };
    window.addEventListener('pagehide',clear,{once:true});
    setTimeout(clear,300000);
    return {students:students.map(o => o.label),activities:activities.map(o => o.label),verb:found.verb};
  }
  const state = globalThis[key];
  if (!state || state.nonce !== input.nonce || state.href !== location.href ||
      ['form','student','practice','button','url','verb','signature'].some(f => state[f] !== found[f])) return fail('The form changed. Prepare the practice again.');
  const student = state.students[input.studentIndex], activity = state.activities[input.activityIndex];
  function sameOptions(reviewed, select) {
    const live = options(select);
    return live?.length === reviewed.length && live.every((o,i) => o.node === reviewed[i].node && o.value === reviewed[i].value && o.label === reviewed[i].label);
  }
  if (!student || !activity || !sameOptions(state.students,found.student) || !sameOptions(state.activities,found.practice)) return fail('The student or activity choices changed. Review the form again.');
  const titleWords = new Set(activity.label.toLowerCase().split(/[^\p{L}\p{N}]+/u));
  const hasName = state.students.some(o => o.label.toLowerCase().split(/[^\p{L}\p{N}]+/u).some(word => word.length > 1 && titleWords.has(word)));
  const containsRosterId = state.students.some(o => titleWords.has(o.value.toLowerCase()) ||
    (o.value.length >= 4 && activity.label.toLowerCase().includes(o.value.toLowerCase())));
  if (hasName || containsRosterId || /@|\b(?:student|learner)\s*(?:id|name|number|#|:)|\b\d{3}-\d{2}-\d{4}\b/i.test(activity.label)) return fail('Choose a shared instructional activity with a title free of student details.');
  const before = assignmentRows();
  if (before?.some(([s,p,status]) => s === student.label && p === activity.label && assigned.test(status))) return fail('This student already has that practice.');
  if (command === 'review') return {student:student.label,practice:activity.label,verb:found.verb};
  if (command !== 'submit') return fail('Review the assignment first.');
  if (document.hidden) return {unsent:true};
  found.student.value = student.value;
  found.practice.value = activity.value;
  if (!found.form.checkValidity() || found.student.value !== student.value || found.practice.value !== activity.value) return fail('Complete the required practice form fields on the site.');
  if (fingerprint && !globalThis.__luliaSchoolSafety?.isCurrent(fingerprint)) return {unsent:true};
  if (fingerprint && !globalThis.__luliaSchoolSafety?.permitsURL(found.form.action)) return {unsent:true};
  delete globalThis[key];
  const referrer=location.href.split('#')[0];
  HTMLFormElement.prototype.requestSubmit.call(found.form, found.button);
  return {submitted:true,baseline:Array.isArray(before),referrer};
}
