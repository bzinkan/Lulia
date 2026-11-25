// Owned by one authenticated dashboard tab. The extension mirrors this instance.
const blank = () => ({
  taskId: crypto.randomUUID(), messages: [], phase: 'idle', status: '', request: '', proposal: null,
  fact: null, resource: null, material: null, dueDate: '', dueTime:'', requestedCourse:'', requireCourseChoice:false,
  saved: false, dismissed: false, staged: false, publishedUrl: '',
});

export function factSummary(fact) {
  const source = fact.source === 'ixl' ? 'IXL' : 'Quill';
  return source + (fact.method === 'csv' ? ' export' : ' teacher-entered totals') + ', ' + fact.dateFrom + ' to ' + fact.dateTo +
    ': ' + fact.numerator + ' of ' + fact.denominator + ' learners with a recorded score were below ' + fact.target + ' on ' + fact.skill + '.';
}

export function createBrowserTask({classId, api, search, stage, changed = () => {}, onOpen = () => {}, onSave, restore}) {
  const base = '/api/v1/lulia/browser-tasks/' + encodeURIComponent(classId);
  let current = blank();
  if (restore?.material?.thread_id) {
    current = {...current, material: restore.material, dueDate: restore.dueDate || '', dueTime: restore.dueTime || '',
      requireCourseChoice:restore.requireCourseChoice === true,
      phase: restore.classroom ? 'prepare_classroom' : 'done', status:'Resumed your material in Create.'};
  }
  let version = 0;
  let busy = false;
  let disposed = false;
  let operation = null;
  let remaining = [];
  let retryWork = null;
  const completed = new Set();
  let lastSource = null;
  let conversation = [];

  function update(values) {
    if (disposed) return;
    current = {...current,...values};
    changed(current);
  }
  function say(role, text) {
    if (text) update({messages:[...current.messages, {role,text}].slice(-30)});
  }
  function stop() {
    version++;
    busy = false;
    remaining = [];
    retryWork = null;
    operation = null;
    update({taskId:crypto.randomUUID(), phase:'stopped', status:'Stopped. Work already made remains in Create.', resource:null});
  }
  function fail(err) {
    const msg = err instanceof Error ? err.message : 'The task could not continue.';
    update({phase:'error',status:msg});
  }

  async function advance(token) {
    while (remaining.length && token === version) {
      const step = remaining[0];
      retryWork = advance;
      const proposal = current.proposal;
      const source = proposal.source || lastSource;
      const useResource = source === 'resource' || source === 'both';
      const useReport = source === 'report' || source === 'both';
      if (step === 'review_export') {
        update({phase:step, status:'Review the export or enter class totals in Lulia.'});
        return;
      }
      if (step === 'find_resource') {
        update({phase:step,status:'Choose the resource in the Chrome side panel and review the instructional text.'});
        const found = await search?.(proposal.query || proposal.topic);
        if (!found && token === version && current.phase === step) {
          update({status:'Click the Lulia toolbar icon on the teaching site, choose this class, and search or select a resource.'});
        }
        return;
      }
      if (step === 'make_material') {
        operation = operation || crypto.randomUUID();
        update({phase:'making',status:'Starting the material in Create…'});
        const material = await api(base + '/material', {operation_id:operation, topic:proposal.topic || current.fact?.skill || current.resource?.title,
          directions:proposal.directions || '', format:proposal.format, resource:useResource ? current.resource : null});
        if (token !== version) return;
        update({material, publishedUrl:'', dueDate:proposal.due_date || '', dueTime:proposal.due_time || ''});
        say('assistant',material.message);
        if (!material.assignment_id) {
          update({phase:'error',status:'Open the existing Create thread to check this material.'});
          return;
        }
        operation = null;
      } else if (step === 'stage_next_week') {
        const context = [useReport && current.fact && factSummary(current.fact),
          useResource && current.resource && 'Source: ' + current.resource.host + '.'].filter(Boolean).join(' ');
        // The topic and class evidence take precedence within Next Week's note limit.
        const summary = [proposal.topic, context].filter(Boolean).join(' ');
        const note = summary.length + (proposal.directions || '').length < 600
          ? [summary, proposal.directions].filter(Boolean).join(' ') : summary;
        if (!stage?.(note)) throw new Error('Next Week already has a pending suggestion. Review it and try again.');
        update({staged:true});
        say('assistant','The suggestion is ready to review in Next Week.');
      } else if (step === 'prepare_classroom') {
        if (!current.material?.assignment_id) throw new Error('Create an activity in this task before preparing a Classroom draft.');
        update({phase:step,dueDate:proposal.due_date || current.dueDate,dueTime:proposal.due_time || current.dueTime,
          status:'Review the assignment in Lulia before publishing to Classroom.'});
        return;
      }
      remaining.shift();
      completed.add(step);
    }
    if (version === token) update({phase:'done',status:'Task complete.'});
  }

  async function interpret(token, supplied) {
    retryWork = nextToken => interpret(nextToken, supplied);
    const proposal = await api(base + '/plan', {message:current.request, conversation, fact:current.fact,
      resource:current.resource, has_material:Boolean(current.material?.assignment_id), reviewed_for_request:supplied || null});
    if (version !== token) return;
    remaining = proposal.steps.filter(step => !completed.has(step));
    update({proposal, ...(proposal.requested_course ? {requestedCourse:proposal.requested_course, requireCourseChoice:true} : {})});
    say('assistant',proposal.reply);
    if (!proposal.steps.length) {
      update({phase:'idle',status:''});
      return;
    }
    await advance(token);
  }

  async function run(work) {
    const token = ++version;
    busy = true;
    try { await work(token); } catch (error) { if (token === version) fail(error); }
    finally { if (token === version) busy = false; }
  }
  async function command(text) {
    const message = String(text || '').trim().slice(0,800);
    if (!message || busy || disposed) return;
    onOpen();
    operation = null;
    remaining = [];
    completed.clear();
    conversation = current.messages.slice(-8).map(m => ({role:m.role, text:m.text.slice(0,800)}));
    update({taskId:crypto.randomUUID(), phase:'planning',status:'Planning the next step…',request:message,
      requestedCourse:'',requireCourseChoice:false});
    say('user',message);
    await run(token => interpret(token));
  }
  async function accept(kind, input) {
    if (disposed) return;
    const step = kind === 'fact' ? 'review_export' : 'find_resource';
    if (busy && current.phase !== step) {
      update({status:'Wait for this step or stop the task, then share the source again.'});
      return false;
    }
    const resume = current.phase === step;
    onOpen();
    lastSource = kind === 'fact' ? 'report' : 'resource';
    update({[kind]:input, ...(kind === 'fact' && (current.fact == null || factSummary(input) !== factSummary(current.fact))
      ? {saved:false, dismissed:false} : {})});
    say('assistant',kind === 'fact' ? factSummary(input) : 'Selected resource: ' + input.title + ' (' + input.host + ').');
    if (resume) {
      completed.add(step);
      update({phase:'planning',status:'Planning with the reviewed source…'});
      await run(token => interpret(token, step));
    } else {
      update({phase:'idle',status:'What would you like to do with this source?'});
    }
  }

  return {
    state:() => current, command, stop,
    dismiss() { update({dismissed:true}); },
    reset() { stop(); lastSource = null; update(blank()); },
    dispose() { disposed = true; version++; },
    evidence:fact => accept('fact',fact),
    resource:({title, excerpt, host}) => accept('resource',{title, excerpt, host, reviewed:true}),
    async retry() {
      if (busy || current.phase !== 'error') return;
      if (retryWork) await run(retryWork);
    },
    async save() {
      const fact = current.fact;
      if (!fact || current.saved) return;
      try {
        const result = await api('/api/v1/lulia/browser-coaching/' + classId, {fact,reviewed:true});
        if (current.fact === fact && !disposed) {
          update({saved:true,status:result.status === 'dismissed' ? 'Already dismissed in Today.' : 'Saved in Today.'});
          await onSave?.();
        }
      } catch (error) { update({status:error.message}); }
    },
    async published(url) {
      if (current.phase !== 'prepare_classroom') return;
      remaining.shift();
      completed.add('prepare_classroom');
      update({publishedUrl:url});
      say('assistant','Published to the reviewed Classroom course.');
      await run(advance);
    },
  };
}
