import Image from 'next/image';
import { waterActivity } from '@/lib/lessonSamples.mjs';
import styles from './SamplePage.module.css';

// Everything inside the paper is static, readable content. Controls live outside
// the paper so the same example can also be read in the expanded dialog.
function Picture({ word, ink }) {
  return <Image unoptimized src={`/samples/${word}${ink ? '-ink' : ''}.svg`}
    width={96} height={96} alt={word} />;
}

function Phonics({ answers, ink, support }) {
  return <>
    <p>{support ? 'Say it. Circle the middle letter.' : 'Say each word. Circle the vowel you hear in the middle.'}</p>
    <div className={styles.words}>
      {['cat', 'map', 'sun', 'hat'].map(word => (
        <div key={word}>
          <Picture word={word} ink={ink} />
          <b>{word[0]} {answers ? word[1] : '_'} {word[2]}</b>
          <div>{(support ? ['a', 'u'] : ['a', 'i', 'u']).map(vowel =>
            <span className={answers && vowel === word[1] ? styles.correct : ''} key={vowel}>{vowel}</span>)}</div>
        </div>
      ))}
    </div>
    <p>Which word has a different middle sound?</p>
    <div className={styles.line}>{answers && 'Sun has a short u sound. Cat, map and hat have a short a sound.'}</div>
  </>;
}

function Pencils({ count }) {
  return <div className={styles.pencils} aria-hidden="true">
    {Array.from({ length: count }, (_, i) => <i key={i} />)}
  </div>;
}

function Rates({ answers, support }) {
  return <>
    <p>Each shop sells the same pencils. Find the cost of one pencil in each pack.</p>
    <div className={styles.packs}>
      {[[4, '1.60', '0.40'], [6, '2.10', '0.35']].map(([n, total, price], i) => (
        <div key={n}>
          <strong>Pack {i ? 'B' : 'A'}</strong>
          <Pencils count={n} />
          <p>{n} pencils for ${total}</p>
          <div className={styles.line}>{answers ? `$${total} ÷ ${n} = $${price} each`
            : support ? `$${total} ÷ ____ = $____ each` : ''}</div>
        </div>
      ))}
    </div>
    <p>Which pack costs less per pencil? How much less?</p>
    <div className={styles.line}>{answers && 'Pack B. $0.40 − $0.35 = $0.05 less per pencil.'}</div>
  </>;
}

// Placement follows the reviewed 900 × 557 plant cell drawing in
// src/lms_agents/assets/diagrams/manifest.json. Keep the ink and color anchors identical.
function Cell({ ink }) {
  return <svg role="img" aria-label="A points to a structure with stacks of discs, B to a round structure surrounding a smaller sphere, C to the large fluid-filled sac."
    viewBox="-100 0 1100 557">
    <image href={`/samples/plant_cell${ink ? '' : '.colour'}.png`} width="900" height="557" />
    {[[150, 95, -49, 'A'], [190, 268, -49, 'B'], [700, 220, 949, 'C']].map(([x, y, start, label]) => (
      <g key={label} fill="#172e35" stroke="white" strokeWidth="10">
        <path d={`M ${start} ${y} H ${x}`} />
        <path d={`M ${start} ${y} H ${x}`} stroke="#172e35" strokeWidth="5" />
        <circle cx={x} cy={y} r="12" strokeWidth="4" />
        <circle cx={start} cy={y} r="42" strokeWidth="0" />
        <text x={start} y={y + 17} textAnchor="middle" fill="white" stroke="none" fontSize="49" fontWeight="700">{label}</text>
      </g>
    ))}
  </svg>;
}

function Biology({ answers, ink, support }) {
  return <>
    <p>{support ? 'Use nucleus, central vacuole and chloroplast. Give one function for each.' : 'Name each structure and describe one function of each.'}</p>
    <div className={styles.cells}>
      <Cell ink={ink} />
      <div>{['Chloroplast makes sugars using light.', 'Nucleus houses most of the cell’s DNA.', 'Central vacuole stores water.'].map((text, i) =>
        <p className={styles.line} key={text}><b>{'ABC'[i]}.</b> {answers ? text : support ? '________ helps the cell…' : ''}</p>
      )}</div>
    </div>
    <p>If structure C loses water, what happens to the leaf? Explain why.</p>
    <div className={styles.line}>{answers ? 'Lower turgor pressure reduces support, so the leaf may wilt.'
      : support ? 'The leaf may __________________ because __________________.' : ''}</div>
  </>;
}

const waterSupport = 'Listen as each word is read aloud. Point to its place first. Then write the word.';

// The print sample is a single image. In reading view keep its numbered diagram,
// with real, reflowable text for the directions, labels and word bank.
const markerPositions = [[31, 203], [31, 118], [590, 130], [590, 260], [31, 290]];

