'use client';
// The shelf of games on the Games page (Phase 153): a small drawing for each game, and an example of what the game
// prints or shows, so a teacher sees what a game is before making one. Nothing here is the class's own game: the
// examples are fixed, or the class's ticked words when there are enough of them.

const INK = '#3D2B1F';
const TEAL = '#275D63';
const CORAL = '#B24E39';
const MUSTARD = '#DAB04E';
const SAGE = '#6BA08A';

function Frame({ children }) {
  return (
    <svg viewBox="0 0 200 92" aria-hidden="true" className="block w-full rounded-[10px]" style={{ background: '#FBF3E8', height: 92 }}>
      {children}
    </svg>
  );
}

function BoardThumb() {
  const labels = ['100', '200', '300'];
  const done = new Set(['0-0', '0-1', '1-3']);
  return (
    <Frame>
      {labels.map((label, r) => [0, 1, 2, 3, 4].map((c) => {
        const used = done.has(`${r}-${c}`);
        const x = 13 + c * 36;
        const y = 11 + r * 25;
        return (
          <g key={`${r}-${c}`}>
            <rect x={x} y={y} width="30" height="19" rx="4" fill={used ? '#E7DFD3' : TEAL} />
            {!used && <text x={x + 15} y={y + 13.5} fontSize="9" fontWeight="800" fill="#fff" textAnchor="middle">{label}</text>}
          </g>
        );
      }))}
    </Frame>
  );
}

function BingoThumb() {
  const covered = new Set(['0-1', '1-1', '2-1', '3-1', '2-3', '0-2']);
  return (
    <Frame>
      <rect x="62" y="8" width="76" height="76" fill="#fff" stroke={INK} strokeWidth="2" />
      {[0, 1, 2, 3].map((r) => [0, 1, 2, 3].map((c) => {
        const x = 62 + c * 19;
        const y = 8 + r * 19;
        return (
          <g key={`${r}-${c}`}>
            <rect x={x} y={y} width="19" height="19" fill="none" stroke={INK} strokeWidth="1" />
            {covered.has(`${c}-${r}`)
              ? <circle cx={x + 9.5} cy={y + 9.5} r="6" fill={CORAL} opacity="0.85" />
              : <rect x={x + 5} y={y + 8} width="9" height="2.5" rx="1" fill="#B9AB9C" />}
          </g>
        );
      }))}
    </Frame>
  );
}

function LoopThumb() {
  return (
    <Frame>
      <ellipse cx="100" cy="46" rx="66" ry="27" fill="none" stroke={CORAL} strokeWidth="2" strokeDasharray="4 4" />
      {[0, 1, 2, 3, 4, 5].map((i) => {
        const a = ((-90 + i * 60) * Math.PI) / 180;
        const x = Math.round((100 + 66 * Math.cos(a) - 11) * 10) / 10;
        const y = Math.round((46 + 27 * Math.sin(a) - 14) * 10) / 10;
        return (
          <g key={i}>
            <rect x={x} y={y} width="22" height="28" rx="3" fill="#fff" stroke={INK} strokeWidth="1.5" />
            <rect x={x + 4} y={y + 6} width="14" height="3" rx="1" fill={i === 0 ? MUSTARD : INK} />
            <rect x={x + 4} y={y + 14} width="14" height="2" rx="1" fill="#B9AB9C" />
            <rect x={x + 4} y={y + 19} width="10" height="2" rx="1" fill="#B9AB9C" />
          </g>
        );
      })}
      <path d="M96 42 l8 4 l-8 4 z" fill={CORAL} />
    </Frame>
  );
}

function RoomThumb() {
  const cards = [[44, 6], [92, 6], [140, 6], [172, 38], [140, 74], [92, 74], [44, 74], [16, 38]];
  return (
    <Frame>
      <rect x="22" y="12" width="156" height="68" rx="4" fill="#fff" stroke={INK} strokeWidth="2" />
      <polyline points="50,22 146,66 98,22 50,66 146,22" fill="none" stroke={CORAL} strokeWidth="2" strokeDasharray="3 4" />
      {cards.map(([x, y]) => <rect key={`${x}-${y}`} x={x} y={y} width="14" height="12" rx="2" fill={MUSTARD} stroke={INK} strokeWidth="1.2" />)}
      <circle cx="70" cy="46" r="5" fill={SAGE} /><circle cx="80" cy="50" r="5" fill={TEAL} />
      <circle cx="126" cy="40" r="5" fill={SAGE} /><circle cx="135" cy="45" r="5" fill={TEAL} />
    </Frame>
  );
}

