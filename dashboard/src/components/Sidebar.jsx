'use client';
import Image from 'next/image';
import BrandMark from './BrandMark';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { useState } from 'react';
import { Menu, X, NotebookPen, Users, Upload, ChevronLeft, FileText } from 'lucide-react';
import { useClassContext } from './ClassContext';
import AccountMenu from './AccountMenu';
import { useProductMode, isFullProduct } from '../lib/productMode';
import { useWorksheetLibraryEnabled } from '../lib/worksheetLibrary';
import { useLulia } from './lulia/LuliaContext';
import { menuMark } from '../lib/menuMarks.mjs';
import { readerMenuItems } from '../lib/readerDiscovery.mjs';

// `full: true` marks non-launch surfaces that only appear in "full" product
// mode. In launch mode (default) they are hidden, not removed. Flip the backend
// LULIA_PRODUCT_MODE=full to bring them back.
const navItems = [
  // The page a teacher opens each morning (Phase 167): today's lesson, its sheets, and what is waiting.
  { label: 'Today',       icon: 'dashboard.png',  href: '/dashboard' },
  // A folder for each class (Phase 56): its sheets, scans, grades and students.
  { label: 'Classes',     icon: 'classes.png',    href: '/classes' },
  { label: 'Curriculum',  icon: 'book.png',       href: '/curriculum' },
  { label: 'Week Plan',   icon: 'planner.png',    href: '/next-week', match: ['/next-week', '/planner'] },
  // The teacher's week (Phase 50): the plan's lessons, the materials, day types, own items.
  { label: 'Calendar',    icon: 'calendar.png',   href: '/calendar' },
  // Create (chat-first Phase 2) replaced Print & Go as the front door; /print-go redirects here.
  { label: 'Create',      icon: 'pen.png',        href: '/create', match: ['/create', '/print-go'] },
  // A quick game for the class that is open (Phase 152): run from the teacher's laptop, or printed.
  { label: 'Games',       icon: 'gamepad.png',    href: '/games' },
  // Scan & Grade is a button on Grades and in each class folder, so its page lights up Grades.
  { label: 'Grades',      icon: 'check.png',      href: '/grades', match: ['/grades', '/grading'] },
  { label: 'Library',     icon: 'library.png',    href: '/library' },
  ...readerMenuItems,
  // `flag` marks surfaces gated by a backend feature flag (worksheet_library).
  { label: 'Worksheets',  iconComponent: FileText, href: '/library/worksheets', flag: 'worksheet_library' },
  { label: 'Interactive', icon: 'interactive.png', href: '/interactive', full: true },
  { label: 'Prebuilt',    iconComponent: NotebookPen, href: '/prebuilt', full: true },
  { label: 'Community',   iconComponent: Users,  href: '/community', full: true },
  { label: 'My Uploads',  iconComponent: Upload, href: '/my-uploads', full: true },
  { label: 'Video Library', icon: 'video-camera.png', href: '/videos/library', full: true },
  { label: 'Analytics',   icon: 'chart.png',      href: '/analytics', full: true },
];