function WaterReading({ format }) {
  const { prompts, terms } = waterActivity(format);
  const ink = format === 'ink';
  return <>
    {format !== 'key' && <p>{format === 'support' ? waterSupport : 'Match each number with the correct term.'} Label the water cycle processes and where water collects.</p>}
    <div className={styles.diagram}>
      <Image unoptimized src={`/samples/water-cycle-${ink ? 'ink' : 'student'}.webp`} width={1224} height={960}
        alt="Water rises from a lake to clouds. Rain falls on a mountain and a river flows back to the lake." />
      {markerPositions.map(([x, y], index) => <span key={index} aria-hidden="true"
        style={{ left: `${100 * x / 624}%`, top: `${100 * y / 340}%` }}>{index + 1}</span>)}
    </div>
    <ol className={styles.labels}>
      {prompts.map(prompt => <li key={prompt}>{prompt}</li>)}
    </ol>
    {terms.length > 0 && <div className={styles.bank}>
      <strong>Word bank</strong>
      <ul>{terms.map(term => <li key={term}>{term}</li>)}</ul>
    </div>}
  </>;
}

function Water({ answers, ink, support }) {
  const variant = answers ? 'key' : ink ? 'ink' : 'student';
  return <div className={styles.water}>
    <Image unoptimized priority={variant === 'student'} src={`/samples/water-cycle-${variant}.webp`} width={1224} height={960}
      alt={answers ? 'Water cycle key. 1 evaporation, 2 condensation, 3 precipitation, 4 runoff, 5 collection.'
        : 'The water cycle. Label 1 rising water, 2 cloud, 3 falling rain, 4 river and 5 lake. Word bank includes collection, condensation, evaporation, precipitation and runoff.'} />
    {support && <p>{waterSupport}</p>}
  </div>;
}

function Figure({ lesson, slide }) {
  if (lesson.id === 'phonics') return <Picture word={['cat', 'map', 'sun', 'hat'][slide]} />;
  if (lesson.id === 'rates') return <Pencils count={[4, 3, 6, 8][slide]} />;
  if (lesson.id === 'cells') return <Cell />;
  return <Image unoptimized width={900} height={600} src="/samples/water_cycle.colour.png" alt="Sun above a lake. Arrows rise from the lake to clouds. Rain falls on a hillside and a stream flows to the lake." />;
}

function Plan({ lesson }) {
  const total = lesson.plan.reduce((minutes, [length]) => minutes + length, 0);
  return <>
    <div className={styles.objective}>
      <div><strong>Learning goal</strong><p>{lesson.objective}</p></div>
      <Figure lesson={lesson} slide={0} />
    </div>
    <div className={styles.agenda}>
      {lesson.plan.map(([minutes, description]) => <p key={description}><b>{minutes} min</b>{description}</p>)}
    </div>
    <div className={styles.duration}>{total} minutes</div>
  </>;
}

export default function SamplePage({ lesson, format, slide, reading = false }) {
  const options = { answers: format === 'key', ink: format === 'ink', support: format === 'support' };
  const sheet = ['student', 'key', 'ink', 'support'].includes(format);
  const headings = { plan: 'Lesson overview', exit: 'Exit ticket', key: 'Answer key', slides: 'Teaching slides' };
  return <div className={styles.paper} data-reading={reading || undefined} data-topic={lesson.id} data-format={format}>
    {sheet && lesson.id === 'water' && !reading ? <Water {...options} /> :
      <div className={styles.content}>
        <div className={styles.heading}>
          <span>{lesson.grade} · {lesson.subject}</span>
          <span>{headings[format] || 'Worksheet'}</span>
        </div>
        <h3>{lesson.title}</h3>
        {format === 'plan' && <Plan lesson={lesson} />}
        {format === 'slides' && <div className={styles.slide}>
          <Figure lesson={lesson} slide={slide} />
          <strong>{lesson.slides[slide][0]}</strong>
          <p>{lesson.slides[slide][1]}</p>
        </div>}
        {format === 'exit' && <div className={styles.ticket}>
          <Figure lesson={lesson} slide={3} />
          <p>{lesson.exit}</p>
          {lesson.id === 'phonics' ? <strong>h _ t</strong> : <><div className={styles.line} /><div className={styles.line} /></>}
        </div>}
        {sheet && lesson.id === 'water' && <WaterReading format={format} />}
        {sheet && lesson.id === 'phonics' && <Phonics {...options} />}
        {sheet && lesson.id === 'rates' && <Rates {...options} />}
        {sheet && lesson.id === 'cells' && <Biology {...options} />}
      </div>}
  </div>;
}
