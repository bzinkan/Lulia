'use client';

import { useEffect, useRef, useState } from 'react';
import { ChevronRight, Plus } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import styles from '@/components/AccountPages.module.css';
import { useChangedSince, useCloseGuard } from '@/components/CloseGuard';

const profilePath = '/api/v1/accommodations/profiles';
const types = { iep: 'IEP', '504': '504', ell: 'ELL', gifted: 'Gifted', custom: 'Custom' };
const supports = {
  simplify_language: 'simpler language', visual_supports: 'visual supports',
  vocabulary_glossary: 'a vocabulary glossary', sentence_starters: 'sentence starters',
  larger_font: 'larger font', extra_answer_space: 'extra answer space',
  checklist_format: 'a checklist for multistep problems', increase_difficulty: 'higher difficulty',
  real_world_application: 'real-world applications',
};
const listFormat = new Intl.ListFormat('en-US', { style: 'long', type: 'conjunction' });
const capitalize = text => text.charAt(0).toUpperCase() + text.slice(1);
const isSet = value => value !== false && value !== null && value !== undefined && value !== '';
const profileName = profile => profile.is_default ? profile.name.replace(/^(IEP|504|ELL|Gifted)\s*—\s*/i, '') : profile.name;

function describeSetting(key, value) {
  switch (key) {
    case 'reduce_questions_pct': return value + '% fewer questions';
    case 'font_size_min': return 'minimum font size of ' + value;
    case 'reduce_answer_choices': return value + ' answer choices per multiple-choice question';
    case 'grade_level_adjust': return Math.abs(value) + ' grade level' + (Math.abs(value) === 1 ? '' : 's') + (value < 0 ? ' lower' : ' higher');
    case 'depth_of_knowledge': return 'depth of knowledge level ' + value;
    case 'add_extension_questions': return value + ' extension question' + (value === 1 ? '' : 's');
    default:
      if (supports[key]) return supports[key];
      return key.replaceAll('_', ' ') + (value === true ? '' : ' · ' + (typeof value === 'object' ? JSON.stringify(value) : value));
  }
}

function summary(profile) {
  const mods = profile.modifications || {};
  const phrases = Object.keys(mods).filter(key => isSet(mods[key]) && (supports[key] || key === 'add_extension_questions'))
    .map(key => describeSetting(key, mods[key]));
  const sentences = phrases.length ? [capitalize(listFormat.format(phrases)) + '.'] : [];
  if (mods.reduce_questions_pct > 0) sentences.push(describeSetting('reduce_questions_pct', mods.reduce_questions_pct) + '.');
  if (!sentences.length && Object.values(mods).some(isSet)) return Object.entries(mods).filter(([,v]) => isSet(v)).map(([k,v]) => capitalize(describeSetting(k,v))).join('. ') + '.';
  return sentences.join(' ') || 'No modifications selected.';
}

