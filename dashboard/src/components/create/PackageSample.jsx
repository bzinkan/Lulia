import { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, X, ZoomIn } from 'lucide-react';
import SamplePage from '@/app/SamplePage';
import { lessons, formats, nextTab, sampleComparison, sampleDescription } from '@/lib/lessonSamples.mjs';

function lessonFor(grade) {
  const number = /^k/i.test(grade) ? 0 : Number.parseInt(grade, 10);
  return lessons[number <= 2 ? 0 : number <= 5 || Number.isNaN(number) ? 1 : number <= 8 ? 2 : 3];
}

const views = [['page', 'Page'], ['read', 'Read'], ['zoom', 'Zoom in'], ['compare', 'Compare']];
const copies = [['student', 'Original'], ['support', 'Adapted'], ['ink', 'Ink saver']];

function Choices({ label, options, selected, onPick }) {
  return <div className="cw-example-choices" role="group" aria-label={label}>
    {options.map(([id, text], i) => <button type="button" key={id} aria-pressed={id === selected}
      onClick={() => onPick(id)} onKeyDown={event => {
        const next = nextTab(event.key, i, options.length);
        if (next == null) return;
        event.preventDefault();
        event.currentTarget.parentElement.children[next].focus();
        onPick(options[next][0]);
      }}>{text}</button>)}
  </div>;
}

// An offline example shows what the formats mean. No marketing event or generation request.
export default function PackageSample({ grade, draft, onUse }) {
  const lesson = lessonFor(grade);
  const [pick, setPick] = useState(null);
  const [slide, setSlide] = useState(0);
  const pop = useRef(null);
  const [view, setView] = useState(null);
  const [copy, setCopy] = useState(null);
  const [wide, setWide] = useState(false);
  const active = pick ?? (draft.printLook === 'ink_saver' ? 5 : draft.formats.includes('worksheet') ? 1
    : draft.formats.includes('slide_deck') ? 3 : 0);
  const [id, title] = formats[active];
  const page = <SamplePage lesson={lesson} format={id} slide={slide} />;
  const comparison = sampleComparison(id, copy, wide);
  const comparing = view === 'compare' && comparison;
  const open = view !== null;
  useEffect(() => {
    if (!open) return;
    const layout = window.matchMedia('(min-width: 1050px)');
    const sync = () => setWide(layout.matches);
    sync();
    layout.addEventListener('change', sync);
    const dialog = pop.current;
    dialog.showModal();
    return () => layout.removeEventListener('change', sync);
  }, [open]);

  function move(dir) {
    setPick((active + dir + formats.length) % formats.length);
    setSlide(0);
    setCopy(null);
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
        onClick={() => setView(window.matchMedia('(max-width: 740px)').matches ? 'read' : 'page')}>
        <ZoomIn size={20} />
      </button>
    </div>
    {controls()}
    {onUse && <button type="button" className="cw-link" onClick={() => onUse(lesson.title + '. ' + lesson.objective)}>
      Use this topic in my {draft.mode}
    </button>}
    <dialog className="cw-example-large" ref={pop} aria-label={'Sample lesson · ' + lesson.title}
      data-wide={comparing && wide || undefined} onClose={() => { setView(null); setCopy(null); }}>
      {open && <>
        <header><b>{lesson.title}</b>
          <Choices label="Sample view" options={comparison ? views : views.slice(0, 3)} selected={view} onPick={setView} />
          <button type="button" aria-label="Close sample" onClick={() => pop.current.close()}><X size={22} /></button>
        </header>
        {comparing && <div className="cw-example-compare">
          <Choices label="Compare worksheets" options={wide ? copies.slice(1) : copies}
            selected={comparison.at(-1)} onPick={setCopy} />
          <p aria-live="polite">{comparison.at(-1) === 'support' ? lesson.support :
            comparison.at(-1) === 'ink' ? 'The original questions with low-ink artwork.' : 'Original student worksheet.'}</p>
        </div>}
        <div className="cw-example-scroll" tabIndex={0} role="region"
          aria-label={comparing ? 'Student worksheets' : sampleDescription(lesson, id, slide)}
          key={id + view + slide}>
          {comparing ? comparison.map(format => <figure key={format}>
            <figcaption>{formats.find(([key]) => key === format)[1]}</figcaption>
            <SamplePage lesson={lesson} format={format} reading={!wide} />
          </figure>) : <div style={view === 'zoom' ? { minWidth: 1100 } : {}}>
            <SamplePage lesson={lesson} format={id} slide={slide} reading={view === 'read'} />
          </div>}
        </div>
        {!comparing && controls()}
      </>}
    </dialog>
  </section>;
}
