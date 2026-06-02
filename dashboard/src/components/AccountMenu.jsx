'use client';
import { useState, useRef, useEffect } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { useRouter } from 'next/navigation';
import { Settings, CreditCard, Accessibility, GraduationCap, Grid3x3, LogOut, ChevronDown } from 'lucide-react';
import { useAuth } from './AuthContext';

// Global items + logout. Reachable in BOTH chrome modes: the HomeTopBar (top-right)
// and the Sidebar footer (inside an environment), so settings/billing are never
// stranded. variant controls which direction the menu opens.
const LINKS = [
  { label: 'All environments', href: '/environments', icon: Grid3x3 },
  { label: 'Manage classes', href: '/classes', icon: GraduationCap },
  { label: 'Accommodations', href: '/accommodations', icon: Accessibility },
  { label: 'Billing & credits', href: '/billing', icon: CreditCard },
  { label: 'Settings', href: '/settings', icon: Settings },
];

export default function AccountMenu({ variant = 'topbar' }) {
  const { teacher, logout } = useAuth();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);

  useEffect(() => {
    function onClick(e) { if (ref.current && !ref.current.contains(e.target)) setOpen(false); }
    if (open) document.addEventListener('mousedown', onClick);
    return () => document.removeEventListener('mousedown', onClick);
  }, [open]);

  function handleLogout() {
    setOpen(false);
    logout?.();
    router.replace('/login');
  }

  const name = teacher?.name || 'Teacher';
  const sub = teacher?.tier
    ? `${teacher.tier.charAt(0).toUpperCase()}${teacher.tier.slice(1)} plan`
    : (teacher?.email || '');
  const fromSidebar = variant === 'sidebar';

  return (
    <div ref={ref} style={{ position: 'relative' }}>
      <button
        onClick={() => setOpen(o => !o)}
        className="flex items-center gap-2 px-2 py-1.5 rounded-xl"
        style={{ width: fromSidebar ? '100%' : 'auto', background: open ? 'var(--cream)' : 'transparent', cursor: 'pointer', border: 'none' }}
      >
        <Image src="/icons/avatar.png" alt="" width={36} height={36} className="rounded-full" style={{ border: '2px solid var(--border)' }} />
        <div style={{ textAlign: 'left', lineHeight: 1.15, flex: fromSidebar ? 1 : 'none' }}>
          <div className="text-sm font-bold" style={{ color: 'var(--text-dark)' }}>{name}</div>
          <div className="text-[11px]" style={{ color: 'var(--text-light)' }}>{sub}</div>
        </div>
        <ChevronDown className="w-4 h-4" style={{ color: 'var(--text-light)' }} />
      </button>

      {open && (
        <div style={{
          position: 'absolute',
          right: fromSidebar ? 'auto' : 0,
          left: fromSidebar ? 0 : 'auto',
          top: fromSidebar ? 'auto' : '100%',
          bottom: fromSidebar ? '100%' : 'auto',
          marginTop: fromSidebar ? 0 : 8,
          marginBottom: fromSidebar ? 8 : 0,
          minWidth: 220, background: 'var(--warm-card)', borderRadius: 12,
          border: '1px solid var(--border)', boxShadow: '0 8px 24px rgba(60,40,20,0.15)',
          zIndex: 60, overflow: 'hidden',
        }}>
          {LINKS.map(l => (
            <Link key={l.href} href={l.href} onClick={() => setOpen(false)}
              className="flex items-center gap-2.5 px-4 py-2.5 text-sm"
              style={{ color: 'var(--text-dark)' }}
              onMouseEnter={e => e.currentTarget.style.background = 'var(--cream)'}
              onMouseLeave={e => e.currentTarget.style.background = 'transparent'}>
              <l.icon className="w-4 h-4" style={{ color: 'var(--text-light)' }} /> {l.label}
            </Link>
          ))}
          <button onClick={handleLogout}
            className="w-full flex items-center gap-2.5 px-4 py-2.5 text-sm"
            style={{ color: '#EF4444', background: 'transparent', border: 'none', borderTop: '1px solid var(--border)', cursor: 'pointer' }}
            onMouseEnter={e => e.currentTarget.style.background = 'var(--cream)'}
            onMouseLeave={e => e.currentTarget.style.background = 'transparent'}>
            <LogOut className="w-4 h-4" /> Log out
          </button>
        </div>
      )}
    </div>
  );
}
