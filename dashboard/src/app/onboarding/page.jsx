'use client';

import { useState, useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { Sparkles, School, GraduationCap, CheckCircle, ArrowRight, Loader2 } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useAuth } from '@/components/AuthContext';
import { US_STATES } from '@/lib/usStates';
import StateStandardsNote from '@/components/StateStandardsNote';

const GRADES = ['K', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12'];
const SUBJECTS = ['Mathematics', 'Science', 'English Language Arts', 'Social Studies',
  'History', 'Art', 'Music', 'PE', 'World Languages', 'CTE / Electives', 'Other'];

const STEPS = ['Welcome', 'School info', 'First class', 'Done'];

export default function OnboardingPage() {
  const router = useRouter();
  const { teacher, refresh } = useAuth();

  const [step, setStep] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // School-info fields (prefilled from /me where possible)
  const [name, setName] = useState('');
  const [schoolName, setSchoolName] = useState('');
  const [stateCode, setStateCode] = useState('');

  // First-class fields
  const [gradeLevel, setGradeLevel] = useState('4');
  const [subject, setSubject] = useState('Mathematics');

  useEffect(() => {
    if (teacher) {
      setName(teacher.name || '');
      setStateCode(teacher.state_code || '');
    }
  }, [teacher]);

  async function saveSchoolInfo() {
    setBusy(true); setError(null);
    try {
      await apiFetch('/api/v1/onboarding/step', {
        method: 'POST',
        body: JSON.stringify({
          step: 'about_you',
          data: { name: name.trim(), state_code: stateCode || null, school_name: schoolName.trim() || null },
        }),
      });
      await refresh();
      setStep(2);
    } catch (e) {
      setError(friendly(e));
    } finally { setBusy(false); }
  }

  async function createFirstClass() {
    setBusy(true); setError(null);
    try {
      await apiFetch('/api/v1/onboarding/step', {
        method: 'POST',
        body: JSON.stringify({
          step: 'first_class',
          data: {
            name: `${gradeLevel} ${subject}`,
            subject,
            grade_level: gradeLevel,
          },
        }),
      });
      setStep(3);
    } catch (e) {
      setError(friendly(e));
    } finally { setBusy(false); }
  }

  async function finish() {
    setBusy(true); setError(null);
    try {
      await apiFetch('/api/v1/onboarding/complete', { method: 'POST' });
      await refresh();
      router.push('/dashboard');
    } catch (e) {
      setError(friendly(e));
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10"
      style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <div className="w-full max-w-lg">
        {/* Progress */}
        <div className="flex items-center justify-center gap-2 mb-6">
          {STEPS.map((label, i) => (
            <div key={label} className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-full flex items-center justify-center text-[12px] font-bold"
                style={{
                  background: i <= step ? 'var(--coral, #D86C52)' : 'var(--warm-card, white)',
                  color: i <= step ? 'white' : 'var(--text-light, #A8A29E)',
                  border: i <= step ? 'none' : '1px solid var(--border, #E7E5E4)',
                }}>
                {i + 1}
              </div>
              {i < STEPS.length - 1 && (
                <div className="w-8 h-0.5" style={{ background: i < step ? 'var(--coral, #D86C52)' : 'var(--border, #E7E5E4)' }} />
              )}
            </div>
          ))}
        </div>

        <div className="rounded-card p-8"
          style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)',
                   boxShadow: '0 8px 32px rgba(0,0,0,0.08)' }}>

          {/* Step 1 — Welcome */}
          {step === 0 && (
            <div className="text-center">
              <div className="w-14 h-14 rounded-2xl flex items-center justify-center mx-auto mb-4"
                style={{ background: 'rgba(216,108,82,0.1)' }}>
                <Sparkles className="w-7 h-7" style={{ color: 'var(--coral, #D86C52)' }} />
              </div>
              <h1 className="font-serif text-[26px] mb-2" style={{ color: 'var(--text-dark, #1C1917)' }}>
                Welcome{teacher?.name ? `, ${teacher.name.split(' ')[0]}` : ''}!
              </h1>
              <p className="text-[15px] mb-6 leading-relaxed" style={{ color: 'var(--text-mid, #78716C)' }}>
                Let&rsquo;s set up your account. It takes about a minute — we&rsquo;ll confirm your
                standards, then optionally create your first class so your dashboard is ready to go.
              </p>
              <button onClick={() => setStep(1)} className="btn-primary">
                Let&rsquo;s go <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          )}

          {/* Step 2 — School info */}
          {step === 1 && (
            <div>
              <div className="flex items-center gap-2 mb-4">
                <School className="w-5 h-5" style={{ color: 'var(--coral, #D86C52)' }} />
                <h1 className="font-serif text-[22px]" style={{ color: 'var(--text-dark, #1C1917)' }}>
                  About your school
                </h1>
              </div>

              <label className="block mb-3">
                <span className="lbl">Your name</span>
                <input className="ob-input" value={name} onChange={e => setName(e.target.value)}
                  placeholder="e.g. Sarah Johnson" />
              </label>

              <label className="block mb-3">
                <span className="lbl">School name <span style={{ color: 'var(--text-light)' }}>(optional)</span></span>
                <input className="ob-input" value={schoolName} onChange={e => setSchoolName(e.target.value)}
                  placeholder="e.g. Lincoln Elementary" />
              </label>

              <label className="block mb-1">
                <span className="lbl">State you teach in</span>
                <select className="ob-input" value={stateCode} onChange={e => setStateCode(e.target.value)}>
                  <option value="" disabled>Select your state…</option>
                  {US_STATES.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
                </select>
              </label>
              <StateStandardsNote stateCode={stateCode} />

              {error && <Err msg={error} />}
              <div className="flex justify-between mt-6">
                <button onClick={() => setStep(0)} className="btn-ghost">Back</button>
                <button onClick={saveSchoolInfo} disabled={busy || !name.trim() || !stateCode} className="btn-primary">
                  {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <>Continue <ArrowRight className="w-4 h-4" /></>}
                </button>
              </div>
            </div>
          )}

          {/* Step 3 — First class (skippable) */}
          {step === 2 && (
            <div>
              <div className="flex items-center gap-2 mb-1">
                <GraduationCap className="w-5 h-5" style={{ color: 'var(--coral, #D86C52)' }} />
                <h1 className="font-serif text-[22px]" style={{ color: 'var(--text-dark, #1C1917)' }}>
                  Create your first class
                </h1>
              </div>
              <p className="text-[13px] mb-4" style={{ color: 'var(--text-mid, #78716C)' }}>
                Each class keeps its own standards and materials. You can add more later.
              </p>

              <div className="grid grid-cols-2 gap-3">
                <label className="block">
                  <span className="lbl">Grade</span>
                  <select className="ob-input" value={gradeLevel} onChange={e => setGradeLevel(e.target.value)}>
                    {GRADES.map(g => <option key={g} value={g}>Grade {g}</option>)}
                  </select>
                </label>
                <label className="block">
                  <span className="lbl">Subject</span>
                  <select className="ob-input" value={subject} onChange={e => setSubject(e.target.value)}>
                    {SUBJECTS.map(s => <option key={s} value={s}>{s}</option>)}
                  </select>
                </label>
              </div>

              <div className="mt-3 text-[13px] rounded-lg p-2.5"
                style={{ background: 'var(--cream, #FAF6EF)', color: 'var(--text-mid, #78716C)' }}>
                Class name: <strong style={{ color: 'var(--text-dark)' }}>{gradeLevel} {subject}</strong>
              </div>

              {error && <Err msg={error} />}
              <div className="flex items-center justify-between mt-6">
                <button onClick={() => setStep(3)} className="btn-ghost">Skip for now</button>
                <button onClick={createFirstClass} disabled={busy} className="btn-primary">
                  {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <>Create class <ArrowRight className="w-4 h-4" /></>}
                </button>
              </div>
            </div>
          )}

          {/* Step 4 — Done */}
          {step === 3 && (
            <div className="text-center">
              <div className="w-14 h-14 rounded-2xl flex items-center justify-center mx-auto mb-4"
                style={{ background: 'rgba(107,160,138,0.12)' }}>
                <CheckCircle className="w-8 h-8" style={{ color: 'var(--sage, #6BA08A)' }} />
              </div>
              <h1 className="font-serif text-[26px] mb-2" style={{ color: 'var(--text-dark, #1C1917)' }}>
                You&rsquo;re all set!
              </h1>
              <p className="text-[15px] mb-6 leading-relaxed" style={{ color: 'var(--text-mid, #78716C)' }}>
                Your account is ready. Let&rsquo;s head to your dashboard and plan your first week.
              </p>
              {error && <Err msg={error} />}
              <button onClick={finish} disabled={busy} className="btn-primary mx-auto">
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <>Go to dashboard <ArrowRight className="w-4 h-4" /></>}
              </button>
            </div>
          )}
        </div>
      </div>

      <style jsx>{`
        .lbl {
          display: block;
          font-size: 11px; font-weight: 700; text-transform: uppercase;
          letter-spacing: 0.05em; margin-bottom: 4px;
          color: var(--text-mid, #78716C);
        }
        .ob-input {
          width: 100%;
          border: 1px solid var(--border, #E7E5E4);
          background: white; border-radius: 10px;
          padding: 10px 12px; font-size: 14px; outline: none;
          font-family: inherit; color: var(--text-dark, #1C1917);
        }
        .ob-input:focus {
          border-color: var(--coral, #D86C52);
          box-shadow: 0 0 0 3px rgba(216,108,82,0.12);
        }
        :global(.btn-primary) {
          display: inline-flex; align-items: center; gap: 8px;
          background: var(--coral, #D86C52); color: white;
          border: none; border-radius: 12px;
          padding: 10px 20px; font-size: 15px; font-weight: 700;
          cursor: pointer;
        }
        :global(.btn-primary:disabled) { opacity: 0.55; cursor: not-allowed; }
        :global(.btn-ghost) {
          background: transparent; border: 1px solid var(--border, #E7E5E4);
          border-radius: 12px; padding: 10px 18px; font-size: 14px;
          color: var(--text-mid, #78716C); cursor: pointer;
        }
      `}</style>
    </div>
  );
}

function Err({ msg }) {
  return (
    <div className="text-sm rounded-md p-2 mt-4" style={{ background: '#FEF2F2', color: '#B91C1C' }}>
      {msg}
    </div>
  );
}

function friendly(err) {
  const msg = String(err?.message || 'Something went wrong');
  const m = msg.match(/"detail":"([^"]+)"/);
  return m ? m[1] : msg;
}
