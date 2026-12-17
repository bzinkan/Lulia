'use client';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { useAuth } from '@/components/AuthContext';
import { useBrowserTask } from '@/components/lulia/BrowserTaskContext';
import GoogleRecommendations from '@/components/integrations/GoogleRecommendations';
import { queuePlanningNote } from '@/lib/integrationHandoff.mjs';
import { useDashboardHome } from '@/lib/useDashboardHome';
import { useClassContext } from '@/components/ClassContext';
import styles from '@/components/dashboard/Fieldnotes.module.css';
import HeroBanner from '@/components/dashboard/HeroBanner';
import TodayLesson from '@/components/dashboard/TodayLesson';
import QuickActions from '@/components/dashboard/QuickActions';
import ClassMastery from '@/components/dashboard/ClassMastery';
import RecentActivity from '@/components/dashboard/RecentActivity';
import UpcomingCard from '@/components/dashboard/UpcomingCard';
import ReadyMadeThisWeek from '@/components/dashboard/ReadyMadeThisWeek';
import { MorningNote } from '@/components/lulia/LuliaToday';
import { useLulia } from '@/components/lulia/LuliaContext';
import ClassroomAlerts from '@/components/grading/ClassroomAlerts';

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
    <div className={`${styles.page} space-y-6 max-w-[1400px] mx-auto`}>
      <TodayLesson key={activeClassId || 'none'} />
      <MorningNote />
      <ClassroomAlerts key={activeClassId} classId={activeClassId} />
      {!lulia?.today && lulia?.failed && <HeroBanner data={data} loading={loading} />}
      <QuickActions />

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
