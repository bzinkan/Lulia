// Run on a toolbar click in the isolated world. Inspect player attributes in this
// document only. Never open a player, fetch media, or send the page URL.
(() => {
  const originalUrl = location.href;
  const page = new URL(originalUrl);
  const domain = (host, site) => host === site || host.endsWith('.' + site);
  const on = site => domain(page.hostname, site);
  const publishers = [
    ['pbskids.org', 'PBS KIDS'], ['pbs.org', 'PBS'], ['pbslearningmedia.org', 'PBS LearningMedia'],
    ['nasa.gov', 'NASA'], ['nationalgeographic.org', 'National Geographic'],
    ['nationalgeographic.com', 'National Geographic'], ['natgeo.com', 'National Geographic'],
    ['thecrashcourse.com', 'Crash Course'], ['scishow.com', 'SciShow'], ['complexly.org', 'Complexly'],
    ['amoebasisters.com', 'Amoeba Sisters'], ['khanacademy.org', 'Khan Academy'],
    ['ed.ted.com', 'TED-Ed'], ['ted.com', 'TED'], ['vimeo.com', 'Vimeo'],
  ];
  const publisher = publishers.find(([site]) => on(site))?.[1];
  const restricted = ['Amoeba Sisters', 'Khan Academy', 'TED-Ed', 'TED'].includes(publisher);
  const complexly = ['Crash Course', 'SciShow', 'Complexly'].includes(publisher);
  const sensitive = page.username || page.password || page.port || !page.hostname.includes('.')
    || /\.(?:local|localhost|internal|lan|test|home|private|\d+)$/i.test(page.hostname)
    || /(?:^|\.)(?:google\.com|sharepoint\.com|office\.com|instructure\.com|schoology\.com|powerschool\.com|ixl\.com|hmhco\.com|optionc\.com|blackboard\.com|myclasslink\.com|brightspace\.com|clever\.com)$/.test(page.hostname)
    || /(?:^|[./_?&=#-])(?:classroom|gradebook|grades|students?|roster|private|scores?|dashboard|accounts?|admin|login|intranet|lms|token|auth)(?:[./_?&=#-]|$)/i.test(page.host + page.pathname + page.search + page.hash);

  function title(text) {
    const value = (text || '').replace(/[\p{Cc}\p{Cf}]/gu, ' ').replace(/\s+/g, ' ').trim();
    if (!/\p{L}/u.test(value) || /(?:@|[/\\]{2}|www\.|\b[\w-]+\.[a-z]{2,}\b|[<>]|(?:mailto|data|blob|javascript):)/i.test(value)) return '';
    if (/\b(?:password|passcode|token|auth|key|signature|cookie|session|student[_ -]?id)\s*[:=]|[?&][\w-]+=|(?:\d[ .()-]*){7,}/i.test(value)) return '';
    if (/^(?:youtube(?: video)?(?: player)?|vimeo(?: player)?|video(?: player)?|play(?: video)?)$/i.test(value)) return '';
    // The shared transfer validator counts UTF-16 units. Don't split an emoji.
    return value.slice(0, 180).replace(/[\uD800-\uDBFF]$/, '').trim();
  }

  function address(value) {
    if (!value) return null;
    try {
      const url = new URL(value, document.baseURI);
      return url.protocol === 'https:' && !url.username && !url.password && !url.port ? url : null;
    } catch {
      return null;
    }
  }

  function youtubeId(id) {
    return /^[\w-]{11}$/.test(id || '') && !['videoseries', 'live_stream'].includes(id) ? id : null;
  }

  function youtube(url) {
    if (!url) return null;
    const { hostname, pathname, searchParams } = url;
    const regular = /^(?:(?:www|m|music)\.)?youtube\.com$/.test(hostname);
    const embedded = /^(?:www\.)?youtube-nocookie\.com$/.test(hostname);
    let id;
    if (hostname === 'youtu.be') id = pathname.match(/^\/([^/]+)\/?$/)?.[1];
    else if (regular && pathname === '/watch' && searchParams.getAll('v').length === 1) id = searchParams.get('v');
    else if (regular || embedded) id = pathname.match(/^\/embed\/([^/]+)\/?$/)?.[1];
    if (regular && !id) id = pathname.match(/^\/(?:shorts|live)\/([^/]+)\/?$/)?.[1];
    return youtubeId(id);
  }

  // Lazy custom players may not create an iframe until playback.
  const playerSelector = 'video,iframe,lite-youtube,amp-youtube,youtube-player';
  function deferredId(node) {
    const key = { 'LITE-YOUTUBE': 'videoid', 'AMP-YOUTUBE': 'data-videoid', 'YOUTUBE-PLAYER': 'video-id' }[node.tagName];
    return key && youtubeId(node.getAttribute(key));
  }

  // A creator may declare a single video in structured metadata before a player loads.
  // Read only typed video fields. Never run scripts, follow links or infer a clip from a playlist.
  function structuredVideo() {
    let video;
    for (const node of [...document.querySelectorAll('script')].filter(n =>
      n.getAttribute('type') === 'application/ld+json').slice(0, 12)) {
      const raw = node.textContent;
      if (!raw || raw.length > 64000) continue;
      let data;
      try { data = JSON.parse(raw); } catch { continue; }
      const records = Array.isArray(data) ? data : Array.isArray(data?.['@graph']) ? data['@graph'] : [data];
      for (const item of records) {
        if (item?.['@type'] !== 'VideoObject') continue;
        if (video) return null;
        const url = address(typeof item.embedUrl === 'string' ? item.embedUrl : '');
        const name = typeof item.name === 'string' ? title(item.name) : '';
        video = { node, videoId: youtube(url), name, marker: url?.href || '' };
      }
    }
    return video;
  }

  function visible(node) {
    if (node.closest('aside,nav,footer,[role="navigation"],[hidden],[inert],[aria-hidden="true"],[data-ad],[data-ad-slot],'
      + '.related-videos,.recommended-videos,[aria-label="Recommendations" i],[aria-label="Related videos" i]')) return false;
    if (!node.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false;
    const rect = node.getBoundingClientRect();
    return rect.width > 1 && rect.height > 1;
  }

  function playerUrl(frame) {
    if (frame.getAttribute('srcdoc') !== null) return null;
    const source = frame.getAttribute('src')?.trim();
    if (source && source !== 'about:blank') return address(source);
    return address(frame.getAttribute('data-src') || frame.getAttribute('data-lazy-src')
      || frame.getAttribute('data-original') || frame.getAttribute('data-embed-url'));
  }

  function playerProvider(url) {
    if (!url) return null;
    if (url.hostname === 'player.vimeo.com' && /^\/video\/\d+\/?$/.test(url.pathname)) return 'Vimeo';
    if (['player.pbs.org', 'player.pbslearningmedia.org', 'player.pbs-kids.org'].includes(url.hostname)) return 'PBS';
    if (url.hostname === 'players.brightcove.net') return 'Brightcove';
    if (url.hostname === 'fast.wistia.net' && url.pathname.startsWith('/embed/iframe/')) return 'Wistia';
    return null;
  }

  function svsId(video) {
    if (page.hostname !== 'svs.gsfc.nasa.gov') return null;
    const id = page.pathname.match(/^\/([1-9]\d{3,5})\/?$/)?.[1];
    if (!id) return null;
    // SVS sometimes lists HTTP links. Only the product ID can leave the page.
    function officialVtt(source) {
      const url = address(source?.replace(/^http:\/\/svs\.gsfc\.nasa\.gov\//i, 'https://svs.gsfc.nasa.gov/'));
      return url?.hostname === page.hostname && /\.vtt$/i.test(url.pathname);
    }
    const caption = video?.tagName === 'VIDEO' && [...video.querySelectorAll('track')].some(track =>
      /^(captions|subtitles)$/i.test(track.getAttribute('kind') || '')
      && /^en(?:-|$)/i.test(track.getAttribute('srclang') || 'en') && officialVtt(track.getAttribute('src')));
    const linked = !caption && [...document.querySelectorAll('a')].some(link =>
      officialVtt(link.getAttribute('href')) && visible(link));
    return caption || linked ? id : null;
  }

  function knownVideoPage() {
    const path = page.pathname;
    if (on('khanacademy.org')) return /\/v\/[^/]+/.test(path);
    if (on('ted.com')) return /^\/(?:lessons|talks)\/[^/]+/.test(path);
    if (on('amoebasisters.com')) return /\/(?:our-)?videos?(?:[./]|$)/.test(path);
    if (on('vimeo.com')) return /^\/(?:video\/)?\d+\/?$/.test(path);
    if (publisher === 'PBS KIDS' || publisher === 'PBS') return /\/videos?\/[^/]+/.test(path);
    if (publisher === 'NASA' || publisher === 'National Geographic') return /\/videos?\/[^/]+/.test(path);
    return false;
  }

  function discover() {
    if (page.protocol !== 'https:' || !document.head) return [];
    const topic = { kind: 'topic', publisher: sensitive ? 'Private page' : publisher || 'Video',
      title: 'Your own topic' };
    const primary = youtube(address(originalUrl));
    const entries = [];
    const seen = new Set();
    function add(node, data, marker = '') {
      if (data.videoId && seen.has(data.videoId)) return;
      if (data.videoId) seen.add(data.videoId);
      entries.push({ node, data, marker });
    }
    const meta = [...document.head.querySelectorAll('meta')];
    const field = node => node.getAttribute('property') || node.getAttribute('name') || node.getAttribute('itemprop');
    const videoFields = meta.filter(node =>
      ['og:video', 'og:video:url', 'og:video:secure_url', 'twitter:player', 'embedUrl'].includes(field(node)));
    const declared = meta.some(node => field(node) === 'og:type'
      && /^video(?:\.(?:movie|episode|other))?$/i.test(node.getAttribute('content') || ''));
    // These pages never contribute a title, identifier or any page text.
    if (sensitive || restricted) {
      if (primary || knownVideoPage() || videoFields.length || declared || [...document.querySelectorAll(playerSelector)].some(node =>
        visible(node) && (node.tagName === 'VIDEO' || deferredId(node) || youtube(playerUrl(node)) || playerProvider(playerUrl(node))))) {
        add(document.documentElement, topic);
      }
      return entries;
    }

    // A direct video page identifies one item. Never enumerate other clips on YouTube.
    if (primary) {
      const name = title(document.title.replace(/\s*[-|]\s*YouTube\s*$/i, ''));
      add(document.documentElement, { kind: 'youtube', videoId: primary, publisher: 'YouTube', title: name || 'YouTube video' });
      return entries;
    }
    if (on('youtube.com') || on('youtube-nocookie.com') || on('youtu.be')) return [];

    const ogTitle = complexly ? '' : title(meta.find(node => field(node) === 'og:title')?.getAttribute('content'));
    const pageTitle = ogTitle || (publisher && !complexly ? title(document.title) : '');
    const players = [];
    for (const node of document.querySelectorAll(playerSelector)) {
      if (!visible(node)) continue;
      if (node.tagName === 'VIDEO') {
        // The current source stays local and is only used to detect a replaced clip.
        const sources = [...node.querySelectorAll('source')].map(source => source.getAttribute('src'));
        players.push({ node, marker: JSON.stringify([node.currentSrc, node.getAttribute('src'), sources]) });
      } else if (node.tagName !== 'IFRAME') {
        const videoId = deferredId(node);
        if (videoId) players.push({ node, videoId });
      } else {
        const url = playerUrl(node);
        const videoId = youtube(url);
        const provider = playerProvider(url);
        if (videoId || provider) players.push({ node, marker: url.href, videoId, provider });
      }
    }

    // Head metadata is a fallback for pages with a deferred player. An iframe
    // or native player always takes priority over stale or unrelated metadata.
    if (!players.length) {
      const ids = new Map();
      const videoMetadata = [];
      for (const node of complexly ? [] : videoFields) {
        const url = address(node.getAttribute('content'));
        if (!url) continue;
        videoMetadata.push(url.href);
        const videoId = youtube(url);
        if (videoId) ids.set(videoId, node);
      }
      const structured = !publisher && !videoMetadata.length && structuredVideo();
      if (structured && (structured.videoId || structured.name)) {
        players.push(structured);
      } else if (ids.size === 1) {
        const [videoId, node] = ids.entries().next().value;
        players.push({ node, videoId });
      } else if (videoMetadata.length || declared || (complexly && videoFields.length) || knownVideoPage()) {
        players.push({ node: document.documentElement, marker: JSON.stringify(videoMetadata) });
      }
    }

    const nasaId = players.length <= 1 && !players[0]?.videoId ? svsId(players[0]?.node) : null;
    if (nasaId && !players.length) players.push({ node: document.documentElement });
    for (const { node, marker, videoId, provider, name: declaredName } of players) {
      const name = complexly ? '' : declaredName || title(node.getAttribute('title')) || title(node.getAttribute('aria-label'))
        || (players.length === 1 ? pageTitle : '');
      const source = publisher || provider || 'Independent video';
      if (videoId) {
        add(node, { kind: 'youtube', videoId, publisher: publisher || 'YouTube', title: name || 'YouTube video' }, marker);
      } else if (nasaId) {
        add(node, { kind: 'nasa', nasaId, publisher: 'NASA', title: name || 'NASA visualization' }, marker);
      } else if (name || (!publisher && !node.getAttribute('title') && !node.getAttribute('aria-label'))) {
        add(node, { kind: 'lookup', title: name, publisher: source }, marker);
      } else {
        add(node, topic, marker);
      }
    }
    return entries;
  }

  globalThis.luliaCloseVideoPicker?.();
  const clips = discover();
  if (!clips.length) return 'no-video';
  globalThis.luliaCloseScoreTable?.();

  const previous = document.activeElement;
  const host = document.createElement('lulia-video-picker');
  const shadow = host.attachShadow({ mode: 'closed' });
  const assets = /* READER_ASSETS */ {};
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
  const scores = button(options, 'Read a score table', () => {
    if (options.hidden) return;
    showTools(false);
    return submit();
  });
  scores.setAttribute('data-action', 'scores');
  icon(scores, 'M3 3h18v18H3zM3 9h18M3 15h18M10 9v12');
  node('span', 'Read a score table', scores);

  function showTools(open) {
    options.hidden = !open;
    more.setAttribute('aria-expanded', String(open));
    if (open) scores.focus();
  }
  scores.addEventListener('focusout', event => {
    if (event.relatedTarget !== more) showTools(false);
  });
  more.addEventListener('focusout', event => {
    if (event.relatedTarget !== scores) showTools(false);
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
  function card(format, label, description) {
    const el = button(actions, label, () => submit(format));
    el.setAttribute('data-action', format);
    graphic(el, assets[format]);
    node('strong', label, el);
    const hint = node('span', description, el);
    hint.id = format + '-hint';
    el.setAttribute('aria-describedby', hint.id);
    return el;
  }
  const worksheet = card('worksheet', 'Worksheet', 'With answer key');
  const slides = card('slide_deck', 'Teaching slides', 'With questions');
  const error = node('p', '', panel);
  error.setAttribute('role', 'alert');

  function render() {
    const data = clips[index]?.data;
    if (select) select.disabled = pending;
    scores.disabled = more.disabled = cancel.disabled = pending;
    worksheet.disabled = slides.disabled = pending || !data;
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

  async function submit(format) {
    let message = { type: 'reader-video-scores' };
    if (location.href !== originalUrl) {
      error.textContent = 'The page changed. Click Lulia Reader again.';
      return;
    }
    if (format) {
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
      if (reply && !reply.error) return close(Boolean(format));
      error.textContent = reply?.error || 'Click Lulia Reader again to try again.';
    } catch {
      error.textContent = 'Click Lulia Reader again to try again.';
    }
    pending = false;
    render();
  }

  render();
  document.documentElement.append(host);
  (select || worksheet).focus({ preventScroll: true });
  return 'video-ready';
})();
