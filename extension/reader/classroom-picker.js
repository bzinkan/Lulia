// All modes share the same isolated UI. Only a trusted teacher click can start a handoff.
export function classroomPicker(assets, registry) {
  const originalUrl = location.href;
  const page = new URL(originalUrl);
  const { discover, sensitive, restricted } = videoDiscovery();
  globalThis.luliaCloseVideoPicker?.();
  globalThis.luliaCloseScoreTable?.();
  const manual = page.protocol === 'chrome-extension:';
  const vendor = /(^|\.)(ixl|optionc|hmhco)\.com$/i.test(page.hostname);
  const clips = vendor || manual ? [] : discover();
  // Only offer a saved highlight if the current page still permits reading. A
  // new selection is a change of source, even if the old range still exists.
  const scan = saved => detectContext(page, sensitive, restricted, clips, () => {
    const selection = document.getSelection?.();
    if (saved?.unchanged && (!selection?.rangeCount || selection.isCollapsed)) return { selection: saved };
    return readingSource();
  });
  const contexts = scan();
  if (!contexts.length) return 'no-video';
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
  function close(restoreFocus = true) {
    if (globalThis.luliaCloseVideoPicker !== close) return;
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
  const books = node('span', '', brand, 'books');
  books.setAttribute('aria-hidden', 'true');
  for (let i = 0; i < 3; i++) node('i', '', books);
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
  const more = button(bar, 'More tools', () => showTools(options.hidden), 'tool');
  graphic(more, '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="currentColor">' +
    '<circle cx="4" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="20" cy="12" r="1.7"/></svg>');
  const cancel = button(bar, 'Close', close, 'tool');
  icon(cancel, 'M6 6l12 12M18 6 6 18');
  const options = node('div', '', bar, 'options');
  options.id = 'reader-tools';
  options.hidden = true;
  more.setAttribute('aria-controls', options.id);
  more.setAttribute('aria-expanded', 'false');
  const toolButtons = [];
  function tool(label, id, run) {
    const el = button(options, label, () => {
      if (options.hidden) return;
      showTools(false);
      return run();
    });
    el.setAttribute('data-action', id);
    node('span', label, el);
    toolButtons.push(el);
    return el;
  }
  const labels = { article: 'Article', video: 'Video', selection: 'Highlighted text', lesson: 'Textbook lesson', pdf: 'Choose a PDF' };
  const switches = contexts.map(target => tool(labels[target.kind] || 'Current source', target.kind, () => {
    context = target;
    reset();
  }));
  if (!manual && !vendor && context.kind !== 'report') tool('Read a score table', 'scores', () => submit());
  if (context.ref) tool('Import HMH lessons', 'hmh', () => submit('hmh'));
  if (context.kind === 'gradebook') {
    tool(context.only === 'fill_grades' ? 'How to import grades' : 'How to fill grades', 'help', () => {
      error.textContent = context.only === 'fill_grades'
        ? 'Open your OptionC class gradebook to import grades.' : 'Open an OptionC assignment entry page to fill grades.';
    });
  }
  function showTools(open) {
    options.hidden = !open;
    more.setAttribute('aria-expanded', String(open));
    if (open) toolButtons.find(el => !el.hidden)?.focus();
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
  const actions = node('div', '', panel, 'actions');
  const error = node('p', '', panel);
  error.setAttribute('role', 'alert');
  const review = node('div', '', panel, 'review');
  let cards = [];
  function reset() {
    error.textContent = '';
    review.hidden = true;
    actions.hidden = false;
    actions.textContent = '';
    const entries = registry[context.kind].filter(([id]) => !context.only || id === context.only);
    cards = entries.map(([id, label, hint, image]) => {
      const el = button(actions, label, () => context.blocks.length ? preview(id, label) : submit(id));
      el.setAttribute('data-action', id);
      const art = assets.icons?.[image];
      if (art?.startsWith('data:')) {
        const img = node('img', '', el);
        img.alt = '';
        img.src = art;
      } else graphic(el, art);
      node('strong', label, el);
      const desc = node('span', hint, el);
      desc.id = id + '-hint';
      el.setAttribute('aria-describedby', desc.id);
      return el;
    });
    switches.forEach((button, i) => { button.hidden = contexts[i] === context; });
    more.hidden = !toolButtons.some(el => !el.hidden);
    if (select) select.hidden = context.kind !== 'video';
    render();
    (select && !select.hidden ? select : cards[0]).focus({ preventScroll: true });
  }

  function preview(id, label) {
    actions.hidden = true;
    review.textContent = '';
    review.hidden = false;
    node('strong', label + ' · Review text', review);
    node('p', 'Send only the checked text and source shown above. Leave out student information and use text you may share.', review);
    const list = node('div', '', review, 'passages');
    const inputs = context.blocks.map(block => {
      const line = node('label', '', list);
      const checkbox = node('input', '', line);
      checkbox.type = 'checkbox';
      checkbox.checked = true;
      node('span', block.id + '. ' + block.text, line);
      return checkbox;
    });
    const send = button(review, 'Review in Lulia', () => {
      const selected = context.blocks.filter((_, i) => inputs[i].checked);
      if (!selected.length) { error.textContent = 'Choose at least one passage.'; return; }
      return submit(id, selected);
    }, 'send');
    send.textContent = 'Review in Lulia';
    const back = button(review, 'Back', () => reset(), 'back');
    back.textContent = 'Back';
    inputs[0].focus();
  }

  function render() {
    const data = clips[index]?.data;
    if (select) select.disabled = pending;
    more.disabled = cancel.disabled = pending;
    for (const card of cards) card.disabled = pending || (context.kind === 'video' && !data);
    if (context.kind !== 'video') {
      name.textContent = name.title = context.title;
      name.className = name.textContent.length > 60 ? 'long' : '';
      source.textContent = pending ? 'Opening Lulia…' : context.hint || context.attribution
        + (context.blocks.length ? ' · ' + context.blocks.length + (context.blocks.length === 1 ? ' passage' : ' passages') : '');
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
    let message = { type: 'reader-video-scores' };
    const changed = () => { error.textContent = 'The page changed. Click Lulia Reader again.'; };
    if (location.href !== originalUrl) return changed();
    if (format && context.kind !== 'video') {
      const fresh = scan(context).find(c => c.kind === context.kind);
      if (!fresh || JSON.stringify(fresh) !== JSON.stringify(context)
          || (context.unchanged && !context.unchanged())) return changed();
      if (context.vendor || format === 'hmh') {
        message = { type: 'reader-vendor', action: format };
      } else if (context.kind === 'report') {
        message.action = format;
      } else {
        const { kind, title, attribution, ref } = context;
        message = { type: 'reader-source-select', selection: { kind, action: format, title, attribution, blocks,
          ...(ref ? { ref } : {}) } };
      }
    } else if (format) {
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
