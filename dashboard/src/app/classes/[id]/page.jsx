'use client';
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import {
  ArrowLeft, CalendarDays, CheckCircle, ChevronRight, FileText, Loader2, ScanLine, Upload, Users,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { fromClassFolder } from '@/lib/materialView.mjs';
import { studioGrade } from '@/lib/studio.mjs';
import { useClassContext } from '@/components/ClassContext';
import OwnSheetUpload from '@/components/ownSheets/OwnSheetUpload';
import ClassListEditor from '@/components/classes/ClassListEditor';
import ClassMaterials from '@/components/classes/ClassMaterials';
import { SubjectIcon } from '@/lib/subjectIcons';
import MaterialBadge from '@/components/MaterialBadge';
import { inLessonOrder } from '@/lib/materialKinds.mjs';
import ImportedReports from '@/components/report-share/ImportedReports';
import {enabledReportFolders} from '@/lib/growthReportLinks.mjs';
import {useReportShareConfig} from '@/lib/useReportShareConfig';
import ClassFiles from '@/components/exports/ClassFiles';
import Gradebook from '@/components/gradebook/Gradebook';
import {
  addDays, apiError, currentSchoolWeek, DAY_TYPE_BY_ID, fromIso, iso, materialKind,
} from '@/components/calendar/calendarShared';

const TABS = [
  { id: 'week', label: 'This week', Icon: CalendarDays },
  { id: 'materials', label: 'Materials', Icon: FileText },
  { id: 'scans', label: 'Scans', Icon: ScanLine },
  { id: 'grades', label: 'Grades', Icon: CheckCircle },
  { id: 'reports', label: 'Reports', Icon: FileText },
  { id: 'students', label: 'Students', Icon: Users },
];
const panel = { background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' };

function Empty({ children, action }) {
  return (
    <div className="fn-work-empty rounded-card p-10 text-center" style={panel}>
      <p className="text-[13.5px]" style={{ color: 'var(--text-mid)' }}>{children}</p>
      {action}
    </div>
  );
}

function Loading() {
  return <div className="py-12 flex justify-center"><Loader2 className="w-5 h-5 animate-spin" style={{ color: 'var(--coral)' }} /></div>;
}

function useTabData(url) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const load = useCallback(() => {
    setError(null);
    return apiFetch(url).then(setData).catch((e) => setError(apiError(e)));
  }, [url]);
  useEffect(() => { setData(null); load(); }, [load]);
  return { data, error, load };
}

function Week({ classId }) {
  const { environment } = useClassContext();
  const start = useMemo(() => currentSchoolWeek(), []);
  const { data, error } = useTabData(`/api/v1/teacher-calendar/days?class_id=${classId}&start=${iso(start)}&end=${iso(addDays(start, 4))}`);
  if (error) return <p className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>;
  if (!data) return <Loading />;
  const today = iso(new Date());
  return (
    <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5">
      {data.days.map((day) => {
        const off = day.school && !day.school.is_school_day;
        return (
          <section key={day.date} className="rounded-xl p-3 min-h-[150px]" style={{ ...panel, borderColor: day.date === today ? 'var(--coral)' : 'var(--border)', borderWidth: day.date === today ? 1.5 : 1 }}>
            <h3 className="text-[12px] font-extrabold uppercase tracking-wider mb-1.5" style={{ color: day.date === today ? 'var(--coral)' : 'var(--text-light)' }}>
              {fromIso(day.date).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' })}
            </h3>
            {off ? (
              <p className="text-[12.5px] font-semibold" style={{ color: DAY_TYPE_BY_ID[day.school.day_type]?.color || 'var(--text-light)' }}>
                {day.school.label || DAY_TYPE_BY_ID[day.school.day_type]?.label || 'No school'}
              </p>
            ) : (
              <>
                {day.lesson
                  ? <p className="font-serif text-[14px] leading-tight mb-1.5" style={{ color: 'var(--text-dark)' }}>{day.lesson.title}</p>
                  : <p className="text-[12px] mb-1.5" style={{ color: 'var(--text-light)' }}>No lesson planned</p>}
                <ul className="space-y-1">
                  {inLessonOrder(day.materials).map((m) => {
                    const [kind, , label] = materialKind(m.output_template_id, m.delivery, m.job, environment);
                    return (
                      <li key={m.assignment_id}>
                        <Link href={`/assignments/${m.assignment_id}${fromClassFolder(classId, 'week')}`} title={m.title}
                          className="flex items-center gap-1.5 text-[12px] font-semibold hover:underline" style={{ color: 'var(--text-mid)' }}>
                          <MaterialBadge kind={kind} size={18} />
                          <span className="truncate">{label}</span>
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </>
            )}
          </section>
        );
      })}
    </div>
  );
}

/** A class's materials as lessons (Phase 154): a card a teaching day with every material of the lesson in it, named
 * in words with its own icon. Sheets print from here, where the class's sheets are (Phase 153). */
function Materials({ classId }) {
  const [bringing, setBringing] = useState(false);
  const [changed, setChanged] = useState(0);      // a worksheet of the teacher's own came in: the list reads again
  return (
    <div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 mb-3">
        <p className="flex-1 min-w-[240px] text-[13px]" style={{ color: 'var(--text-mid)' }}>
          Every page prints with a small code that says which sheet, class and student it is, so a scanned stack grades itself.
        </p>
        <button type="button" onClick={() => setBringing(true)} className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12.5px] font-bold"
          style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--coral)' }}>
          <Upload className="w-3.5 h-3.5" /> Upload my own worksheet
        </button>
        <Link href="/create" className="text-[13px] font-bold" style={{ color: 'var(--coral)' }}>Make something new &rsaquo;</Link>
      </div>
      <ClassMaterials classId={classId} reload={changed}
        hrefFor={(m) => `/assignments/${m.assignment_id}${fromClassFolder(classId, 'materials')}`} />
      {bringing && (
        <OwnSheetUpload classId={classId} onClose={() => { setBringing(false); setChanged((n) => n + 1); }}
          onDone={() => setChanged((n) => n + 1)} />
      )}
    </div>
  );
}

function Scans({ classId }) {
  const { data, error } = useTabData(`/api/v1/class-folders/${classId}/scans`);
  if (error) return <p className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>;
  if (!data) return <Loading />;
  if (data.items.length === 0) {
    return (
      <Empty action={<Link href="/grading/scan" className="action-primary inline-block mt-3 px-4 py-2 rounded-xl text-[13px] font-bold">Scan &amp; Grade</Link>}>
        No stacks scanned for this class yet.
      </Empty>
    );
  }
  return (
    <ul className="rounded-card overflow-hidden" style={panel}>
      {data.items.map((b, index) => (
        <li key={b.batch_id} style={index ? { borderTop: '1px solid var(--border)' } : undefined}>
          <Link href={`/grading/scan?batch=${b.batch_id}`} className="flex flex-wrap items-center gap-3 px-4 py-3 hover:bg-[var(--cream)]">
            <ScanLine className="w-4 h-4 shrink-0" style={{ color: 'var(--coral)' }} />
            <div className="flex-1 min-w-[200px]">
              <div className="text-[14px] font-semibold truncate" style={{ color: 'var(--text-dark)' }}>{(b.titles || []).join(', ')}</div>
              <div className="text-[11.5px]" style={{ color: 'var(--text-light)' }}>{new Date(b.created_at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</div>
            </div>
            <span className="text-[12px] font-semibold" style={{ color: b.waiting ? 'var(--amber)' : 'var(--green-text)' }}>
              {b.papers} {b.papers === 1 ? 'paper' : 'papers'}{b.waiting ? `, ${b.waiting} to approve` : ', all approved'}
            </span>
            <ChevronRight className="w-4 h-4" style={{ color: 'var(--text-light)' }} />
          </Link>
        </li>
      ))}
    </ul>
  );
}

function SiteResults({classId,receipt}) {
  const {data,error,load}=useTabData('/api/v1/lulia/browser-tasks/' + classId + '/teacher-sites/results'+(receipt?'?task_id='+encodeURIComponent(receipt):''));
  if (!error && !data?.results?.length) return null;
  return <section className="rounded-2xl p-4 mt-4" style={panel}>
    <h3>Teaching site results</h3>
    {error && <button onClick={load}>Reload results</button>}
    {data?.results?.map((r,i)=><details key={r.task_id || i} open={receipt ? true : undefined} className="mt-2">
      <summary>{r.provider} · {r.title} · {r.outcome} · {new Date(r.recorded_at).toLocaleDateString()}</summary>
      <ul>{r.students?.map((s,index)=><li key={index}>{s.name} · {s.status}</li>)}</ul>
    </details>)}
  </section>;
}

/** The class's gradebook (Phase 89): the same grid as Grades, with its exports. */
function Grades({ classId, className }) {
  const router = useRouter();
  return <Gradebook classId={classId} className={className} onReview={() => router.push('/grades?view=review')} />;
}
/** One class's folder. The address decides the class, and the tab bar follows it. */
export default function ClassFolder() {
  const { id } = useParams();
  return <Suspense fallback={null}><Folder key={id} id={id}/></Suspense>;
}

function Folder({id}) {
  const router = useRouter();
  const params=useSearchParams(), receipt=params.get('receipt'), wanted=params.get('tab');
  const { classes, activeClassId, setActiveClassId, environment, loading } = useClassContext();
  const config = useReportShareConfig();
  const studio = environment === 'high_school';
  const section = classes.find(c => c.class_id === id);
  const reportFolders = enabledReportFolders(config);
  const reportsEnabled = reportFolders.length > 0;
  const [tab, setTabState] = useState(TABS.some((t) => t.id === wanted) ? wanted : 'week');
  // The address keeps the tab, so a sheet's back link, a reload and another class's folder open on the same one.
  const setTab = useCallback((next) => {
    setTabState(next);
    const url = new URL(window.location.href);
    url.searchParams.set('tab', next);
    for (const name of ['receipt', 'provider', 'report', 'import']) url.searchParams.delete(name);
    window.history.replaceState(null, '', url);
  }, []);
  const [folder, setFolder] = useState(null);
  const [error, setError] = useState(null);
  const followed = useRef(false);

  useEffect(() => {
    if (TABS.some((t) => t.id === wanted)) setTabState(wanted);
  }, [wanted,receipt]);

  useEffect(() => {
    if (loading) return;
    if (!followed.current) {
      if (classes.some((c) => c.class_id === id) && activeClassId !== id) {
        setActiveClassId(id);
        return;
      }
      followed.current = true;
      return;
    }
    // The teacher picked another class in the tab bar: open that class's folder.
    if (activeClassId && activeClassId !== id) router.replace(`/classes/${activeClassId}?tab=${tab}`);
  }, [loading, classes, activeClassId, id, setActiveClassId, router, tab]);

  const loadFolder = useCallback(() => apiFetch(`/api/v1/class-folders/${id}`).then(setFolder).catch((e) => setError(apiError(e))), [id]);
  useEffect(() => { loadFolder(); }, [loadFolder]);

  if (error) {
    return (
      <div className="max-w-[1100px] mx-auto py-10 text-center">
        <p className="text-[14px] mb-2" style={{ color: 'var(--red)' }}>{error}</p>
        <Link href={studio ? '/studio' : '/classes'} className="text-[13px] font-bold" style={{ color: 'var(--coral)' }}>{studio ? 'Back to courses and periods' : 'Back to Classes'}</Link>
      </div>
    );
  }
  if (!folder) return <Loading />;

  return (
    <div className="max-w-[1100px] mx-auto">
      <Link href={studio ? '/studio' : '/classes'} className="inline-flex items-center gap-1 text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" /> {studio ? 'Courses and periods' : 'Classes'}
      </Link>
      <header className="fn-work-heading flex flex-wrap items-center gap-3 mb-4">
        <span className="fn-object"><SubjectIcon subject={folder.subject} /></span>
        <div className="flex-1 min-w-[220px]">
          <h1 className="font-serif text-[28px] leading-tight" style={{ color: 'var(--text-dark)' }}>{studio && section ? `${section.course_name} · ${section.period}` : folder.name}</h1>
          <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
            Grade {studio ? studioGrade(folder.grade_level) : folder.grade_level} · {folder.subject}{!studio && folder.period ? ` · Period ${folder.period}` : ''} · {folder.students} {folder.students === 1 ? 'student' : 'students'}
          </p>
        </div>
        {folder.waiting > 0 && (
          <button type="button" onClick={() => setTab('grades')} className="text-[12.5px] font-bold rounded-full px-3 py-1.5" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>
            {folder.waiting} {folder.waiting === 1 ? 'paper' : 'papers'} to approve
          </button>
        )}
        <Link href="/grading/scan" className="action-primary flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-bold">
          <ScanLine className="w-4 h-4" /> Scan &amp; Grade
        </Link>
      </header>

      <div role="tablist" aria-label={`${folder.name} folder`} className="fn-work-tabs flex flex-wrap gap-1.5 mb-4">
        {TABS.filter(t => t.id !== 'reports' || reportsEnabled).map(({ id: tabId, label, Icon }) => (
          <button key={tabId} type="button" role="tab" aria-selected={tab === tabId} onClick={() => setTab(tabId)}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-bold"
            style={tab === tabId ? { background: 'var(--coral)', color: 'white' } : { background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
            <Icon className="w-4 h-4" /> {label}
          </button>
        ))}
      </div>

      {tab === 'week' && <Week classId={id} />}
      {tab === 'materials' && <Materials classId={id} />}
      {tab === 'scans' && <Scans classId={id} />}
      {tab === 'grades' && <>{config.browserAssistantEnabled && receipt && <SiteResults key={receipt} classId={id} receipt={receipt}/>}
        <Grades classId={id} className={folder.name} />
        {config.browserAssistantEnabled && !receipt && <SiteResults key={id} classId={id}/>}</>}
      {tab === 'reports' && (reportsEnabled ? <ImportedReports key={id} classId={id} className={folder.name}
        folders={reportFolders} provider={params.get('provider')} reportId={params.get('report')}/> : <p>{config.loading ? 'Loading reports…' : 'Imported reports are unavailable.'}</p>)}
      {tab === 'students' && (
        <div>
          <div className="flex justify-end mb-3">
            <ClassFiles classId={id} className={folder.name} sheet="class_list" primary={false} />
          </div>
          <ClassListEditor classId={id} onSaved={loadFolder} />
        </div>
      )}
    </div>
  );
}
