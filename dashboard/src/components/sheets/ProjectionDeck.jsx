'use client';

import { useEffect, useId, useRef, useState } from 'react';
import Link from 'next/link';
import { ChevronLeft, ChevronRight, LayoutGrid, Play } from 'lucide-react';
import { fitted, turned } from '@/lib/boardPictures.mjs';
import NightLabWindow, { NightLabControls } from './NightLabWindow';
import styles from './ProjectionRoom.module.css';

// Only the selected stored page goes into the scriptless preview. The original copies remain available for export.
const SLIDE_WIDTH = 1920;
const SLIDE_HEIGHT = 1080;
const screenStyle = '<style>html,body{margin:0;padding:0;overflow:hidden}.deck{display:block;padding:0;margin:0}.deck .slide-page{zoom:1;margin:0;border-radius:0;box-shadow:none}</style>';

export function readDeck(html, notesHtml) {
  const template = document.createElement('template');
  template.innerHTML = html;
  const notes = document.createElement('template');
  notes.innerHTML = notesHtml || '';
  const notePages = notes.content.querySelectorAll('.notes-page');
  const sheetStyles = Array.from(template.content.querySelectorAll('style'), node => node.outerHTML).join('');
  const slides = Array.from(template.content.querySelectorAll('.deck > .slide-page'), (page, i) => {
    const notePage = notePages[i]?.dataset.kind === page.dataset.kind ? notePages[i] : null;
    const note = Array.from(notePage?.querySelectorAll('.notes > p:not(.muted)') || [], p => p.textContent.trim()).filter(Boolean).join('\n');
    const label = page.querySelector('.title-main, .teach-title, .passage-title, .lead')?.textContent.trim()
      || notePage?.querySelector('.notes-head .kind')?.textContent.trim() || page.dataset.kind || '';
    const src = page.querySelector('img')?.getAttribute('src') || '';
    return { label, note, markup: page.outerHTML, thumb: /^data:image\/(jpeg|png|webp);base64,/i.test(src) ? src : '' };
  });
  return { sheetStyles, slides };
}

