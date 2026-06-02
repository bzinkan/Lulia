import { Beaker, Globe, BookOpen, Calculator, GraduationCap, Music, Paintbrush, Heart } from 'lucide-react';

// Subject → icon mapping. Shared by ClassTabBar and the environment picker cards.
export const SUBJECT_ICONS = {
  Science: Beaker,
  'Social Studies': Globe,
  History: Globe,
  ELA: BookOpen,
  'English Language Arts': BookOpen,
  English: BookOpen,
  Math: Calculator,
  Mathematics: Calculator,
  Music: Music,
  Art: Paintbrush,
  'Fine Arts': Paintbrush,
  PE: Heart,
  'Health & PE': Heart,
};

export function getSubjectIcon(subject) {
  return SUBJECT_ICONS[subject] || GraduationCap;
}
