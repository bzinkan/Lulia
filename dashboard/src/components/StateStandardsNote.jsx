'use client';
import { stateName } from '@/lib/usStates';

/**
 * The shared message shown the moment a teacher picks their state — at signup
 * and again in the onboarding School-info step. Makes the three-tier default
 * (custom > state > national) explicit at the point of selection.
 *
 * Renders nothing until a state is chosen.
 */
export default function StateStandardsNote({ stateCode }) {
  if (!stateCode) {
    return (
      <span className="text-[11px] mt-1 block" style={{ color: 'var(--text-light, #A8A29E)' }}>
        Pick the state you teach in.
      </span>
    );
  }
  return (
    <span className="text-[12px] mt-1.5 block leading-snug"
      style={{ color: 'var(--text-mid, #78716C)' }}>
      Your default standards will be{' '}
      <strong style={{ color: 'var(--text-dark, #1C1917)' }}>
        {stateName(stateCode)} state standards
      </strong>
      . You can upload your own custom standards or switch a class to national
      (Common Core / NGSS) anytime.
    </span>
  );
}
