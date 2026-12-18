'use client';

import { useState, useEffect } from 'react';
import { School, GraduationCap, CheckCircle, ArrowRight, Loader2, Plus, X } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { plainError } from '@/lib/plainError.mjs';
import { defaultClassName } from '@/lib/classNames.mjs';
import {
  GRADES, SUBJECTS, newRow, nextRow, rowName, sameNames, classesPayload, addLabel, nameList,
} from '@/lib/onboardingClasses.mjs';
import { useAuth } from '@/components/AuthContext';
import { registrationStep } from '@/lib/sampleEvents.mjs';
import { US_STATES } from '@/lib/usStates';
import StateStandardsNote from '@/components/StateStandardsNote';

import StudioOnboarding from '@/components/studio/StudioOnboarding';
import styles from '@/components/studio/Studio.module.css';

export default function OnboardingPage() {
  const { teacher, refresh } = useAuth();
  useEffect(() => {
    if (teacher && !teacher.onboarding_complete) registrationStep('onboarding');
  }, [teacher]);

  const [step, setStep] = useState(teacher?.workspace_environment ? 1 : 0);
  const [workspace, setWorkspace] = useState(teacher?.workspace_environment || '');
  const studio = workspace === 'high_school';
  const steps = ['About you', workspace ? (studio ? 'Courses and periods' : 'Your classes') : 'Teaching setup', 'Done'];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  // About you (prefilled from /me where possible)
  const [name, setName] = useState('');
  const [schoolName, setSchoolName] = useState('');
  const [stateCode, setStateCode] = useState('');

  // Your classes: one row a class
  const [rows, setRows] = useState([]);
  const [savedClasses, setSavedClasses] = useState(null);
  const [classLoadFailed, setClassLoadFailed] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [added, setAdded] = useState([]);       // the names saved, for the last step

  useEffect(() => {
    if (teacher) {
      setSchoolName(teacher.school_name || '');
      setName(teacher.name || '');
      setStateCode(teacher.state_code || '');
    }
  }, [teacher]);

  const teacherId = teacher?.teacher_id;
  useEffect(() => {
    if (step !== 1 || workspace !== 'k8' || !teacherId) return;
    const controller = new AbortController();
    setSavedClasses(null);
    setClassLoadFailed(false);
    apiFetch('/api/v1/classes/', { signal: controller.signal })
      .then(({ classes }) => {
        if (controller.signal.aborted) return;
        const saved = classes.filter(c => !c.archived_at).map(c => ({
          id: c.class_id, name: c.name, grade: c.grade_level, subject: c.subject,
        }));
        setSavedClasses(saved);
        setRows(drafts => (drafts.length || saved.length) ? drafts : [newRow()]);
      })
      .catch(() => { if (!controller.signal.aborted) setClassLoadFailed(true); });
    return () => controller.abort();
  }, [step, workspace, teacherId, loadAttempt]);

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
      await apiFetch('/api/v1/onboarding/step', {
        method: 'POST', body: JSON.stringify({ step: 'environment', data: { workspace_environment: workspace } }),
      });
      await refresh();
      setStep(1);
    } catch (e) {
      setError(friendly(e));
    } finally { setBusy(false); }
  }

  const change = (id, patch) => setRows((now) => now.map((row) => (row.id === id ? { ...row, ...patch } : row)));
  const remove = (id) => setRows((now) => now.filter((row) => row.id !== id));
  const allRows = [...(savedClasses || []), ...rows];
  const again = sameNames(allRows).filter(id => rows.some(row => row.id === id));

  function continueWithSaved() {
    setError(null);
    setAdded(savedClasses.map(c => c.name));
    setStep(2);
  }

  async function saveClasses() {
    setBusy(true); setError(null);
    try {
      await apiFetch('/api/v1/onboarding/step', {
        method: 'POST',
        body: JSON.stringify({ step: 'classes', data: { classes: classesPayload(rows) } }),
      });
      setAdded(allRows.map(rowName));
      setStep(2);
    } catch (e) {
      setError(friendly(e));
    } finally { setBusy(false); }
  }

  async function finish() {
    setBusy(true); setError(null);
    try {
      await apiFetch('/api/v1/onboarding/complete', { method: 'POST' });
      if (!(await refresh())?.onboarding_complete) {
        throw new Error('Your setup is saved. Please try opening your workspace again.');
      }
    } catch (e) {
      setError(friendly(e));
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10"
      style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <div className="w-full max-w-xl">
        {/* Progress */}
        <ol className="flex items-center justify-center gap-2 mb-6" aria-label="Setup steps">
          {steps.map((label, i) => (
            <li key={label} className="flex items-center gap-2" aria-current={i === step ? 'step' : undefined}>
              <span className="w-7 h-7 shrink-0 rounded-full flex items-center justify-center text-[12px] font-bold"
                style={{
                  background: i <= step ? 'var(--coral, #D86C52)' : 'var(--warm-card, white)',
                  color: i <= step ? 'white' : 'var(--text-light, #A8A29E)',
                  border: i <= step ? 'none' : '1px solid var(--border, #E7E5E4)',
                }}>
                {i + 1}
              </span>
              <span className={`text-[12px] font-bold ${i !== step ? 'max-[400px]:sr-only' : ''}`} style={{ color: i === step ? 'var(--text-dark)' : 'var(--text-light)' }}>{label}</span>
              {i < steps.length - 1 && (
                <span aria-hidden="true" className="w-6 h-0.5" style={{ background: i < step ? 'var(--coral, #D86C52)' : 'var(--border, #E7E5E4)' }} />
              )}
            </li>
          ))}
        </ol>

        <div className="rounded-card p-6 sm:p-8"
          style={{ background: 'var(--warm-card, white)', border: '1px solid var(--border, #E7E5E4)',
                   boxShadow: '0 8px 32px rgba(0,0,0,0.08)' }}>

          {/* Step 1: About you */}
          {step === 0 && (
            <div>
              <div className="flex items-center gap-2 mb-1">
                <School className="w-5 h-5" style={{ color: 'var(--coral, #D86C52)' }} aria-hidden="true" />
                <h1 className="font-serif text-[24px]" style={{ color: 'var(--text-dark, #1C1917)' }}>
                  Welcome{teacher?.name ? `, ${teacher.name.split(' ')[0]}` : ''}!
                </h1>
              </div>
              <p className="text-[14px] mb-5 leading-relaxed" style={{ color: 'var(--text-mid, #78716C)' }}>
                Choose your teaching workspace and the state whose standards you use.
              </p>

              <fieldset className="mt-4">
                <legend className="lbl">Teaching workspace</legend>
                <div className={styles.workspaceChoice}>
                  {[
                    ['k8', 'K–8', 'Set up your classes by grade and subject.'],
                    ['high_school', 'High School Studio', 'Set up your courses and the periods you teach.'],
                  ].map(([value, label, description]) => (
                    <label key={value}>
                      <input type="radio" name="workspace" value={value} checked={workspace === value}
                        aria-labelledby={`ws-${value}`} aria-describedby={`ws-${value}-hint`}
                        onChange={() => setWorkspace(value)} />
                      <span><strong id={`ws-${value}`}>{label}</strong>
                        <small id={`ws-${value}-hint`}>{description}</small></span>
                    </label>
                  ))}
                </div>
              </fieldset>

              <label className="block mb-3">
                <span className="lbl">Your name</span>
                <input className="ob-input" value={name} onChange={e => setName(e.target.value)}
                  placeholder="e.g. Sarah Johnson" />
              </label>

              <label className="block mb-3">
                <span className="lbl">School name <span style={{ color: 'var(--text-light)' }}>(optional)</span></span>
                <input className="ob-input" value={schoolName} onChange={e => setSchoolName(e.target.value)}
                  placeholder="e.g. Lincoln School" />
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
              <div className="flex justify-end mt-6">
                <button onClick={saveSchoolInfo} disabled={busy || !workspace || !name.trim() || !stateCode} className="action-primary btn-primary">
                  {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <>Continue <ArrowRight className="w-4 h-4" /></>}
                </button>
              </div>
            </div>
          )}

          {/* Step 2: Your classes, all of them on one screen */}
          {step === 1 && studio && <StudioOnboarding teacherId={teacher.teacher_id}
            onBack={() => setStep(0)} onSaved={names => { setAdded(names); setStep(2); }} />}
          {step === 1 && !studio && (
            <div>
              <div className="flex items-center gap-2 mb-1">
                <GraduationCap className="w-5 h-5" style={{ color: 'var(--coral, #D86C52)' }} aria-hidden="true" />
                <h1 className="font-serif text-[24px]" style={{ color: 'var(--text-dark, #1C1917)' }}>
                  Add your classes
                </h1>
              </div>
              <p className="text-[14px] mb-4 leading-relaxed" style={{ color: 'var(--text-mid, #78716C)' }}>
                Add each class you teach. Every class keeps its own standards, plans, materials and grades, and you can add or change classes any time.
              </p>

              {savedClasses === null ? <>
                {classLoadFailed ? <p role="alert" className="mt-4">Your classes could not be loaded.{' '}
                  <button type="button" className="underline" onClick={() => setLoadAttempt(n => n + 1)}>Try again</button>
                </p> : <p role="status">Loading your classes…</p>}
                <button type="button" onClick={() => setStep(0)} className="btn-ghost mt-4">Back</button>
              </> : <>
                {savedClasses.length > 0 && <section aria-label="Saved classes" className="mb-4">
                  <h2 className="font-semibold text-sm mb-1">Saved classes</h2>
                  <ul className="list-disc pl-5">{savedClasses.map(c => <li key={c.id}>{c.name}</li>)}</ul>
                </section>}
                <ul className="space-y-3">
                  {rows.map((row, i) => {
                    const clash = again.includes(row.id);
                    return (
                      <li key={row.id} className="rounded-xl p-3" style={{ background: 'var(--cream, #FAF6EF)', border: `1px solid ${clash ? '#C2412D' : 'var(--border, #E7E5E4)'}` }}>
                        <fieldset>
                          <legend className="sr-only">Class {i + 1}</legend>
                          <div className="flex items-end gap-2">
                            <label className="block w-[38%] min-w-[112px]">
                              <span className="lbl">Grade</span>
                              <select className="ob-input" value={row.grade} onChange={e => change(row.id, { grade: e.target.value })}>
                                {GRADES.filter(g => g === 'K' || Number(g) <= 8).map(g => <option key={g} value={g}>{g === 'K' ? 'Kindergarten' : `Grade ${g}`}</option>)}
                              </select>
                            </label>
                            <label className="block flex-1 min-w-0">
                              <span className="lbl">Subject</span>
                              <select className="ob-input" value={row.subject} onChange={e => change(row.id, { subject: e.target.value })}>
                                {SUBJECTS.map(s => <option key={s} value={s}>{s}</option>)}
                              </select>
                            </label>
                            {(rows.length > 1 || savedClasses.length > 0) && (
                              <button type="button" onClick={() => remove(row.id)} className="ob-remove" aria-label={`Remove ${rowName(row)}`} title="Remove this class">
                                <X className="w-4 h-4" aria-hidden="true" />
                              </button>
                            )}
                          </div>
                          <label className="block mt-2">
                            <span className="lbl">Class name</span>
                            <input className="ob-input" value={row.name} maxLength={80} aria-invalid={clash || undefined}
                              placeholder={defaultClassName(row.grade, row.subject)}
                              onChange={e => change(row.id, { name: e.target.value })} />
                          </label>
                          {clash && (
                            <p role="alert" className="text-[12.5px] mt-1.5 font-semibold" style={{ color: '#B91C1C' }}>
                              Another class here has this name. Add something to tell them apart, like “Period 2”.
                            </p>
                          )}
                        </fieldset>
                      </li>
                    );
                  })}
                </ul>

                <button type="button" onClick={() => setRows((now) => [...now, nextRow([...savedClasses, ...now])])} disabled={busy}
                  className="ob-add mt-3">
                  <Plus className="w-4 h-4" aria-hidden="true" /> Add another class
                </button>
                {rows.length > 0 && <p className="text-[12.5px] mt-2" style={{ color: 'var(--text-light, #A8A29E)' }}>
                  Lulia names each class for you. Type your own name if you like.
                </p>}

                {error && <Err msg={error} />}
                <div className="flex flex-wrap items-center justify-between gap-3 mt-6">
                  <button type="button" onClick={() => { setError(null); setStep(0); }} disabled={busy} className="btn-ghost">Back</button>
                  <div className="flex flex-wrap items-center gap-4">
                    <button type="button" onClick={continueWithSaved} disabled={busy}
                      className={rows.length === 0 ? 'action-primary btn-primary' : 'ob-skip'}>
                      {savedClasses.length ? 'Continue with saved classes' : 'Skip for now'}
                    </button>
                    {rows.length > 0 && <button type="button" onClick={saveClasses} disabled={busy || again.length > 0} className="action-primary btn-primary">
                      {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <>{addLabel(rows.length)} <ArrowRight className="w-4 h-4" /></>}
                    </button>}
                  </div>
                </div>
              </>}
            </div>
          )}

          {/* Step 3: Done */}
          {step === 2 && (
            <div className="text-center">
              <div className="w-14 h-14 rounded-2xl flex items-center justify-center mx-auto mb-4"
                style={{ background: 'rgba(107,160,138,0.12)' }}>
                <CheckCircle className="w-8 h-8" style={{ color: 'var(--sage, #6BA08A)' }} aria-hidden="true" />
              </div>
              <h1 className="font-serif text-[26px] mb-2" style={{ color: 'var(--text-dark, #1C1917)' }}>
                You&rsquo;re all set!
              </h1>
              {added.length > 0 ? (
                <p className="text-[15px] mb-6 leading-relaxed" style={{ color: 'var(--text-mid, #78716C)' }}>
                  {studio ? 'Ready in High School Studio — ' : added.length === 1 ? 'Your class is ready: ' : 'Your classes are ready: '}
                  <strong style={{ color: 'var(--text-dark)' }}>{nameList(added)}</strong>.
                  {!studio && added.length > 1 ? ' Choose a class at the top of your workspace to switch between them.' : ''}
                </p>
              ) : (
                <p className="text-[15px] mb-6 leading-relaxed" style={{ color: 'var(--text-mid, #78716C)' }}>
                  You have no classes yet. You can add your first one on the next page.
                </p>
              )}
              {error && <Err msg={error} />}
              <button onClick={finish} disabled={busy} className="action-primary btn-primary mx-auto">
                {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <>{studio ? 'Open High School Studio' : 'Start using Lulia'} <ArrowRight className="w-4 h-4" /></>}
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
        .ob-remove {
          flex-shrink: 0; width: 40px; height: 40px; border-radius: 10px; cursor: pointer;
          display: inline-flex; align-items: center; justify-content: center;
          background: white; border: 1px solid var(--border, #E7E5E4); color: var(--text-mid, #78716C);
        }
        .ob-remove:hover { color: #B91C1C; border-color: #B91C1C; }
        .ob-add {
          width: 100%; display: inline-flex; align-items: center; justify-content: center; gap: 6px;
          padding: 10px 12px; border-radius: 12px; cursor: pointer; font-size: 14px; font-weight: 700;
          background: transparent; border: 1px dashed var(--coral, #D86C52); color: var(--coral, #D86C52);
        }
        .ob-add:disabled { opacity: 0.45; cursor: default; }
        .ob-skip {
          background: none; border: none; padding: 0; cursor: pointer;
          font-size: 13px; text-decoration: underline; text-underline-offset: 2px;
          color: var(--text-light, #A8A29E);
        }
        .ob-skip:hover { color: var(--text-mid, #78716C); }
        .ob-remove:focus-visible, .ob-add:focus-visible, .ob-skip:focus-visible { outline: 2px solid var(--coral, #D86C52); outline-offset: 2px; }
        :global(.btn-primary) {
          display: inline-flex; align-items: center; gap: 8px;
          border: none; border-radius: 12px;
          padding: 10px 20px; font-size: 15px; font-weight: 700;
          cursor: pointer;
        }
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
    <div role="alert" className="text-sm rounded-md p-2 mt-4" style={{ background: '#FEF2F2', color: '#B91C1C' }}>
      {msg}
    </div>
  );
}

function friendly(err) {
  return plainError(err, "That didn't save. Try again in a moment.");
}
