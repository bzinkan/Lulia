'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { classroomHeading, classroomPending } from '@/lib/classroomAlerts.mjs';
import { usePathname } from 'next/navigation';
import { Loader2, Send, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import ItemCard, { Primary, Quiet } from './ItemCard';
import { problemText, useLulia } from './LuliaContext';
import { useClassContext } from '@/components/ClassContext';
import { LaterList, waitingLine } from './LuliaToday';
import BrowserTaskView from './BrowserTaskView';
import { useBrowserTask } from './BrowserTaskContext';

const OPEN_KEY = 'lulia.panel.open';
const DOCK_WIDTH = 340;
const DOCK_FROM = 1280;         // narrower than this, the panel opens over the page
const OPEN_FROM = 1440;         // wide enough to start open
const QUESTIONS = [
  'Who is missing from my last stack?',
  'Which class needs a sheet for tomorrow?',
];

function AskBox() {
  const pathname = usePathname() || '';
  const [messages, setMessages] = useState([]);
  const [text, setText] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const bottom = useRef(null);

  useEffect(() => {
    apiFetch('/api/v1/lulia/ask/history').then((d) => setMessages(d.messages || [])).catch(() => {});
  }, []);
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }); }, [messages, sending]);

  async function ask(question) {
    const message = question.trim();
    if (!message || sending) return;
    setText(''); setError(null); setSending(true);
    setMessages((m) => [...m, { role: 'user', content: message }]);
    try {
      const r = await apiFetch('/api/v1/lulia/ask', { method: 'POST', body: JSON.stringify({ message, page: pathname }) });
      setMessages((m) => [...m, { role: 'assistant', content: r.answer }]);
    } catch (e) {
      setError(problemText(e));
    }
    setSending(false);
  }

  async function clear() {
    setError(null);
    try {
      await apiFetch('/api/v1/lulia/ask/history', { method: 'DELETE' });
      setMessages([]);
    } catch (e) {
      setError(problemText(e));
    }
  }

  return (
    <div className="space-y-2 pt-4" style={{ borderTop: '1px solid var(--border)' }}>
      <div className="flex items-center justify-between">
        <label htmlFor="lulia-ask" className="text-[13.5px] font-extrabold" style={{ color: 'var(--text-dark)' }}>Ask about your classes</label>
        {messages.length > 0 && (
          <button type="button" onClick={clear} className="min-h-[32px] px-1 text-[12px] font-bold underline" style={{ color: 'var(--text-mid)' }}>Clear</button>
        )}
      </div>
      {messages.length === 0 && QUESTIONS.map((q) => (
        <button
          key={q}
          type="button"
          onClick={() => ask(q)}
          className="w-full min-h-[44px] px-3 py-1.5 rounded-xl text-left text-[13px] font-bold"
          style={{ border: '1px solid #38707B', background: 'var(--warm-card)', color: '#2D5B64' }}
        >
          {q}
        </button>
      ))}
      {messages.length > 0 && (
        <div className="space-y-2 max-h-[300px] overflow-y-auto pr-1" aria-live="polite">
          {messages.map((m, i) => (
            <p
              key={i}
              className={`text-[13.5px] rounded-xl px-3 py-2 whitespace-pre-wrap ${m.role === 'user' ? 'ml-6 font-semibold' : 'mr-3'}`}
              style={m.role === 'user' ? { background: 'var(--cream)', color: 'var(--text-dark)' } : { background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
            >
              {m.content}
            </p>
          ))}
          {sending && <Loader2 className="w-4 h-4 animate-spin" style={{ color: 'var(--coral)' }} />}
          <div ref={bottom} />
        </div>
      )}
      <form className="flex gap-1.5" onSubmit={(e) => { e.preventDefault(); ask(text); }}>
        <input
          id="lulia-ask"
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={800}
          placeholder="Type a question"
          className="flex-1 min-w-0 min-h-[44px] rounded-xl px-3 text-[13.5px] outline-none"
          style={{ border: '1px solid #B8A898', background: 'white', color: 'var(--text-dark)' }}
        />
        <Primary type="submit" aria-label="Ask" disabled={sending || !text.trim()} className="!px-3.5">
          {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
        </Primary>
      </form>
      {error && <p role="alert" className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>}
    </div>
  );
}

/** Lulia beside every page: the same list as the Dashboard, and the ask box. */
export default function LuliaPanel() {
  const pathname = usePathname() || '';
  const lulia = useLulia();
  const { activeClass } = useClassContext();
  const [open, setOpen] = useState(false);
  const browser = useBrowserTask();
  const [usingSite,setUsingSite] = useState(false);
  useEffect(() => {
    if (browser?.openRequest) { setOpen(true); setUsingSite(true); }
  },[browser?.openRequest]);
  useEffect(() => {
    if (pathname === '/dashboard/growth-reports' && browser?.state?.phase === 'review_class_growth') setOpen(false);
  },[pathname,browser?.state?.phase,browser?.state?.taskId]);
  const [wide, setWide] = useState(false);
  // Give a newly opened report the full screen, including on phones.
  const roomy = !pathname.startsWith('/create') && pathname !== '/dashboard/growth-reports';
  const onDashboard = pathname === '/dashboard';

  useEffect(() => {
    let saved = null;
    try { saved = window.localStorage.getItem(OPEN_KEY); } catch { /* storage unavailable */ }
    setOpen(roomy && (saved ? saved === '1' : window.innerWidth >= OPEN_FROM));
  }, [roomy]);

  useEffect(() => {
    const measure = () => setWide(window.innerWidth >= DOCK_FROM);
    measure();
    window.addEventListener('resize', measure);
    return () => window.removeEventListener('resize', measure);
  }, []);

  const docked = open && wide;
  const besideList = onDashboard && docked;
  useEffect(() => {
    document.documentElement.style.setProperty('--lulia-dock', docked ? `${DOCK_WIDTH}px` : '0px');
    return () => document.documentElement.style.setProperty('--lulia-dock', '0px');
  }, [docked]);

  const toggle = useCallback((next) => {
    setOpen(next);
    if (roomy) {
      try { window.localStorage.setItem(OPEN_KEY, next ? '1' : '0'); } catch { /* storage unavailable */ }
    }
  }, [roomy]);

  if (!lulia) return null;
  const items = lulia.today?.items || [];
  const pending = classroomPending(lulia.today?.classroom_alerts);
  const total = items.length + pending;

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => toggle(true)}
        aria-label={`Open Lulia. ${waitingLine(total)}.`}
        className="lulia-launch action-primary fixed right-0 bottom-24 z-40 flex items-center gap-1.5 pl-3 pr-2.5 min-h-[44px] rounded-l-xl text-[13px] font-extrabold shadow-lg"
      >
        <svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" className="shrink-0">
          <path fill="#fffaef" d="M7 2h10a6 6 0 0 1 6 6v5a6 6 0 0 1-6 6h-6l-5.5 3.3a.8.8 0 0 1-1.2-.7v-3.3A6 6 0 0 1 1 13V8a6 6 0 0 1 6-6Z" />
          <g transform="skewY(-9)">
            <rect x="6" y="11" width="3" height="6" rx=".6" fill="#dc9c2e" />
            <rect x="10.5" y="9" width="3" height="8" rx=".6" fill="#c46445" />
            <rect x="15" y="7" width="3" height="10" rx=".6" fill="#286157" />
          </g>
        </svg>
        Lulia
        {total > 0 && <span className="min-w-[20px] h-5 px-1 rounded-full flex items-center justify-center text-[11.5px]" style={{ background: 'white', color: '#8F3D2B' }}>{total}</span>}
      </button>
    );
  }

  return (
    <aside
      aria-label="Lulia"
      className="fixed right-0 top-0 h-full z-40 flex flex-col w-full sm:w-[340px]"
      style={{ background: 'var(--warm-bg)', borderLeft: '1px solid var(--border)', boxShadow: docked ? 'none' : '-12px 0 32px var(--shadow)' }}
    >
      <header className="flex items-center gap-2 px-4 py-3" style={{ borderBottom: '1px solid var(--border)', background: 'var(--warm-card)' }}>
        <div className="flex-1 min-w-0">
          <h2 className="font-serif text-[22px] leading-none" style={{ color: 'var(--text-dark)' }}>Lulia</h2>
          <p className="text-[12.5px] font-bold" style={{ color: 'var(--text-mid)' }}>{waitingLine(total)}</p>
        </div>
        <button type="button" aria-label="Close Lulia" onClick={() => toggle(false)} className="w-11 h-11 flex items-center justify-center rounded-xl" style={{ color: 'var(--text-mid)' }}>
          <X className="w-5 h-5" />
        </button>
      </header>
      <div className="flex-1 overflow-y-auto p-3.5 space-y-3">
        {lulia.failed && !lulia.today && (
          <div className="space-y-2">
            <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>Lulia could not read your classes just now.</p>
            <Quiet onClick={lulia.refresh}>Try again</Quiet>
          </div>
        )}
        {/* Beside the Dashboard's own list, a second copy would only be noise. Over it, on a phone, it is needed. */}
        {besideList && items.length > 0 && (
          <p className="text-[13.5px] font-semibold px-1" style={{ color: 'var(--text-mid)' }}>Your list is on this page.</p>
        )}
        {!besideList && items.map((item) => <ItemCard key={item.item_id} item={item} compact />)}
        {pending > 0 && (
          <Link href="/grades" onClick={() => { if (!docked) toggle(false); }}
            className="block px-1 text-sm font-bold underline text-[var(--coral-dark)]">
            {classroomHeading(lulia.today.classroom_alerts)}
          </Link>
        )}
        {lulia.today && total === 0 && (
          <p className="text-[13.5px] font-semibold px-1" style={{ color: 'var(--text-mid)' }}>You are caught up{activeClass ? ` in ${activeClass.name}` : ''}. Lulia will speak up when something changes.</p>
        )}
        {!besideList && <LaterList items={lulia.today?.later} />}
        {!usingSite && browser?.practiceData?.remember && browser.practiceData.insights?.length > 0 &&
          <section aria-label="Practice suggestion" className="space-y-1 rounded-xl bg-[var(--warm-card)] p-3 text-sm">
            <h3 className="font-bold">Practice in {browser.className}</h3>
            <p>{browser.practiceData.insights[0].text}</p>
          </section>}
        {browser && <div className="flex gap-2 flex-wrap" aria-label="Ask Lulia">
          <Quiet aria-pressed={!usingSite} onClick={() => setUsingSite(false)}>Class questions</Quiet>
          <Quiet aria-pressed={usingSite} onClick={() => setUsingSite(true)}>Work with a site</Quiet>
        </div>}
        {browser && usingSite ? <BrowserTaskView key={browser.scope} /> : <AskBox />}
        <p className="text-[12.5px] pb-2" style={{ color: 'var(--text-mid)' }}>
          Lulia reads your classes and suggests. Printing, filing and changing a grade always take your tap.
        </p>
      </div>
    </aside>
  );
}
