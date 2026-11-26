// The service worker rechecks this binding immediately before each external write.
// A visible side panel can outlive its original tab, class and browser window.
export async function assertWorkingTarget(api, {windowId, tabId, origin, attachmentId, pair}) {
  const key = 'browser.window.' + windowId;
  const [stored, tab, win] = await Promise.all([
    api.storage.session.get(key), api.tabs.get(tabId), api.windows.get(windowId),
  ]);
  const state = stored[key];
  if (!pair || !attachmentId || state?.pair !== pair || state.attached?.id !== attachmentId ||
      state.attached.tabId !== tabId) throw new Error('The tab or class changed. Review the task again.');
  if (tab.windowId !== windowId || !tab.active || !win.focused)
    throw new Error('Return to the attached tab to continue.');
  if (tab.status==='loading' || (tab.pendingUrl && tab.pendingUrl!==tab.url))
    throw Object.assign(new Error('The destination changed. Wait for it to finish loading.'),{code:'TARGET_LOADING'});
  if (!tab.url || new URL(tab.url).origin!==origin) throw new Error('The destination changed. Review the current page again.');
}

// Grouping is optional. Only undo the single-tab group we created if the teacher
// has left its membership and title alone. A tab badge works without permissions.
export async function updateTabMarker(api, windowId, formerId, currentId, groupEnabled) {
  if (Number.isInteger(formerId) && formerId !== currentId)
    await api.action.setBadgeText?.({tabId:formerId,text:''}).catch(()=>{});
  if (Number.isInteger(currentId))
    await api.action.setBadgeText?.({tabId:currentId,text:'ON'}).catch(()=>{});
  const key = 'browser.tabGroup.' + windowId;
  const old = (await api.storage.session.get(key))[key];
  if (old && (old.tabId !== currentId || !groupEnabled)) {
    await api.storage.session.remove(key);
    try {
      const tab = await api.tabs.get(old.tabId);
      if (tab.windowId === windowId && tab.groupId === old.groupId && !tab.pinned) {
        const group = await api.tabGroups.get(old.groupId);
        const members = await api.tabs.query({groupId:old.groupId});
        if (group.title === 'Lulia' && members.length === 1 && members[0].id === old.tabId)
          await api.tabs.ungroup(old.tabId);
      }
    } catch { /* The tab was closed or its group permission changed. */ }
  }
  if (!groupEnabled || !Number.isInteger(currentId) || !api.tabGroups ||
      (old?.tabId === currentId) || !await api.permissions.contains({permissions:['tabGroups']})) return;
  const tab = await api.tabs.get(currentId);
  if (tab.windowId !== windowId || tab.pinned || tab.groupId !== -1) return;
  const groupId = await api.tabs.group({tabIds:[currentId]});
  try {
    await api.tabGroups.update(groupId,{title:'Lulia',color:'cyan'});
    await api.storage.session.set({[key]:{tabId:currentId,groupId}});
  } catch (error) {
    if ((await api.tabs.get(currentId).catch(()=>null))?.groupId === groupId)
      await api.tabs.ungroup(currentId).catch(()=>{});
    throw error;
  }
}
