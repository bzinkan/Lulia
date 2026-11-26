import { createSiteWork } from './siteWork.mjs';

// Owned by one authenticated dashboard tab. The extension mirrors this instance.
const watchLink = /^https:\/\/www\.youtube\.com\/watch\?v=[\w-]{11}$/;
const nativeId = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
const validVideo = video => typeof video?.title === 'string' && !!video.title.trim() && watchLink.test(video.url);
const blank = () => ({
  taskId: crypto.randomUUID(), messages: [], phase: 'idle', status: '', request: '', proposal: null,
  fact: null, resource: null, material: null, dueDate: '', dueTime:'', requestedCourse:'', requireCourseChoice:false,
  saved: false, dismissed: false, staged: false, publishedUrl: '', practice:null, attachedProvider:null, growthReportId:null,
  siteResult:null, hasSiteAttachment:false, videoReview:null, worksheetState:null, foundVideo:null, videoSlidesId:null, studentSlides:false,
});

export function panelSnapshot({taskId, messages, status, phase, material, materialTaskId, worksheetState, foundVideo, videoSlidesId}) {
  const working = ['planning','making','work_on_site','site_saving','worksheet_pending'].includes(phase);
  const snapshot = {taskId, messages, status, working, videoReviewPending:phase === 'review_video'};
  if (materialTaskId === taskId && material?.assignment_id && material.thread_id && material.video && phase !== 'worksheet_unavailable') {
    snapshot.worksheetThreadId = material.thread_id;
    if (worksheetState) snapshot.worksheetState = worksheetState;
    if (worksheetState === 'ready' && nativeId.test(material.assignment_id)) snapshot.worksheetAssignmentId = material.assignment_id;
    snapshot.worksheetVideo = {title:material.video.title, url:material.video.url};
  }
  if (foundVideo?.taskId === taskId) {
    snapshot.worksheetVideo = {title:foundVideo.video.title,url:foundVideo.video.url};
    if (foundVideo.fresh) snapshot.videoFound = true;
  }
  if (snapshot.worksheetVideo && nativeId.test(videoSlidesId)) snapshot.videoSlidesId = videoSlidesId;
  if (snapshot.worksheetVideo && phase === 'done' && !snapshot.videoSlidesId) snapshot.canCreateVideoSlides = true;
  return snapshot;
}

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
      materialTaskId:restore.materialTaskId || restore.taskId || current.taskId,
      requireCourseChoice:restore.requireCourseChoice === true,
      studentSlides:restore.studentSlides === true,
      phase: restore.classroom ? 'prepare_classroom' : 'done', status:'Resumed your material in Create.'};
    if (current.materialTaskId === current.taskId && current.material.video && current.material.assignment_id) {
      current.worksheetState = 'pending';
      if (!restore.classroom) {
        current.phase = 'worksheet_pending';
        current.status = 'Checking your saved worksheet…';
      }
    }
  }
  if (restore?.taskId && validVideo(restore.standaloneVideo)) {
    const slides = nativeId.test(restore.videoSlidesId) ? restore.videoSlidesId : null;
    current = {...current, taskId:restore.taskId, phase:'done', videoSlidesId:slides,
      status:slides ? 'Your teaching slides and questions are ready.' : 'Video ready to watch.',
      foundVideo:{taskId:restore.taskId,video:restore.standaloneVideo,fresh:false}};
  }
  let version = 0;
  let activeCommandId = (restore?.classroom || current.worksheetState === 'pending') ? restore?.taskId : null;
  let busy = false;
  let disposed = false;
  let operation = null;
  let videoReviewToken = null;
  let recheckVideoId = null;
  let approvedWatchId = null;
  let videoApproved = false;
  let referencedVideo = null;
  let verifiedEvidence = null;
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
    if (outcome === 'completed' && current.materialTaskId === current.taskId && current.worksheetState === 'pending') return;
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
    if (current.phase !== 'worksheet_pending' && current.phase !== 'worksheet_failed') reportOutcome('stopped');
    activeCommandId = null;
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
      if (['find_video','make_video_worksheet','make_video_slides','make_material'].includes(step)) {
        const videoSlides = step === 'make_video_slides';
        const videoWorksheet = step === 'make_video_worksheet';
        const finding = step === 'find_video';
        const needsVideo = finding || videoWorksheet || videoSlides;
        const videoId = recheckVideoId || proposal.video_id || (!finding && referencedVideo?.id);
        const useSelected = videoId && videoId === referencedVideo?.id && !skippedVideos.has(videoId);
        const language = proposal.video_language || (useSelected && referencedVideo.language);
        const evidence = useSelected && referencedVideo.token && (!proposal.video_language || proposal.video_language === referencedVideo.language)
          ? referencedVideo.token : null;
        operation = operation || crypto.randomUUID();
        let status = 'Starting the material in Create…';
        if (needsVideo) status = 'Finding a YouTube video and checking it for this class…';
        if (videoSlides) status = useSelected ? 'Creating teaching slides and questions from your video…' : 'Finding a video and creating teaching slides with questions…';
        update({phase:'making',...(videoWorksheet && {material:null,publishedUrl:''}),status});
        const endpoint = videoSlides ? '/video-slides' : finding ? '/video' : '/material';
        const body = {operation_id:operation,
          ...(!finding && {directions:proposal.directions || ''}),
          ...(needsVideo ? {topic:proposal.topic,
            ...(evidence && !finding && {video_source_token:evidence}),
            ...(videoWorksheet && {format:'worksheet',youtube_video:true}),
            ...(videoId && !skippedVideos.has(videoId) && {video_id:videoId}),
            ...(language && {video_language:language}),
            ...(skippedVideos.size && {excluded_video_ids:[...skippedVideos]}),
            ...(videoApproved && videoReviewToken && {video_review_token:videoReviewToken})}
            : {topic:proposal.topic || current.fact?.skill || current.resource?.title, format:proposal.format, resource:useResource ? current.resource : null})};
        let response;
        try {
          response = await api(base + endpoint,body,current.taskId);
        } catch (error) {
          if (token !== version) return;
          if (body.video_review_token && String(error?.message).startsWith('This video preview has expired')) {
            recheckVideoId = approvedWatchId;
            videoReviewToken = null;
            videoApproved = false;
            return advance(token);
          }
          if (!body.video_source_token || !String(error?.message).startsWith('This saved video has expired')) throw error;
          // Recheck the exact watch ID and grade when the short-lived evidence handoff expires.
          referencedVideo = {...referencedVideo,token:null};
          verifiedEvidence = null;
          return advance(token);
        }
        if (token !== version) return;
        const {video_source_token:sourceToken,...material} = response;
        if (needsVideo && material.video_review) {
          const {title,url,reason,grade_level,token:reviewToken} = material.video_review;
          if (!title || !reason || !grade_level || !reviewToken ||
              !watchLink.test(url)) throw new Error('The video review is unavailable. Start a new task.');
          videoApproved = false;
          videoReviewToken = reviewToken;
          approvedWatchId = new URL(url).searchParams.get('v');
          update({phase:'review_video',status:'Preview the video and decide whether to use it for this class.',
            videoReview:{id:crypto.randomUUID(),title,url,reason,grade_level}});
          onOpen();
          return;
        }
        videoReviewToken = null;
        recheckVideoId = null;
        approvedWatchId = null;
        videoApproved = false;
        if (needsVideo && !validVideo(material.video)) {
          throw new Error('Lulia could not verify a playable YouTube link for this class. Try again.');
        }
        const foundVideo = {taskId:current.taskId,video:material.video,fresh:true};
        if (videoSlides && !nativeId.test(material.assignment_id)) {
          throw new Error('Lulia could not confirm a saved presentation. Retry to check this task.');
        }
        if (needsVideo && (sourceToken || verifiedEvidence?.url !== material.video.url)) {
          verifiedEvidence = {url:material.video.url,token:sourceToken || null};
        }
        if (finding || videoSlides) {
          update({foundVideo,...(videoSlides && {videoSlidesId:material.assignment_id})});
          say('assistant',videoSlides ? 'I saved your teaching slides with questions in Lulia.' : 'I found ' + material.video.title + ' for this class.');
          operation = null;
          remaining.shift();
          completed.add(step);
          continue;
        }
        update({material, materialTaskId:current.taskId,...(videoWorksheet && {foundVideo}),worksheetState:videoWorksheet && material.assignment_id ? 'pending' : null, publishedUrl:'', dueDate:proposal.due_date || '', dueTime:proposal.due_time || ''});
        say('assistant',videoWorksheet ? 'I found ' + material.video.title + '. I’m preparing the worksheet from what it teaches.' : material.message);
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
        if (current.videoSlidesId && current.materialTaskId !== current.taskId) {
          remaining = [];
          update({phase:'done',status:'Your teaching slides are saved. Classroom publication here supports worksheets and exit tickets.'});
          reportOutcome('blocked');
          return;
        }
        if (!current.material?.assignment_id) throw new Error('Create an activity in this task before preparing a Classroom draft.');
        update({phase:step,dueDate:proposal.due_date || current.dueDate,dueTime:proposal.due_time || current.dueTime,
          status:'Review the assignment in Lulia before publishing to Classroom.'});
        return;
      }
      remaining.shift();
      completed.add(step);
    }
    if (version === token) {
      if (current.materialTaskId === current.taskId && current.worksheetState === 'pending') {
        update({phase:'worksheet_pending',status:'Video found. Preparing your worksheet…'});
        return;
      }
      update({phase:'done',status:current.videoSlidesId ? 'Your teaching slides and questions are ready.' :
        completed.size === 1 && completed.has('find_video') ? 'Video ready to watch.' : 'Task complete.'});
      reportOutcome('completed');
    }
  }

  async function interpret(token, supplied) {
    retryWork = nextToken => interpret(nextToken, supplied);
    // Resolve “that video” before planning, including after a dashboard reload.
    const reference = referencedVideo && !current.request.includes(referencedVideo.url) &&
      /\b(?:work\s?sheets?|slides?|presentations?|deck)\b/i.test(current.request)
      ? '\nSelected video: ' + referencedVideo.url : '';
    const message = current.request.length + reference.length <= 800 ? current.request + reference : current.request;
    const proposal = await api(base + '/plan', {message, conversation, fact:current.fact,
      resource:current.resource, has_material:Boolean(current.material?.assignment_id), reviewed_for_request:supplied || null,
      attached_provider:current.attachedProvider, reviewed_practice:current.practice?.skill || null,
      practice_outcome:current.practice?.status || null, growth_report_id:shareClassGrowth ? current.growthReportId : null,
      has_site_attachment:current.hasSiteAttachment,site_work_run_id:
        ['verified','complete'].includes(current.siteResult?.status) ? current.siteResult.run_id : null}, current.taskId);
    if (version !== token) return;
    remaining = proposal.steps.filter(step => !completed.has(step));
    update({proposal,studentSlides:proposal.student_slides === true, ...(proposal.requested_course ? {requestedCourse:proposal.requested_course, requireCourseChoice:true} : {})});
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
    if (!['error','practice_unconfirmed','worksheet_pending','worksheet_failed'].includes(current.phase)) reportOutcome('stopped');
    site.clear();
    onOpen();
    operation = null;
    videoReviewToken = null;
    videoApproved = false;
    skippedVideos.clear();
    recheckVideoId = null;
    approvedWatchId = null;
    remaining = [];
    completed.clear();
    verifiedReceipts.clear();
    conversation = current.messages.slice(-8).map(m => ({role:m.role, text:m.text.slice(0,800)}));
    const provider = ['ixl','quill','youtube'].includes(context?.provider) ? context.provider : null;
    const previous = current.foundVideo?.taskId === current.taskId ? current.foundVideo.video :
      (current.materialTaskId === current.taskId ? current.material?.video : null);
    const thisTab = /\b(?:this|current|open) (?:youtube )?video\b/i.test(message);
    const refersToVideo = thisTab || /\b(?:(?:that|same) (?:youtube )?video|(?:based on|from|for) it|(?:the )?video you (?:just )?(?:found|picked|recommended))\b/i.test(message);
    const requestsDifferentSource = /https?:\/\/|\b(?:another|different|other|instead|new video)\b/i.test(message);
    const attachedId = provider === 'youtube' && /^[\w-]{11}$/.test(context?.attachedVideoId || '') ? context.attachedVideoId : null;
    let selectedUrl = validVideo(previous) && message.includes(previous.url) ? previous.url : null;
    if (refersToVideo && !requestsDifferentSource) {
      if (attachedId && (thisTab || !validVideo(previous))) selectedUrl = 'https://www.youtube.com/watch?v=' + attachedId;
      else if (validVideo(previous)) selectedUrl = previous.url;
    }
    referencedVideo = selectedUrl ? {url:selectedUrl,id:new URL(selectedUrl).searchParams.get('v'),
      language:previous?.url === selectedUrl ? previous.language : null,
      token:verifiedEvidence?.url === selectedUrl ? verifiedEvidence.token : null} : null;
    update({taskId:crypto.randomUUID(), phase:'planning',status:'Planning the next step…',request:message,videoReview:null,worksheetState:null,foundVideo:null,videoSlidesId:null,studentSlides:false,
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
    worksheetProgress(taskId, assignmentId, result) {
      if (disposed || taskId !== current.taskId || taskId !== current.materialTaskId ||
          assignmentId !== current.material?.assignment_id || current.worksheetState !== 'pending') return;
      if (result?.status === 'failed') {
        remaining = [];
        retryWork = null;
        reportOutcome('failed');
        activeCommandId = null;
        update({worksheetState:'failed',phase:'worksheet_failed',
          status:'Lulia couldn’t finish this worksheet. You can retry with the same video.'});
      } else if (['complete','completed','ready'].includes(result?.status)) {
        if (['worksheet_pending','done'].includes(current.phase)) {
          update({worksheetState:'ready',phase:'done',status:current.studentSlides
            ? 'Your worksheet is ready. Open its Export menu to make student slides for Chromebooks.'
            : 'Your worksheet and answer key are ready.'});
          reportOutcome('completed');
        } else {
          // A later step, such as a Classroom review, still belongs to this command.
          update({worksheetState:'ready'});
        }
      } else if (result?.status === 'unavailable') {
        activeCommandId = null;
        remaining = [];
        update({phase:'worksheet_unavailable',worksheetState:null,
          status:'This worksheet is no longer available in this class. You can start a new task.'});
      } else if (current.phase === 'worksheet_pending') {
        const status = result?.status === 'generating'
          ? (result.stage_label || 'Preparing your worksheet') + '…'
          : 'Waiting for an update from Create. Your worksheet progress will refresh here.';
        if (current.status !== status) update({status});
      }
    },
    async createVideoSlides() {
      const snapshot = panelSnapshot(current);
      if (disposed || busy || !snapshot.canCreateVideoSlides) return;
      const {title,url} = snapshot.worksheetVideo;
      await command('Create teaching slides with questions for this exact YouTube video: ' + url + '\n' + title,{provider:'youtube'});
    },
    async retryWorksheet() {
      if (disposed || busy || current.phase !== 'worksheet_failed' || current.materialTaskId !== current.taskId) return;
      const url = current.material?.video?.url;
      if (!watchLink.test(url)) return;
      const directions = current.proposal?.directions || '';
      const language = current.proposal?.video_language || current.material.video.language;
      const instructions = [url, language && 'Use this video in ' + language + '.', directions].filter(Boolean).join('\n');
      await command('Make a new worksheet for this class using this exact YouTube video: ' + instructions,
        {provider:'youtube'});
    },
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
