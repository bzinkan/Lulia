'use client';
// The responses to a Google Forms quiz that Lulia could not give to a student (Phase 205): a nickname, a first name two
// students share, no name at all. The teacher says whose each one is, and Lulia remembers the name for the next quiz
// once the paper is approved. Nothing here is a guess (decision 62).
import { useState } from 'react';
import { ExternalLink, Loader2 } from 'lucide-react';
import GoogleIcon from '@/components/GoogleIcon';
import { allowedGoogleUrl } from '@/lib/integrationHandoff.mjs';
import { elsewhereLine, responseName, withoutResponse } from '@/lib/classroomGrading.mjs';

const card = { background: 'var(--warm-card)', border: '1px solid var(--border)', borderRadius: 14 };

function when(iso) {
  const sent = iso ? new Date(iso) : null;
  return sent && !Number.isNaN(sent.getTime())
    ? sent.toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) : '';
}

export default function FormResponses({ form, papers, busy, onPlace }) {
  const [chosen, setChosen] = useState({});          // {response: the student's row}
  const loose = form?.loose || [];
  const elsewhere = elsewhereLine(form);
  if (!loose.length) {
    return elsewhere ? <p className="text-[12.5px] mb-3" style={{ color: 'var(--text-mid)' }}>{elsewhere}</p> : null;
  }
  const open = withoutResponse(papers);
  return (
    <section aria-label="Responses to place" className="p-4 mb-3" style={card}>
      <h3 className="text-[15px] font-bold" style={{ color: 'var(--text-dark)' }}>
        Whose {loose.length === 1 ? 'response is this' : 'responses are these'}?
      </h3>
      <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>
        The name on {loose.length === 1 ? 'this one' : 'these'} does not fit one student in this class. Choose the student, and Lulia
        grades it as theirs. {elsewhere}
      </p>
      <ul>
        {loose.map((response) => {
          const url = allowedGoogleUrl(response.url);
          const row = open.find((p) => p.id === chosen[response.response_id]);
          const working = busy === `place:${response.response_id}`;
          const name = responseName(response);
          return (
            <li key={response.response_id} className="py-2.5 mt-2 flex flex-wrap items-center gap-3" style={{ borderTop: '1px solid var(--border)' }}>
              <span className="flex-1 min-w-[200px] text-[13px]">
                <b style={{ color: 'var(--text-dark)' }}>{name}</b>
                <span className="block text-[12px]" style={{ color: 'var(--text-light)' }}>
                  {[response.name && response.email, when(response.sent)].filter(Boolean).join(' · ')}
                </span>
              </span>
              {url && (
                <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[12.5px] underline" style={{ color: 'var(--teal)' }}>
                  <GoogleIcon product="forms" size={16} /> Open response <ExternalLink className="w-3 h-3" aria-hidden />
                </a>
              )}
              <select value={row ? row.id : ''} disabled={!!busy || !open.length} aria-label={`Student for ${name}`}
                onChange={(e) => setChosen((prev) => ({ ...prev, [response.response_id]: e.target.value }))}
                className="rounded-lg px-2.5 py-1.5 text-[13px]" style={{ border: '1px solid var(--border)', background: 'white', color: 'var(--text-dark)' }}>
                <option value="">{open.length ? 'Choose a student' : 'Every student has a response'}</option>
                {open.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
              <button type="button" disabled={!!busy || !row} onClick={() => onPlace(response.response_id, row)}
                className="action-primary inline-flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-[13px] font-bold disabled:opacity-50">
                {working && <Loader2 className="w-4 h-4 animate-spin" aria-hidden />} Grade as theirs
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
