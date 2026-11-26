'use client';

import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { ScanLine } from 'lucide-react';
import { useAuth } from '@/components/AuthContext';
import ShareReportPanel from '@/components/report-share/ShareReportPanel';
import { useBrowserTask } from '@/components/lulia/BrowserTaskContext';
import GoogleRecommendations from '@/components/integrations/GoogleRecommendations';
import { useReportShareConfig } from '@/lib/useReportShareConfig';
import { currentPlanningNote, queuePlanningNote } from '@/lib/integrationHandoff.mjs';
import { useScrollReveal } from '@/lib/useScrollReveal';
import { useDashboardHome } from '@/lib/useDashboardHome';
import { useClassContext } from '@/components/ClassContext';
import HeroBanner from '@/components/dashboard/HeroBanner';
import StatsGrid from '@/components/dashboard/StatsGrid';
import TodaySchedule from '@/components/dashboard/TodaySchedule';
import QuickActions from '@/components/dashboard/QuickActions';
import WeeklyActivityChart from '@/components/dashboard/WeeklyActivityChart';
import ClassMastery from '@/components/dashboard/ClassMastery';
import RecentActivity from '@/components/dashboard/RecentActivity';
import UpcomingCard from '@/components/dashboard/UpcomingCard';
import ReadyMadeThisWeek from '@/components/dashboard/ReadyMadeThisWeek';
import LuliaToday from '@/components/lulia/LuliaToday';
import { useLulia } from '@/components/lulia/LuliaContext';

export default function DashboardPage() {
  useScrollReveal();
  const { data, loading } = useDashboardHome();
  const { activeClass, activeClassId } = useClassContext();
  const { teacher } = useAuth();
  const router = useRouter();
  const lulia = useLulia();
  const reportConfig = useReportShareConfig();
  const browser = useBrowserTask();
  const [sharingClassId, setSharingClassId] = useState(null);
  const canShare = reportConfig.approvedProviders.length > 0 || reportConfig.allowSynthetic;
  useEffect(() => { setSharingClassId(null); }, [activeClassId]);
  // Lulia for Chrome opens /dashboard?report=extension when no Share a Report
  // is open; open it here so the panel can collect the reading.
  const extensionOn = reportConfig.extensionIds.length > 0;
  useEffect(() => {
    if (!activeClassId || !canShare || !extensionOn) return;
    const params = new URLSearchParams(window.location.search);
    if (params.get('report') !== 'extension') return;
    params.delete('report');
    const rest = params.toString();
    window.history.replaceState(window.history.state, '', window.location.pathname + (rest ? '?' + rest : '') + window.location.hash);
    setSharingClassId(activeClassId);
  }, [activeClassId, canShare, extensionOn]);

  function useInNextWeek(summary) {
    if (!queuePlanningNote(teacher?.teacher_id, activeClassId, summary)) return false;
    setSharingClassId(null);
    router.push('/next-week');
    return true;
  }

  return (
    <div className="space-y-6 max-w-[1400px] mx-auto">
      {/* Lulia's morning note and what is waiting */}
      <LuliaToday />

      {/* Active environment header */}
      {activeClass && (
        <div className="reveal">
          <h1 className="text-xl font-semibold" style={{ color: 'var(--text-dark)' }}>
            {activeClass.name}{' '}
            <span style={{ color: 'var(--text-light)', fontWeight: 400 }}>— Overview</span>
          </h1>
          <p className="text-sm" style={{ color: 'var(--text-mid)' }}>
            Grade {activeClass.grade_level} · {activeClass.subject}
          </p>
        </div>
      )}

      {activeClassId && canShare && (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={() => setSharingClassId(activeClassId)}
            className="inline-flex items-center gap-2 rounded-xl border border-stone-200 bg-white px-4 py-2 text-sm font-bold text-stone-800">
            <ScanLine className="h-4 w-4" aria-hidden /> Share a Report
          </button>
          {browser?.growthProviders.includes('ixl') &&
            <Link href="/dashboard/growth-reports" className="text-sm font-semibold underline">IXL class growth reports</Link>}
        </div>
      )}
      {activeClassId && sharingClassId === activeClassId && canShare && (
        <ShareReportPanel key={JSON.stringify([teacher?.teacher_id, activeClassId])} classId={activeClassId} className={activeClass?.name}
          planningNote={currentPlanningNote(teacher?.teacher_id, activeClassId)} {...reportConfig}
          onUseBrowserEvidence={browser ? fact => { setSharingClassId(null); return browser.task.evidence(fact); } : undefined}
          onClose={() => setSharingClassId(null)} onAddToNextWeek={useInNextWeek} onStageForNextWeek={useInNextWeek} />
      )}
      {activeClassId && (
        <GoogleRecommendations key={activeClassId} classId={activeClassId} onAddToNextWeek={useInNextWeek} />
      )}

      {/* The older greeting, only when Lulia's note could not load: never two greetings. */}
      {!lulia?.today && lulia?.failed && (
        <div className="reveal">
          <HeroBanner data={data} loading={loading} />
        </div>
      )}

      {/* Stats grid */}
      <div className="reveal">
        <StatsGrid data={data} loading={loading} />
      </div>

      {/* Main content: 2-column layout */}
      <div className="grid grid-cols-1 lg:grid-cols-[1fr_340px] gap-6">
        {/* Left column */}
        <div className="space-y-6">
          <div className="reveal">
            <TodaySchedule data={data} loading={loading} />
          </div>
          <div className="reveal">
            <QuickActions />
          </div>
        </div>

        {/* Right column */}
        <div className="space-y-6">
          <div className="reveal">
            <WeeklyActivityChart data={data} loading={loading} />
          </div>
          {/* Flag-gated; renders nothing when there is no plan this week. */}
          <ReadyMadeThisWeek />
        </div>
      </div>

      {/* Bottom grid: 3-column layout */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        <div className="reveal">
          <ClassMastery data={data} loading={loading} />
        </div>
        <div className="reveal">
          <RecentActivity data={data} loading={loading} />
        </div>
        <div className="reveal md:col-span-2 lg:col-span-1">
          <UpcomingCard data={data} loading={loading} />
        </div>
      </div>
    </div>
  );
}