const THUMBS = { board: BoardThumb, bingo: BingoThumb, loop: LoopThumb, room: RoomThumb };

/** The small drawing on a game's card. */
export function GameThumb({ id }) {
  const Thumb = THUMBS[id] || BoardThumb;
  return <Thumb />;
}

// --- Examples -------------------------------------------------------------------------------------------------------
const QUESTIONS = [
  { q: 'What is 6 × 7?', a: '42' }, { q: 'What is half of 50?', a: '25' }, { q: 'How many sides does a hexagon have?', a: '6' },
  { q: 'What is 9 × 9?', a: '81' }, { q: 'What is 100 − 36?', a: '64' }, { q: 'How many minutes are in 2 hours?', a: '120' },
  { q: 'What is 15 + 15?', a: '30' }, { q: 'What is 3 × 3 × 3?', a: '27' },
];
const WORDS = [
  { q: 'The place where a plant or animal lives.', a: 'habitat' }, { q: 'Water changing from a liquid into a gas.', a: 'evaporation' },
  { q: 'An animal that eats only plants.', a: 'herbivore' }, { q: 'A push or a pull on an object.', a: 'force' },
  { q: 'The path one object takes around another.', a: 'orbit' }, { q: 'The remains of a living thing kept in rock.', a: 'fossil' },
  { q: 'A material that heat passes through easily.', a: 'conductor' }, { q: 'The living and nonliving things in one place.', a: 'ecosystem' },
];

const paper = { fontFamily: '"Helvetica Neue", Helvetica, Arial, sans-serif', color: '#111' };
const label = { display: 'block', fontSize: 9, fontWeight: 700, letterSpacing: '0.08em', textTransform: 'uppercase', color: '#555' };
const sheet = { background: '#fff', border: '1.5px solid #111', borderRadius: 6 };

function LoopExample({ items, words }) {
  const asks = words ? 'Who has the word that means' : 'Who has the answer to';
  return (
    <div className="flex flex-wrap items-stretch gap-1.5" style={paper}>
      {[0, 1, 2].map((i) => (
        <div key={i} className="flex items-stretch gap-1.5" style={{ flex: '1 1 130px', minWidth: 124 }}>
          {i > 0 && <span aria-hidden="true" className="self-center text-[18px] font-extrabold" style={{ color: CORAL }}>→</span>}
          <div className="relative flex-1" style={{ ...sheet, padding: '8px 9px' }}>
            {i === 0 && <span aria-hidden="true" className="absolute" style={{ top: 5, right: 7, fontSize: 13 }}>★</span>}
            <span style={label}>I have</span>
            <b className="block" style={{ fontSize: 16, margin: '1px 0 7px', paddingBottom: 6, borderBottom: '1px dashed #999', overflowWrap: 'anywhere' }}>
              {items[(i + items.length - 1) % items.length].a}
            </b>
            <span style={label}>{asks}</span>
            <p style={{ margin: '2px 0 0', fontSize: 11.5, lineHeight: 1.3 }}>{items[i].q}</p>
          </div>
        </div>
      ))}
    </div>
  );
}

