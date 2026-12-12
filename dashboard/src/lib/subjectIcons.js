import Image from 'next/image';
import { subjectFrom } from './courseLinks';

// The artwork has transparent margins. Scale each object to the same visual size in a tab.
const artwork = {
  Mathematics: ['calculator', 1.55],
  Science: ['microscope', 1.7],
  'English Language Arts': ['book', 1.7],
  'Social Studies': ['dashboard', 1.48],
  History: ['subject-history', 1.7],
  Art: ['palette', 1.53],
  Music: ['subject-music', 1.7],
  PE: ['subject-pe', 1.7],
  'World Languages': ['subject-languages', 1.7],
  'CTE / Electives': ['subject-cte', 1.7],
  Other: ['graduation', 1.55],
};

export function SubjectIcon({ subject, className, style }) {
  const key = subjectFrom(subject) || (/\b(cte|electives?)\b/i.test(subject) ? 'CTE / Electives' : 'Other');
  const [file, scale] = artwork[key] ?? artwork.Other;
  return (
    <Image unoptimized
      src={`/icons/${file}.png`} alt="" width={24} height={24}
      className={className} style={{ ...style, transform: `scale(${scale})` }}
    />
  );
}
