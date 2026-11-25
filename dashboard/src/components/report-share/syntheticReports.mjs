const profiles = {
  ixl: {
    title: 'IXL Score Grid',
    topic: 'Fraction operations',
    headers: ['Student', 'Fraction operations', 'Unit rates'],
    rows: [['Sample Learner A', '54', '83'], ['Sample Learner B', '68', '87'], ['Sample Learner C', '78', '63'],
      ['Sample Learner D', '88', '87'], ['Sample Learner E', '81', '73'], ['Sample Learner F', '93', '91']],
  },
  quill: {
    title: 'Quill Activity Analysis',
    topic: 'Sentence combining',
    headers: ['Student', 'Score (%)'],
    rows: [['Sample Learner A', '43%'], ['Sample Learner B', '63%'], ['Sample Learner C', '89%'],
      ['Sample Learner D', '86%'], ['Sample Learner E', '83%'], ['Sample Learner F', '92%']],
  },
  brainpop: {
    title: 'BrainPOP Assignment Report',
    topic: 'Water cycle',
    headers: ['Student', 'Score', 'Points possible'],
    rows: [['Sample Learner A', '4', '10'], ['Sample Learner B', '6', '10'], ['Sample Learner C', '9', '10'],
      ['Sample Learner D', '8', '10'], ['Sample Learner E', '9', '10'], ['Sample Learner F', '10', '10']],
  },
};

export function syntheticTokens(provider) {
  const profile = profiles[provider];
  if (!profile) return [];
  const info = [profile.title, 'Topic: ' + profile.topic, 'Class: Sample class', 'Students: ' + profile.rows.length, 'Date range: November 1 to November 15'];
  const lines = [...info.map((line) => [line]), profile.headers, ...profile.rows];
  return lines.flatMap((line, index) => line.map((text, col) => ({
    text, x: 18 + col * 225, y: 16 + index * 29, width: text.length * 7, height: 14, confidence: 95,
  })));
}
