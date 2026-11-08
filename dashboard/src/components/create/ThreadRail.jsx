'use client';
import { Plus, MessageSquare } from 'lucide-react';

function when(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const today = new Date();
  const sameDay = d.toDateString() === today.toDateString();
  if (sameDay) return d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  return d.toLocaleDateString([], { month: 'short', day: 'numeric' });
}

/**
 * The last 20 Create threads, newest first, so a teacher can come back to
 * Tuesday's sheet. Pure presentation; the page owns the data.
 */
export default function ThreadRail({ threads, activeId, onSelect, onNew, className = '' }) {
  return (
    <aside
      className={`rounded-card flex flex-col overflow-hidden ${className}`}
      style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}
    >
      <div className="flex items-center justify-between px-3 py-2.5" style={{ borderBottom: '1px solid var(--border)' }}>
        <span className="text-[11px] font-extrabold uppercase tracking-wider" style={{ color: 'var(--text-light)' }}>
          Threads
        </span>
        <button
          type="button"
          onClick={onNew}
          className="flex items-center gap-1 text-[12px] font-bold px-2 py-1 rounded-lg"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}
        >
          <Plus className="w-3.5 h-3.5" /> New
        </button>
      </div>
      <div className="flex-1 overflow-y-auto">
        {threads.length === 0 && (
          <p className="px-3 py-4 text-[12px]" style={{ color: 'var(--text-light)' }}>
            Your conversations show up here.
          </p>
        )}
        {threads.map((t) => {
          const active = t.thread_id === activeId;
          return (
            <button
              key={t.thread_id}
              type="button"
              onClick={() => onSelect(t.thread_id)}
              className="w-full text-left px-3 py-2.5 flex items-start gap-2 transition-colors"
              style={{
                background: active ? 'var(--cream)' : 'transparent',
                borderLeft: active ? '3px solid var(--coral)' : '3px solid transparent',
              }}
            >
              <MessageSquare className="w-3.5 h-3.5 mt-0.5 shrink-0" style={{ color: active ? 'var(--coral)' : 'var(--text-light)' }} />
              <span className="min-w-0 flex-1">
                <span className="block text-[12.5px] font-bold truncate" style={{ color: 'var(--text-dark)' }}>
                  {t.title || 'Untitled'}
                </span>
                <span className="block text-[11px]" style={{ color: 'var(--text-light)' }}>
                  {when(t.updated_at)}{t.artifact_count ? ` · ${t.artifact_count} sheet${t.artifact_count > 1 ? 's' : ''}` : ''}
                </span>
              </span>
            </button>
          );
        })}
      </div>
    </aside>
  );
}
