'use client';
import {
  Backpack, BookA, BookOpen, ClipboardCheck, FileText, FileUp, Gamepad2, LayoutGrid, Laptop, Mountain, NotebookPen,
  PencilLine, Presentation, RotateCcw, Sunrise, Tags, Ticket, Timer,
} from 'lucide-react';
import { kindColour } from '@/lib/materialKinds.mjs';

// A material's kind as an icon on its colour (Phase 154): a sunrise for a warm-up, a pencil for a worksheet, a ticket
// for an exit ticket. It always sits beside the kind's name in words, so the icon is decoration for a screen reader.
const ICONS = {
  warm_up: Sunrise, teacher_guide: BookOpen, key_terms: BookA, slides: Presentation, worksheet: PencilLine, student_slides: Laptop,
  reteach: RotateCcw, challenge: Mountain, fluency: Timer, own_sheet: FileUp, task_cards: LayoutGrid, game: Gamepad2,
  homework_packet: Backpack, study_guide: NotebookPen, activity: Tags, quiz_test: ClipboardCheck, exit_ticket: Ticket,
};

export default function MaterialBadge({ kind, size = 32, className = '' }) {
  const Icon = ICONS[kind] || FileText;
  const icon = Math.round(size * 0.55);
  return (
    <span aria-hidden="true" className={`inline-flex items-center justify-center shrink-0 ${className}`}
      style={{ width: size, height: size, borderRadius: Math.max(6, Math.round(size * 0.28)), background: kindColour(kind) }}>
      <Icon style={{ width: icon, height: icon, color: 'white' }} strokeWidth={2.2} />
    </span>
  );
}