export default function Sidebar() {
  const pathname = usePathname();
  const { environment, activeClassId } = useClassContext();
  const studio = environment === 'high_school';
  const [open, setOpen] = useState(false);
  const mode = useProductMode();
  const worksheetLibraryOn = useWorksheetLibraryEnabled();
  // Only the open class's pending work belongs on its menu.
  const today = useLulia()?.today;

  // Don't show sidebar on admin pages
  if (pathname?.startsWith('/admin')) return null;

  // In launch mode, hide experimental/non-core surfaces (kept, just not linked).
  const items = (isFullProduct(mode) ? navItems : navItems.filter((it) => !it.full))
    .filter((it) => !it.flag || (it.flag === 'worksheet_library' && worksheetLibraryOn))
    .map(item => studio && item.href === '/classes'
      ? { ...item, label: 'Section folder', href: `/classes/${activeClassId}?tab=materials`, match: ['/classes'] }
      : item);
  // Longest matching href wins, so /library stays inactive on /library/worksheets.
  const activeHref = items
    .flatMap((it) => it.match || [it.href])
    .filter((href) => (href === '/' ? pathname === '/' : pathname?.startsWith(href)))
    .sort((a, b) => b.length - a.length)[0];

  return (
    <>
      {/* Mobile top bar */}
      <div
        className="cabinet-mobilebar md:hidden fixed top-0 left-0 right-0 h-14 flex items-center justify-between px-4 z-30"
        style={{ background: 'var(--warm-card)', borderBottom: '1px solid var(--border)' }}
      >
        <Link href={studio ? '/studio' : '/dashboard'} className="flex items-center gap-2">
          <BrandMark />
          <span className="font-serif text-lg" style={{ color: 'var(--text-dark)' }}>
            {studio ? 'High School Studio' : 'Lulia'}
          </span>
        </Link>
        <button type="button" onClick={() => setOpen(!open)} aria-label={open ? 'Close navigation' : 'Open navigation'}
          aria-controls="teacher-sidebar" aria-expanded={open} className="p-2" style={{ color: 'var(--text-mid)' }}>
          {open ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
        </button>
      </div>

      {/* Mobile overlay */}
      {open && <div className="md:hidden fixed inset-0 bg-black/30 z-30" onClick={() => setOpen(false)} />}

      {/* Sidebar */}
      <aside
        id="teacher-sidebar"
        className={`
          fixed top-0 left-0 h-full w-[240px] z-40
          transform transition-transform duration-200
          md:visible md:translate-x-0
          ${open ? 'visible translate-x-0' : 'invisible -translate-x-full'}
        `}
        style={{
          background: 'var(--cabinet-peacock)',
          borderRight: '1px solid var(--border)',
          boxShadow: '2px 0 20px var(--shadow)',
        }}
      >
        {/* Logo */}
        <div className="cabinet-rail-brand px-5 pt-6 pb-5">
          <Link href={studio ? '/studio' : '/dashboard'} className="flex items-center gap-3">
            <BrandMark />
            <div>
              <span className="font-serif text-[26px] leading-none" style={{ color: 'var(--text-dark)' }}>
                {studio ? 'High School Studio' : 'Lulia'}
              </span>
              <div className="text-[10px] font-semibold tracking-wider uppercase" style={{ color: 'var(--text-light)', marginTop: '-2px' }}>
                {studio ? 'Lulia Lesson Lab' : 'Lesson Lab'}
              </div>
            </div>
          </Link>
        </div>

        {/* Navigation */}
        <nav className="cabinet-rail-nav px-3 overflow-y-auto" style={{ maxHeight: 'calc(100vh - 130px - 80px)' }}>
          <Link
            href={studio ? '/studio' : '/environments'}
            onClick={() => setOpen(false)}
            className="flex items-center gap-2 px-3 py-2 mb-1 rounded-xl text-[13px] font-semibold"
            style={{ color: 'var(--text-light)' }}
            onMouseEnter={e => e.currentTarget.style.color = 'var(--coral)'}
            onMouseLeave={e => e.currentTarget.style.color = 'var(--text-light)'}
          >
            <ChevronLeft className="w-4 h-4" /> {studio ? 'Courses and periods' : 'Switch class'}
          </Link>
          <div className="space-y-1">
            {items.map((item) => {
              const matches = item.match || [item.href];
              const isActive = matches.includes(activeHref);
              const mark = menuMark(item.href, today?.waiting, today?.classroom_alerts);

              // Reader 1.7 validates the URL of the document that sent the check.
              const MenuLink = item.reader ? 'a' : Link;
              return (
                <MenuLink
                  key={item.href}
                  href={item.href}
                  onClick={() => setOpen(false)}
                  aria-current={isActive ? 'page' : undefined}
                  className={`icon-hover hover-slide relative flex items-center gap-3 px-3 py-2.5 rounded-xl text-[14px] ${isActive ? 'font-extrabold' : 'font-semibold'}`}
                  style={isActive
                    ? {
                        background: '#F4D080',
                        color: 'var(--text-dark)',
                      }
                    : {
                        color: '#E5EDDE',
                      }
                  }
                >
                  {isActive && <span aria-hidden="true" className="absolute left-0 h-[18px] w-[3px] rounded-full bg-[#2B6158]" />}
                  {item.reader ? <span className="w-8 flex justify-center"><BrandMark /></span> : item.icon ? (
                    <span
                      className={item.animate === 'printer' ? 'printer-anim' : ''}
                      style={{ width: 32, height: 32, display: 'inline-flex', alignItems: 'center', justifyContent: 'center' }}
                    >
                      <Image
                        src={`/icons/${item.icon}`}
                        alt=""
                        width={32}
                        height={32}
                        className="nav-icon-img"
                        onError={(e) => {
                          if (item.iconComponent) e.currentTarget.style.display = 'none';
                        }}
                        style={{ opacity: 1 }}
                      />
                      {item.iconComponent && (
                        <item.iconComponent
                          className="w-[20px] h-[20px] lucide-fallback"
                          style={{ color: isActive ? 'var(--text-dark)' : 'var(--coral)', display: 'none' }}
                          strokeWidth={2.25}
                        />
                      )}
                    </span>
                  ) : item.iconComponent ? (
                    <span
                      className={item.animate === 'printer' ? 'printer-anim' : ''}
                      style={{
                        width: 32, height: 32,
                        display: 'inline-flex', alignItems: 'center', justifyContent: 'center',
                        borderRadius: 8,
                        background: isActive ? 'transparent' : 'var(--cream)',
                      }}
                    >
                      <item.iconComponent
                        className="w-[18px] h-[18px]"
                        style={{ color: isActive ? 'var(--text-dark)' : 'var(--coral)' }}
                        strokeWidth={2.25}
                      />
                    </span>
                  ) : null}
                  {item.label}
                  {mark && (
                    <span className="ml-auto flex-shrink-0 rounded-full px-2 py-[1px] text-[11px] font-extrabold" title={mark.label}
                      style={{ background: '#FBEBC8', color: '#7A5410', border: '1px solid #E9D08F' }}>
                      <span aria-hidden="true">{mark.text}</span>
                      <span className="sr-only">, {mark.label}</span>
                    </span>
                  )}
                </MenuLink>
              );
            })}
          </div>
        </nav>

        {/* Account menu footer (global items + logout) */}
        <div
          className="cabinet-account absolute bottom-0 left-0 right-0 px-3 py-3"
          style={{ borderTop: '1px solid var(--border)' }}
        >
          <AccountMenu variant="sidebar" onNavigate={() => setOpen(false)} />
        </div>
      </aside>
    </>
  );
}
