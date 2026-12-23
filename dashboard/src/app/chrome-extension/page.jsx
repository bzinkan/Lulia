'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowLeft, CheckCircle2, ChevronDown, Copy, ExternalLink, RefreshCw } from 'lucide-react';
import BrandMark from '@/components/BrandMark';
import { useAuth } from '@/components/AuthContext';
import { useClassContext } from '@/components/ClassContext';
import { ReaderStoreLink } from '@/components/bookmarks/ReaderInstallLink';
import ReaderDemos from '@/components/reader/ReaderDemos';
import { checkReaderConnection } from '@/lib/readerConnection.mjs';
import { demoAvailability } from '@/lib/readerDiscovery.mjs';
import { canPromoteReader, useReaderConfig } from '@/lib/readerMode';
import { READER_STORE_URL } from '@/lib/scoreTableImport.mjs';
import s from './guide.module.css';

function useConnection() {
  const [status, setStatus] = useState('checking');
  const sequence = useRef(0);
  const check = useCallback(async () => {
    const id = ++sequence.current;
    setStatus('checking');
    const ready = await checkReaderConnection();
    if (id === sequence.current) setStatus(ready ? 'ready' : 'unknown');
  }, []);

  useEffect(() => {
    let frame;
    // Returning from the Store can fire both events in the same frame.
    function onReturn() {
      if (document.hidden) return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(check);
    }
    check();
    window.addEventListener('focus', onReturn);
    window.addEventListener('pageshow', onReturn);
    document.addEventListener('visibilitychange', onReturn);
    return () => {
      sequence.current++;
      cancelAnimationFrame(frame);
      window.removeEventListener('focus', onReturn);
      window.removeEventListener('pageshow', onReturn);
      document.removeEventListener('visibilitychange', onReturn);
    };
  }, [check]);
  return { status, check };
}

function CopyText({ text, children }) {
  const [result, setResult] = useState('');
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setResult('Copied');
    } catch {
      setResult('manual');
    }
  }
  return <div>
    <button type="button" className={s.copy} onClick={copy}>
      <Copy size={16} aria-hidden="true" />{children}
    </button>
    <span className={s.result} role="status">{result === 'Copied' && 'Copied'}</span>
    {result === 'manual' && <label className={s.manual}>Select and copy this text
      <textarea readOnly value={text} rows={3} onFocus={event => event.target.select()} />
    </label>}
  </div>;
}

function Connection({ config }) {
  const { status, check } = useConnection();
  const ready = status === 'ready';
  const checking = status === 'checking';
  const [mobile, setMobile] = useState(false);
  useEffect(() => {
    setMobile(/Android|iPhone|iPad|iPod/.test(navigator.userAgent)
      || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1));
  }, []);
  return <section className={s.connection} aria-label="Reader setup">
    <div role="status" className={s.status}>
      {ready && <CheckCircle2 size={21} aria-hidden="true" />}
      {checking ? 'Checking for Reader…' : ready ? 'Reader is ready in this Chrome profile.'
        : 'We couldn’t confirm Reader is connected.'}
    </div>
    {ready ? <p>Pin Lulia Reader in Chrome’s Extensions menu. Open a reading or score report and click the three books.</p>
      : mobile ? <p>Install Reader in Chrome on your computer. You can try every example on this device.</p>
      : <p>{config && !canPromoteReader(config) ? 'You can try all six examples here.'
        : 'Already installed? Refresh this page or check again in the same Chrome profile.'}</p>}
    <div className={s.actions}>
      {!ready && (mobile ? canPromoteReader(config) &&
        <CopyText text={READER_STORE_URL}>Copy link for desktop Chrome</CopyText>
        : <ReaderStoreLink config={config} className={s.install}>
          Add to Chrome <ExternalLink size={16} aria-hidden="true" />
        </ReaderStoreLink>)}
      <button type="button" onClick={check} disabled={checking} className={s.retry}>
        <RefreshCw size={15} aria-hidden="true" /> Check again
      </button>
    </div>
  </section>;
}

const schoolNote = 'Could you allow Lulia Reader in my school Chrome profile? I’d like to create classroom activities and review score reports in Lulia. Here is the Chrome Web Store listing. ' + READER_STORE_URL;

function SetupHelp({ config }) {
  const promote = canPromoteReader(config);
  return <section id="setup-help" className={s.help} aria-labelledby="help-title">
    <h2 id="help-title">Setup and school access</h2>
    <details>
      <summary>How do I install and use Reader?<ChevronDown aria-hidden="true" /></summary>
      <ol>
        {promote && <li>On your computer, open <ReaderStoreLink config={config}>Lulia Reader in the Chrome Web Store</ReaderStoreLink>.
          Choose <strong>Add to Chrome</strong>, then <strong>Add extension</strong>. Return to Lulia.</li>}
        <li>In the Chrome profile you use for Lulia, open the Extensions menu (the puzzle piece) and pin <strong>Lulia Reader</strong>.</li>
        <li>Open a video, article, lesson or score report you can use. Click the three books and choose an activity. Review what you send to Lulia.</li>
      </ol>
      <p>For scores, open the report with students and grades. Reader works with many gradebooks. Filling grades back into a school site is available for OptionC only. You decide what to save.</p>
    </details>
    <details>
      <summary>I already installed Reader. Why isn’t it showing up?<ChevronDown aria-hidden="true" /></summary>
      <p>In Chrome, check <strong>Extensions → Manage extensions</strong>. Make sure Reader is on in this profile, then refresh Lulia and choose <strong>Check again</strong>. Older versions can still work from the toolbar without answering this check.</p>
      <p>Only this guide checks for a reply. The check sends no class or account details. A reply confirms Reader is here. Access to individual school sites can vary.</p>
    </details>
    <details>
      <summary>My school manages Chrome. What can I do?<ChevronDown aria-hidden="true" /></summary>
      {promote && <>
        <p>If your school blocks installation, share this request with your IT team.</p>
        <blockquote>{schoolNote}</blockquote>
        <CopyText text={schoolNote}>Copy request for IT</CopyText>
      </>}
      <p>If your school allows bookmarks that run code, the{' '}
        <Link href="/settings#bookmark">Lulia bookmark</Link> can help with IXL, HMH Ed and OptionC.</p>
      <p>You can also paste a permitted reading into <strong>Create</strong> or import a CSV or Excel file in <strong>Gradebook</strong>.</p>
    </details>
  </section>;
}

export default function ChromeExtensionPage() {
  const { teacher } = useAuth();
  const { activeClass, environment } = useClassContext();
  const config = useReaderConfig();
  const studio = environment === 'high_school';
  const back = studio ? '/studio' : activeClass ? '/dashboard' : '/environments';
  return <div className={s.guide}>
    <Link className={s.back} href={back}><ArrowLeft size={16} aria-hidden="true" />
      {studio ? 'Back to High School Studio' : activeClass ? 'Back to Today' : 'Back to classes'}
    </Link>
    <div className={s.hero}>
      <div className={s.intro}>
        <h1><span className={s.mark}><BrandMark /></span>Lulia Reader for Chrome</h1>
        <p>Turn a reading or video into a class activity, or bring scores into Lulia for review.</p>
        <div className={s.links}>
          <a href="#try-reader">Try a demo</a>
          <a href="#setup-help">Get setup help</a>
        </div>
      </div>
      <Connection config={config} />
    </div>
    <ReaderDemos availability={demoAvailability(config, teacher?.create_video_enabled === true)} />
    <SetupHelp config={config} />
  </div>;
}
