'use client';

import { useRef, useState, useEffect } from 'react';
import Image from 'next/image';
import Link from 'next/link';
import { ArrowRight, BookOpen, ChevronLeft, ChevronRight, FileText, ZoomIn, X } from 'lucide-react';
import { formats, lessons, nextTab, sampleDescription } from '@/lib/lessonSamples.mjs';
import { logSample, recordLanding, startRegistration } from '@/lib/sampleEvents.mjs';
import SamplePage from './SamplePage';
import styles from './Samples.module.css';

export function SignUp({ className }) {
  return (
    <Link href="/login?mode=register" onClick={startRegistration} className={className}>
      Get started free <ArrowRight size={19} aria-hidden="true" />
    </Link>
  );
}

export default function SampleSheet() {
  const [band, setBand] = useState(1);
  const [view, setView] = useState(1);
  const [slide, setSlide] = useState(0);
  const dialog = useRef(null);
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState('page');
  const lesson = lessons[band];
  const [format, label] = formats[view];
  const enlargeLabel = `Enlarge ${label.toLowerCase()} for ${lesson.title}`;
  const description = sampleDescription(lesson, format, slide);

  useEffect(() => {
    recordLanding();
  }, []);

  function choose(nextBand, nextView) {
    setBand(nextBand);
    setView(nextView);
    setSlide(0);
    logSample('preview', lessons[nextBand].id, formats[nextView][0]);
  }

  function moveTab(event) {
    const next = nextTab(event.key, band, lessons.length);
    if (next == null) return;
    event.preventDefault();
    event.currentTarget.children[next].focus();
    choose(next, view);
  }

  function enlarge() {
    // An exact page fit puts lesson text below 16px on narrow screens.
    setMode(window.matchMedia('(max-width: 680px)').matches ? 'read' : 'page');
    setOpen(true);
    dialog.current.showModal();
    logSample('enlarge', lesson.id, format);
  }

  const page = <SamplePage lesson={lesson} format={format} slide={slide} />;
  const controls = (
    <div className={styles.controls}>
      <button type="button" aria-label="Previous format" onClick={() => choose(band, (view + formats.length - 1) % formats.length)}>
        <ChevronLeft aria-hidden="true" size={19} />
      </button>
      <select aria-label="Lesson format" value={format} onChange={e => choose(band, e.target.selectedIndex)}>
        {formats.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select>
      <button type="button" aria-label="Next format" onClick={() => choose(band, (view + 1) % formats.length)}>
        <ChevronRight aria-hidden="true" size={19} />
      </button>
    </div>
  );
  const extras = format === 'slides' ? (
    <div className={styles.slides} role="group" aria-label="Choose slide">
      Slide {lesson.slides.map(([name], i) => (
        <button key={name} type="button" aria-label={`Slide ${i + 1}. ${name}`} aria-pressed={i === slide}
          onClick={() => { setSlide(i); logSample('preview', lesson.id, format); }}>{i + 1}</button>
      ))}
    </div>
  ) : format === 'support' ? <p className={styles.hint}>{lesson.support}</p>
    : format === 'exit' ? <details className={styles.hint} key={lesson.id}><summary>Check the answer</summary>{lesson.answer}</details> : null;

  return (
    <section className={styles.demo} id="sample" aria-labelledby="sample-heading">
      <h2 id="sample-heading" className="sr-only">Explore a sample lesson</h2>
      <div role="tablist" aria-label="Grade band" className={styles.tabs} onKeyDown={moveTab}>
        {lessons.map(({ id, band: range, subject }, index) => (
          <button key={id} type="button" role="tab" data-topic={id} id={`band-${id}`} aria-selected={band === index}
            aria-controls="sample-sheet" tabIndex={band === index ? 0 : -1} onClick={() => choose(index, view)}>
            {range}<span>{subject}</span>
          </button>
        ))}
      </div>
      <div role="tabpanel" aria-labelledby={`band-${lesson.id}`} id="sample-sheet" className={styles.folder} data-topic={lesson.id}>
        <div className={styles.preview}>
          {page}
          <button type="button" className={styles.expand} onClick={enlarge} aria-haspopup="dialog"
            aria-label={enlargeLabel} />
          <Image src="/icons/pen.png" alt="" width={240} height={240} className={styles.pencil} unoptimized />
        </div>
        <div className={styles.bar}>
          {controls}
          <button className={styles.enlarge} aria-label={enlargeLabel} onClick={enlarge} type="button" aria-haspopup="dialog">
            <ZoomIn size={18} aria-hidden="true" /> Enlarge
          </button>
        </div>
        {extras}
        <span className="sr-only" aria-live="polite">{description}</span>
      </div>
      <dialog ref={dialog} className={styles.dialog} aria-labelledby="enlarged-title"
        onClose={() => setOpen(false)}>
        <div className={styles.header}>
          <h2 id="enlarged-title">{lesson.grade} <span aria-hidden="true">· </span><span>{lesson.subject}</span></h2>
          <div className={styles.modes} role="group" aria-label="Preview layout">
            <button type="button" aria-pressed={mode === 'read'} onClick={() => setMode('read')}>
              <BookOpen size={17} aria-hidden="true" /> Read
            </button>
            <button type="button" aria-pressed={mode === 'page'} onClick={() => setMode('page')}>
              <FileText size={17} aria-hidden="true" /> Page
            </button>
            <button type="button" aria-pressed={mode === 'zoom'} onClick={() => setMode('zoom')}>
              <ZoomIn size={17} aria-hidden="true" /> Zoom in
            </button>
          </div>
          <button aria-label="Close preview" type="button" onClick={() => dialog.current.close()}><X size={21} /></button>
        </div>
        {open && <>
          <span className="sr-only" aria-live="polite" aria-atomic="true">{description}</span>
          {/* Reset pan on a page or layout change without moving keyboard focus off the controls. */}
          <section key={mode + description} className={styles.viewport} aria-label={description} tabIndex={0}>
            {mode === 'read' ? <SamplePage lesson={lesson} format={format} slide={slide} reading /> :
              <div className={mode === 'zoom' ? styles.zoomed : undefined}>{page}</div>}
          </section>
          <div className={styles.bottom}>{controls}{extras}</div>
        </>}
      </dialog>
    </section>
  );
}