function RoomExample({ items, words }) {
  return (
    <div className="grid gap-3 sm:grid-cols-[1.1fr_0.9fr]" style={paper}>
      <div style={{ ...sheet, overflow: 'hidden' }}>
        <div className="flex items-center justify-between gap-2" style={{ borderBottom: '2px solid #111', padding: '8px 10px', background: '#EFEFEF' }}>
          <span>
            <span style={label}>The answer to another card</span>
            <b style={{ fontSize: 21, overflowWrap: 'anywhere' }}>{items[0].a}</b>
          </span>
          <span className="flex items-center justify-center shrink-0" style={{ width: 38, height: 38, border: '2px solid #111', borderRadius: '50%', fontSize: 20, fontWeight: 800, background: '#fff' }}>G</span>
        </div>
        <div style={{ padding: 10 }}>
          <span style={label}>{words ? 'Your next question · which word means this?' : 'Your next question'}</span>
          <p style={{ margin: '3px 0 0', fontSize: 14.5, fontWeight: 700, lineHeight: 1.3 }}>{items[1].q}</p>
        </div>
      </div>
      <div style={{ ...sheet, padding: '8px 9px', fontSize: 11 }}>
        <span style={label}>Recording strip · start at any card</span>
        <table className="w-full" style={{ borderCollapse: 'collapse', marginTop: 5 }}>
          <thead>
            <tr>{['Card', 'My answer'].map((h) => <th key={h} style={{ border: '1px solid #111', padding: '3px 5px', fontSize: 9, textTransform: 'uppercase', letterSpacing: '0.06em', background: '#EFEFEF', textAlign: 'left' }}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {[['G', items[1].a], ['B', items[2].a], ['', ''], ['', '']].map(([card, answer], i) => (
              <tr key={i}>
                {[card, answer].map((cell, j) => (
                  <td key={j} style={{ border: '1px solid #111', padding: '3px 5px', height: 21, fontFamily: '"Segoe Print", "Bradley Hand", cursive', color: '#334', fontSize: 11.5 }}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function BingoExample({ items }) {
  const order = [3, 6, 0, 5, null, 2, 7, 1, 4];
  return (
    <div className="grid gap-3 items-start sm:grid-cols-[1fr_1fr]" style={paper}>
      <div className="grid grid-cols-3" style={{ border: '2px solid #111', background: '#fff' }}>
        {order.map((i, n) => (
          <div key={n} className="flex items-center justify-center text-center"
            style={{ border: '1px solid #111', aspectRatio: '1 / 0.8', fontSize: i === null ? 10 : 12, fontWeight: 700, padding: 2, lineHeight: 1.1, overflowWrap: 'anywhere', background: i === null ? '#E6E6E6' : '#fff', letterSpacing: i === null ? '0.1em' : 0 }}>
            {i === null ? 'FREE' : items[i].a}
          </div>
        ))}
      </div>
      <div style={{ ...sheet, padding: '8px 9px', fontSize: 11 }}>
        <span style={label}>Your calling sheet</span>
        {items.slice(0, 3).map((item, i) => (
          <div key={item.a} className="grid gap-1.5" style={{ gridTemplateColumns: '14px 1fr', padding: '5px 0', borderBottom: i < 2 ? '1px solid #bbb' : 0 }}>
            <span style={{ width: 12, height: 12, border: '1.5px solid #111', borderRadius: 2, marginTop: 1 }} />
            <span>{item.q} <b>{item.a}</b></span>
          </div>
        ))}
      </div>
    </div>
  );
}

function BoardExample() {
  const teams = [['Team 1', 600, CORAL], ['Team 2', 400, '#4E8C96'], ['Team 3', 500, SAGE]];
  const tiles = [null, null, 100, 100, 200, null, 200, 200, 300, 300, 300, 300];
  return (
    <div className="rounded-xl p-2.5" style={{ background: '#FFFDF9', border: '1px solid var(--border)' }}>
      <div className="flex gap-2 mb-2">
        {teams.map(([name, score, colour]) => (
          <div key={name} className="flex-1 rounded-[10px] px-2 py-1 text-[11px] font-bold" style={{ border: '1px solid #E7E5E4', borderTop: `4px solid ${colour}` }}>
            {name}<b className="block text-[18px]">{score}</b>
          </div>
        ))}
      </div>
      <div className="grid grid-cols-4 gap-1.5">
        {tiles.map((points, i) => (
          <div key={i} className="rounded-[9px] py-2 text-center font-extrabold"
            style={points ? { background: TEAL, color: '#fff' } : { background: '#F5F5F4', color: '#A8A29E' }}>
            {points || '✓'}
          </div>
        ))}
      </div>
    </div>
  );
}

/**
 * An example of what a game prints or shows. ``words``: the class's ticked words as [{ word, meaning }]; with eight
 * or more of them the example is made of the class's own words, else of fixed ones.
 */
export function GamePreview({ id, words = null }) {
  const own = Array.isArray(words) && words.length >= 8 ? words.slice(0, 8).map((w) => ({ q: w.meaning, a: w.word })) : null;
  const asWords = Array.isArray(words);
  const items = own || (asWords ? WORDS : QUESTIONS);
  if (id === 'loop') return <LoopExample items={items} words={asWords} />;
  if (id === 'room') return <RoomExample items={items} words={asWords} />;
  if (id === 'bingo') return <BingoExample items={items} />;
  return <BoardExample />;
}