function ProfileList({ profiles, onOpen, builtIn }) {
  return (
    <div className={styles.panel}>
      <div className={styles.columns} aria-hidden="true"><span>Profile</span><span>What changes</span></div>
      <ul>
        {profiles.map(profile => (
          <li className={styles.profileRow} key={profile.profile_id}>
            <div className={styles.profileTitle}><span className={styles.badge} data-type={profile.type}>{types[profile.type] || profile.type}</span><strong>{profileName(profile)}</strong></div>
            <p className={styles.summary}>{summary(profile)}</p>
            <button className={styles.rowButton} onClick={() => onOpen(profile)}
              aria-label={(builtIn ? 'See details for ' : 'Edit ') + profile.name}>
              {builtIn ? 'Details' : 'Edit'} <ChevronRight size={14} aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function ProfileDialog({ profile, onClose, onSaved }) {
  const dialog = useRef(null);
  const [form, setForm] = useState(() => ({ name: profile?.name || '', type: profile?.type || 'custom', modifications: { ...profile?.modifications } }));
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const editing = !!profile;
  const readOnly = profile?.is_default;
  const changed = useChangedSince(form);
  const { requestClose, guard } = useCloseGuard(!readOnly && changed, onClose,
    { what: editing ? 'your changes to this profile' : 'this profile', inline: true });

  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);

  async function save(event) {
    event.preventDefault();
    if (busy || readOnly) return;
    const name = form.name.trim();
    if (!name && !confirmDelete) {
      setError('Enter a profile name.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const path = editing ? profilePath + '/' + profile.profile_id : profilePath;
      if (confirmDelete) {
        await apiFetch(path, { method: 'DELETE' });
        onSaved(profile, 'deleted');
      } else {
        const payload = { ...form, name };
        const saved = await apiFetch(path, { method: editing ? 'PUT' : 'POST', body: JSON.stringify(payload) });
        onSaved({ ...payload, profile_id: saved.profile_id, is_default: false }, 'saved');
      }
    } catch {
      setError(confirmDelete ? 'Could not delete this profile. It may still be assigned to a student.' : 'Could not save this profile. Please try again.');
      setBusy(false);
    }
  }

  function toggle(key, checked) {
    setForm(old => {
      const modifications = { ...old.modifications };
      if (checked) modifications[key] = true;
      else delete modifications[key];
      return { ...old, modifications };
    });
  }

  return (
    <dialog ref={dialog} className={styles.dialog} aria-labelledby="profile-title"
      onCancel={e => { e.preventDefault(); if (!busy) requestClose(); }}>
      {readOnly ? <>
        <span className={styles.badge} data-type={profile.type}>{types[profile.type] || profile.type}</span>
        <h2 id="profile-title">{profileName(profile)}</h2>
        <ul>{Object.entries(form.modifications).filter(([,value]) => isSet(value)).map(([key,value]) =>
          <li key={key}>{capitalize(describeSetting(key, value))}</li>)}</ul>
        <div className={styles.actions}><button className={'action-secondary ' + styles.button} onClick={onClose}>Close</button></div>
      </> : <form onSubmit={save}>
        <h2 id="profile-title">{confirmDelete ? 'Delete profile?' : editing ? 'Edit profile' : 'New profile'}</h2>
        {confirmDelete ? <p>Remove {profile.name} from your profiles?</p> : <>
          <label className={styles.field}>Profile name
            <input required autoFocus value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} placeholder="e.g. Reading with visuals" />
          </label>
          <label className={styles.field}>Type
            <select value={form.type} onChange={e => setForm({ ...form, type: e.target.value })}>
              {Object.entries(types).map(([value,label]) => <option key={value} value={value}>{label}</option>)}
              {!types[form.type] && <option value={form.type}>{form.type}</option>}
            </select>
          </label>
          <fieldset><legend>Modifications</legend><div className={styles.checks}>
            {Object.entries(supports).map(([key,label]) => <label key={key}>
              <input type="checkbox" checked={!!form.modifications[key]} onChange={e => toggle(key, e.target.checked)} />{capitalize(label)}
            </label>)}
          </div></fieldset>
          {Object.entries(form.modifications).some(([k,v]) => !supports[k] && isSet(v)) && <ul className={styles.hint}>
            {Object.entries(form.modifications).filter(([k,v]) => !supports[k] && isSet(v)).map(([k,v]) =>
              <li key={k}>{capitalize(describeSetting(k,v))}</li>)}</ul>}
        </>}
        {error && <p className={styles.error} role="alert">{error}</p>}
        <div className={styles.actions}>
          {editing && !confirmDelete && <button type="button" disabled={busy} className={styles.rowButton + ' ' + styles.danger}
            onClick={() => { setError(''); setConfirmDelete(true); }}>Delete</button>}
          <button type="button" disabled={busy} className={'action-secondary ' + styles.button}
            onClick={() => { if (confirmDelete) { setError(''); setConfirmDelete(false); } else requestClose(); }}>{confirmDelete ? 'Keep profile' : 'Cancel'}</button>
          <button disabled={busy} className={'action-primary ' + styles.button}>{confirmDelete ? 'Delete profile' : editing ? 'Save changes' : 'Create profile'}</button>
        </div>
      </form>}
      {guard}
    </dialog>
  );
}

export default function AccommodationsPage() {
  const [profiles, setProfiles] = useState(null);
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [dialog, setDialog] = useState(null);
  const [status, setStatus] = useState('');
  const newButton = useRef(null);
  const opener = useRef(null);

  useEffect(() => {
    let active = true;
    setLoadError(false);
    apiFetch(profilePath).then(data => { if (active) setProfiles(data.profiles); })
      .catch(() => { if (active) setLoadError(true); });
    return () => { active = false; };
  }, [attempt]);

  function openProfile(profile) {
    opener.current = document.activeElement;
    setDialog({ profile });
  }

  function closeProfile() {
    setDialog(null);
    requestAnimationFrame(() => {
      const target = opener.current?.isConnected ? opener.current : newButton.current;
      target?.focus();
    });
  }

  function onSaved(profile, action) {
    setProfiles(list => {
      const others = list.filter(p => p.profile_id !== profile.profile_id);
      if (action === 'deleted') return others;
      return [...others, profile];
    });
    setStatus(profile.name + (action === 'deleted' ? ' deleted.' : ' saved.'));
    closeProfile();
  }

  const builtIn = (profiles || []).filter(p => p.is_default);
  const custom = (profiles || []).filter(p => !p.is_default).sort((a,b) => a.name.localeCompare(b.name));
  return (
    <div className={styles.workspace}>
      <header className={styles.header}>
        <div className={styles.heading}><img src="/icons/accommodations.svg" alt="" /><div>
          <h1 className={styles.title}>Accommodations</h1><p className={styles.lead}>Each profile adapts an assignment and keeps the original template.</p>
        </div></div>
        <button ref={newButton} disabled={!profiles} className={'action-primary ' + styles.button} onClick={() => openProfile(null)}>
          <Plus size={16} aria-hidden="true" /> New profile
        </button>
      </header>
      {loadError ? <div role="alert">Could not load profiles. <button className={styles.rowButton} onClick={() => setAttempt(n => n + 1)}>Try again</button></div> :
        !profiles ? <p role="status">Loading profiles…</p> : <>
          <section className={styles.section}>
            <div className={styles.sectionHeading}><h2>Built-in profiles</h2><span className={styles.count}>{builtIn.length}</span></div>
            <ProfileList profiles={builtIn} builtIn onOpen={openProfile} />
          </section>
          <section className={styles.section}>
            <div className={styles.sectionHeading}><h2>Your profiles</h2><span className={styles.count}>{custom.length}</span></div>
            {custom.length ? <ProfileList profiles={custom} onOpen={openProfile} /> :
              <p className={styles.empty}>Profiles you create will appear here.</p>}
          </section>
        </>}
      <span role="status" className="sr-only">{status}</span>
      {dialog && <ProfileDialog profile={dialog.profile} onClose={closeProfile} onSaved={onSaved} />}
    </div>
  );
}
