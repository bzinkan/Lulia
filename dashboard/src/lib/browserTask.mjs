import { createSiteWork } from './siteWork.mjs';

// Owned by one authenticated dashboard tab. The extension mirrors this instance.
const blank = () => ({
  taskId: crypto.randomUUID(), messages: [], phase: 'idle', status: '', request: '', proposal: null,
  fact: null, resource: null, material: null, dueDate: '', dueTime:'', requestedCourse:'', requireCourseChoice:false,
  saved: false, dismissed: false, staged: false, publishedUrl: '', practice:null, attachedProvider:null, growthReportId:null,
  siteResult:null, hasSiteAttachment:false, videoReview:null,
});

export function factSummary(fact) {
  const source = fact.source === 'ixl' ? 'IXL' : 'Quill';
  return source + (fact.method === 'csv' ? ' export' : ' teacher-entered totals') + ', ' + fact.dateFrom + ' to ' + fact.dateTo +
    ': ' + fact.numerator + ' of ' + fact.denominator + ' learners with a recorded score were below ' + fact.target + ' on ' + fact.skill + '.';
}

export function createBrowserTask({classId, api, search, stage, preparePractice, recordUse, openClassGrowth,
  siteBridge = () => null, pendingSiteResult, shareClassGrowth = true, changed = () => {}, onOpen = () => {}, onSave, restore, onOutcome}) {
  const base = '/api/v1/lulia/browser-tasks/' + encodeURIComponent(classId);
  let current = blank();
  if (restore?.material?.thread_id) {
    current = {...current, ...(restore.taskId && {taskId:restore.taskId}), material: restore.material, dueDate: restore.dueDate || '', dueTime: restore.dueTime || '',
      requireCourseChoice:restore.requireCourseChoice === true,
      phase: restore.classroom ? 'prepare_classroom' : 'done', status:'Resumed your material in Create.'};
  }
  let version = 0;
  let activeCommandId = restore?.classroom && restore?.taskId || null;
  let busy = false;
  let disposed = false;
  let operation = null;
  let videoReviewToken = null;
  let videoApproved = false;
  const skippedVideos = new Set();
  let remaining = [];
  let retryWork = null;
  const completed = new Set();
  const verifiedReceipts = new Set();
  let lastSource = null;
  let conversation = [];
  const site = createSiteWork({base,api,bridge:siteBridge,pending:pendingSiteResult,update,finished:async result => {
    if (disposed) return;
    completed.add('work_on_site');
    remaining = remaining.filter(step => step !== 'work_on_site');
    const usable = ['verified','complete'].includes(result.status);
    if (!usable) remaining = [];
    if (!remaining.length) reportOutcome(usable ? 'completed' : result.status);
    update({phase:'done',siteResult:result,status:'Site result saved in Lulia.'});
    say('assistant',[result.summary,result.recommendation].filter(Boolean).join(' '));
    if (remaining.length) await run(token => interpret(token,'work_on_site'));
  }});

  function update(values) {
    if (disposed) return;
    current = {...current,...values};
    changed(current);
  }
  function reportOutcome(outcome) {
    if (!activeCommandId || activeCommandId !== current.taskId) return;
    onOutcome?.(activeCommandId,outcome);
    if (outcome === 'completed' || outcome === 'stopped' || outcome === 'blocked') activeCommandId = null;
  }
  function say(role, text) {
    if (text) update({messages:[...current.messages, {role,text}].slice(-30)});
  }
  function stop() {
    if (current.phase === 'site_saving' || current.phase === 'site_save_error') return;
    if (['work_on_site','site_paused','site_attach'].includes(current.phase) && site.stop()) {
      remaining = []; return;
    }
    site.clear();
    reportOutcome('stopped');
    version++;
    busy = false;
    remaining = [];
    retryWork = null;
    operation = null;
    videoReviewToken = null;
    videoApproved = false;
    skippedVideos.clear();
    update({taskId:crypto.randomUUID(), phase:'stopped', status:'Stopped. Work already made remains in Create.', resource:null,videoReview:null});
  }
  function fail(err) {
    reportOutcome('failed');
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
      if (step === 'work_on_site') {
        await site.begin(current.taskId,current.request);
        return;
      }
      if (step === 'review_export') {
        update({phase:step, status:'Review the export or enter class totals in Lulia.'});
        return;
      }
      if (step === 'review_student_practice') {
        update({phase:step,status:'Review the evidence for one learner and choose a practice target.'});
        return;
      }
      if (step === 'review_class_growth') {
        update({phase:step,growthReportId:null,status:'Review the class Score Grid and optional MAP scores in Lulia.'});
        openClassGrowth?.(current.taskId);
        return;
      }
      if (step === 'practice_history') {
        update({phase:step,status:'Review saved practice and suggestions for this class.'});
        remaining.shift();
        completed.add(step);
        if (!remaining.length) { reportOutcome('completed'); return; }
        continue;
      }
      if (step === 'assign_site_practice') {
        update({phase:step,status:'Review the student and practice on the attached teaching site before confirming.'});
        const available = await preparePractice?.();
        if (!available && token === version && current.phase === step) {
          update({status:'Attach a permitted teaching site with a single-student practice form, then open the practice review in the side panel.'});
        }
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
      if (step === 'make_video_worksheet' || step === 'make_material') {
        const videoWorksheet = step === 'make_video_worksheet';
        operation = operation || crypto.randomUUID();
        update({phase:'making',...(videoWorksheet && {material:null,publishedUrl:''}),
          status:videoWorksheet ? 'Finding a video for this class and preparing its worksheet…' : 'Starting the material in Create…'});
        const material = await api(base + '/material', {operation_id:operation, directions:proposal.directions || '',
          ...(videoWorksheet ? {topic:proposal.topic, format:'worksheet', youtube_video:true,
            ...(skippedVideos.size && {excluded_video_ids:[...skippedVideos]}),
            ...(videoApproved && videoReviewToken && {video_review_token:videoReviewToken})}
            : {topic:proposal.topic || current.fact?.skill || current.resource?.title, format:proposal.format, resource:useResource ? current.resource : null})}, current.taskId);
        if (token !== version) return;
        if (videoWorksheet && material.video_review) {
          const {title,url,reason,grade_level,token:reviewToken} = material.video_review;
          if (!title || !reason || !grade_level || !reviewToken ||
              !/^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{11}$/.test(url)) throw new Error('The video review is unavailable. Start a new task.');
          videoApproved = false;
          videoReviewToken = reviewToken;
          update({phase:'review_video',status:'Preview the video and decide whether to use it for this class.',
            videoReview:{id:crypto.randomUUID(),title,url,reason,grade_level}});
          onOpen();
          return;
        }
        videoReviewToken = null;
        videoApproved = false;
        update({material, publishedUrl:'', dueDate:proposal.due_date || '', dueTime:proposal.due_time || ''});
        say('assistant',material.message);
        if (!material.assignment_id) {
          reportOutcome('failed');
          update({phase:'error',status:'Open the existing Create thread to check this material.'});
          return;
        }
        const provider = source === 'growth_report' && current.growthReportId ? 'ixl'
          : useReport ? current.fact?.source : source === 'practice' ? current.practice?.provider : null;
        if (provider && !videoWorksheet) recordUse?.(provider,'material_created',operation);
        operation = null;
      } else if (step === 'stage_next_week') {
        const context = [source === 'practice' && current.practice && 'Reviewed practice: ' + current.practice.skill + '.',
          useReport && current.fact && factSummary(current.fact),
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
    if (version === token) {
      update({phase:'done',status:'Task complete.'});
      reportOutcome('completed');
    }
  }

  async function interpret(token, supplied) {
    retryWork = nextToken => interpret(nextToken, supplied);
    const proposal = await api(base + '/plan', {message:current.request, conversation, fact:current.fact,
      resource:current.resource, has_material:Boolean(current.material?.assignment_id), reviewed_for_request:supplied || null,
      attached_provider:current.attachedProvider, reviewed_practice:current.practice?.skill || null,
      practice_outcome:current.practice?.status || null, growth_report_id:shareClassGrowth ? current.growthReportId : null,
      has_site_attachment:current.hasSiteAttachment,site_work_run_id:
        ['verified','complete'].includes(current.siteResult?.status) ? current.siteResult.run_id : null}, current.taskId);
    if (version !== token) return;
    remaining = proposal.steps.filter(step => !completed.has(step));
    update({proposal, ...(proposal.requested_course ? {requestedCourse:proposal.requested_course, requireCourseChoice:true} : {})});
    say('assistant',proposal.reply);
    if (!proposal.steps.length) {
      // The planning endpoint records whether this supplied an answer or requested clarification.
      activeCommandId = null;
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
  async function command(text, context = {}) {
    const message = String(text || '').trim().slice(0,800);
    if (!message || busy || disposed) return;
    if (['work_on_site','site_saving','site_save_error'].includes(current.phase)) return;
    if (!['error','practice_unconfirmed'].includes(current.phase)) reportOutcome('stopped');
    site.clear();
    onOpen();
    operation = null;
    videoReviewToken = null;
    videoApproved = false;
    skippedVideos.clear();
    remaining = [];
    completed.clear();
    verifiedReceipts.clear();
    conversation = current.messages.slice(-8).map(m => ({role:m.role, text:m.text.slice(0,800)}));
    const provider = ['ixl','quill','youtube'].includes(context?.provider) ? context.provider : null;
    update({taskId:crypto.randomUUID(), phase:'planning',status:'Planning the next step…',request:message,videoReview:null,
      requestedCourse:'',requireCourseChoice:false,attachedProvider:provider,hasSiteAttachment:context?.hasSiteAttachment === true,
      ...(context?.growthReportId && {growthReportId:context.growthReportId,fact:null,resource:null,practice:null,siteResult:null}),
      ...(context?.siteResult && {siteResult:context.siteResult,growthReportId:null,fact:null,resource:null,practice:null})});
    activeCommandId = current.taskId;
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
    update({[kind]:input, practice:null,growthReportId:null,siteResult:null, ...(kind === 'fact' && (current.fact == null || factSummary(input) !== factSummary(current.fact))
      ? {saved:false, dismissed:false} : {})});
    say('assistant',kind === 'fact' ? factSummary(input) : 'Selected resource: ' + input.title + ' (' + input.host + ').');
    if (kind === 'fact') recordUse?.(input.source,'report_reviewed',crypto.randomUUID());
    if (resume) {
      completed.add(step);
      update({phase:'planning',status:'Planning with the reviewed source…'});
      await run(token => interpret(token, step));
    } else {
      update({phase:'idle',status:'What would you like to do with this source?'});
    }
  }

  async function reviewedPractice(skill, status, provider, step, followup = false) {
    if (disposed || !skill || (busy && current.phase !== step)) return;
    const resume = current.phase === step;
    onOpen();
    update({practice:{skill,status,provider},fact:null,resource:null,growthReportId:null});
    lastSource = 'practice';
    say('assistant',followup ? 'Follow-up result saved in Lulia for ' + skill + '.' : status === 'verified' ? 'The site confirmed the assignment of ' + skill + '.'
      : status === 'teacher_reported' ? 'You confirmed applying practice for ' + skill + '.' : 'Practice plan saved in Lulia for ' + skill + '.');
    if (resume) {
      completed.add(step);
      // The teacher can see the saved result without a second model call.
      remaining = remaining.filter(s => s !== step);
      if (remaining.length) {
        update({phase:'planning',status:'Continuing with the reviewed practice…'});
        await run(token => interpret(token,step));
      } else {
        reportOutcome('completed');
        update({phase:status === 'verified' ? 'done' : 'practice_history',
          status:followup ? 'Open the saved plan below to see progress and next practice.' : status === 'verified' ? 'Practice assignment verified on the teaching site.'
            : 'The plan is ready in Lulia. Open it below to apply it in the teaching tool.'});
      }
    } else if (status === 'verified') {
      update({phase:'done',status:'Practice assignment verified on the teaching site.'});
    }
  }

  return {
    state:() => current, command, stop,
    dismiss() { update({dismissed:true}); },
    reset() { site.clear(); stop(); lastSource = null; update(blank()); },
    dispose() { site.clear(); disposed = true; videoReviewToken = null; version++; },
    async decideVideo(id, approved) {
      if (disposed || busy || current.phase !== 'review_video' || id !== current.videoReview?.id || !videoReviewToken) return;
      if (!approved) {
        skippedVideos.add(new URL(current.videoReview.url).searchParams.get('v'));
        videoReviewToken = null;
        videoApproved = false;
        retryWork = null;
        update({phase:'video_skipped',videoReview:null,status:'Video skipped.'});
        return;
      }
      videoApproved = true;
      update({videoReview:null});
      await run(advance);
    },
    async findAnotherVideo() {
      if (disposed || busy || current.phase !== 'video_skipped' || !skippedVideos.size) return;
      await run(advance);
    },
    sourceSafetyStop(packet) {
      if (disposed || !packet?.taskId || packet.taskId !== current.taskId) return;
      // A reviewed receipt already submitted for a previous page can finish saving independently.
      if (['site_saving','site_save_error'].includes(current.phase)) { remaining = []; return; }
      site.clear(false);
      reportOutcome(packet.uncertain ? 'uncertain' : 'blocked');
      activeCommandId = null;
      stop();
      update({status:packet.uncertain ? 'Lulia stopped. Check the teaching site for the outcome of the previous action.'
        : 'Lulia stopped using this page. Choose another teaching resource.'});
    },
    siteObservation:site.observe,siteOutcome:site.outcome,siteDisconnect:site.disconnected,retrySiteSave:site.retrySave,
    restoreSiteResult:site.restore,
    attachSite() { if (current.phase === 'site_attach') return site.begin(current.taskId,current.request); },
    evidence:fact => accept('fact',fact),
    resource:({title, excerpt, host}) => accept('resource',{title, excerpt, host, reviewed:true}),
    async classGrowthSaved(reportId, taskId) {
      if (disposed || !reportId || current.taskId !== taskId || current.phase !== 'review_class_growth') return;
      completed.add('review_class_growth');
      remaining = remaining.filter(s => s !== 'review_class_growth');
      lastSource = 'growth_report';
      update({growthReportId:reportId,fact:null,resource:null,practice:null,siteResult:null,phase:'done',status:'Class growth report saved in Lulia.'});
      if (!remaining.length) reportOutcome('completed');
      say('assistant','The reviewed class growth report is saved in Lulia.');
      if (remaining.length) {
        onOpen();
        if (!shareClassGrowth) {
          remaining = [];
          reportOutcome('blocked');
          update({status:'Report saved. Follow-up materials from class reports are unavailable in this class.'});
          return;
        }
        update({phase:'planning',status:'Continuing with your reviewed class report…'});
        await run(token => interpret(token,'review_class_growth'));
      }
    },
    studentPlan:(plan,followup) => reviewedPractice(plan.skill,plan.status,plan.provider,'review_student_practice',followup),
    async usePlan(plan) {
      if (busy || disposed || !['ixl','quill'].includes(plan?.provider) ||
          !['prepared','teacher_reported'].includes(plan.status) || !plan.skill) return;
      lastSource = 'practice';
      update({practice:{skill:plan.skill,provider:plan.provider,status:plan.status},fact:null,resource:null,growthReportId:null});
      await command('Make a follow-up practice activity on ' + plan.skill + ' using the reviewed ' +
        (plan.provider === 'ixl' ? 'IXL' : 'Quill') + ' plan.');
    },
    async siteResult(result) {
      if (disposed || result?.taskId !== current.taskId || !result.receiptId || !result.host ||
          verifiedReceipts.has(result.receiptId) ||
          !['assign_site_practice','practice_unconfirmed','idle','done'].includes(current.phase)) return;
      if (result.status === 'uncertain') {
        reportOutcome('uncertain');
        update({phase:'practice_unconfirmed',status:'The teaching site has not confirmed the assignment. Check the site before trying again.'});
        return;
      }
      if (result.status !== 'verified' || !result.practice) return;
      verifiedReceipts.add(result.receiptId);
      if (current.phase === 'practice_unconfirmed') update({phase:'assign_site_practice'});
      recordUse?.('site','practice_verified',result.receiptId,result.host);
      await reviewedPractice(result.practice,'verified',null,'assign_site_practice');
    },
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
