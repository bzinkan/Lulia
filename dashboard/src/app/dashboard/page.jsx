'use client';
// Today (Phase 166): the page a teacher opens each morning. Lulia's note, then today's lesson with its sheets and
// their Print buttons beside what is waiting. What the class has done so far is folded underneath; the running
// totals that used to lead the page (students, assignments, credits, a week's activity) are gone, because a count
// of what is stored tells a teacher nothing to do.

import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { useAuth } from '@/components/AuthContext';
import { useBrowserTask } from '@/components/lulia/BrowserTaskContext';
import GoogleRecommendations from '@/components/integrations/GoogleRecommendations';
import { queuePlanningNote } from '@/lib/integrationHandoff.mjs';
import { useDashboardHome } from '@/lib/useDashboardHome';
import { useClassContext } from '@/components/ClassContext';
import HeroBanner from '@/components/dashboard/HeroBanner';
import TodayLesson from '@/components/dashboard/TodayLesson';
import QuickActions from '@/components/dashboard/QuickActions';
import ClassMastery from '@/components/dashboard/ClassMastery';
import RecentActivity from '@/components/dashboard/RecentActivity';
import UpcomingCard from '@/components/dashboard/UpcomingCard';
import ReadyMadeThisWeek from '@/components/dashboard/ReadyMadeThisWeek';
import { MorningNote, WaitingList } from '@/components/lulia/LuliaToday';
import { useLulia } from '@/components/lulia/LuliaContext';

export default function DashboardPage() {
  const { data, loading } = useDashboardHome();
  const { activeClassId } = useClassContext();
  const { teacher } = useAuth();
  const router = useRouter();
  const lulia = useLulia();
  const browser = useBrowserTask();

  function useInNextWeek(summary) {
    if (!queuePlanningNote(teacher?.teacher_id, activeClassId, summary)) return false;
    router.push('/next-week');
    return true;
  }

  return (
    <div className="space-y-6 max-w-[1400px] mx-auto">
      {/* Lulia's morning note. The older greeting shows only when the note could not load: never two greetings. */}
      <MorningNote />
      {!lulia?.today && lulia?.failed && <HeroBanner data={data} loading={loading} />}

      {/* Today's lesson beside what is waiting. The two sit side by side when the page is wide enough for both, and the
          lesson comes first when it is not (Lulia's panel takes its width from the page, so this follows the room left). */}
      <div className="flex flex-wrap items-start gap-6">
        <div className="min-w-0" style={{ flex: '3 1 440px' }}>
          <TodayLesson key={activeClassId || 'none'} />
        </div>
        <div className="min-w-0 space-y-6" style={{ flex: '1 1 300px' }}>
          <WaitingList />
          <QuickActions />
        </div>
      </div>

      {activeClassId && browser?.growthProviders.includes('ixl') && (
        <Link href="/dashboard/growth-reports" className="text-sm font-semibold underline">IXL class growth reports</Link>
      )}
      {activeClassId && (
        <GoogleRecommendations key={activeClassId} classId={activeClassId} onAddToNextWeek={useInNextWeek} />
      )}
      {/* Flag-gated; renders nothing when there is no plan this week. */}
      <ReadyMadeThisWeek />

      <details className="today-more rounded-card" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <summary className="cursor-pointer select-none px-5 py-3.5 text-[14px] font-extrabold" style={{ color: 'var(--text-dark)' }}>
          More about this class
          <span className="ml-2 text-[13px] font-semibold" style={{ color: 'var(--text-light)' }}>Mastery by standard, recent activity and what is coming up</span>
        </summary>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 px-5 pb-5">
          <ClassMastery data={data} loading={loading} />
          <RecentActivity data={data} loading={loading} />
          <div className="md:col-span-2 lg:col-span-1">
            <UpcomingCard data={data} loading={loading} />
          </div>
        </div>
      </details>
    </div>
  );
}
