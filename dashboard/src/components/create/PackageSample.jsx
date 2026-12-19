import { useState, useRef } from 'react';
import { ChevronLeft, ChevronRight, X, ZoomIn } from 'lucide-react';
import SamplePage from '@/app/SamplePage';
import { lessons, formats } from '@/lib/lessonSamples.mjs';

function lessonFor(grade) {
  const number = /^k/i.test(grade) ? 0 : Number.parseInt(grade, 10);
  return lessons[number <= 2 ? 0 : number <= 5 || Number.isNaN(number) ? 1 : number <= 8 ? 2 : 3];
}

// An offline example shows what the formats mean. No marketing event or generation request.
export default function PackageSample({ grade, draft, onUse }) {
  const lesson = lessonFor(grade);
  const [pick, setPick] = useState(null);
  const [slide, setSlide] = useState(0);
  const pop = useRef(null);
  const [zoom, setZoom] = useState(false);
  const [reading, setReading] = useState(false);
  const active = pick ?? (draft.printLook === 'ink_saver' ? 5 : draft.formats.includes('worksheet') ? 1
    : draft.formats.includes('slide_deck') ? 3 : 0);
  const [id, title] = formats[active];
  const page = <SamplePage lesson={lesson} format={id} slide={slide} />;
  function move(dir) {
    setPick((active + dir + formats.length) % formats.length);
    setSlide(0);
  }
  function controls() {
    return <>
      <div className="cw-example-turn">
        <button type="button" aria-label="Previous sample format" onClick={() => move(-1)}><ChevronLeft size={18} /></button>
        <strong aria-live="polite">{title}</strong>
        <button type="button" aria-label="Next sample format" onClick={() => move(1)}><ChevronRight size={18} /></button>
      </div>
      {id === 'slides' && <div className="cw-example-turn" role="group" aria-label="Sample slide">
        {lesson.slides.map((_,i) => <button type="button" key={i} onClick={() => setSlide(i)}
          aria-pressed={slide === i}>{i+1}</button>)}
      </div>}
    </>;
  }
  return <section className="cw-panel cw-example" aria-label="Sample lesson">
    <span>Sample lesson · {lesson.grade} {lesson.subject}</span>
    <h2>{lesson.title}</h2>
    <div className="cw-example-page">
      {page}
      <button type="button" aria-label={'Enlarge sample ' + title.toLowerCase()} aria-haspopup="dialog"
        onClick={() => { setReading(true); pop.current.showModal(); }}><ZoomIn size={20} /></button>
    </div>
    {controls()}
    {onUse && <button type="button" className="cw-link" onClick={() => onUse(lesson.title + '. ' + lesson.objective)}>
      Use this topic in my {draft.mode}
    </button>}
    <dialog className="cw-example-large" ref={pop} aria-label={'Sample lesson · ' + lesson.title}
      onClose={() => { setReading(false); setZoom(false); }}>
      {reading && <>
        <header><b>{lesson.title}</b>
          <button type="button" onClick={() => setZoom(!zoom)}>{zoom ? 'Fit width' : 'Zoom in'}</button>
          <button type="button" aria-label="Close sample" onClick={() => pop.current.close()}><X size={22} /></button>
        </header>
        <div className="cw-example-scroll" tabIndex={0} key={id}>
          <div style={zoom ? {minWidth:920} : {}}>{page}</div>
        </div>
        {controls()}
      </>}
    </dialog>
  </section>;
}
