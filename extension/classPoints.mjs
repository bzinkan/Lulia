// These controls live entirely in Lulia. No script is injected into ClassDojo.
export function classPointsPanel(el, request) {
  let scope = '', version = 0, operationId, command, source;
  const box = el('dojoChecklist'), choices = el('dojoAssignments'), rows = el('dojoRows');
  const status = el('dojoStatus'), confirm = el('dojoConfirm');
  function clear() {
    source = null;
    choices.replaceChildren();
    choices.hidden = true;
    rows.replaceChildren();
    confirm.hidden = true;
  }
  function sync(next) {
    const key = next.pair && next.attachment?.provider === 'classdojo' && !next.pageSafety
      ? JSON.stringify([next.pair,next.attachment.id]) : '';
    if (key !== scope) {
      scope = key;
      version++;
      clear();
      status.textContent = '';
    }
    box.hidden = !key;
  }
  function renderRoster(data, awarded) {
    const previous = new Set(awarded);
    const approved = data.rows.filter(row=>row.approved);
    const held = data.rows.length-approved.length;
    rows.replaceChildren();
    for (const row of approved) {
      const label = document.createElement('label'), check = document.createElement('input');
      check.type='checkbox'; check.value=row.studentId; check.disabled=previous.has(row.studentId);
      check.checked=!check.disabled;
      label.className='check';
      label.append(check,document.createTextNode((row.name || 'Unnamed student') + (check.disabled ? ' · already confirmed' : '')));
      rows.append(label);
    }
    confirm.hidden = !approved.some(r=>!previous.has(r.studentId));
    confirm.disabled = false;
    const count = approved.filter(r=>!previous.has(r.studentId)).length;
    status.textContent = data.title + ' · ' + count + ' ready · ' + (approved.length-count) +
      ' already confirmed · ' + held + ' without an approved grade.';
  }
  async function load(assignmentId) {
    const ticket = ++version;
    clear();
    status.textContent = 'Finding approved grades in the selected class…';
    try {
      const reply=await request('dojoSource',{operationId,command,assignmentId});
      if (ticket !== version) return;
      source=reply.source;
      if (source) renderRoster(source,reply.awarded);
      else if (reply.assignments.length) {
        choices.hidden=false;
        choices.replaceChildren(new Option('Choose an assignment',''),...reply.assignments.map(a=>new Option(a.title,a.id)));
        status.textContent='Choose the graded assignment for these points.';
      } else status.textContent='This class has no assignments with approved grades yet.';
    } catch (e) { if (ticket===version) status.textContent=e.message; }
  }
  function start(text) {
    command=text; operationId=crypto.randomUUID();
    box.scrollIntoView({block:'nearest'});
    return load();
  }
  choices.onchange=()=>{ if (choices.value) void load(choices.value); };
  el('dojoStart').onclick=()=>start('Give a point for completed work');
  confirm.onclick=async()=>{
    if (!source || confirm.disabled) return;
    const studentIds=Array.from(rows.querySelectorAll('input:checked:not(:disabled)'),i=>i.value);
    if (!studentIds.length) { status.textContent='Select the students you awarded in ClassDojo.'; return; }
    const ticket=++version;
    confirm.disabled=true;
    try {
      const reply=await request('dojoConfirm',{operationId,assignmentId:source.assignmentId,revision:source.revision,studentIds});
      if (ticket!==version) return;
      renderRoster(source,reply.awarded);
      status.textContent='Teacher confirmed · '+source.title+'. '+status.textContent.slice(source.title.length+3);
      const open=document.createElement('button'),savedId=operationId;
      open.type='button';open.textContent='View full results in Lulia';
      open.onclick=()=>request('openTeachingResults',{provider:'classdojo',operationId:savedId}).catch(e=>{status.textContent=e.message;});
      rows.append(open);
    } catch (e) { if (ticket===version) { confirm.disabled=false; status.textContent=e.message; } }
  };
  return {sync,start,handles:text=>!!scope && /\b(?:points?|award|reward)\b/i.test(text)};
}