function SlideSurface({ title, slide, sheetStyles }) {
  const stage = useRef(null);
  useEffect(() => {
    const element = stage.current;
    const fit = () => element.style.setProperty('--projection-scale',
      String(fitted(element.clientWidth, element.clientHeight, SLIDE_WIDTH, SLIDE_HEIGHT)));
    fit();
    const observer = new ResizeObserver(fit);
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  const slideHtml = `<!doctype html><html><head><meta charset="utf-8">${sheetStyles}${screenStyle}</head><body><div class="deck">${slide.markup}</div></body></html>`;
  return (
    <div ref={stage} className={styles.stage}>
      <iframe title={title} srcDoc={slideHtml} sandbox="" tabIndex={-1}
        style={{ width: SLIDE_WIDTH, height: SLIDE_HEIGHT }} />
    </div>
  );
}

function SlideFrames({ slides, at, onSelect }) {
  return (
    <div className={styles.frames}>
      {slides.map(({ label, thumb }, i) => (
        <button key={i} type="button" className={styles.frame} aria-pressed={at === i}
          aria-label={`Slide ${i + 1}${label ? ': ' + label : ''}`} onClick={() => onSelect(i)}>
          {thumb && <img src={thumb} alt="" />}
          <span className={styles.ordinal}>{String(i + 1).padStart(2, '0')}</span>
          <span className={styles.caption}>{label}</span>
        </button>
      ))}
    </div>
  );
}

export function DeckPresentation({ title, deck, initialSlide = 0, onClose, materialHref, children }) {
  const [index, setIndex] = useState(initialSlide);
  const [pickerOpen, setPickerOpen] = useState(false);
  const pickerId = useId();
  const picker = useRef(null);
  const toggle = useRef(null);
  const projection = useRef(null);
  const count = deck?.slides.length || 0;
  const at = turned(index, 0, count);
  const turn = by => setIndex(now => turned(now, by, count));

  useEffect(() => {
    if (pickerOpen) picker.current?.querySelector('[aria-pressed="true"]')?.focus();
  }, [pickerOpen]);

  function selectSlide(i) {
    setIndex(i);
    setPickerOpen(false);
    // Return clicker keys to the slide after the thumbnail disappears.
    projection.current?.focus({ preventScroll: true });
  }

  function navigatePicker(event) {
    if (event.key === 'Escape') {
      event.preventDefault();
      event.stopPropagation();
      setPickerOpen(false);
      toggle.current?.focus();
      return;
    }
    const buttons = Array.from(picker.current.querySelectorAll('button'));
    const i = buttons.indexOf(event.target);
    if (i < 0 || event.altKey || event.ctrlKey || event.metaKey) return;
    const destination = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: count - 1 }[event.key];
    if (destination === undefined) return;
    event.preventDefault();
    event.stopPropagation();
    buttons[turned(destination, 0, count)]?.focus();
  }

  return (
    <NightLabWindow title={title} onClose={onClose} onTurn={count > 1 ? turn : undefined}>
      {count ? <>
        <div className={styles.projectionArea} ref={projection} tabIndex={-1} role="group" aria-label="Projected slide">
          <SlideSurface title={title} slide={deck.slides[at]} sheetStyles={deck.sheetStyles} />
        </div>
        {pickerOpen && (
          <nav id={pickerId} ref={picker} className={styles.slidePicker} aria-label="Choose a slide" onKeyDown={navigatePicker}>
            <SlideFrames slides={deck.slides} at={at} onSelect={selectSlide} />
          </nav>
        )}
        <NightLabControls canBack={at > 0} canAdvance={at < count - 1} onTurn={turn} action={count > 1 && (
          <button ref={toggle} type="button" className={styles.pickerToggle} aria-expanded={pickerOpen}
            aria-controls={pickerOpen ? pickerId : undefined} onClick={() => setPickerOpen(open => !open)}>
            <LayoutGrid size={16} aria-hidden /> Slides
          </button>
        )}>
          Slide {at + 1} of {count}
        </NightLabControls>
      </> : (
        <div className={styles.empty}>
          {children || <div>
            <p>This material has no individual slides to present.</p>
            {materialHref && <Link href={materialHref} onClick={onClose} className={styles.retry}>Open saved material</Link>}
          </div>}
        </div>
      )}
    </NightLabWindow>
  );
}

export default function ProjectionDeck({ title, html, notesHtml }) {
  const [deck, setDeck] = useState({ sheetStyles: '', slides: [] });
  const [at, setAt] = useState(0);
  const [presenting, setPresenting] = useState(false);
  const { slides, sheetStyles } = deck;

  useEffect(() => {
    setDeck(readDeck(html, notesHtml));
    setAt(0);
  }, [html, notesHtml]);

  function onArrow(event) {
    if (presenting || event.altKey || event.ctrlKey || event.metaKey || !slides.length) return;
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
    event.preventDefault();
    setAt(n => turned(n, event.key === 'ArrowRight' ? 1 : -1, slides.length));
  }

  const slide = slides[at];
  return (
    <section className={styles.room} aria-label="Slide preview" tabIndex={slides.length ? 0 : -1} onKeyDown={onArrow}>
      <header className={styles.bar}>
        <span className={styles.roomName}>Slide preview</span>
        {slide && <>
          <span className={styles.counter} aria-live="polite">Slide {at + 1} of {slides.length}</span>
          <button className={styles.present} type="button" onClick={() => setPresenting(true)}>
            <Play size={15} aria-hidden /> Present
          </button>
        </>}
      </header>
      {slide ? <SlideSurface title={title} slide={slide} sheetStyles={sheetStyles} /> :
        <div className={styles.original}><iframe title={title} srcDoc={html} sandbox="" /></div>}
      {slides[at]?.note && (
        <details className={styles.notes}>
          <summary>Presenter note</summary>
          <p>{slides[at].note}</p>
        </details>
      )}
      {slides.length > 0 && (
        <nav className={styles.sequence} aria-label="Slide sequence">
          <button type="button" aria-label="Previous slide" className={styles.arrow} disabled={!at} onClick={() => setAt(at - 1)}><ChevronLeft size={18} /></button>
          <SlideFrames slides={slides} at={at} onSelect={setAt} />
          <button type="button" aria-label="Next slide" className={styles.arrow} disabled={at === slides.length - 1} onClick={() => setAt(at + 1)}><ChevronRight size={18} /></button>
        </nav>
      )}
      {presenting && <DeckPresentation title={title} deck={deck} initialSlide={at} onClose={() => setPresenting(false)} />}
    </section>
  );
}
