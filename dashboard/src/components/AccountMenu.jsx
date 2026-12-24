'use client';
import { useState, useRef, useEffect, useId } from 'react';
import Link from 'next/link';
import Image from 'next/image';
import { LogOut, ChevronDown } from 'lucide-react';
import { useAuth } from './AuthContext';
import BrandMark from './BrandMark';
import { readerMenuItems } from '../lib/readerDiscovery.mjs';

// Global items + logout. Reachable in BOTH chrome modes: the HomeTopBar (top-right)
// and the Sidebar footer (inside an environment), so settings/billing are never
// stranded. variant controls which direction the menu opens.
const LINKS = [
  { label: 'Switch class', href: '/environments', icon: 'environments.svg' },
  { label: 'Manage classes', href: '/classes', icon: 'classes.png' },
  { label: 'Accommodations', href: '/accommodations', icon: 'accommodations.svg' },
  { label: 'Billing', href: '/billing', icon: 'calculator.png' },
  ...readerMenuItems,
  { label: 'Settings', href: '/settings', icon: 'settings.png' },
  { label: 'Send feedback', href: '/settings#feedback', icon: 'postit.png' },
];

const rowClasses = 'w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-semibold hover:bg-[var(--cream)] focus-visible:bg-[var(--cream)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-[var(--action-focus)]';

export default function AccountMenu({ variant = 'topbar', onNavigate }) {
  const { teacher, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const trigger = useRef(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    function outside(event) {
      if (!ref.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, [open]);

  function closeForNavigation() {
    setOpen(false);
    onNavigate?.();
  }

  function handleLogout() {
    closeForNavigation();
    void logout();
  }

  const links = teacher?.workspace_environment === 'high_school'
    ? [{ label: 'Courses and periods', href: '/studio', icon: 'classes.png' }, ...LINKS.filter(l => !['/classes', '/environments'].includes(l.href))]
    : LINKS;
  const name = teacher?.name?.trim() || 'Teacher';
  const parts = name.split(/\s+/);
  const initials = (parts.length === 1 ? parts : [parts[0], parts.at(-1)])
    .map(part => Array.from(part)[0]).join('').toUpperCase();
  const sub = teacher?.tier
    ? `${teacher.tier.charAt(0).toUpperCase()}${teacher.tier.slice(1)} plan`
    : (teacher?.email || '');
  const fromSidebar = variant === 'sidebar';

  return (
    <div ref={ref} className="relative min-w-0"
      onBlur={event => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={event => {
        if (open && event.key === 'Escape') {
          event.stopPropagation();
          setOpen(false);
          trigger.current?.focus();
        }
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-label={`Account menu for ${name}`}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen(o => !o)}
        className="max-w-full flex items-center gap-2 px-2 py-1.5 rounded-xl focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--action-focus)]"
        style={{ width: fromSidebar ? '100%' : 'auto', background: open ? 'var(--cream)' : 'transparent', cursor: 'pointer', border: 'none' }}
      >
        <span className="account-initials" aria-hidden="true">{initials}</span>
        <span className="min-w-0 truncate text-left leading-tight" style={{ flexGrow: fromSidebar ? 1 : 0 }}>
          <span className="block truncate text-sm font-bold" style={{ color: 'var(--text-dark)' }}>{name}</span>
          <span className="block truncate text-[11px]" style={{ color: 'var(--text-mid)' }}>{sub}</span>
        </span>
        <ChevronDown aria-hidden="true" className={`w-4 h-4 shrink-0 ${fromSidebar !== open ? 'rotate-180' : ''}`} style={{ color: 'var(--text-mid)' }} />
      </button>

      {open && (
        <nav id={panelId} aria-label="Account" className="p-1" style={{
          position: 'absolute',
          right: fromSidebar ? 'auto' : 0,
          left: fromSidebar ? 0 : 'auto',
          top: fromSidebar ? 'auto' : '100%',
          bottom: fromSidebar ? '100%' : 'auto',
          marginTop: fromSidebar ? 0 : 8,
          marginBottom: fromSidebar ? 8 : 0,
          width: 220, maxWidth: 'calc(100vw - 24px)', maxHeight: 'calc(100dvh - 84px)',
          background: 'var(--warm-card)', borderRadius: 12,
          border: '1px solid var(--border)', boxShadow: '0 8px 24px rgba(60,40,20,0.15)',
          zIndex: 60, overflowY: 'auto',
        }}>
          {links.filter(l => !l.reader || !fromSidebar).map(l => {
            const MenuLink = l.reader ? 'a' : Link;
            return (
              <MenuLink key={l.href} href={l.href} onClick={closeForNavigation}
                className={rowClasses} style={{ color: 'var(--text-dark)' }}>
                {l.reader ? <BrandMark /> : <Image src={`/icons/${l.icon}`} width={24} height={24} alt="" />}
                {l.label}
              </MenuLink>
            );
          })}
          <hr className="my-1 border-[var(--border)]" />
          <button type="button" onClick={handleLogout} className={rowClasses} style={{ color: 'var(--action-terracotta)' }}>
            <span className="w-6 h-6 flex items-center justify-center"><LogOut className="w-4 h-4" aria-hidden="true" /></span>
            Log out
          </button>
        </nav>
      )}
    </div>
  );
}
