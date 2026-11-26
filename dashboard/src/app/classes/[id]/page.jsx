'use client';
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useParams, useRouter, useSearchParams } from 'next/navigation';
import {
  ArrowLeft, CalendarDays, CheckCircle, ChevronDown, ChevronRight, FileText, Loader2, Printer, ScanLine, Users,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import PrintDialog from '@/components/PrintDialog';
import ClassListEditor from '@/components/classes/ClassListEditor';
import ImportedReports from '@/components/report-share/ImportedReports';
import {useReportShareConfig} from '@/lib/useReportShareConfig';
import ClassFiles from '@/components/exports/ClassFiles';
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
const KINDS = [['all', 'All'], ['sheet', 'Sheets'], ['slides', 'Slides'], ['activity', 'Activities']];
const panel = { background: 'var(--warm-card)', border: '1px solid var(--border)', boxShadow: '0 4px 16px var(--shadow)' };

function Empty({ children, action }) {
  return (
    <div className="rounded-card p-10 text-center" style={panel}>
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
                  {day.materials.map((m) => {
                    const [letter, colour] = materialKind(m.output_template_id);
                    return (
                      <li key={m.assignment_id}>
                        <Link href={`/assignments/${m.assignment_id}`} className="flex items-center gap-1.5 text-[12px] hover:underline" style={{ color: 'var(--text-mid)' }}>
                          <span aria-hidden="true" className="w-4 h-4 rounded flex items-center justify-center text-[9px] font-extrabold text-white shrink-0" style={{ background: colour }}>{letter}</span>
                          <span className="truncate">{m.title}</span>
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

function Materials({ classId }) {
  const { data, error, load } = useTabData(`/api/v1/class-folders/${classId}/materials`);
  const [kind, setKind] = useState('all');
  const [printing, setPrinting] = useState(null);
  if (error) return <p className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>;
  if (!data) return <Loading />;
  const items = data.items.filter((i) => kind === 'all' || i.kind === kind);
  return (
    <div>
      <div className="flex flex-wrap items-center gap-1.5 mb-3">
        {KINDS.map(([id, label]) => (
          <button key={id} type="button" onClick={() => setKind(id)} className="px-3 py-1 rounded-full text-[12.5px] font-bold"
            style={kind === id ? { background: 'var(--teal)', color: 'white' } : { background: 'var(--cream)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
            {label}
          </button>
        ))}
        <Link href="/create" className="ml-auto text-[13px] font-bold" style={{ color: 'var(--coral)' }}>Make something new &rsaquo;</Link>
      </div>
      {items.length === 0 ? <Empty>Nothing here yet. Print a sheet for this class, or make one on Create.</Empty> : (
        <ul className="rounded-card overflow-hidden" style={panel}>
          {items.map((m, index) => {
            const [letter, colour, label] = materialKind(m.output_template_id);
            const printable = m.kind === 'sheet';
            return (
              <li key={m.assignment_id} className="flex flex-wrap items-center gap-3 px-4 py-2.5" style={index ? { borderTop: '1px solid var(--border)' } : undefined}>
                <span aria-hidden="true" className="w-8 h-8 rounded-lg flex items-center justify-center text-[13px] font-extrabold text-white shrink-0" style={{ background: colour }}>{letter}</span>
                <div className="flex-1 min-w-[200px]">
                  <Link href={`/assignments/${m.assignment_id}`} className="text-[14px] font-semibold hover:underline" style={{ color: 'var(--text-dark)' }}>{m.title}</Link>
                  <div className="text-[11.5px]" style={{ color: 'var(--text-light)' }}>
                    {label}{m.version > 1 ? ` · version ${m.version}` : ''} · {new Date(m.created_at).toLocaleDateString()}
                    {m.printed ? ' · printed for this class' : ''}
                  </div>
                </div>
                {m.papers > 0 && (
                  <span className="text-[12px] font-semibold" style={{ color: m.waiting ? 'var(--amber)' : 'var(--green-text)' }}>
                    {m.papers} {m.papers === 1 ? 'paper' : 'papers'}{m.waiting ? `, ${m.waiting} to approve` : ''}
                  </span>
                )}
                {printable && (
                  <button type="button" onClick={() => setPrinting(m)} className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-bold" style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
                    <Printer className="w-3.5 h-3.5" /> Print
                  </button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      {printing && (
        <PrintDialog assignmentId={printing.assignment_id} title={printing.title} defaultClassId={classId}
          onClose={() => { setPrinting(null); load(); }} />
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
      <Empty action={<Link href="/grading/scan" className="action-primary inline-block mt-3 px-4 py-2 rounded-xl text-[13px] font-bold">Scan a stack</Link>}>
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

function SheetPapers({ classId, assignmentId }) {
  const { data, error } = useTabData(`/api/v1/submissions?class_id=${classId}&assignment_id=${assignmentId}&limit=200`);
  if (error) return <p className="px-4 pb-3 text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>;
  if (!data) return <Loading />;
  const label = { needs_you: 'Needs you', ready: 'Ready', approved: 'Approved' };
  const tone = { needs_you: 'var(--amber)', ready: 'var(--teal)', approved: 'var(--green-text)' };
  return (
    <ul className="px-4 pb-3 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-0.5">
      {data.submissions.map((s) => (
        <li key={s.submission_id}>
          <Link href={`/grades/${s.submission_id}`} className="flex items-center gap-2 py-1 text-[13px] hover:underline" style={{ color: 'var(--text-dark)' }}>
            <span className="flex-1 truncate">{s.student_name || 'Unknown student'}</span>
            <span className="font-bold">{s.percentage != null ? `${s.percentage}%` : '–'}</span>
            <span className="text-[11px] font-bold w-16 text-right" style={{ color: tone[s.review_state] }}>{label[s.review_state]}</span>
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

function Grades({ classId, className }) {
  const { data, error } = useTabData(`/api/v1/class-folders/${classId}/grades`);
  const [open, setOpen] = useState(null);

  if (error) return <p className="text-[13px]" style={{ color: 'var(--red)' }}>{error}</p>;
  if (!data) return <Loading />;
  return (
    <div>
      <div className="flex flex-wrap items-start gap-3 mb-3">
        <p className="flex-1 min-w-[220px] text-[13px]" style={{ color: 'var(--text-mid)' }}>The gradebook has approved grades only. It opens in Excel or Google Sheets, so you can copy grades into your school&apos;s system.</p>
        <ClassFiles classId={classId} className={className} sheet="gradebook" />
      </div>
      {data.items.length === 0 ? <Empty>No papers yet. Scan a stack and the grades land here.</Empty> : (
        <ul className="rounded-card overflow-hidden" style={panel}>
          {data.items.map((g, index) => {
            const isOpen = open === g.assignment_id;
            return (
              <li key={g.assignment_id} style={index ? { borderTop: '1px solid var(--border)' } : undefined}>
                <button type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : g.assignment_id)} className="w-full flex flex-wrap items-center gap-3 px-4 py-3 text-left">
                  {isOpen ? <ChevronDown className="w-4 h-4" style={{ color: 'var(--text-light)' }} /> : <ChevronRight className="w-4 h-4" style={{ color: 'var(--text-light)' }} />}
                  <span className="flex-1 min-w-[180px] text-[14px] font-semibold" style={{ color: 'var(--text-dark)' }}>{g.title}</span>
                  <span className="text-[12px]" style={{ color: 'var(--text-mid)' }}>{g.approved} of {g.papers} approved</span>
                  {g.waiting > 0 && <span className="text-[11px] font-bold rounded-full px-2 py-0.5" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>{g.waiting} to approve</span>}
                  <span className="w-14 text-right text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>{g.average != null ? `${Number(g.average)}%` : '–'}</span>
                </button>
                {isOpen && <SheetPapers classId={classId} assignmentId={g.assignment_id} />}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

/** One class's folder. The address decides the class, and the tab bar follows it. */
export default function ClassFolder() {
  const { id } = useParams();
  return <Suspense fallback={null}><Folder key={id} id={id}/></Suspense>;
}

function Folder({id}) {
  const router = useRouter();
  const params=useSearchParams(), receipt=params.get('receipt'), wanted=params.get('tab');
  const { classes, activeClassId, setActiveClassId, loading } = useClassContext();
  const config = useReportShareConfig();
  const reportsEnabled = config.browserAssistantEnabled && config.approvedProviders.includes('ixl') && config.approvedReportModes.ixl?.includes('growth');
  const [tab, setTab] = useState('week');
  const [folder, setFolder] = useState(null);
  const [error, setError] = useState(null);
  const followed = useRef(false);

  useEffect(() => {
    if (TABS.some((t) => t.id === wanted)) setTab(wanted);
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
        <Link href="/classes" className="text-[13px] font-bold" style={{ color: 'var(--coral)' }}>Back to Classes</Link>
      </div>
    );
  }
  if (!folder) return <Loading />;

  return (
    <div className="max-w-[1100px] mx-auto">
      <Link href="/classes" className="inline-flex items-center gap-1 text-[13px] mb-3" style={{ color: 'var(--text-mid)' }}>
        <ArrowLeft className="w-4 h-4" /> Classes
      </Link>
      <header className="flex flex-wrap items-center gap-3 mb-4">
        <div className="flex-1 min-w-[220px]">
          <h1 className="font-serif text-[28px] leading-tight" style={{ color: 'var(--text-dark)' }}>{folder.name}</h1>
          <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
            Grade {folder.grade_level} · {folder.subject}{folder.period ? ` · Period ${folder.period}` : ''} · {folder.students} {folder.students === 1 ? 'student' : 'students'}
          </p>
        </div>
        {folder.waiting > 0 && (
          <button type="button" onClick={() => setTab('grades')} className="text-[12.5px] font-bold rounded-full px-3 py-1.5" style={{ background: 'var(--amber-bg)', color: 'var(--amber)' }}>
            {folder.waiting} {folder.waiting === 1 ? 'paper' : 'papers'} to approve
          </button>
        )}
        <Link href="/grading/scan" className="action-primary flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-[13px] font-bold">
          <ScanLine className="w-4 h-4" /> Scan a stack
        </Link>
      </header>

      <div role="tablist" aria-label={`${folder.name} folder`} className="flex flex-wrap gap-1.5 mb-4">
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
      {tab === 'reports' && (reportsEnabled ? <ImportedReports key={id} classId={id}/> : <p>{config.loading ? 'Loading reports…' : 'Imported reports are unavailable.'}</p>)}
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
