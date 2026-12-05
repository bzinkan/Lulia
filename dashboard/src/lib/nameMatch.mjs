// Two spellings of one child's name: "Kae'den Boykins" in IXL is "Kay'den Boykins" on the class list, "Nicole" is
// "Nichole". Code only suggests such a pair; the teacher says whether it is the same child (decision 52: never a guess).

const SUFFIXES = new Set(['jr', 'sr', 'ii', 'iii', 'iv']);

/** A name's first and last name in plain letters: "Keith Johnson III" is keith / johnson, "Boykins, Kae'den" is
 * kaeden / boykins, and a double last name keeps its parts ("Roscoe-Powell"). Null for an empty name. */
export function nameParts(value) {
  const raw = String(value || '').normalize('NFKD').replace(/[̀-ͯ]/g, '');
  const halves = raw.split(',');
  const ordered = halves.length === 2 ? `${halves[1]} ${halves[0]}` : raw;
  const words = ordered.toLowerCase().split(/\s+/).map((w) => w.replace(/[^a-z-]/g, '').replace(/^-+|-+$/g, '')).filter(Boolean);
  while (words.length > 1 && SUFFIXES.has(words[words.length - 1].replace(/-/g, ''))) words.pop();
  if (!words.length) return null;
  const lastWord = words[words.length - 1];
  return { first: words[0].replace(/-/g, ''), last: lastWord.replace(/-/g, ''), lastParts: lastWord.split('-').filter(Boolean),
    single: words.length === 1 };
}

/** Letters to change, add, drop or swap to turn one word into the other. */
function distance(a, b) {
  const d = Array.from({ length: a.length + 1 }, (_, i) => [i, ...Array(b.length).fill(0)]);
  for (let j = 1; j <= b.length; j += 1) d[0][j] = j;
  for (let i = 1; i <= a.length; i += 1) {
    for (let j = 1; j <= b.length; j += 1) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      d[i][j] = Math.min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + cost);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) d[i][j] = Math.min(d[i][j], d[i - 2][j - 2] + 1);
    }
  }
  return d[a.length][b.length];
}

/** A letter off (two in a name of 8 letters or more); names under 3 letters must be the same. */
function close(a, b) {
  if (a === b) return true;
  const shorter = Math.min(a.length, b.length);
  return shorter >= 3 && distance(a, b) <= (shorter >= 8 ? 2 : 1);
}

const firstFits = (a, b) => close(a, b) || (Math.min(a.length, b.length) >= 3 && (a.startsWith(b) || b.startsWith(a)));
const lastSame = (a, b) => a.last === b.last || a.lastParts.includes(b.last) || b.lastParts.includes(a.last);

/** The same last name and a first name a letter or two off, or a short form of it (Kae'den and Kay'den, Nicole and
 * Nichole, Alex and Alexander); or the same first name and a last name a letter or two off. A one-word name is never
 * nearly anyone's: it says too little. */
export function nearlySame(x, y) {
  const a = nameParts(x);
  const b = nameParts(y);
  if (!a || !b || a.single || b.single) return false;
  if (lastSame(a, b)) return firstFits(a.first, b.first);
  return a.first === b.first && close(a.last, b.last);
}

/** Pairs to suggest: each item of ``left`` whose name is nearly one name in ``right`` and no other, where that name is
 * nearly no other item of ``left``. Two possible children for one name is a question for the teacher, never a pair.
 * ``refused(l, r)`` is a pair the teacher already said is two children. */
export function nearPairs(left, right, leftName, rightName, refused = () => false) {
  const fits = left.map((l) => right.filter((r) => !refused(l, r) && nearlySame(leftName(l), rightName(r))));
  const count = new Map();
  for (const list of fits) for (const r of list) count.set(r, (count.get(r) || 0) + 1);
  return left.flatMap((l, i) => (fits[i].length === 1 && count.get(fits[i][0]) === 1 ? [[l, fits[i][0]]] : []));
}

/** ``options`` for choosing who ``name`` is: names nearly the same first, then by last name. */
export function byLikeness(name, options, optionName) {
  const key = (o) => {
    const p = nameParts(optionName(o));
    return `${p ? p.last : '~'} ${p ? p.first : ''} ${String(optionName(o) || '').toLowerCase()}`;
  };
  return [...options].sort((a, b) => {
    const near = Number(nearlySame(name, optionName(b))) - Number(nearlySame(name, optionName(a)));
    return near || key(a).localeCompare(key(b));
  });
}
