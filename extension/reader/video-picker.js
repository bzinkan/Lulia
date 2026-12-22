// Run on a toolbar click in the isolated world. Inspect player attributes in this
// document only. Never open a player, fetch media, or send the page URL.
export function videoDiscovery() {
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

  // The page is the video, whatever else is written on it.
  function videoPage() {
    return Boolean(youtube(address(originalUrl)) || knownVideoPage() || [...document.querySelectorAll('meta')].some(node =>
      node.getAttribute('property') === 'og:type' && /^video(?:\.|$)/i.test(node.getAttribute('content') || '')));
  }

  return { discover, videoPage, sensitive, restricted: restricted || complexly };
}
