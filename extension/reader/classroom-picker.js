// All modes share the same isolated UI. Only a trusted teacher click can start a handoff.
export function classroomPicker(assets, registry) {
  const originalUrl = location.href;
  const page = new URL(originalUrl);
  const { discover, videoPage, sensitive, restricted } = videoDiscovery();
  globalThis.luliaCloseVideoPicker?.();
  globalThis.luliaCloseScoreTable?.();
  const manual = page.protocol === 'chrome-extension:';
  const vendor = /(^|\.)(ixl|optionc|hmhco)\.com$/i.test(page.hostname);
  const clips = vendor || manual ? [] : discover();
  const videoFirst = !vendor && !manual && (videoPage() || clips.some(clip => clip.data.kind === 'nasa'));
  // Only offer a saved highlight if the current page still permits reading. A
  // new selection is a change of source, even if the old range still exists.
  const scan = saved => detectContext(page, sensitive, restricted, clips, () => {
    const selection = document.getSelection?.();
    if (saved?.unchanged && (!selection?.rangeCount || selection.isCollapsed)) return { selection: saved };
    return readingSource();
  }, videoFirst);
  let contexts = scan();
  let context = contexts[0];
  const previous = document.activeElement;
  const host = document.createElement('lulia-video-picker');
  const shadow = host.attachShadow({ mode: 'closed' });
  const fonts = [];

  // Shadow styles cannot reliably register @font-face in Chrome. Register these
  // bundled bytes only for the life of this picker, under Reader-specific names.
  function font(family, encoded, weight) {
    if (!encoded) return;
    const bytes = Uint8Array.from(atob(encoded), ch => ch.charCodeAt(0));
    const face = new FontFace(family, bytes, { weight });
    document.fonts.add(face);
    fonts.push(face);
  }
  font('LuliaReaderSans', assets.sans, '100 1000');
  font('LuliaReaderSerif', assets.serif, '400');

  function node(tag, text, parent, className = '') {
    const element = document.createElement(tag);
    element.className = className;
    element.textContent = text;
    parent.append(element);
    return element;
  }
  node('style', assets.css, shadow);

  // Only use SVG packaged with the extension. Page titles always use textContent.
  function graphic(parent, markup, className = '') {
    if (!markup) return;
    const parsed = new DOMParser().parseFromString(markup, 'image/svg+xml');
    const svg = document.importNode(parsed.documentElement, true);
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('class', className);
    parent.append(svg);
  }
  function icon(parent, path) {
    graphic(parent, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" ' +
      'stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">' +
      '<path d="' + path + '"/></svg>');
  }
  let stopWatching;
  function close(restoreFocus = true) {
    if (globalThis.luliaCloseVideoPicker !== close) return;
    stopWatching?.();
    for (const face of fonts) document.fonts.delete(face);
    host.remove();
    delete globalThis.luliaCloseVideoPicker;
    if (restoreFocus && previous?.isConnected) previous.focus({ preventScroll: true });
  }
  globalThis.luliaCloseVideoPicker = close;

  const multiple = clips.length > 1;
  let index = multiple ? -1 : 0;
  let pending = false;
  let select;
  const panel = node('section', '', shadow, 'resting');
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-label', 'Lulia Reader');
  const header = node('header', '', panel);
  const bar = node('div', '', header, 'bar');
  const brand = node('div', '', bar, 'brand');
  graphic(brand, assets.logo, 'books');
  node('span', 'Lulia Reader', brand);

  function button(parent, label, action, className = '') {
    const el = node('button', '', parent, className);
    el.type = 'button';
    el.setAttribute('aria-label', label);
    if (className === 'tool') el.title = label;
    el.addEventListener('click', event => {
      if (event.isTrusted && !pending && !el.disabled && host.isConnected) return action();
    });
    return el;
  }
  const more = button(bar, 'Change source', () => showTools(options.hidden), 'tool change');
  more.textContent = 'Change source';
  const cancel = button(bar, 'Close', close, 'tool');
  icon(cancel, 'M6 6l12 12M18 6 6 18');
  const options = node('div', '', bar, 'options');
  options.id = 'reader-tools';
  options.hidden = true;
  more.setAttribute('aria-controls', options.id);
  more.setAttribute('aria-expanded', 'false');
  function tool(label, id, run) {
    const el = button(options, label, () => {
      if (options.hidden) return;
      showTools(false);
      return run();
    });
    el.setAttribute('data-action', id);
    node('span', label, el);
    return el;
  }
  function label(target) {
    if (target.kind === 'article') return target.blocks.length ? 'Article' : 'Paste a reading';
    if (target.kind === 'selection') return target.attribution ? 'Highlighted text' : 'Paste a passage';
    return { video: 'Video', lesson: 'Textbook lesson', pdf: 'Choose a PDF', start: 'All choices' }[target.kind] || 'Current source';
  }
  function use(target) {
    context = target;
    reset();
  }
  // Two or more sources found on this page stay in sight. Everything else is behind Change source.
  const found = contexts.filter(target => target.blocks.length || target.kind === 'video');
  const tabbed = found.length > 1 ? found : [];
  const others = contexts.filter(target => !tabbed.includes(target));
  const switches = contexts.length === 1 ? [] : others.map(target => tool(label(target), target.kind, () => use(target)));
  const tabs = node('div', '', header, 'tabs');
  tabs.hidden = !tabbed.length;
  tabs.setAttribute('role', 'group');
  tabs.setAttribute('aria-label', 'On this page');
  const tabButtons = tabbed.map(target => {
    const el = button(tabs, label(target), () => { if (context !== target) use(target); });
    el.textContent = label(target);
    el.setAttribute('data-action', target.kind);
    return el;
  });
  function showTools(open) {
    options.hidden = !open;
    more.setAttribute('aria-expanded', String(open));
    if (open) switches.find(el => !el.hidden)?.focus();
  }
  bar.addEventListener('focusout', event => {
    if (!bar.contains(event.relatedTarget)) showTools(false);
  });
  panel.addEventListener('focusout', () => { panel.className = ''; }, { once: true });
  panel.addEventListener('keydown', event => {
    panel.className = '';
    if (!event.isTrusted || event.key !== 'Escape' || pending) return;
    event.stopPropagation();
    if (options.hidden) close();
    else {
      showTools(false);
      more.focus();
    }
  });

  function displayTitle(data, i) {
    if (data.kind === 'topic') return 'Create from your notes';
    if (data.kind === 'nasa') {
      return data.title.replace(/^NASA (?:Scientific Visualization Studio|SVS)\s*\|\s*/i, '') || data.title;
    }
    return data.title || 'Video ' + (i + 1);
  }
  if (multiple) {
    select = node('select', '', header);
    select.setAttribute('aria-label', 'Video');
    node('option', 'Choose a video', select).value = '';
    const titleCounts = new Map();
    for (const { data } of clips) titleCounts.set(data.title, (titleCounts.get(data.title) || 0) + 1);
    clips.forEach(({ data }, i) => {
      const id = data.videoId && titleCounts.get(data.title) > 1
        ? ' (' + data.videoId + ')' : '';
      node('option', (i + 1) + '. ' + displayTitle(data, i) + id, select).value = String(i);
    });
    select.addEventListener('change', event => {
      if (!event.isTrusted || pending) return;
      index = select.value === '' ? -1 : Number(select.value);
      error.textContent = '';
      render();
    });
  }
  const details = node('article', '', header);
  details.setAttribute('aria-live', 'polite');
  graphic(details, assets.sky, 'sky');
  const name = node('h2', '', details);
  const source = node('small', '', details);
  const primary = node('div', '', panel, 'primary');
  const actions = node('div', '', panel, 'actions');
  const footer = node('div', '', panel, 'footer');
  const error = node('p', '', panel);
  error.setAttribute('role', 'alert');
  const review = node('div', '', panel, 'review');
  let cards = [];
  function link(root, label, href, newTab = false) {
    const a = node('a', label, root);
    a.href = href;
    if (newTab) a.target = '_blank';
    a.rel = 'noopener noreferrer';
    return a;
  }

  function watchGradebook() {
    if (!globalThis.MutationObserver || stopWatching) return;
    let debounce;
    function obsolete() {
      if (host.isConnected && location.href === originalUrl) return false;
      primary.textContent = 'The page changed. Click Reader again when the grades are visible.';
      stopWatching?.();
      return true;
    }
    const observer = new MutationObserver(() => {
      if (obsolete()) return;
      if (!debounce) debounce = setTimeout(check, 180);
    });
    function check() {
      debounce = undefined;
      if (obsolete()) return;
      const next = scan();
      if (next[0]?.only !== 'import_grades') return;
      stopWatching();
      contexts = next;
      context = next[0];
      reset(false);
    }
    const timeout = setTimeout(() => {
      stopWatching();
      error.textContent = 'Still waiting for grades. Once you see the scores, click Reader again.';
    }, 120000);
    stopWatching = () => {
      clearTimeout(timeout);
      clearTimeout(debounce);
      observer.disconnect();
      stopWatching = undefined;
    };
    observer.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['hidden','class','style'] });
  }

  function reset(focus = true) {
    error.textContent = '';
    review.hidden = true;
    actions.hidden = false;
    actions.textContent = '';
    primary.hidden = footer.hidden = false;
    primary.textContent = footer.textContent = '';
    let preferred;
    if (context.kind === 'guide') {
      node('p', context.help, primary);
      if (context.gradebook) preferred = link(primary, 'Open Gradebook', context.gradebook);
      if (context.file) preferred = link(primary, 'Import a file in Lulia', 'https://lulialessonlab.com/grades?view=gradebook', true);
      if (context.watch) watchGradebook();
    }
    if (context.kind === 'hmh' || context.ref) {
      const label = context.ref ? 'Save this lesson' : context.book ? 'Import page references' : 'Import lessons';
      preferred = button(primary, label, () => submit('hmh'));
      preferred.textContent = label;
      preferred.setAttribute('data-action', 'hmh');
      if (context.ref) node('div', 'Or make materials', primary);
    }
    if (context.only === 'fill_grades') {
      if (context.gradebook) link(footer, 'Open Gradebook to import into Lulia ↗', context.gradebook, true);
      else footer.textContent = 'To import into Lulia, open your class Gradebook.';
    } else if (context.only === 'import_grades') {
      footer.textContent = 'To fill grades in OptionC, open an assignment with “grade it”.';
    }
    const entries = (registry[context.kind] || []).filter(([id]) => !context.only || id === context.only);
    const starting = context.kind === 'start';
    actions.hidden = entries.length === 0 && !starting;
    actions.className = 'actions ' + context.kind;
    function dress(el, id, title, hint, image) {
      el.setAttribute('data-action', id);
      const art = assets.icons?.[image];
      if (art?.startsWith('data:')) {
        const img = node('img', '', el);
        img.alt = '';
        img.src = art;
      } else graphic(el, art);
      node('strong', title, el);
      const desc = node('span', hint, el);
      desc.id = id + '-hint';
      el.setAttribute('aria-describedby', desc.id);
      return el;
    }
    if (starting) {
      // A topic needs nothing from Reader, so this is a plain link to Create.
      const topic = link(actions, '', 'https://lulialessonlab.com/create', true);
      topic.className = 'card';
      topic.addEventListener('click', event => { if (event.isTrusted) setTimeout(close); });
      dress(topic, 'topic', 'Type a topic', 'Lulia writes it for you', 'lightbulb.png');
      const pick = (kind, title, hint, image) =>
        dress(button(actions, title, () => use(contexts.find(target => target.kind === kind)), 'card'), 'use-' + kind, title, hint, image);
      cards = [pick('article', 'Paste a reading', 'Text you may use', 'book.png'),
        pick('pdf', 'Choose a PDF', 'From this computer', 'document.png'),
        pick('lesson', 'Textbook lesson', 'Enter its details', 'planner.png')];
      preferred = topic;
    } else cards = entries.map(([id, title, hint, image]) => {
      if (id === 'import_grades') {
        title = 'Review in Lulia';
        hint = 'Check the class and assignments before importing';
      }
      if (id === 'fill_grades') hint = 'Paste scores from Lulia and review changes';
      return dress(button(actions, title, () => context.blocks.length ? preview(id, title) : submit(id), 'card'), id, title, hint, image);
    });
    switches.forEach((button, i) => { button.hidden = others[i] === context; });
    tabButtons.forEach((button, i) => { button.setAttribute('aria-pressed', String(tabbed[i] === context)); });
    // The start panel already shows every choice.
    source.className = starting ? 'why' : '';
    more.hidden = starting || !switches.some(el => !el.hidden);
    if (select) select.hidden = context.kind !== 'video';
    render();
    if (focus) (preferred || (select && !select.hidden ? select : cards[0]) || cancel).focus({ preventScroll: true });
  }

  // One handoff holds 20,000 characters in up to 200 paragraphs.
  const size = blocks => blocks.reduce((total, block) => total + block.text.length, 0);
  const fits = blocks => size(blocks) <= 20000 && blocks.length <= 200;
  const plural = (n, word) => n + ' ' + word + (n === 1 ? '' : 's');

  // Paragraphs under the page's own headings, in order.
  function sections(blocks) {
    const groups = [];
    for (const block of blocks) {
      const title = block.section || '';
      if (!groups.length || groups.at(-1).title !== title) groups.push({ title, blocks: [] });
      groups.at(-1).blocks.push(block);
    }
    return groups;
  }

  // Whole sections from the top. If the first is already too long, its first paragraphs.
  function opening(groups) {
    let taken = [];
    for (const group of groups) {
      if (fits(taken.concat(group.blocks))) { taken = taken.concat(group.blocks); continue; }
      for (const block of taken.length ? [] : group.blocks) {
        if (!fits(taken.concat(block))) break;
        taken.push(block);
      }
      break;
    }
    return taken;
  }

  function preview(id, title) {
    actions.hidden = true;
    primary.hidden = footer.hidden = true;
    review.textContent = '';
    review.hidden = false;
    const { blocks, left, cut } = context;
    const groups = sections(blocks);
    const whole = fits(blocks);
    const ticked = whole ? blocks : opening(groups);
    node('strong', title + ' · Review text', review);
    node('p', 'Send only the checked text and source shown above. Leave out student information and use text you may share.', review);
    if (!whole) {
      const full = groups.filter(group => group.blocks.every(block => ticked.includes(block))).length;
      node('p', 'This reading is long. The first ' + (full && groups.length > 1
        ? (full === 1 ? 'section is' : full + ' of ' + groups.length + ' sections are') : plural(ticked.length, 'paragraph') + (ticked.length === 1 ? ' is' : ' are'))
        + ' checked. Choose the part you want.', review);
    }
    if (left) node('p', plural(left, 'paragraph') + ' with a web address, an email or private-looking words ' + (left === 1 ? 'was' : 'were') + ' left out.', review);
    if (cut) node('p', 'The end of this very long page is not listed. Highlight it on the page to use it.', review);
    const list = node('div', '', review, 'passages');
    const boxes = new Map();
    const heads = [];
    function check(parent, text, checked, className = '') {
      const line = node('label', '', parent, className);
      const checkbox = node('input', '', line);
      checkbox.type = 'checkbox';
      checkbox.checked = checked;
      node('span', text, line);
      return checkbox;
    }
    for (const group of groups) {
      let parent = list;
      if (groups.length > 1) {
        const head = check(list, (group.title || 'Beginning') + ' · ' + plural(group.blocks.length, 'paragraph'), false, 'section');
        head.addEventListener('change', () => {
          for (const block of group.blocks) boxes.get(block).checked = head.checked;
          count();
        });
        heads.push([head, group]);
        // A long reading is chosen by its headings, with the words one click away.
        if (!whole) {
          parent = node('details', '', list);
          node('summary', 'Show the text', parent);
        }
      }
      for (const block of group.blocks) {
        const checkbox = check(parent, block.id + '. ' + block.text, ticked.includes(block));
        checkbox.addEventListener('change', count);
        boxes.set(block, checkbox);
      }
    }
    const chosen = () => blocks.filter(block => boxes.get(block).checked);
    const total = node('p', '', review, 'total');
    total.setAttribute('role', 'status');
    function count() {
      for (const [head, group] of heads) {
        const on = group.blocks.filter(block => boxes.get(block).checked).length;
        head.checked = on === group.blocks.length;
        head.indeterminate = on > 0 && !head.checked;
      }
      error.textContent = '';
      total.textContent = whole ? '' : size(chosen()).toLocaleString('en-US') + ' of 20,000 characters checked';
    }
    count();
    const send = button(review, 'Review in Lulia', () => {
      const selected = chosen();
      if (!selected.length) { error.textContent = 'Choose at least one passage.'; return; }
      if (!fits(selected)) { error.textContent = 'That is more than Lulia can use at once. Uncheck a part of it.'; return; }
      return submit(id, selected.map(block => ({ id: block.id, text: block.text })));
    }, 'send');
    send.textContent = 'Review in Lulia';
    const back = button(review, 'Back', () => reset(), 'back');
    back.textContent = 'Back';
    (heads[0]?.[0] || boxes.get(blocks[0])).focus();
  }

  function render() {
    const data = clips[index]?.data;
    if (select) select.disabled = pending;
    more.disabled = cancel.disabled = pending;
    for (const tab of tabButtons) tab.disabled = pending;
    if (primary.firstElementChild?.tagName === 'BUTTON') primary.firstElementChild.disabled = pending;
    for (const card of cards) card.disabled = pending || (context.kind === 'video' && !data);
    if (context.kind !== 'video') {
      name.textContent = name.title = context.title;
      name.className = name.textContent.length > 60 ? 'long' : '';
      source.textContent = pending ? (context.only === 'fill_grades' ? 'Opening grade review…' : context.kind === 'report' && !context.vendor ? 'Checking scores…' : 'Opening Lulia…') : context.hint || context.attribution
        + (context.blocks.length ? ' · ' + plural(context.blocks.length, context.kind === 'article' ? 'paragraph' : 'passage') : '');
      return;
    }
    name.textContent = data ? displayTitle(data, index) : clips.length + ' videos on this page';
    name.title = name.textContent;
    name.className = name.textContent.length > 60 ? 'long' : '';
    source.textContent = '';
    if (pending) source.textContent = 'Opening Lulia…';
    else if (!data) source.textContent = 'Select a video to continue.';
    else if (data.kind === 'topic') source.textContent = sensitive
      ? 'This page stays private. Only your own notes will be used.'
      : 'Use your own topic in Lulia. This video won’t be analyzed.';
    else if (data.kind === 'lookup') source.textContent = data.title
      ? data.publisher + ' · Find a public match on YouTube'
      : 'Enter the title in Create to find a public YouTube match.';
    else if (data.kind === 'nasa') {
      icon(source, 'M5 4h14q3 0 3 3v10q0 3-3 3H5q-3 0-3-3V7q0-3 3-3z M10.5 10q0-1-1-1H8q-1.5 0-1.5 1.5v3Q6.5 15 8 15h1.5q1 0 1-1m7-4q0-1-1-1H15q-1.5 0-1.5 1.5v3Q13.5 15 15 15h1.5q1 0 1-1');
      node('span', 'NASA captions', source);
    } else {
      icon(source, 'M5 4h14q3 0 3 3v10q0 3-3 3H5q-3 0-3-3V7q0-3 3-3z M10 9l5 3-5 3z');
      const origin = data.publisher === 'YouTube' ? 'YouTube' : data.publisher + ' on YouTube';
      node('span', origin + (data.title === 'YouTube video' ? ' · ' + data.videoId : ''), source);
    }
  }

  async function submit(format, blocks = []) {
    let message;
    const changed = () => { error.textContent = 'The page changed. Click Lulia Reader again.'; };
    if (location.href !== originalUrl) return changed();
    if (context.kind !== 'video') {
      const fresh = scan(context).find(c => c.kind === context.kind);
      if (!fresh || JSON.stringify(fresh) !== JSON.stringify(context)
          || (context.unchanged && !context.unchanged())) return changed();
      if (context.vendor || format === 'hmh') {
        message = { type: 'reader-vendor', action: format };
      } else if (context.kind === 'report') {
        message = { type: 'reader-video-scores', action: format };
      } else {
        const { kind, title, attribution, ref } = context;
        message = { type: 'reader-source-select', selection: { kind, action: format, title, attribution, blocks,
          ...(ref ? { ref } : {}) } };
      }
    } else {
      // The same URL and player can now be inside a grade report or a login.
      if (!scan().some(c => c.kind === 'video')) return changed();
      const chosen = clips[index];
      if (!chosen || (select && select.value !== String(index))) return;
      const current = discover()[index];
      if (!current || current.node !== chosen.node || current.marker !== chosen.marker
        || JSON.stringify(current.data) !== JSON.stringify(chosen.data)) {
        error.textContent = 'The video changed. Click Lulia Reader again.';
        return;
      }
      message = { type: 'reader-video-select', selection: { ...chosen.data, format } };
    }
    pending = true;
    error.textContent = '';
    render();
    try {
      const reply = await chrome.runtime.sendMessage(message);
      if (reply && !reply.error) return close(message.type !== 'reader-video-scores');
      error.textContent = reply?.error || 'Click Lulia Reader again to try again.';
    } catch {
      error.textContent = 'Click Lulia Reader again to try again.';
    }
    pending = false;
    render();
  }

  document.documentElement.append(host);
  reset();
  return 'video-ready';
}
