import Link from 'next/link';

export const LEGAL_UPDATED = 'November 22, 2026';
const SUPPORT_EMAIL = process.env.NEXT_PUBLIC_SUPPORT_EMAIL || '';

export function ContactLine() {
  if (SUPPORT_EMAIL) {
    return <a href={`mailto:${SUPPORT_EMAIL}`} className="underline" style={{ color: 'var(--coral, #D86C52)' }}>{SUPPORT_EMAIL}</a>;
  }
  return <span>the support address we will publish here before Lulia opens to the public</span>;
}

export function LegalSection({ title, children }) {
  return (
    <section className="mb-8">
      <h2 className="font-serif text-2xl mb-3" style={{ color: 'var(--text-dark, #3D2B1F)' }}>{title}</h2>
      <div className="space-y-3 text-[15px] leading-relaxed" style={{ color: 'var(--text-mid, #6B5344)' }}>
        {children}
      </div>
    </section>
  );
}

export function LegalList({ items }) {
  return (
    <ul className="list-disc pl-5 space-y-1.5">
      {items.map((item) => <li key={item}>{item}</li>)}
    </ul>
  );
}

export default function LegalPage({ title, intro, updated = LEGAL_UPDATED, children }) {
  return (
    <div className="min-h-screen px-4 py-10" style={{ background: 'var(--warm-bg, #F5EDE0)' }}>
      <main className="max-w-2xl mx-auto rounded-card p-7 sm:p-10"
        style={{ background: 'var(--warm-card, #FFFAF3)', border: '1px solid var(--border, #E8DDD0)' }}>
        <Link href="/" className="font-serif text-xl" style={{ color: 'var(--coral, #D86C52)' }}>Lulia Lesson Lab</Link>
        <h1 className="font-serif text-4xl mt-6 mb-2" style={{ color: 'var(--text-dark, #3D2B1F)' }}>{title}</h1>
        <p className="text-sm mb-6" style={{ color: 'var(--text-light, #9A8678)' }}>Last updated {updated}</p>
        <p className="text-[15px] leading-relaxed mb-8" style={{ color: 'var(--text-mid, #6B5344)' }}>{intro}</p>
        {children}
        <nav className="pt-6 flex gap-4 text-sm" style={{ borderTop: '1px solid var(--border, #E8DDD0)', color: 'var(--text-light, #9A8678)' }}>
          <Link href="/" className="hover:underline">Home</Link>
          <Link href="/privacy" className="hover:underline">Privacy</Link>
          <Link href="/terms" className="hover:underline">Terms</Link>
          <Link href="/login" className="hover:underline">Sign in</Link>
        </nav>
      </main>
    </div>
  );
}
