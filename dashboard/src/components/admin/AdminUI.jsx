'use client';

export function PageTitle({ title, subtitle, children }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-6">
      <div>
        <h1 className="font-serif text-3xl" style={{ color: 'var(--text-dark)' }}>{title}</h1>
        {subtitle && <p className="text-sm mt-1" style={{ color: 'var(--text-mid)' }}>{subtitle}</p>}
      </div>
      {children}
    </div>
  );
}

export function Card({ title, action, className = '', children }) {
  return (
    <section className={`rounded-[14px] p-5 ${className}`}
      style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      {(title || action) && (
        <div className="flex items-center justify-between gap-3 mb-3">
          {title && <h2 className="font-serif text-lg" style={{ color: 'var(--text-dark)' }}>{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  );
}

const DOTS = { coral: 'var(--coral)', sage: 'var(--sage)', teal: 'var(--teal)', mustard: 'var(--mustard)' };

export function Stat({ label, value, hint, dot = 'teal' }) {
  return (
    <div className="rounded-[14px] p-4" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
      <p className="flex items-center gap-1.5 text-xs font-bold" style={{ color: 'var(--text-mid)' }}>
        <span className="w-2 h-2 rounded-full" style={{ background: DOTS[dot] }} aria-hidden="true" />
        {label}
      </p>
      <p className="text-3xl font-extrabold mt-1" style={{ color: 'var(--text-dark)' }}>{value}</p>
      {hint && <p className="text-xs mt-0.5" style={{ color: 'var(--text-light)' }}>{hint}</p>}
    </div>
  );
}

export function Row({ label, value }) {
  return (
    <div className="flex justify-between gap-3 py-1.5 text-sm">
      <span style={{ color: 'var(--text-mid)' }}>{label}</span>
      <span className="font-bold text-right" style={{ color: 'var(--text-dark)' }}>{value}</span>
    </div>
  );
}

const PILLS = {
  active: { background: '#E3F0EA', color: '#3E6B59', label: 'Active' },
  suspended: { background: '#FBE3DC', color: '#9C3F29', label: 'Suspended' },
  pending: { background: '#FBF3DD', color: '#7A5B12', label: 'Waiting' },
  approved: { background: '#E3F0EA', color: '#3E6B59', label: 'Approved' },
  declined: { background: '#F1E9E1', color: '#6B5344', label: 'Declined' },
};

export function StatusPill({ status }) {
  const pill = PILLS[status] || { background: '#F1E9E1', color: '#6B5344', label: status };
  return (
    <span className="inline-block text-xs font-bold px-2 py-0.5 rounded-full"
      style={{ background: pill.background, color: pill.color }}>
      {pill.label}
    </span>
  );
}

export function Button({ tone = 'plain', className = '', ...props }) {
  const tones = {
    primary: { background: 'var(--coral)', color: '#fff', border: '1px solid var(--coral)' },
    good: { background: 'var(--sage)', color: '#fff', border: '1px solid var(--sage)' },
    danger: { background: '#fff', color: '#9C3F29', border: '1px solid #E7B9AB' },
    plain: { background: '#fff', color: 'var(--text-dark)', border: '1px solid var(--border)' },
  };
  return (
    <button {...props}
      className={`text-sm font-bold rounded-lg px-3 py-1.5 transition-opacity hover:opacity-85 disabled:opacity-50 disabled:cursor-not-allowed ${className}`}
      style={tones[tone]} />
  );
}

export function Loading() {
  return (
    <div className="space-y-4 animate-pulse" role="status" aria-label="Loading">
      {[1, 2, 3].map((i) => <div key={i} className="h-24 rounded-[14px]" style={{ background: 'rgba(255,255,255,0.55)' }} />)}
    </div>
  );
}

export function Empty({ children }) {
  return <p className="text-sm py-6 text-center" style={{ color: 'var(--text-light)' }}>{children}</p>;
}

export function ErrorNote({ children }) {
  if (!children) return null;
  return (
    <p role="alert" className="text-sm rounded-lg px-3 py-2 mb-4"
      style={{ background: '#FBEAE5', color: '#9C3F29', border: '1px solid #F0C8BB' }}>
      {children}
    </p>
  );
}

export function timeAgo(value) {
  if (!value) return 'Never';
  const seconds = Math.max(0, (Date.now() - new Date(value).getTime()) / 1000);
  if (seconds < 60) return 'Just now';
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} hr ago`;
  if (seconds < 86400 * 30) return `${Math.floor(seconds / 86400)} days ago`;
  return new Date(value).toLocaleDateString();
}

export function money(value) {
  const n = Number(value || 0);
  if (n > 0 && n < 0.01) return '<$0.01';
  return `$${n.toFixed(2)}`;
}
