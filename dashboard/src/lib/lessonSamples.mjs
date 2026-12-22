// The public desk uses only these original, fixed examples. Its content never comes
// from a teacher's library, an account, or a generation request.
export const formats = [
  ['plan', 'Lesson overview'],
  ['student', 'Student worksheet'],
  ['key', 'Answer key'],
  ['slides', 'Teaching slides'],
  ['exit', 'Exit ticket'],
  ['ink', 'Ink saver'],
  ['support', 'Adapted copy'],
];

export const lessons = [
  {
    id: 'phonics', band: 'K–2', grade: 'Grade 1', subject: 'Phonics', title: 'The short a sound',
    objective: 'Hear the middle sound in a word and match it to the letter a.',
    plan: [
      [3, 'Say cat slowly. Have students tap once for each of the three sounds.'],
      [7, 'Name each picture, stretch the middle sound, then circle the matching vowel.'],
      [5, 'Try a new word alone. Ask students to say it, then write its missing letter.'],
    ],
    slides: [
      ['Listen for the middle', 'Say cat. Tap a finger for each sound. What sound comes between /k/ and /t/?'],
      ['Try it together', 'Say map. Stretch the middle sound. Is it the sound in cat or the sound in bed?'],
      ['Find another match', 'Say sun. Does its middle sound match cat? Tell a partner how you know.'],
    ],
    exit: 'Say hat. Write the missing letter. Then read the whole word.',
    answer: 'Write a to make hat. Listen for the same vowel sound as in cat.',
    support: 'Two vowel choices per picture and a shorter direction.',
  },
  {
    id: 'water', band: '3–5', grade: 'Grade 5', subject: 'Science', title: 'The water cycle',
    objective: 'Use a model to explain how water moves from a lake to a cloud and back.',
    plan: [
      [4, 'Ask where a puddle goes on a sunny day. Record two possible explanations.'],
      [12, 'Trace one route through the diagram. Pair each arrow or feature with a word from the bank.'],
      [4, 'Ask students to explain a change of state in their own words.'],
    ],
    slides: [
      ['Where did the puddle go?', 'Sunlight warms the water. Some liquid water evaporates into the air as invisible water vapor.'],
      ['What makes a cloud?', 'Water vapor cools and condenses into tiny droplets. Many tiny droplets together can form a visible cloud.'],
      ['Follow a raindrop', 'Rain is precipitation. Trace a path from the mountain to the lake. Where does runoff collect?'],
    ],
    exit: 'A puddle shrinks on a warm day. Later, tiny water droplets form a cloud. Name both changes and describe what happens to the water.',
    answer: 'Evaporation changes liquid water to water vapor. Condensation changes water vapor back to liquid droplets.',
    support: 'A read-aloud cue and a two-step prompt keep the same five labels and diagram.',
  },
  {
    id: 'rates', band: '6–8', grade: 'Grade 6', subject: 'Math', title: 'Ratios and unit rates',
    objective: 'Find a price per item and use it to compare two packs of pencils.',
    plan: [
      [5, 'Show the two prices. Ask which pack costs less and which might be a better buy.'],
      [12, 'Model the price for one pencil in a third pack. Ask partners to compare packs A and B using the same unit.'],
      [3, 'Use a new price to check whether students can explain what their quotient means.'],
    ],
    slides: [
      ['Which price matters?', 'Comparing packs of different sizes takes a common unit. What would you need to know about one pencil?'],
      ['A worked example', 'A pack of 3 costs $1.20. Divide $1.20 by 3 to get $0.40 per pencil. Multiply by 3 to check.'],
      ['Compare the packs', 'Pack A has 4 pencils for $1.60. Pack B has 6 for $2.10. Which costs less per pencil?'],
    ],
    exit: 'A shop sells 8 pencils for $2.40. What is the unit price? Show how you know and include the units.',
    answer: '$2.40 ÷ 8 = $0.30 per pencil. Accept 30 cents per pencil with equivalent reasoning.',
    support: 'Separate calculation prompts and unit labels help students organize both rates.',
  },
  {
    id: 'cells', band: '9–12', grade: 'Grade 9', subject: 'Biology', title: 'Inside a plant cell',
    objective: 'Connect organelle structure to function and predict what happens when a cell loses water.',
    plan: [
      [5, 'Show a wilted plant. Ask how a change inside its cells might affect the whole leaf.'],
      [15, 'Locate the three structures in the model. Link each to a function and predict the effect of losing water.'],
      [5, 'Ask students to defend an explanation for wilting using evidence from the cell model.'],
    ],
    slides: [
      ['How does a leaf stay firm?', 'Look at the large central vacuole. Predict how a change in its volume could affect the cell.'],
      ['From a cell to a leaf', 'Water in the central vacuole helps maintain pressure against the cell wall. That pressure helps support the leaf.'],
      ['What changes in a drought?', 'Root cells take up less water than the plant loses. Sketch what might happen to a leaf cell’s central vacuole.'],
    ],
    exit: 'A student says a wilted leaf must have lost its cell walls. Explain how the leaf could wilt even with intact walls.',
    answer: 'As cells lose water, the central vacuoles shrink. Turgor pressure falls and cells provide less support even with intact walls.',
    support: 'A structure bank and a sentence frame support the same explanation.',
  },
];

// Pointers 1–5 in both fixed water-cycle diagrams. Keep student labels separate
// from the key and alphabetize the word bank so its order gives no clues.
const waterLabels = [
  ['Rising water', 'evaporation'], ['Cloud', 'condensation'], ['Falling rain', 'precipitation'],
  ['River', 'runoff'], ['Lake', 'collection'],
];

export function waterActivity(format) {
  const key = format === 'key';
  return {
    prompts: waterLabels.map(([feature, answer]) => key ? answer : feature),
    terms: key ? [] : waterLabels.map(([, term]) => term).sort(),
  };
}

export function sampleDescription(lesson, format, slide) {
  const [, label] = formats.find(([id]) => id === format);
  const material = `${lesson.grade} ${lesson.subject}. ${lesson.title}. ${label}.`;
  if (format !== 'slides') return material;
  return `${material} Slide ${slide + 1} of ${lesson.slides.length}. ${lesson.slides[slide][0]}`;
}

export function nextTab(key, current, count) {
  switch (key) {
    case 'Home': return 0;
    case 'End': return count - 1;
    case 'ArrowLeft': return (current + count - 1) % count;
    case 'ArrowRight': return (current + 1) % count;
    default: return null;
  }
}

// A worksheet can only be paired with another student copy. Keep teacher-only
// formats out of the comparison even if an old selection survives a resize.
export function sampleComparison(format, selected, sideBySide) {
  const copies = ['student', 'ink', 'support'];
  if (!copies.includes(format)) return null;
  const alternate = copies.includes(selected) && !(sideBySide && selected === 'student')
    ? selected : format === 'ink' ? 'ink' : 'support';
  return sideBySide ? ['student', alternate] : [alternate];
}
