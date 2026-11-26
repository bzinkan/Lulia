const wait = milliseconds => new Promise(resolve=>setTimeout(resolve,milliseconds));
const labelKey = label => String(label || '').trim().replace(/\s+/g,' ').toLowerCase();
const sameLabel = (a,b) => !!labelKey(a) && labelKey(a)===labelKey(b);

export function optioncPanel(el,windowId,getState) {
  const card=el('optioncGradeTask'), controls=el('optioncActions'), status=el('optioncStatus');
  const pauseButton=el('optioncPause');
  let job=null, bound='', restore=0, transferring=null;
  const storageKey='optionc.resume.'+windowId;
  const reviewedStatus=row=>row.action==='skip' ? 'skipped' : row.action==='unchanged' ? 'verified':'unresolved';
  const scope = state => JSON.stringify([state?.pair,state?.attachment?.id]);
  function message(text) {status.textContent=text; controls.replaceChildren();}
  function button(label,handler,primary=false) {
    const item=document.createElement('button'); item.type='button'; item.textContent=label;
    if (primary) item.className='primary';
    const owner=job;
    item.onclick=()=>{item.disabled=true; Promise.resolve(handler()).catch(error=>{if(job===owner) failed(error);});};
    controls.append(item); return item;
  }
  function list(lines) {
    const ul=document.createElement('ul');
    for (const text of lines) {const li=document.createElement('li'); li.textContent=text; ul.append(li);}
    controls.append(ul);
  }
  function choose(label,items,chosen='') {
    const control=document.createElement('select'), holder=document.createElement('label');
    holder.textContent=label; control.add(new Option('Choose…',''));
    items.forEach(item=>control.add(new Option(item,item))); control.value=chosen; holder.append(control); controls.append(holder);
    return control;
  }
  function active(task) {
    const s=getState();
    if (job!==task || task.cancelled || task.paused || !s?.pair || task.bound!==scope(s) || s.attachment?.provider!=='optionc')
      throw new Error('The OptionC task was paused. Review the current class and tab.');
    return s;
  }
  async function send(task,type,data={}) {
    const state=active(task);
    const result=await chrome.runtime.sendMessage({type,windowId,pair:state.pair,taskId:state.snapshot.taskId,
      operationId:task.id,attachmentId:state.attachment.id,assignmentId:task.source?.assignmentId || task.assignmentId || '',
      revision:task.source?.revision || '', section:task.section || '',term:task.term || '',nonce:task.preview?.nonce || '',...data});
    active(task);
    if (!result?.ok) throw new Error(result?.error || 'Reconnect Lulia to continue the OptionC task.');
    return result;
  }
  const page=(task,op,data)=>send(task,'optioncPage',{op,...data});
  function failed(error) {
    const task=job;
    if (!task || task.cancelled || task.paused) return;
    message(error.message || 'OptionC could not finish this task.');
    void page(task,'idle').catch(()=>{});
    button('Review again',()=>prepare(task),true);
  }
  function stopTask(task) {
    // Capture the bound port before the local UI cancels its awaited requests.
    // Both requests are issued synchronously up to their first await.
    task.paused=false;
    void page(task,'stop').catch(()=>{});
    void send(task,'optioncStop').catch(()=>{});
    task.cancelled=true;
  }
  function pauseTask(task) {
    if (!task || task.cancelled || task.paused) return;
    void page(task,'stop').catch(()=>{});
    task.paused=true; task.preview=null;
    pauseButton.textContent='Resume';
    message('Paused. Resume to check the grades already saved in OptionC.');
  }
  function finish(task,detail) {
    message(detail);
    el('optioncStop').hidden=true;
    pauseButton.hidden=true;
    button('View full results in Lulia',async()=>{
      const state=getState();
      if (!state || scope(state)!==task.bound) return;
      const reply=await chrome.runtime.sendMessage({type:'openTeachingResults',provider:'optionc',operationId:task.id,
        windowId,pair:state.pair,taskId:state.snapshot.taskId,attachmentId:state.attachment.id});
      if (!reply?.ok) status.textContent=reply?.error || 'Reconnect this class in Lulia.';
    });
    if(job===task) job=null;
  }
  function savePointer(task) {
    // Retain opaque IDs only. A reopened panel rebuilds the preview from both systems.
    return chrome.storage.session.set({[storageKey]:{id:task.id,bound:task.bound,assignmentId:task.source.assignmentId}});
  }
  async function prepare(task,assignmentId=task.source?.assignmentId || task.assignmentId || '') {
    active(task); task.preview=null;
    message('Finding approved grades in Lulia…');
    const answer=await send(task,'optioncSource',{command:task.command,assignmentId});
    if (answer.classChoices?.length) {
      const next=active(task), [origin,,teacher]=JSON.parse(next.pair);
      async function switchClass(candidate) {
        const choice=next.choices.find(c=>{
          const [home,,owner,classId]=JSON.parse(c.key);
          return home===origin && owner===teacher && classId===candidate.id;
        });
        if (!choice) throw new Error('Refresh your Lulia classes and select '+candidate.label+'.');
        message('Opening '+candidate.label+' to find its approved grades…');
        const paired=await chrome.runtime.sendMessage({type:'pair',windowId,key:choice.key,
          forClassTask:true,pair:next.pair,attachmentId:next.attachment.id,taskId:next.snapshot.taskId});
        if (!paired?.ok || paired.attachment?.provider!=='optionc') throw new Error('Reconnect the selected Lulia class.');
        // Pairing rotates the attachment ID to invalidate any former approval.
        // Resume only against the new binding acknowledged by the worker.
        transferring={command:task.command,operationId:task.id,origin,teacher,classId:candidate.id,
          attachmentId:paired.attachment.id,deadline:Date.now()+30000};
      }
      if (answer.classChoices.length===1) await switchClass(answer.classChoices[0]);
      else {
        message('Which class has the grades you want to enter?');
        answer.classChoices.forEach(c=>button(c.label,()=>switchClass(c)));
      }
      return;
    }
    if (!answer.source) {
      message(answer.assignments?.length ? 'Choose the Lulia assignment.' : 'No matching approved assignment was found in this class.');
      (answer.assignments || []).forEach(item=>button(item.title,()=>prepare(task,item.id)));
      return;
    }
    task.source=answer.source; task.writesEnabled=answer.writesEnabled===true;
    await savePointer(task);
    task.history=await send(task,'optioncHistory');
    if(task.history.outcome==='verified') {
      await chrome.storage.session.remove(storageKey);
      finish(task,'This batch was already verified in OptionC. Its receipt is saved in Lulia.');return;
    }
    await page(task,'resume');
    await navigate(task);
  }
  async function observe(task) {
    for (let n=0;;n++) {
      try { return await page(task,'observe'); }
      catch (error) {
        if (n>=15 || !/destination changed|finish loading|frame was removed|cannot access contents/i.test(error.message)) throw error;
        await wait(200);
      }
    }
  }
  async function navigate(task) {
    const seen=new Set();
    for (let step=0;step<12;step++) {
      message('Finding '+task.source.title+' in OptionC…');
      const current=await observe(task);
      const options=current.sectionOptions;
      const matchingSections=label=>options.filter(option=>sameLabel(option,label));
      const ambiguous='OptionC lists multiple sections with that name. Open the intended gradebook and review again.';
      if (task.section && matchingSections(task.section).length>1) throw new Error(ambiguous);
      if (!task.section) {
        const wanted=task.source.section || task.source.className;
        if (options.length) {
          const matches=matchingSections(wanted);
          if (matches.length===1) task.section=matches[0];
          else {
            message('Which OptionC section matches '+task.source.className+'?');
            const sel=choose('OptionC section',options);
            button('Use section',async()=>{
              if (!sel.value) throw new Error('Choose a section.');
              if (matchingSections(sel.value).length!==1) throw new Error(ambiguous);
              task.section=sel.value;await navigate(task);
            },true);
            await page(task,'idle'); return;
          }
        } else if (sameLabel(current.context.section,wanted)) task.section=current.context.section;
      }
      const inSection=sameLabel(current.context.section,task.section);
      if (inSection) task.section=current.context.section;
      if (!task.term && inSection) {
        if (current.context.term) {task.term=current.context.term; continue;}
        if (current.termOptions.length) {
          message('Choose the OptionC grading period.');
          const sel=choose('Grading period',current.termOptions);
          button('Use period',async()=>{if(!sel.value) throw new Error('Choose a grading period.');task.term=sel.value;await navigate(task);},true);
          await page(task,'idle');return;
        }
      }
      if (inSection && sameLabel(current.context.term,task.term)) {
        task.term=current.context.term;
        if (current.grid) {await review(task); return;}
        if (current.form) {await configure(task,current.form);return;}
      }
      const links=(current.navigationLinks || []).filter(link=>!seen.has(link.kind)).slice(0,12);
      const kinds=current.controls.filter(kind=>!seen.has(current.documentId+'/'+kind)).concat(links.map(link=>link.kind));
      if (!kinds.length) throw new Error('Lulia could not find another route to this assignment. Open the matching OptionC gradebook and choose Review again.');
      const objective=current.context.section!==task.section ? 'find_section' :
        !task.term || current.context.term!==task.term ? 'find_grading_period' : 'find_assignment';
      const choice=await send(task,'optioncNavigate',{controls:kinds,links,objective});
      if (!kinds.includes(choice.kind)) throw new Error('The OptionC navigation options changed.');
      seen.add(links.some(link=>link.kind===choice.kind) ? choice.kind : current.documentId+'/'+choice.kind);
      await page(task,'navigate',{kind:choice.kind,documentId:current.documentId});
      await wait(350);
    }
    throw new Error('Open the matching OptionC assignment and review again.');
  }
  async function configure(task,form) {
    message('Prepare a new OptionC assignment for '+task.source.title+' · '+task.section+' · '+task.term+'.');
    const category=choose('Category',form.categories,form.category);
    const extra=new Map();
    for(const field of form.extra) {
      if(field.type==='select') extra.set(field.name,choose(field.name,field.options,field.value));
      else {
        const label=document.createElement('label'),input=document.createElement('input');
        label.textContent=field.name;input.type='date';input.value=field.value || '';label.append(input);controls.append(label);extra.set(field.name,input);
      }
    }
    button('Review assignment and grades',()=>review(task,{category:category.value,
      extra:Object.fromEntries([...extra].map(([name,input])=>[name,input.value]))}),true);
    await page(task,'idle');
  }
  async function review(task,settings={}) {
    const pending=await page(task,'preview',settings); task.preview=pending;
    if (task.history?.destinationKey && task.history.destinationKey!==pending.destinationKey)
      throw new Error('The saved batch belongs to another destination. Open its original section, term and assignment.');
    const changes=pending.rows.filter(row=>['enter','replace'].includes(row.action));
    message(task.section+' · '+task.term+' · '+task.source.title+' · '+pending.points+' points');
    if (pending.create) list(['Create assignment in '+pending.create.category,...Object.entries(pending.create.extra).map(([key,val])=>key+' · '+val)]);
    const summary=document.createElement('p');
    const replaced=changes.filter(row=>row.action==='replace').length, skipped=pending.rows.filter(row=>row.action==='skip').length;
    summary.textContent=changes.length+' ready · '+replaced+' existing scores to replace · '+skipped+' skipped';
    controls.append(summary);
    const detail=document.createElement('details'), caption=document.createElement('summary'), rows=document.createElement('ul');
    caption.textContent='Review '+pending.rows.length+' scores';
    for(const row of pending.rows) {
      const item=document.createElement('li');
      item.textContent=row.name+' · '+({enter:'Blank → '+row.earned,replace:row.before+' → '+row.earned,
        skip:'Skip · '+row.reason,unchanged:'Already entered · '+row.earned})[row.action];
      rows.append(item);
    }
    detail.append(caption,rows);controls.append(detail);
    const prior=new Set((task.history?.rows || []).filter(row=>row.status==='verified').map(row=>row.studentId));
    const changed=changes.filter(row=>prior.has(row.studentId));
    if (changed.length) list(changed.map(row=>row.name+' has a different score from the previously verified entry. Approving will replace its current value.'));
    if (pending.create && task.history?.outcome) {
      list(['An earlier attempt may have created this assignment. Locate it in OptionC and review again before continuing.']);return;
    }
    if (!changes.length) {
      list(['No score changes to enter.']);
      if (!task.writesEnabled) return;
      button('Save comparison in Lulia',async()=>{
        const grant=await send(task,'optioncAuthorize');
        if(!grant.writesEnabled || grant.source?.revision!==task.source.revision) throw new Error('The approved scores changed. Review again.');
        const rows=new Map(pending.rows.map(row=>[row.studentId,reviewedStatus(row)]));
        await receipt(task,rows,[...rows.values()].includes('verified') ? 'verified':'partial');
        await page(task,'finish');await chrome.storage.session.remove(storageKey);finish(task,'Comparison saved in Lulia.');
      });return;
    }
    if (!task.writesEnabled) {list(['This account can preview grades. Live grade entry requires access to the OptionC teacher pilot.']);return;}
    button((pending.create ? 'Create assignment and enter ' : 'Approve and enter ')+changes.length+
      (changes.length===1?' grade':' grades'),()=>commit(task),true);
  }
  async function receipt(task,rows,outcome) {
    return send(task,'optioncReceipt',{rows:[...rows].map(([studentId,status])=>({studentId,status})),outcome,destinationKey:task.preview.destinationKey});
  }
  async function commit(task) {
    const plan=task.preview;
    message('Checking the approved scores before entry…');
    const grant=await send(task,'optioncAuthorize');
    if (grant.writesEnabled!==true || grant.source?.revision!==task.source.revision)
      throw new Error('The pilot or approved scores changed. Review again.');
    const statuses=new Map(plan.rows.map(row=>[row.studentId,reviewedStatus(row)]));
    try {
      // Record the pending operation before the first provider write. The same
      // operation is updated after each independent readback.
      await receipt(task,statuses,'uncertain');
      if (plan.create) {
        message('Creating the assignment in OptionC…');
        await page(task,'create'); await page(task,'reload');
      }
      const changes=plan.rows.filter(row=>['enter','replace'].includes(row.action));
      let verifiedChanges=0;
      for (const row of changes) {
        message('Entering score '+(verifiedChanges+1)+' of '+changes.length+' · '+verifiedChanges+' changes verified');
        // Checking the current source again catches a reopened paper or edited
        // mark while a long batch is in progress, without another teacher click.
        const fresh=await send(task,'optioncAuthorize');
        if(!fresh.writesEnabled || fresh.source?.revision!==task.source.revision)
          throw new Error('Approved grades changed. Review the remaining rows.');
        await page(task,'write',{studentId:row.studentId});
        const check=await page(task,'reload');
        if (!check.statuses.some(item=>item.studentId===row.studentId && item.verified)) throw new Error('OptionC has not verified the last saved score.');
        statuses.set(row.studentId,'verified'); verifiedChanges++; await receipt(task,statuses,'partial');
      }
      const verified=[...statuses.values()].filter(s=>s==='verified').length;
      await receipt(task,statuses,'verified');
      await page(task,'finish'); await chrome.storage.session.remove(storageKey);
      finish(task,'Saved in Lulia · '+verified+' verified in OptionC · '+(plan.rows.length-verified)+' skipped.');
    } catch (error) {
      await receipt(task,statuses,'uncertain').catch(()=>{});
      throw error;
    }
  }
  function begin(command,saved) {
    if (job && job.id!==saved?.id) stopTask(job);
    else if(job) job.cancelled=true;
    job={id:saved?.id || crypto.randomUUID(),assignmentId:saved?.assignmentId,section:saved?.section,term:saved?.term,bound,command};
    el('optioncStop').hidden=false;
    pauseButton.hidden=false;pauseButton.textContent='Pause';
    const task=job;
    void prepare(task).catch(error=>{if(job===task) failed(error);});
  }
  pauseButton.onclick=()=>{
    if(!job) return;
    if(job.paused) {
      if (getState()?.focus?.away) {message('Return to the attached OptionC tab, then resume.');return;}
      begin(job.command,{id:job.id,assignmentId:job.source?.assignmentId || job.assignmentId,section:job.section,term:job.term});
    } else pauseTask(job);
  };
  el('optioncStop').onclick=()=>{
    const task=job;
    if (task) {stopTask(task);job=null;}
    el('optioncStop').hidden=true;pauseButton.hidden=true;
    void chrome.storage.session.remove(storageKey);
    message('Stopped. Check any pending entry in OptionC before continuing.');
  };
  return {
    render(next) {
      const shown=next.attachment?.provider==='optionc' && !!next.pair && !next.pageSafety;
      card.hidden=!shown;
      const current=shown ? scope(next):'';
      if (transferring && (transferring.attachmentId!==next.attachment?.id || transferring.deadline<Date.now())) transferring=null;
      if (transferring && shown) {
        const [origin,,teacher,classId]=JSON.parse(next.pair);
        if (classId===transferring.classId && origin===transferring.origin && teacher===transferring.teacher) {
          const target=transferring; transferring=null; bound=current; ++restore;
          begin(target.command,{id:target.operationId}); return;
        }
      }
      if (current===bound) {if(next.focus?.away && job) pauseTask(job); return;}
      bound=current; const ticket=++restore;
      if (job) job.cancelled=true; job=null;
      el('optioncStop').hidden=true;pauseButton.hidden=true;
      message('Ask Lulia to enter approved assignment grades for this class.');
      if(shown) void chrome.storage.session.get(storageKey).then(result=>{
        if(restore!==ticket || job) return;
        const saved=result[storageKey];
        if(saved?.bound===bound) button('Review interrupted batch',()=>begin('',saved));
      });
    },
    start(command) {
      if(!bound || !command.trim()) return false;
      begin(command);return true;
    },
  };
}
