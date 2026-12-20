'use client';
import styles from './Week.module.css';
import PlannedHumanities from '@/components/next-week/PlannedHumanities';
import { CollectionChoices, LessonOutline, SharedDetails, SupportChoices } from '@/components/next-week/LessonOutline';
import LessonDownloads from '@/components/next-week/LessonDownloads';
import PracticePreferences from '@/components/PracticePreferences';
import { ClassAnswerSpace, ClassPrintSize, ClassWorksheetColumns, ClassSlideIntro, ClassSlideSpace } from '@/components/ClassAnswerSpace';
import { practiceChoices } from '@/lib/practicePreferences.mjs';
import { extras, supportProfiles, versionTargets, versionPayload } from '@/lib/lessonCollection.mjs';
import { packageDefaults, reschedulePackage } from '@/lib/packageRequest.mjs';
import PackageAppearance from '@/components/next-week/PackageAppearance';
import SharedDiagrams from '@/components/next-week/SharedDiagrams';
import PackDiagrams from '@/components/next-week/PackDiagrams';
import { diagramApproval, diagramScope } from '@/lib/weekDiagrams.mjs';
import { supportsHumanities, humanitiesActivities } from '@/lib/humanities.mjs';

import { Suspense, useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  ArrowRight, BookOpen, CalendarDays, CheckCircle, FileText, Loader2,
  ImagePlus, Languages, ListPlus, RefreshCw, Scissors, ShieldCheck, Sparkles, Sun,
  Presentation, Upload, Wand2, X,
} from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import CourseStandards from '@/components/curriculum/CourseStandards';
import QualityScorecard from '@/components/QualityScorecard';
import { gradeLabel } from '@/components/OwnUnitsDialog';
import PacingLessonReference from '@/components/PacingLessonReference';
import PacingSchedule from '@/components/PacingSchedule';
import { ownKinds } from '@/lib/hmhMatch.mjs';
import { useAuth } from '@/components/AuthContext';
import { useBrowserTask } from '@/components/lulia/BrowserTaskContext';
import GoogleRecommendations from '@/components/integrations/GoogleRecommendations';
import DrivePacingOffer from '@/components/integrations/DrivePacingOffer';
import PracticeOnSites from '@/components/next-week/PracticeOnSites';
import { BuiltWeekBanner, StartOverDialog } from '@/components/next-week/StartOver';
import ChangeBox from '@/components/next-week/ChangeBox';
import MakeForLesson from '@/components/next-week/MakeForLesson';
import ScheduleFeedback from '@/components/next-week/ScheduleFeedback';
import OwnDaysCard from '@/components/next-week/OwnDaysCard';
import { previewDayLimit, scheduleRequest } from '@/lib/scheduleRequest.mjs';
import { ownDaysRequest, remainingDates } from '@/lib/ownDays.mjs';
import WeekRecap from '@/components/next-week/WeekRecap';
import PlanAhead, { LessonSuggestions } from '@/components/next-week/PlanAhead';
import YearDue from '@/components/next-week/YearDue';
import WeekNav, { NextWeekLead } from '@/components/next-week/WeekNav';
import { dayInWeek, dayNames, daysBefore, daysFrom, planStart, replacing, weekDates, weekdaysBefore } from '@/lib/startOver.mjs';
import { askedDay, canChangeLesson, lessonDraft } from '@/lib/lessonChange.mjs';
import LessonStandards, { StandardsDialog } from '@/components/next-week/LessonStandards';
import { applyStandards, lessonsToMatch, withWording } from '@/lib/lessonStandards.mjs';
import { dayList, weekSlots } from '@/lib/weekRecap.mjs';
import { linesFromEntries, practiceKey, practicePayload as practiceEntries } from '@/lib/practiceLines.mjs';
import { fromNextWeek } from '@/lib/materialView.mjs';
import { LEVELS, dayTarget } from '@/lib/makeChoices.mjs';
import { assessmentLabel, assessmentPlan } from '@/lib/assessmentPlan.mjs';
import AssessmentPlanner from '@/components/create/AssessmentPlanner';
import { dayStory, storyHeading } from '@/lib/weekStory.mjs';
import { firstPlanningDay, iso, mondayOf, planningWeek, schoolDay, weekNamed } from '@/lib/schoolWeek.mjs';
import BoardView from '@/components/BoardView';
import { guideForDay } from '@/lib/boardPictures.mjs';
import ExportMenu from '@/components/exports/ExportMenu';
import GoogleButtons from '@/components/exports/GoogleButtons';
import WeekFiles from '@/components/exports/WeekFiles';
import ClassroomDraftButton, { useClassroomDraftAvailability } from '@/components/integrations/ClassroomDraftButton';
import ClassroomBatchButton from '@/components/integrations/ClassroomBatchButton';
import {
  NOTE_LIMIT, acceptPlanningNote, appendPlanningNote, currentPlanningNote, finishPlanningNote,
  peekPlanningNote, planningNoteCapacity, rememberPlanningNote,
} from '@/lib/integrationHandoff.mjs';
import { plainError } from '@/lib/plainError.mjs';

// What the week's builder makes (Phase 84): a worksheet once per lesson and a check every day;
// student slides (Phase 85) are a separate Chromebook activity once per lesson. Teaching
// slides may follow the approved lesson or a finished sheet.
const MATERIALS = [
  { id: 'warm_up', label: 'Warm-up', hint: 'A half page every day, reviewing the lesson before', icon: Sun },
  { id: 'teacher_guide', label: 'Teacher guide', hint: 'What to say, write and ask in direct instruction, with board pictures', icon: Presentation },
  { id: 'worksheet', label: 'Worksheet', hint: 'One per lesson', icon: FileText },
  { id: 'quiz_test', label: 'Exit tickets and tests', hint: 'Choose a quiz, test or exam for assessment days', icon: CheckCircle },
  { id: 'student_slides', label: 'Student slides', hint: 'Chromebook activity, one per lesson; students type answers', icon: BookOpen },
];
const GROUPINGS = [
  { id: 'partner', label: 'Partner work' },
  { id: 'group', label: 'Group work' },
  { id: 'stations', label: 'Stations' },
];
const CLASS_LENGTHS = [30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 100, 110, 120];
// How the week's sheets print (Phase 86), kept on the class.
const PRINT_LOOKS = [
  { id: 'retro_earth', label: 'Standard', hint: 'The grade look.' },
  { id: 'illustrated', label: 'Illustrated', hint: 'Large type and friendly cut-paper details.' },
  { id: 'workbook', label: 'Workbook', hint: 'Clear sections and numbered practice.' },
  { id: 'academic', label: 'Academic', hint: 'Serif text with a restrained title and numbered items.' },
  { id: 'full_colour', label: 'Full colour', hint: 'Drawings and pictures in colour, for a colour printer.' },
  { id: 'ink_saver', label: 'Ink saver', hint: 'Black and white, for the copier.' },
];
const SLIDE_SOURCES = new Set(['worksheet', 'warm_up', 'morning_work', 'homework_packet', 'quiz_test', 'exit_ticket']);
// Who prints the textbook's pieces (Phase 127): the teacher from HMH, or Lulia its own.
const HMH_USE_HINTS = {
  print: 'Students use HMH’s printed pages. Lulia makes no sheet HMH already has.',
  online: 'Students work in HMH online. Lulia makes no sheet HMH already has.',
  both: 'Students use HMH’s printed and online pieces. Lulia makes no sheet HMH already has.',
  lulia: 'Lulia makes its own warm-up, worksheets, challenge sheets, fluency sheets, and exit tickets where HMH lists them for the lesson. Nothing to find or print in HMH.',
};

const ARTIFACT_ACTIONS = [
  { id: 'regenerate', label: 'Regenerate', icon: RefreshCw },
  { id: 'make_easier', label: 'Make easier', icon: Wand2 },
  { id: 'make_shorter', label: 'Make shorter', icon: Scissors },
  { id: 'add_visuals', label: 'Add visuals', icon: ImagePlus },
  { id: 'add_word_bank', label: 'Add word bank', icon: ListPlus },
  { id: 'add_ell_support', label: 'Add ELL support', icon: Languages },
];
// A guide is changed by saying what to change, below the pack or on its own page (Phase 119).
const actionsFor = template => (['teacher_guide', 'key_terms', 'slide_deck'].includes(template)
  ? ARTIFACT_ACTIONS.filter(a => a.id === 'regenerate') : ARTIFACT_ACTIONS);

const TEMPLATE_LABELS = {
  worksheet: 'Worksheet',
  morning_work: 'Morning work',
  homework_packet: 'Homework packet',
  slide_deck: 'Teaching slides',
  key_terms: 'Guided notes',
  study_guide: 'Study guide',
  task_cards: 'Task cards',
  vocab_cards: 'Vocabulary cards',
  quiz_test: 'Quiz',
  exit_ticket: 'Exit ticket',
  warm_up: 'Warm-up',
  teacher_guide: 'Teacher guide',
  reteach: 'Reteach sheet',
  challenge: 'Challenge sheet',
  fluency: 'Fluency sheet',
  slides: 'Slides',
  student_slides: 'Student slides',
  interactive: 'Interactive',
};

// How many questions each material has (Phase 109), kept on the class and set by code, never by the planner.
const COUNT_LABELS = { warm_up: 'Warm-up', worksheet: 'Worksheet', quiz_test: 'Quiz', exit_ticket: 'Exit ticket', student_slides: 'Student slides',
  challenge: 'Challenge sheet', fluency: 'Fluency sheet' };
const COUNTS_FOR = { warm_up: ['warm_up'], worksheet: ['worksheet'], quiz_test: ['exit_ticket', 'quiz_test'], student_slides: ['student_slides'] };

function orderLabel(order, testPlan) {
  const plan = order?.output_template_id === 'quiz_test' && (order.assessment_plan || order.config?.assessment_plan || testPlan);
  const count = Number(order?.config?.question_count || order?.question_count || plan?.question_count);
  const label = plan ? assessmentLabel(plan.purpose) : templateLabel(order?.output_template_id);
  if (order?.output_template_id === 'slide_deck') return `${label} · ${count} slides`;
  if (order?.output_template_id === 'key_terms') return `${label} · ${count} terms`;
  if (['task_cards', 'vocab_cards'].includes(order?.output_template_id)) return count ? `${label} · ${count} cards` : label;
  return `${label}${count > 0 ? ` · ${count} question${count === 1 ? '' : 's'}` : ''}${plan?.total_points ? ` · ${plan.total_points} points` : ''}`;
}

const DAY_LABELS = { mon: 'Monday', tue: 'Tuesday', wed: 'Wednesday', thu: 'Thursday', fri: 'Friday' };

function templateLabel(id) {
  return TEMPLATE_LABELS[id] || humanitiesActivities[id]?.[0] || String(id || 'Material').replace(/_/g, ' ');
}

// What is left to teach in a unit. A finished unit offers all of it again.
function defaultCodes(unit) {
  if (!unit) return [];
  const left = unit.standards.filter(s => !s.taught).map(s => s.code);
  return left.length ? left : unit.standards.map(s => s.code);
}

const WEEKDAY_KEYS = ['sun', 'mon', 'tue', 'wed', 'thu', 'fri', 'sat'];

/** The planned days as { key: 'mon', label: 'Mon, Nov 30' }, for practice lines (Phase 82). */
function plannedDays(dates) {
  return dates.map(value => {
    const d = new Date(`${value}T12:00:00`);
    return { key: WEEKDAY_KEYS[d.getDay()], label: d.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' }) };
  }).filter(day => DAY_LABELS[day.key]);
}

function practiceFor(practice, day) {
  const key = String(day?.day || '').toLowerCase().slice(0, 3);
  return (practice || []).filter(line => line.day === key);
}

// <input type="date"> values are plain YYYY-MM-DD; parse them as local dates,
// never via new Date(string), which treats them as UTC midnight.
function fromInput(value) {
  const [y, m, d] = value.split('-').map(Number);
  return new Date(y, m - 1, d);
}

export default function NextWeekPage() {
  return <Suspense fallback={null}><NextWeek /></Suspense>;
}

function ClassSupports({ classId, settings, disabled, onSaved }) {
  const [saved, setSaved] = useState(settings.instructional_supports || []);
  const [selected, setSelected] = useState(saved);
  const [saving, setSaving] = useState(false);
  const [note, setNote] = useState('');
  const changed = saved.length !== selected.length || saved.some(item => !selected.includes(item));

  async function save(values) {
    setSaving(true);
    setNote('');
    try {
      const result = await apiFetch('/api/v1/next-week/class-settings', {
        method: 'PUT',
        body: JSON.stringify({ class_id: classId, instructional_supports: values }),
      });
      const kept = result.instructional_supports || [];
      onSaved(kept);
      setSaved(kept);
      setSelected(kept);
      setNote(kept.length ? 'Saved for this class.' : 'Cleared for this class.');
    } catch (error) {
      setNote(plainError(error));
    } finally {
      setSaving(false);
    }
  }

  return (
    <fieldset disabled={disabled || saving} className="mt-5 border-t pt-4" style={{ borderColor: 'var(--border)' }}>
      <legend className="float-left w-full font-bold text-[14px]" style={{ color: 'var(--text-dark)' }}>
        Remember for this class
      </legend>
      <p className="clear-both pt-1 pb-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
        New plans and practice can use these choices. Your instructions for a lesson take priority.
        Existing plans stay as they are.
      </p>
      {settings.support_choices.map(({ id, label }) => (
        <label key={id} className="flex gap-2 items-center py-2 text-[13px]" style={{ color: 'var(--text-dark)' }}>
          <input type="checkbox" className="size-4 shrink-0" style={{ accentColor: 'var(--action-terracotta)' }}
            checked={selected.includes(id)}
            onChange={(event) => {
              setNote('');
              setSelected(event.target.checked ? [...selected, id] : selected.filter(item => item !== id));
            }} />
          {label}
        </label>
      ))}
      <div className="flex flex-wrap items-center gap-3 mt-2">
        <button type="button" onClick={() => save(selected)} disabled={!changed || saving}
          className="rounded-xl px-3 py-2 font-bold text-[13px] disabled:opacity-60"
          style={{ background: 'var(--action-terracotta)', color: 'white' }}>
          {saving ? 'Saving…' : 'Save preferences'}
        </button>
        {(saved.length > 0 || selected.length > 0) && (
          <button type="button" onClick={() => save([])} className="py-2 underline text-[13px]"
            style={{ color: 'var(--text-mid)' }}>Clear supports</button>
        )}
      </div>
      <p role="status" className="text-[13px] mt-2" style={{ color: 'var(--text-mid)' }}>
        {note || (changed && 'Changes are not saved yet.')}
      </p>
    </fieldset>
  );
}

function NextWeek() {
  const { activeClassId, activeClass } = useClassContext();
  const { teacher } = useAuth();
  const teacherId = teacher?.teacher_id;
  // The page opens on the week it is time to plan, or on the week its address names: a material's back link, the
  // browser's Back, a reload and the return from Google's permission screen all come back to the week left.
  const params = useSearchParams();
  const savedPlan = params.get('plan');
  const cameBackTo = useRef(weekNamed(params.get('week')));
  const [weekStart, setWeekStart] = useState(() => cameBackTo.current || planningWeek());
  // The first day the week plans (Phase 138): any weekday of it. In the week under way it is the day still to plan,
  // so a teacher planning on Tuesday evening gets Wednesday to Friday. The week itself still starts on its Monday.
  const [firstDay, setFirstDay] = useState(() => iso(firstPlanningDay(weekStart)));
  const [days, setDays] = useState(5);
  const [include, setInclude] = useState(['worksheet', 'quiz_test']);
  const [visit, setVisit] = useState(0);
  const shownWeek = useRef(weekStart);

  useEffect(() => {
    // A link to another week while the page is open ("Plan next week" in Lulia's list) goes to that week.
    const named = weekNamed(params.get('week'));
    if (named && shownWeek.current === weekStart && iso(named) !== iso(weekStart)) {
      cameBackTo.current = shownWeek.current = named;
      setWeekStart(named);
      setFirstDay(iso(firstPlanningDay(named)));
      setVisit(n => n + 1);
      return;
    }
    shownWeek.current = weekStart;
    const url = new URL(window.location.href);
    if (iso(weekStart) === iso(planningWeek())) url.searchParams.delete('week');
    else url.searchParams.set('week', iso(weekStart));
    if (url.href !== window.location.href) window.history.replaceState(null, '', url.pathname + url.search + url.hash);
  }, [weekStart, params]);

  return <ClassNextWeek key={JSON.stringify([teacherId, activeClassId, visit])} teacherId={teacherId} studio={teacher?.workspace_environment === 'high_school'} activeClassId={activeClassId} activeClass={activeClass}
    sourcePilot={Boolean(teacher?.humanities_sources_enabled)}
    weekStart={weekStart} setWeekStart={setWeekStart} firstDay={firstDay} setFirstDay={setFirstDay} cameBackTo={cameBackTo}
    days={days} setDays={setDays} include={include} setInclude={setInclude} savedPlan={savedPlan} changeDay={params.get('change')} />;
}

function ClassNextWeek({ teacherId, studio, activeClassId, activeClass, sourcePilot, weekStart, setWeekStart, firstDay, setFirstDay, cameBackTo, days, setDays, include, setInclude, savedPlan, changeDay = null }) {
  const [sourceDays, setSourceDays] = useState({});
  const [collectionExtras, setCollectionExtras] = useState([]);
  const [practiceDraft, setPracticeDraft] = useState({});
  const [assessmentDraft, setAssessmentDraft] = useState(null);
  const [dna, setDna] = useState(null);
  const [plan, setPlan] = useState(null);
  const [pack, setPack] = useState(null);
  const [busy, setBusy] = useState(false);
  const [approving, setApproving] = useState(false);
  const [artifactBusy, setArtifactBusy] = useState({});
  const [error, setError] = useState(null);
  const [evidenceNotice, setEvidenceNotice] = useState('');
  const browser = useBrowserTask();
  const classroom = useClassroomDraftAvailability();

  // What the week covers
  const [focus, setFocus] = useState(null);
  const [unitId, setUnitId] = useState('');
  const [pickedCodes, setPickedCodes] = useState([]);
  const [note, setNote] = useState(() => currentPlanningNote(teacherId, activeClassId));
  const [pendingEvidence, setPendingEvidence] = useState(null);
  const [selectedEvidence, setSelectedEvidence] = useState('');
  const [preferPacing, setPreferPacing] = useState(true);
  const [lessonChoices, setLessonChoices] = useState({});
  const [focusRefresh, setFocusRefresh] = useState(0);
  const [aheadRefresh, setAheadRefresh] = useState(0);
  const [practiceLines, setPracticeLines] = useState([]);
  const [practiceSaving, setPracticeSaving] = useState(false);
  const [practiceNotice, setPracticeNotice] = useState('');
  // How long the class is and how it may be grouped, kept on the class (Phase 84).
  const [periodLength, setPeriodLength] = useState(null);
  const [grouping, setGrouping] = useState([]);
  const [printLook, setPrintLook] = useState('retro_earth');
  const [packageLook, setPackageLook] = useState('');
  const [editSchedule, setEditSchedule] = useState(null);
  const [level, setLevel] = useState('on_grade');
  const [counts, setCounts] = useState(null);
  const [hmhUse, setHmhUse] = useState('print');
  const [hmhNote, setHmhNote] = useState('');
  const [countChoices, setCountChoices] = useState({});
  // Standards for calendar lessons that name none (Phase 109)
  const [findingStandards, setFindingStandards] = useState(false);
  const [standardsNote, setStandardsNote] = useState('');
  const [editingLesson, setEditingLesson] = useState(null);
  const standardsAsked = useRef(new Set());
  const [illustratedDays, setIllustratedDays] = useState([]);
  const [versionChoices, setVersionChoices] = useState({});
  const [diagramDraft, setDiagramDraft] = useState(null);
  const [boardDay, setBoardDay] = useState(null);
  const [slides, setSlides] = useState({});
  // A week already built, and starting it over (Phase 111)
  const [built, setBuilt] = useState(null);
  const [startingOver, setStartingOver] = useState(false);
  const weekDate = iso(weekStart);
  const startDate = dayInWeek(weekDate, firstDay);

  // Reading a day and asking for changes
  const [openDay, setOpenDay] = useState(null);
  const [revising, setRevising] = useState(false);
  const [scheduleFeedback, setScheduleFeedback] = useState(null);
  // Days the teacher keeps for their own plans (Phase 169): asked, kept, then the preview is built without them.
  const [ownCard, setOwnCard] = useState(null);
  const [changedDays, setChangedDays] = useState([]);
  // Changing a pack that is already built (Phase 118)
  const [packBusy, setPackBusy] = useState(false);
  const [changedSheets, setChangedSheets] = useState([]);
  // One day's lesson in a built week (Phase 197): the day's window, or the Calendar's link, starts the sentence.
  const [packDraft, setPackDraft] = useState(null);
  const askedChange = useRef(changeDay);
  const classIsOpen = useRef(false);

  useEffect(() => {
    if (!teacherId || !activeClassId) return;
    const onSuggestion = () => {
      const incoming = peekPlanningNote(teacherId, activeClassId);
      if (incoming) {
        setPendingEvidence(incoming);
        setSelectedEvidence(incoming);
        setEvidenceNotice('');
      }
    };
    window.addEventListener('lulia:planning-note', onSuggestion);
    const incoming = peekPlanningNote(teacherId, activeClassId);
    if (incoming) {
      const combined = acceptPlanningNote(teacherId, activeClassId, incoming);
      if (combined === null) {
        setPendingEvidence(incoming);
        setSelectedEvidence(incoming);
      } else {
        setNote(combined);
        setEvidenceNotice('Planning evidence is in your note. Review it before building the preview.');
      }
    }
    return () => window.removeEventListener('lulia:planning-note', onSuggestion);
  }, [teacherId, activeClassId]);

  useEffect(() => {
    classIsOpen.current = true;
    if (activeClassId) loadDna();
    return () => { classIsOpen.current = false; };
  }, [activeClassId]);

  useEffect(() => { setOwnCard(null); }, [activeClassId, weekDate]);
  useEffect(() => { setPracticeDraft({}); }, [activeClassId, weekDate]);

  useEffect(() => {
    if (!activeClassId) return;
    const request = new AbortController();
    setFocus(null);
    setLessonChoices({});
    setHmhNote('');
    const params = new URLSearchParams({ class_id: activeClassId, week_start: weekDate });
    apiFetch(`/api/v1/next-week/focus?${params}`, { signal: request.signal }).then(data => {
      if (request.signal.aborted) return;
      const unit = data.units.find(item => item.unit_id === data.current_unit_id);
      if (data.class_settings) {
        setPeriodLength(data.class_settings.period_length_minutes);
        setGrouping(data.class_settings.grouping || []);
        setPrintLook(data.class_settings.print_look || 'retro_earth');
        setLevel(data.class_settings.level || 'on_grade');
        setCounts(data.class_settings.question_counts || null);
        setHmhUse(data.class_settings.hmh_use || 'print');
        setCountChoices(data.class_settings.question_choices || {});
        // What Next Week makes for this class (Phase 117). A week that reopened keeps its own.
        const kept = (data.class_settings.materials || []).filter(id => MATERIALS.some(m => m.id === id));
        if (kept.length && !planRef.current) setInclude(kept);
      }
      setFocus(data);
      setUnitId(unit?.unit_id || '');
      setPickedCodes(defaultCodes(unit));
    }).catch(() => {
      if (request.signal.aborted) return;
      // Not read is not the same as nothing there: the page says so and offers to try again (Phase 141).
      setFocus({ source: 'none', units: [], current_unit_id: null, failed: true });
      setUnitId('');
      setPickedCodes([]);
    });
    return () => request.abort();
  }, [activeClassId, weekDate, focusRefresh]);

  async function loadBuilt() {
    try {
      const params = new URLSearchParams({ class_id: activeClassId, week_start: weekDate });
      const data = await apiFetch(`/api/v1/next-week/built-week?${params}`);
      if (classIsOpen.current) setBuilt({ ...data, week: weekDate });
      return data;
    } catch {
      if (classIsOpen.current) setBuilt(null);
      return null;
    }
  }

  useEffect(() => {
    setBuilt(null);
    if (activeClassId) loadBuilt();
  }, [activeClassId, weekDate]);

  // Leaving Next Week and coming back reopens the week left, or the class's newest week from the one
  // the page opened on: its preview, or its pack once approved (Phase 105). It never replaces a preview
  // the teacher built after the page opened.
  const planRef = useRef(null);
  planRef.current = plan;
  const reopenAsked = useRef(false);

  // `wantStart` is a first day the teacher just picked: a stored preview that starts on another day is not reopened over
  // it. A built week always is.
  async function reopenWeek(params, wantStart = null) {
    try {
      const data = await apiFetch(`/api/v1/next-week/latest?${new URLSearchParams({ class_id: activeClassId, ...params })}`);
      if (!classIsOpen.current || planRef.current) return;
      if (!data?.plan) {
        if (params.plan_id) setError('This preview is unavailable. Check the selected class and try again.');
        return;
      }
      const restored = data.plan;
      const restoredDays = restored.daily_plans || restored.plan_data?.daily_plans || [];
      const dayCount = restoredDays.length;
      const restoredWeek = restored.week_start_date ? iso(mondayOf(fromInput(restored.week_start_date))) : weekDate;
      const restoredStart = planStart(restored, restoredDays, restoredWeek);
      if (wantStart && !data.pack && restoredStart !== wantStart) return;
      planRef.current = restored;
      if (restoredWeek !== weekDate) setWeekStart(fromInput(restoredWeek));
      // A week planned from Wednesday, or started over from it, opens on Wednesday with its own days.
      setFirstDay(restoredStart);
      if (dayCount >= 1 && dayCount <= 5) setDays(dayCount);
      const shape = restored.day_shape || restored.plan_data?.day_shape;
      if (!data.pack && shape?.package_request) {
        const defaults = packageDefaults(restored);
        setIllustratedDays(defaults.images);
        setVersionChoices(defaults.copies);
        setNote((restored.focus || restored.plan_data?.focus)?.note || '');
        setPreferPacing(false);
      }
      setCollectionExtras(shape?.collection_additions || []);
      setAssessmentDraft(shape?.assessment_plan || null);
      const materials = (shape?.include || []).filter(id => MATERIALS.some(m => m.id === id));
      if (materials.length) setInclude(materials);
      setSourceDays(Object.fromEntries(Object.entries(restored.humanities_days || restored.plan_data?.humanities_days || {})
        .map(([day, item]) => [day, { day, activity: item.humanities_activity, source_ids: item.source_ids || [],
          source_set_id: item.source_set_id || null, prompt: item.prompt || '' }])));
      setPracticeLines(linesFromEntries(restored.practice));
      setPlan(restored);
      if (data.pack) {
        setPack(data.pack);
        if (!['complete', 'partial', 'failed'].includes(data.pack.status)) {
          setApproving(true);
          poll(restored.plan_id);
        }
      }
    } catch (error) {
      if (params.plan_id && classIsOpen.current) setError(plainError(error));
    }
  }

  useEffect(() => {
    if (!activeClassId || reopenAsked.current) return;
    reopenAsked.current = true;
    const cameBack = cameBackTo.current && iso(cameBackTo.current) === weekDate;
    cameBackTo.current = null;
    reopenWeek(savedPlan ? { plan_id: savedPlan } : cameBack ? { week_start: weekDate } : { from_week: weekDate });
  }, [activeClassId, savedPlan]);

  const dnaSummary = dna?.summary_json;
  const dailyPlans = plan?.daily_plans || plan?.plan_data?.daily_plans || [];
  const pacedPreview = dailyPlans.some(day => day.pacing_lesson);
  const generatedAssignments = pack?.assignments || plan?.generation_progress?.assignments || [];
  const shareable = generatedAssignments.filter(item => !item.release_blocked && !['slide_deck', 'teacher_guide'].includes(item.template));
  const targets = versionTargets(dailyPlans, plan);
  const selectedVersions = versionPayload(targets, versionChoices);
  const diagramScopeId = diagramScope(plan, activeClassId);
  const canPickDiagrams = Boolean(!pack && plan?.plan_id && !plan?.reader_lesson_date
    && !Object.keys(plan.humanities_days || {}).length && !plan.figures
    && /scien|biolog|chemis|physic|earth|life|ecolog|geolog|astronom|anatom|environment/i.test(activeClass?.subject || '')
    && dailyPlans.some(day => day.work_orders?.some(o =>
      ['worksheet', 'warm_up', 'quiz_test', 'student_slides', 'teacher_guide', 'exit_ticket', 'fluency', 'challenge'].includes(o.output_template_id))));
  const diagrams = canPickDiagrams ? diagramApproval(diagramDraft, diagramScopeId, activeClassId) : {};
  const copyCount = selectedVersions.reduce((total, item) => total + item.profiles.length, 0);
  const focusUnits = focus?.units || [];
  const chosenUnit = focusUnits.find(u => u.unit_id === unitId) || null;
  const pacing = focus?.pacing;
  const usePacing = Boolean(pacing && preferPacing);
  const schoolDates = focus?.school_dates ?? weekDates(weekDate);
  const pacingDates = pacing?.days.map(day => day.date) || [];
  const savedFocus = plan?.focus || plan?.plan_data?.focus;
  const savedShape = plan?.day_shape || plan?.plan_data?.day_shape;
  const packageMode = savedShape?.package_request?.mode;
  const restartEmpty = packageMode && pack?.status === 'failed' && !generatedAssignments.length;
  const draftUsesPacing = savedFocus ? Boolean(savedFocus.pacing_days) : usePacing;
  const draftFocusReady = draftUsesPacing ? Boolean(pacing) : Boolean(savedFocus?.unit_id || savedFocus?.note || legacyFocusReady());

  function legacyFocusReady() {
    return chosenUnit ? chosenUnit.standards.length === 0 || pickedCodes.length > 0 : note.trim().length > 0;
  }

  function scheduleFor(first, count, paced = usePacing) {
    const span = daysFrom(paced ? pacingDates : schoolDates, first, count);
    // Include earlier paced slots so a lesson that began on Monday is still day 2 on Tuesday.
    const slots = paced ? weekSlots(pacing, span.span, lessonChoices, plan) : [];
    const selected = slots.filter(slot => slot.lesson_id);
    const plannedSlots = selected.filter(slot => slot.date >= first);
    return { span, slots, selected, plannedSlots, dates: paced ? plannedSlots.map(slot => slot.date) : span.days };
  }

  const schedule = scheduleFor(startDate, days);
  const { span, slots: pacingSlots, plannedSlots } = schedule;
  const availableDayCount = span.available;
  const selectedDayCount = span.count;
  const openLessons = usePacing ? lessonsToMatch(pacing, plannedSlots) : [];
  const openLessonsKey = openLessons.join(',');
  const practiceDays = plannedDays(schedule.dates);
  const planPractice = plan?.practice || plan?.plan_data?.practice || [];
  // A practice line may be on several days (Phase 105); the plan keeps one entry a day.
  const practicePayload = practiceEntries(practiceLines, practiceDays.map(day => day.key));
  const practiceChanged = Boolean(plan?.plan_id) && practiceKey(practicePayload) !== practiceKey(planPractice);
  const focusReady = usePacing ? plannedSlots.length > 0 : legacyFocusReady() && span.count > 0;
  const weekBuilt = Boolean(built?.built && built.week === weekDate);
  const previewStart = plan && !pack ? planStart(plan, dailyPlans, weekDate) : null;
  const replaced = !packageMode && weekBuilt && previewStart ? replacing(built, previewStart) : null;
  const keptDays = weekBuilt && plan?.replace_from ? daysBefore(built, plan.replace_from) : [];
  const planningBusy = busy || revising || approving || packBusy;
  const testDays = include.includes('quiz_test');
  const showPractice = !plan && !pack && counts && !Object.keys(sourceDays).length;
  const practiceChoicesForWeek = include.includes('worksheet') ? countChoices.worksheet : undefined;
  const hasStudentSlides = include.includes('student_slides');
  const once = showPractice ? practiceChoices(practiceDraft, { worksheet: include.includes('worksheet'), slides: hasStudentSlides, choices: practiceChoicesForWeek }) : undefined;
  const assessment = assessmentPlan(assessmentDraft, { grade: activeClass?.grade_level, level: once?.level || level, quizCount: counts?.quiz_test });
  const canPreview = !planningBusy && focus !== null && include.length > 0 && focusReady && !(testDays && assessment.error);
  const canRevise = Boolean(plan?.plan_id) && !approving && !pack;
  // The textbook's own lessons this week, and the sheets Lulia makes in their place (Phase 127).
  const weekLessons = usePacing ? plannedSlots.map(slot => pacing.lessons.find(l => l.id === slot.lesson_id)).filter(Boolean) : [];
  const hasTextbook = weekLessons.some(l => l.textbook || l.book_pages || l.hmh_own?.length);
  const ownThisWeek = ownKinds(weekLessons.filter(l => l.kind !== 'assessment').flatMap(l => l.hmh_own || []));
  const countIds = [...new Set([...MATERIALS.filter(m => include.includes(m.id)).flatMap(m => COUNTS_FOR[m.id] || []), ...ownThisWeek])]
    .filter(id => id !== 'quiz_test' || !assessmentDraft);
  const shownDay = openDay ? dailyPlans.find(d => d.day === openDay) : null;
  const lessonCanChange = canChangeLesson(pack, generatedAssignments) && !approving;

  function startLessonChange(day) {
    setOpenDay(null);
    setPackDraft({ text: lessonDraft(day), key: Date.now() });
  }

  // The Calendar's "Change this lesson" names its day in the address (?change=wed): once the built week is on
  // screen and its sheets are made, the pack's box starts the sentence. Asked once, then the address forgets it.
  useEffect(() => {
    if (!askedChange.current || !plan?.plan_id) return;
    if (pack && !lessonCanChange) return;                      // its sheets are still being made: wait for them
    const day = pack ? askedDay(askedChange.current, dailyPlans) : null;
    askedChange.current = null;
    const url = new URL(window.location.href);
    if (url.searchParams.has('change')) {
      url.searchParams.delete('change');
      window.history.replaceState(null, '', url.pathname + url.search + url.hash);
    }
    if (day) setPackDraft({ text: lessonDraft(day), key: Date.now() });
  }, [plan?.plan_id, Boolean(pack), lessonCanChange]);

  const knownStandards = withWording(pacing?.standards, (plan?.focus || plan?.plan_data?.focus)?.standards);

  // This week's lessons with no standards are looked up once when they show: one short call for their
  // units, kept for the class, so the next weeks ask nothing.
  useEffect(() => {
    const asked = standardsAsked.current;
    const ids = openLessonsKey ? openLessonsKey.split(',').filter(id => !asked.has(id)) : [];
    if (!ids.length || !activeClassId) return;
    ids.forEach(id => asked.add(id));
    setFindingStandards(true); setStandardsNote('');
    apiFetch('/api/v1/next-week/lesson-standards/match', {
      method: 'POST',
      body: JSON.stringify({ class_id: activeClassId, lesson_ids: ids }),
    }).then(result => {
      if (!classIsOpen.current) return;
      setFocus(prev => (prev?.pacing ? { ...prev, pacing: applyStandards(prev.pacing, result) } : prev));
      setStandardsNote(result.note || '');
    }).catch(() => {
      if (classIsOpen.current) setStandardsNote("Lulia couldn't look up standards right now. You can add them yourself.");
    }).finally(() => {
      if (classIsOpen.current) setFindingStandards(false);
    });
  }, [activeClassId, openLessonsKey]);

  // The teacher's standards for a lesson. With a preview on that lesson, its days and sheets take them too.
  async function saveLessonStandards(lessonId, codes) {
    const day = canRevise && codes ? dailyPlans.find(d => d.pacing_lesson?.lesson_id === lessonId) : null;
    const result = day
      ? await apiFetch(`/api/v1/next-week/${plan.plan_id}/days/${String(day.day).toLowerCase().slice(0, 3)}/standards`, {
        method: 'PUT', body: JSON.stringify({ codes }),
      })
      : await apiFetch('/api/v1/next-week/lesson-standards', {
        method: 'PUT', body: JSON.stringify({ class_id: activeClassId, lesson_id: lessonId, codes }),
      });
    if (day) {
      applyRevision({ ...result, changed_days: [] });
      setPlan(prev => ({ ...prev, focus: result.focus }));
    }
    if (!codes) standardsAsked.current.delete(lessonId);
    const kept = day ? result.lesson_standards : result;
    setFocus(prev => (prev?.pacing ? { ...prev, pacing: applyStandards(prev.pacing, kept) } : prev));
  }

  function applyPlanningEvidence(summary) {
    if (planningBusy) return false;
    const combined = appendPlanningNote(note, summary);
    if (combined === null) {
      setEvidenceNotice('Make some room in your planning note, then try again.');
      return false;
    }
    editPlanningNote(combined);
    resetPreview();
    setEvidenceNotice('Planning evidence added. Review your note before building the preview.');
    return true;
  }

  function editPlanningNote(value) {
    rememberPlanningNote(teacherId, activeClassId, value);
    setNote(value);
  }

  function resolvePendingEvidence(discard) {
    if (discard) {
      finishPlanningNote(teacherId, activeClassId, pendingEvidence);
    } else {
      const combined = acceptPlanningNote(teacherId, activeClassId, pendingEvidence, selectedEvidence);
      if (combined === null) return;
      setNote(combined);
      resetPreview();
      setEvidenceNotice('Planning evidence is in your note. Review it before building the preview.');
    }
    setPendingEvidence(null);
    setSelectedEvidence('');
  }

  function resetPreview() {
    if (savedPlan) {
      const url = new URL(window.location.href);
      url.searchParams.delete('plan');
      window.history.replaceState(null, '', url.pathname + url.search + url.hash);
    }
    setScheduleFeedback(null);
    setIllustratedDays([]);
    setVersionChoices({});
    setDiagramDraft(null);
    setPackageLook('');
    setEditSchedule(null);
    planRef.current = null;
    setPlan(null);
    setPack(null);
    setChangedDays([]);
    setOpenDay(null);
    setChangedSheets([]);
  }

  // The other days keep what they show: a reopened week's lessons come from its plan, which this clears.
  function changePacedLesson(date, lessonId) {
    setLessonChoices({ ...Object.fromEntries(pacingSlots.map(slot => [slot.date, slot.lesson_id])), [date]: lessonId });
    resetPreview();
  }

  // The lessons follow how last week went (Phase 131). A preview built before that stays, and says it is older.
  function recapSaved(moved, making = null) {
    // A class planning ahead has this week made now, from these answers (Phase 145): the board shows it being made.
    if (making) setAheadRefresh(value => value + 1);
    if (!moved) return;
    setPlan(prev => (prev ? { ...prev, before_recap: true } : prev));
    setFocus(null);
    setFocusRefresh(value => value + 1);
    setAheadRefresh(value => value + 1);
  }

  // The header's arrows, its This week and Next week, and the lead to next week: the same move as the board's.
  function openWeek(monday) {
    openAheadWeek(iso(monday));
  }

  // A week chosen on the plan-ahead board opens here, on its first day still to plan.
  function openAheadWeek(value) {
    const next = mondayOf(fromInput(value));
    if (iso(next) === weekDate) return;
    const first = iso(firstPlanningDay(next));
    resetPreview();
    setFocus(null);
    setFirstDay(first);
    setSourceDays({});
    setAssessmentDraft(null);
    setWeekStart(next);
    reopenWeek({ week_start: iso(next) }, first);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function aheadChanged(kind) {
    if (kind === 'built') loadBuilt();
    else setFocusRefresh(value => value + 1);       // a lesson's length moves this week's days too
  }

  function lessonsSaved() {
    setPreferPacing(true);
    setFocusRefresh(value => value + 1);
    setAheadRefresh(value => value + 1);
  }

  function changeFocusMode() {
    setPreferPacing(value => !value);
    resetPreview();
  }

  // The first day may be any weekday (Phase 138); a Saturday or Sunday means the Monday after it.
  function changeFirstDay(value) {
    if (!value) return;
    const day = schoolDay(fromInput(value));
    const next = mondayOf(day);
    if (iso(day) === startDate) return;

    setFirstDay(iso(day));
    resetPreview();
    if (iso(next) === weekDate) return;
    setFocus(null);
    setSourceDays({});
    setAssessmentDraft(null);
    setWeekStart(next);
    reopenWeek({ week_start: iso(next) }, iso(day));
  }

  function chooseUnit(id) {
    const unit = focusUnits.find(u => u.unit_id === id) || null;
    setUnitId(id);
    setPickedCodes(defaultCodes(unit));
  }

  function toggleCode(code) {
    setPickedCodes(prev => prev.includes(code) ? prev.filter(c => c !== code) : [...prev, code]);
  }

  function applyRevision(result) {
    setPlan(prev => ({
      ...prev,
      daily_plans: result.daily_plans,
      chat: result.chat,
      can_undo: result.can_undo,
      revision: result.revision,
      focus_missing: result.focus_missing,
    }));
    setChangedDays(result.changed_days || []);
  }

  async function reviseWeek(message, pictures) {
    if (!canRevise || planningBusy) return false;
    const previousDates = dailyPlans.map(day => day.date?.slice(0, 10)).filter(Boolean).sort();
    // "Leave Thursday and Friday blank" (Phase 169): asked here with no model, kept only on Keep.
    const own = ownDaysRequest(message, { weekDate, dates: previousDates });
    if (own) {
      setScheduleFeedback(null);
      setOwnCard(own.reason ? { stage: own.reason } : { stage: 'ask', dates: own.dates, rest: own.rest });
      return pictures?.length ? 'words' : true;
    }
    setOwnCard(null);
    const reply = scheduleRequest(message, {
      weekDate, firstDay: previousDates[0] || startDate, teachingDays: dailyPlans.length,
      dates: draftUsesPacing ? pacingDates : schoolDates,
    });
    if (reply) {
      const scheduled = reply.reason ? null : scheduleFor(reply.firstDay, reply.teachingDays, draftUsesPacing);
      if (!focus || !draftFocusReady || reply.reason) {
        setScheduleFeedback({ reason: focus && draftFocusReady ? reply.reason : 'unavailable' });
      } else if (scheduled.dates.join() !== reply.dates.join()) {
        setScheduleFeedback({ reason: 'lessons' });
      } else if (previousDates.join() === reply.dates.join()) {
        setScheduleFeedback({ reason: 'same' });
      } else {
        setScheduleFeedback({ proposal: reply, previousDates });
      }
      // The dates are settled here, in the page. A picture sent with them was not used: it stays in the box.
      return pictures?.length ? 'words' : true;
    }
    setScheduleFeedback(null);
    setRevising(true); setError(null);
    try {
      const result = await apiFetch(`/api/v1/next-week/${plan.plan_id}/revise`, {
        method: 'POST',
        body: JSON.stringify(pictures?.length ? { message, pictures } : { message }),
      });
      applyRevision(result);
      // Lulia read days to keep for the teacher in a less plain message; the teacher still presses Keep.
      if (result.own_days?.length) setOwnCard({ stage: 'ask', dates: result.own_days });
      return true;
    } catch (e) {
      setError(plainError(e));
      return false;
    } finally {
      setRevising(false);
    }
  }

  async function keepOwnDays(dates, label) {
    if (!activeClassId || !dates?.length) return;
    const previousDates = dailyPlans.map(day => day.date?.slice(0, 10)).filter(Boolean).sort();
    setOwnCard(card => ({ ...card, busy: true, error: null }));
    try {
      await apiFetch('/api/v1/own-days', {
        method: 'PUT',
        body: JSON.stringify({ class_id: activeClassId, dates, label, today: iso(new Date()) }),
      });
      if (!classIsOpen.current) return;
      setOwnCard({ stage: 'kept', dates, previousDates, remaining: remainingDates(previousDates, dates) });
      setFocusRefresh(value => value + 1);        // the week's teaching days leave out the teacher's days now
    } catch (e) {
      if (classIsOpen.current) setOwnCard(card => ({ ...card, busy: false, error: plainError(e) }));
    }
  }

  async function giveBackOwnDays() {
    const card = ownCard;
    if (!activeClassId || !card?.dates?.length) return;
    setOwnCard({ ...card, busy: true, error: null });
    try {
      await apiFetch('/api/v1/own-days', {
        method: 'PUT',
        body: JSON.stringify({ class_id: activeClassId, dates: card.dates, own: false, today: iso(new Date()) }),
      });
      if (!classIsOpen.current) return;
      setOwnCard(null);
      setFocusRefresh(value => value + 1);
    } catch (e) {
      if (classIsOpen.current) setOwnCard({ ...card, busy: false, error: plainError(e) });
    }
  }

  function rebuildWithoutOwnDays() {
    const remaining = ownCard?.remaining || [];
    if (!remaining.length) return;
    const change = {
      proposal: { firstDay: remaining[0], teachingDays: remaining.length, dates: remaining },
      previousDates: ownCard.previousDates,
    };
    setOwnCard(null);
    preview(null, change);
  }

  // A built pack changes by message too (Phase 118): its sheets, and since Phase 197 the lesson of a day the teacher
  // names. The days on screen follow the pack: a changed lesson, and the sheets a day gained or lost. New sheets are
  // watched until made.
  async function changePack(path, body, reportProblem = setError) {
    const planId = pack?.plan_id;
    if (!planId || packBusy) return false;
    setPackBusy(true); setError(null);
    try {
      const result = await apiFetch(`/api/v1/next-week/${planId}/pack/${path}`, { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) });
      if (!classIsOpen.current) return true;
      if (path === 'diagrams' && (!result?.applied || result.pack?.plan_id !== planId)) {
        reportProblem('Reopen Week Plan to check whether your diagram changed.');
        return false;
      }
      setPack(result.pack);
      const stored = result.pack?.plan_data;
      if (Array.isArray(stored?.daily_plans)) {
        setPlan(prev => (prev ? { ...prev, daily_plans: stored.daily_plans, focus_missing: stored.focus_missing, figures: stored.figures } : prev));
      }
      setChangedDays(result.changed_days || []);
      setChangedSheets(result.changed || []);
      if (result.pack?.status === 'generating') {
        setApproving(true);
        poll(planId);
      }
      return path === 'diagrams' ? result.pack : true;
    } catch (e) {
      reportProblem(plainError(e));
      return false;
    } finally {
      setPackBusy(false);
    }
  }

  async function undoRevision() {
    if (!canRevise || revising) return;
    setRevising(true); setError(null);
    try {
      const result = await apiFetch(`/api/v1/next-week/${plan.plan_id}/undo`, { method: 'POST' });
      applyRevision(result);
    } catch (e) {
      setError(plainError(e));
    } finally {
      setRevising(false);
    }
  }

  async function loadDna() {
    try {
      const data = await apiFetch(`/api/v1/classes/${activeClassId}/dna`);
      setDna(data.status === 'missing' ? null : data);
    } catch {
      setDna(null);
    }
  }

  async function analyzeDna() {
    if (!activeClassId) return;
    setBusy(true); setError(null);
    try {
      const data = await apiFetch(`/api/v1/classes/${activeClassId}/dna/analyze`, { method: 'POST' });
      setDna(data);
    } catch (e) {
      setError(plainError(e));
    } finally {
      setBusy(false);
    }
  }

  function chooseCollection(length) {
    if (planningBusy || plan || pack || !availableDayCount) return;
    // This is a draft for the selected dates. Never replace the class defaults.
    setDays(Math.min(length, availableDayCount));
    setInclude([...new Set([...include, ...MATERIALS.map(item => item.id)])]);
    if (!Object.keys(sourceDays).length) setCollectionExtras(extras.map(([id]) => id));
    resetPreview();
  }

  function toggleMaterial(id) {
    const next = include.includes(id) ? include.filter(x => x !== id) : [...include, id];
    setInclude(next);
    const kept = next.filter(x => MATERIALS.some(m => m.id === x));
    if (kept.length) saveClassSettings({ materials: kept });
  }

  async function saveClassSettings(change) {
    if (change.period_length_minutes) setPeriodLength(change.period_length_minutes);
    if (change.grouping) setGrouping(change.grouping);
    if (change.level) setLevel(change.level);
    if (change.hmh_use) setHmhUse(change.hmh_use);
    if (change.question_counts) setCounts(prev => ({ ...prev, ...change.question_counts }));
    try {
      const saved = await apiFetch('/api/v1/next-week/class-settings', {
        method: 'PUT',
        body: JSON.stringify({ class_id: activeClassId, ...change }),
      });
      setPeriodLength(saved.period_length_minutes);
      setGrouping(saved.grouping || []);
      setPrintLook(saved.print_look || 'retro_earth');
      setLevel(saved.level || 'on_grade');
      setCounts(saved.question_counts || null);
      setHmhUse(saved.hmh_use || 'print');
      if (change.hmh_use) await reloadLessons();
      if (change.question_counts && canRevise && !revising) {
        // A preview already built takes the new counts with no new preview (Phase 109).
        applyRevision(await apiFetch(`/api/v1/next-week/${plan.plan_id}/question-counts`, { method: 'PUT' }));
      }
    } catch (e) {
      setError(plainError(e));
    }
  }

  // Who makes the textbook's pieces changed (Phase 127): the lessons say it at once, and the teacher's choices stay.
  async function reloadLessons() {
    const params = new URLSearchParams({ class_id: activeClassId, week_start: weekDate });
    const data = await apiFetch(`/api/v1/next-week/focus?${params}`);
    if (!classIsOpen.current) return;
    setFocus(prev => (prev?.pacing && data.pacing ? { ...prev, pacing: data.pacing } : prev));
    setHmhNote(canRevise ? 'Build the preview again and it will follow this.' : '');
  }

  // Slides from a finished sheet of the approved week (Phase 84): the same deck Create makes.
  async function makeSlides(assignmentId) {
    const planId = pack?.plan_id || plan?.plan_id;
    if (!planId || slides[assignmentId]?.busy) return null;
    if (slides[assignmentId]?.deckId) return slides[assignmentId].deckId;
    setSlides(prev => ({ ...prev, [assignmentId]: { busy: true } }));
    try {
      const made = await apiFetch(`/api/v1/next-week/${planId}/slides`, {
        method: 'POST',
        body: JSON.stringify({ assignment_id: assignmentId }),
      });
      setSlides(prev => ({ ...prev, [assignmentId]: { deckId: made.deck_id, summary: made.summary } }));
      return made.deck_id;
    } catch (e) {
      setSlides(prev => ({ ...prev, [assignmentId]: { error: plainError(e) } }));
      return null;
    }
  }

  async function makeAllSlides(items) {
    for (const item of items) {
      if (!slides[item.assignment_id]?.deckId) await makeSlides(item.assignment_id);
    }
  }

  // Practice added or changed after the preview is built goes onto it, with no new preview (Phase 82).
  async function savePracticeToPreview() {
    if (!plan?.plan_id || practiceSaving) return;
    setPracticeSaving(true); setPracticeNotice(''); setError(null);
    try {
      const data = await apiFetch(`/api/v1/next-week/${plan.plan_id}/practice`, {
        method: 'PUT',
        body: JSON.stringify({ practice: practicePayload }),
      });
      setPlan(prev => ({ ...prev, practice: data.practice, plan_data: prev?.plan_data ? { ...prev.plan_data, practice: data.practice } : prev?.plan_data }));
      setPracticeNotice('This week’s preview has your practice now.');
    } catch (e) {
      setError(plainError(e));
    } finally {
      setPracticeSaving(false);
    }
  }

  // A week already built is asked about first: the new one takes its place (Phase 111).
  function startOver() {
    if (!canPreview) return;
    setStartingOver(true);
    loadBuilt();
  }

  // Back to the week the teacher built: the preview nobody approved goes, and its pack shows again.
  async function keepBuilt() {
    if (planningBusy) return;
    setError(null);
    try {
      await apiFetch('/api/v1/next-week/keep-built', {
        method: 'POST', body: JSON.stringify({ class_id: activeClassId, week_start: weekDate }),
      });
      resetPreview();
      await reopenWeek({ week_start: weekDate });
    } catch (e) {
      setError(plainError(e));
    }
  }

  async function preview(replaceFrom = null, change = null) {
    const proposal = change?.proposal;
    const first = proposal?.firstDay || startDate;
    const updatingPackage = proposal && savedShape?.package_request;
    const paced = updatingPackage ? false : proposal ? draftUsesPacing : usePacing;
    const target = proposal ? scheduleFor(first, proposal.teachingDays, paced) : schedule;
    const materials = (proposal ? savedShape?.include || include : include).filter(id => MATERIALS.some(item => item.id === id));
    const assessmentForWeek = materials.includes('quiz_test')
      && (proposal ? savedShape?.assessment_plan : assessmentDraft && assessment.plan);
    const buildFocus = proposal && savedFocus
      ? { unit_id: savedFocus.unit_id || null, standards: (savedFocus.standards || []).map(item => item.code), note: savedFocus.note || null }
      : { unit_id: unitId || null, standards: chosenUnit ? pickedCodes : [], note: note.trim() || null };
    if (!activeClassId || planningBusy) return;
    if (proposal) {
      if (!focus || !materials.length || !draftFocusReady || target.dates.join() !== proposal.dates.join()) {
        setScheduleFeedback({ reason: 'unavailable' });
        return;
      }
    } else if (!canPreview) return;

    setStartingOver(false);
    setBusy(true); setError(null);
    if (!proposal) resetPreview();
    // The day chosen when starting a built week over, else the week's first day when it is not Monday (Phase 138).
    const starts = replaceFrom || (first > weekDate ? first : null);
    const keptKeys = new Set(starts ? plannedDays(weekdaysBefore(weekDate, starts)).map(day => day.key) : []);
    const practice = proposal ? practiceEntries(practiceLines, plannedDays(target.dates).map(day => day.key)) : practicePayload;
    try {
      const data = await apiFetch('/api/v1/next-week/preview', {
        method: 'POST',
        body: JSON.stringify({
          class_id: activeClassId,
          week_start: weekDate,
          days: paced ? target.span.span : previewDayLimit(weekDate, target.dates),
          include: materials,
          practice_preferences: proposal ? savedShape?.practice_preferences : once,
          collection_additions: Object.keys(sourceDays).length ? [] : (proposal ? savedShape?.collection_additions : collectionExtras),
          ...(assessmentForWeek ? { assessment_plan: assessmentForWeek } : {}),
          humanities_selections: sourcePilot && supportsHumanities(activeClass) ? plannedDays(target.dates)
            .map(d => sourceDays[d.key]).filter(item => item && !keptKeys.has(item.day)) : [],
          content_source: 'curriculum',
          period_length_minutes: (proposal ? savedShape?.period : null) || periodLength || undefined,
          grouping: (proposal ? savedShape?.grouping : null) || grouping,
          print_look: (proposal ? savedShape?.print_look : null) || printLook,
          note: buildFocus.note,
          ...(paced
            ? { pacing: { revision: pacing.revision, days: target.selected } }
            : { unit_id: buildFocus.unit_id, standards: buildFocus.standards }),
          practice: practice.filter(line => !keptKeys.has(line.day)),
          ...(starts ? { replace_from: starts } : {}),
          ...(proposal ? { expected_dates: proposal.dates } : {}),
          ...(updatingPackage ? {
            ...reschedulePackage(updatingPackage, proposal.dates),
            replace_from: undefined, collection_additions: [], assessment_plan: undefined,
            print_look: packageLook || savedShape.print_look || printLook,
          } : {}),
        }),
      });
      if (!classIsOpen.current) return;
      if (proposal) {
        resetPreview();
        if (updatingPackage) {
          const defaults = packageDefaults(data);
          setIllustratedDays(defaults.images);
          setVersionChoices(defaults.copies);
          const url = new URL(window.location.href);
          url.searchParams.set('plan', data.plan_id);
          url.searchParams.set('week', weekDate);
          window.history.replaceState(null, '', url.pathname + url.search);
        }
        setFirstDay(proposal.firstDay);
        setDays(proposal.teachingDays);
        setPreferPacing(paced);
        setInclude(materials);
        setAssessmentDraft(assessmentForWeek || null);
        if (savedFocus) {
          setUnitId(buildFocus.unit_id || '');
          setPickedCodes(buildFocus.standards);
          setNote(buildFocus.note || '');
        }
        setScheduleFeedback({
          previousDates: change.previousDates,
          appliedDates: (data.daily_plans || []).map(day => day.date?.slice(0, 10)).filter(Boolean),
        });
      }
      planRef.current = data;
      setPlan(data);
      setPracticeDraft({});
    } catch (e) {
      if (!classIsOpen.current) return;
      if (proposal) setScheduleFeedback({ ...change, error: plainError(e) });
      else setError(plainError(e));
      if ((paced || proposal) && /^API 409:/.test(e.message)) {
        setFocus(null);
        setFocusRefresh(value => value + 1);
      }
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    if (!plan?.plan_id || revising || approving || diagrams.problem || (packageMode && pack && !restartEmpty) || (!pack && copyCount > 40)) return;
    setApproving(true); setError(null);
    try {
      await apiFetch(`/api/v1/next-week/${plan.plan_id}/approve`, {
        method: 'PUT',
        body: JSON.stringify({ sync_to_classroom: false, replace_built: Boolean(replaced),
          ...(restartEmpty && { revision: plan.revision ?? 0 }),
          ...(diagrams.payload && { shared_diagrams: diagrams.payload }),
          ...(!pack ? { revision: plan.revision ?? 0, collection_versions: selectedVersions,
            ...((packageLook || packageMode) && { print_look: packageLook || savedShape.print_look || printLook }),
            illustrated_worksheet_days: illustratedDays.filter(id => dailyPlans.some(d => d.day === id
              && d.work_orders?.some(o => o.output_template_id === 'worksheet'))) } : {}) }),
      });
      await poll(plan.plan_id);
    } catch (e) {
      setError(plainError(e));
      setApproving(false);
    }
    loadBuilt();
  }

  async function poll(planId) {
    for (let i = 0; i < 120; i++) {
      await new Promise(r => setTimeout(r, 3000));
      if (!classIsOpen.current) return;
      try {
        const data = await apiFetch(`/api/v1/next-week/${planId}`);
        if (!classIsOpen.current) return;
        setPack(data);
        if (['complete', 'partial', 'failed'].includes(data.status)) {
          setApproving(false);
          return;
        }
      } catch {
        // transient poll errors are fine
      }
    }
    setApproving(false);
    setError('Generation is still running. Check back in a minute.');
  }

  async function reviseArtifact(assignmentId, action) {
    const key = `${assignmentId}:${action}`;
    setArtifactBusy(prev => ({ ...prev, [key]: true }));
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/assignments/${assignmentId}/revise`, {
        method: 'POST',
        body: JSON.stringify({ action, replace_in_plan: true }),
      });
      const planId = res.plan_id || pack?.plan_id || plan?.plan_id;
      if (planId) {
        await poll(planId);
      }
    } catch (e) {
      setError(plainError(e));
    } finally {
      setArtifactBusy(prev => ({ ...prev, [key]: false }));
    }
  }

  // The header names the week; a week planned from a later day than its Monday also says from when (Phase 138).
  const fromDay = useMemo(() => (startDate === weekDate ? '' : fromInput(startDate).toLocaleDateString('en-US', {
    weekday: 'short', month: 'short', day: 'numeric',
  }).replace(',', '')), [startDate, weekDate]);

  if (!activeClassId) {
    return (
      <div className="max-w-[900px] mx-auto text-center py-16">
        <CalendarDays className="w-12 h-12 mx-auto mb-4" style={{ color: 'var(--text-muted)' }} />
        <h1 className="font-serif text-[24px]" style={{ color: 'var(--text-dark)' }}>Select a class</h1>
        <p className="text-[14px] mt-1" style={{ color: 'var(--text-mid)' }}>
          Week Plan packs are built from a class curriculum and materials.
        </p>
      </div>
    );
  }

  return (
    <div className={`${styles.page} max-w-[1120px] mx-auto space-y-6 pb-24`}>
      <header className={styles.header}>
        <div className={styles.heading}>
          {activeClass?.name && <p className={styles.className}>{activeClass.name}</p>}
          <h1>Week Plan</h1>
          {/* Which week is on screen, in words: the page opens on the week under way until Friday afternoon. */}
          <WeekNav weekStart={weekStart} disabled={planningBusy} onOpen={openWeek} />
          <p className={styles.dates}>
            {fromDay && <span>From {fromDay}</span>}
            <span>{packageMode ? (packageMode === 'unit' ? 'Complete unit' : 'Complete lesson')
              : usePacing ? 'Pacing map' : 'Library-first, quality-checked pack'}</span>
          </p>
          <Link href={`/calendar?week=${weekDate}`} className={styles.calendar}>
            <CalendarDays size={15} aria-hidden="true" /> See it on the Calendar
          </Link>
        </div>
        {!packageMode && <div className={styles.actions}>
          <Link href="/library"
            className="action-secondary inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold">
            <Upload className="w-4 h-4" /> Add materials
          </Link>
          <button onClick={() => (weekBuilt ? startOver() : preview())} disabled={!canPreview}
            title={focusReady ? undefined : usePacing ? 'Choose at least one lesson' : 'Choose what this week covers first'}
            className="action-primary inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold">
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : weekBuilt ? <RefreshCw className="w-4 h-4" /> : <Sparkles className="w-4 h-4" />}
            {busy ? 'Building your week...' : weekBuilt ? 'Start this week over' : 'Build preview'}
          </button>
        </div>}
      </header>

      {error && (
        <div role="alert" className="rounded-card p-4 text-[13px]" style={{ background: '#FEF2F2', color: '#B91C1C', border: '1px solid #EF4444' }}>
          {error}
        </div>
      )}

      {/* From Thursday, or once this week is built, next week is the first thing offered. */}
      {!packageMode && <NextWeekLead classId={activeClassId} weekStart={weekStart} built={weekBuilt} disabled={planningBusy} onOpen={openWeek} />}

      {startingOver && (
        <StartOverDialog built={built} weekDate={weekDate} start={startDate} onClose={() => setStartingOver(false)} onStart={preview} />
      )}
      {!packageMode && weekBuilt && !busy && !approving && !pack && (
        <BuiltWeekBanner built={built} preview={previewStart} disabled={planningBusy} onKeep={keepBuilt} />
      )}

      {!packageMode && !pack && built && built.week === weekDate && !built.built && (
        <WeekRecap classId={activeClassId} weekDate={weekDate} disabled={planningBusy} onSaved={recapSaved} />
      )}

      {!pack && !packageMode && (
        <PlanAhead classId={activeClassId} weekDate={weekDate} disabled={planningBusy} refreshKey={aheadRefresh}
          onOpenWeek={openAheadWeek} onPlanChanged={aheadChanged} />
      )}

      {!packageMode && <GoogleRecommendations classId={activeClassId} onAddToNextWeek={applyPlanningEvidence} disabled={planningBusy} />}
      {pendingEvidence && (
        <section className="rounded-card border border-[var(--border)] bg-[var(--warm-card)] p-4" aria-label="Pending planning evidence">
          <h2 className="font-serif text-lg">Fit the suggestion into your note</h2>
          <p className="my-2 text-sm">{planningNoteCapacity(note)} characters are available for a new paragraph. Shorten the class-level suggestion or edit your planning note.</p>
          <label className="block text-sm font-semibold">Class-level suggestion
            <textarea value={selectedEvidence} rows={3} onChange={(event) => setSelectedEvidence(event.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border)] p-2" />
          </label>
          <div className="mt-2 flex gap-4 text-sm font-semibold">
            <button type="button" disabled={planningBusy || !selectedEvidence.trim() || appendPlanningNote(note, selectedEvidence) === null}
              className="rounded-xl bg-[var(--text-dark)] px-3 py-2 text-white disabled:opacity-50" onClick={() => resolvePendingEvidence(false)}>Add to note</button>
            <button type="button" onClick={() => resolvePendingEvidence(true)}>Discard suggestion</button>
          </div>
        </section>
      )}

      {!packageMode && <>
      <section aria-labelledby="week-focus-title" className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id="week-focus-title" className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>
            What are we covering?
          </h2>
          {pacing && (
            <button type="button" disabled={planningBusy} onClick={changeFocusMode}
              className="text-[13px] font-bold underline underline-offset-2 disabled:opacity-50" style={{ color: 'var(--action-terracotta)' }}>
              {usePacing ? 'Plan by unit or standards' : 'Use the pacing map'}
            </button>
          )}
        </div>
        <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
          {usePacing && `${[pacing.program, pacing.edition].filter(Boolean).join(' · ')}. ${pacing.lessons.some(lesson => lesson.planned_date)
            ? 'Each day starts on the lesson your calendar dates for it. Change any day, or choose the same lesson again for a lesson that takes longer.'
            : 'Choose a lesson for each day you want to plan. For multi-day lessons, choose the same lesson again.'}`}
          {!usePacing && focus?.source === 'curriculum' && 'Your current unit is selected, with the standards you have not taught yet.'}
          {!usePacing && (focus?.source === 'national' || (studio && activeClass?.course_id && focus?.source === 'state')) &&
            `Choose a unit from the standards for ${activeClass?.course_name || 'this course'}.`}
          {!usePacing && focus?.source === 'state' && !(studio && activeClass?.course_id) && (pacing
            ? `Choose from ${focus.state_code}'s units for this class.`
            : `You have no curriculum yet, so these are ${focus.state_code}'s units for this class.`)}
          {!usePacing && focus?.source === 'none' && !focus.failed && 'Tell Lulia what you are teaching this week.'}
          {focus === null && 'Loading your units...'}
        </p>
        {focus?.failed && (
          <p role="alert" className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] font-semibold" style={{ color: 'var(--red)' }}>
            Lulia couldn&apos;t load this class&apos;s units and lessons. Everything you saved is still there.
            <button type="button" onClick={() => setFocusRefresh(n => n + 1)} className="font-bold underline underline-offset-2" style={{ color: 'var(--action-terracotta)' }}>
              Try again
            </button>
          </p>
        )}
        {!usePacing && focus?.note && (
          <p className="text-[12px] rounded-lg px-3 py-2 mt-3" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
            {focus.note}
          </p>
        )}
        {!usePacing && studio && activeClass?.course_id && focus?.source === 'none' && !focus.failed && !focus.state_code &&
          <Link href="/settings" className="font-bold underline">Choose a state in Settings</Link>}
        {!usePacing && studio && activeClass?.course_id && focus?.source === 'none' && !focus.failed && focus.available_tier &&
          <CourseStandards classId={activeClassId} courseName={activeClass.course_name} state={focus.state_code}
            label="Choose course standards" onSaved={() => setFocusRefresh(n => n + 1)} />}
        <DrivePacingOffer offer={focus?.drive_pacing} disabled={planningBusy} onUsed={() => setFocusRefresh(n => n + 1)} />
        <YearDue classId={activeClassId} due={focus?.year_due} disabled={planningBusy} onWritten={() => setFocusRefresh(n => n + 1)} />

        {focus && (
          <div className={styles.focusFields}>
            {usePacing ? (
              <div id="next-week-lessons" tabIndex={-1}>
                <PacingSchedule pacing={pacing} slots={pacingSlots} from={startDate} onLessonChange={changePacedLesson} disabled={planningBusy}
                  findingStandards={findingStandards} onEditStandards={setEditingLesson} />
                {standardsNote && <p role="status" className="mt-2 text-[12px]" style={{ color: 'var(--text-mid)' }}>{standardsNote}</p>}
                {hasTextbook && (
                  <label className="block mt-3 rounded-xl px-3 py-2.5 text-[12.5px] font-bold" style={{ background: 'var(--cream)', border: '1px solid var(--border)', color: 'var(--text-dark)' }}>
                    HMH worksheets for this class
                    <select value={hmhUse} disabled={planningBusy} onChange={e => saveClassSettings({ hmh_use: e.target.value })}
                      className="mt-1 w-full rounded-lg px-2.5 py-1.5 text-[13px] font-normal"
                      style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }}>
                      <option value="print">I print HMH&apos;s</option>
                      <option value="online">Students use HMH online</option>
                      <option value="both">Both: printed and online</option>
                      <option value="lulia">Lulia makes its own</option>
                    </select>
                    <span className="block mt-1 font-normal text-[12px]" style={{ color: 'var(--text-mid)' }}>{HMH_USE_HINTS[hmhUse] || HMH_USE_HINTS.print} Saved for this class.</span>
                    {hmhNote && <span role="status" className="block mt-1 text-[12px]" style={{ color: 'var(--action-terracotta)' }}>{hmhNote}</span>}
                  </label>
                )}
                {pacing.hmh_open > 0 && (
                  <p className="mt-2 text-[12.5px]" style={{ color: 'var(--text-mid)' }}>
                    {pacing.hmh_open} of these lessons {pacing.hmh_open === 1 ? 'has' : 'have'} no HMH lesson yet.{' '}
                    <Link href={`/curriculum/hmh?class=${activeClassId}`} className="font-bold underline underline-offset-2" style={{ color: 'var(--action-terracotta)' }}>
                      Match {pacing.hmh_open === 1 ? 'it' : 'them'} for the student book pages
                    </Link>
                  </p>
                )}
              </div>
            ) : focusUnits.length > 0 && <div>
              <label htmlFor="week-unit" className="block text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>
                Unit
              </label>
              <select id="week-unit" value={unitId} disabled={busy} onChange={e => chooseUnit(e.target.value)}
                className="w-full rounded-xl px-3 py-2 text-[14px]"
                style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }}>
                {focus.source !== 'curriculum' && <option value="">Choose a unit...</option>}
                {focusUnits.map(unit => (
                  <option key={unit.unit_id} value={unit.unit_id}>
                    {unit.name}{unit.unit_id === focus.current_unit_id ? ' (current)' : ''}
                  </option>
                ))}
              </select>

              {chosenUnit && chosenUnit.standards.length > 0 && (
                <fieldset className="mt-3" disabled={busy}>
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <legend className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
                      Standards for this week
                    </legend>
                    <div className="flex gap-3 text-[12px] font-semibold">
                      <button type="button" onClick={() => setPickedCodes(chosenUnit.standards.map(s => s.code))} style={{ color: 'var(--action-terracotta)' }}>
                        All
                      </button>
                      <button type="button" onClick={() => setPickedCodes([])} style={{ color: 'var(--text-mid)' }}>
                        None
                      </button>
                    </div>
                  </div>
                  <div className="space-y-1.5 max-h-[220px] overflow-y-auto pr-1">
                    {chosenUnit.standards.map(standard => {
                      const picked = pickedCodes.includes(standard.code);
                      return (
                        <label key={standard.code} className="flex items-start gap-2 rounded-xl px-3 py-2 cursor-pointer focus-within:ring-2"
                          style={{ background: picked ? 'var(--selection-bg)' : 'var(--warm-card)', border: picked ? '1px solid var(--selection-border)' : '1px solid var(--border)' }}>
                          <input type="checkbox" checked={picked} onChange={() => toggleCode(standard.code)} className="mt-0.5" style={{ accentColor: 'var(--action-terracotta)' }} />
                          <span className="text-[11px] font-mono font-bold flex-shrink-0 mt-0.5" style={{ color: 'var(--text-mid)' }}>{standard.code}</span>
                          <span className="flex-1 min-w-0 text-[13px]" style={{ color: 'var(--text-dark)' }}>
                            {standard.description || 'Wording not on file'}
                          </span>
                          {standard.other_grade && (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
                              {gradeLabel(standard.grade_level)}
                            </span>
                          )}
                          {standard.taught && (
                            <span className="text-[10px] font-bold px-2 py-0.5 rounded-full flex-shrink-0" style={{ background: 'var(--green-bg, #DCFCE7)', color: 'var(--green-text, #16A34A)' }}>
                              Taught
                            </span>
                          )}
                        </label>
                      );
                    })}
                  </div>
                  {pickedCodes.length === 0 && (
                    <p className="text-[12px] mt-2" style={{ color: 'var(--text-mid)' }}>Choose at least one standard.</p>
                  )}
                </fieldset>
              )}
              {!pacing && chosenUnit && chosenUnit.standards.length > 0 && (
                <LessonSuggestions classId={activeClassId} weekDate={weekDate} unitId={unitId} codes={pickedCodes} note={note}
                  disabled={planningBusy} onSaved={lessonsSaved} />
              )}
            </div>}

            <div>
              <label htmlFor="week-note" className="block text-[12px] font-bold mb-1" style={{ color: 'var(--text-mid)' }}>
                {usePacing || focusUnits.length > 0 ? 'Anything else for this week? (optional)' : 'What are you covering?'}
              </label>
              <textarea id="week-note" value={note} disabled={planningBusy} maxLength={NOTE_LIMIT} rows={5} onChange={e => editPlanningNote(e.target.value)}
                placeholder="For example: microscope lab on Wednesday, no homework on Friday."
                className="w-full rounded-xl px-3 py-2 text-[13px] resize-none"
                style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }} />
              {evidenceNotice && <p role="status" className="mt-2 text-xs text-stone-700">{evidenceNotice}</p>}
            </div>
          </div>
        )}
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-[1.1fr_0.9fr] gap-4">
        <div className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>
                What Lulia learned
              </h2>
              <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>
                This pack uses what you chose above, your uploaded examples, and class context.
              </p>
            </div>
            <button onClick={analyzeDna} disabled={busy}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
              style={{ background: 'var(--cream)', color: 'var(--action-terracotta)' }}>
              <RefreshCw className="w-3.5 h-3.5" /> Refresh
            </button>
          </div>
          {dnaSummary ? (
            <div className="mt-4 space-y-2">
              <p className="text-[14px] font-bold" style={{ color: 'var(--text-dark)' }}>
                {dnaSummary.headline}
              </p>
              {(dnaSummary.what_lulia_learned || []).map(line => (
                <div key={line} className="flex items-start gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
                  <CheckCircle className="w-4 h-4 mt-0.5 flex-shrink-0" style={{ color: 'var(--sage)' }} />
                  <span>{line}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="mt-4 rounded-xl p-4" style={{ background: 'var(--cream)' }}>
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                Upload a pacing guide and a few old materials, then refresh this summary.
              </p>
            </div>
          )}
          {activeClassId && focus?.class_settings?.support_choices?.length > 0 && (
            <ClassSupports key={activeClassId} classId={activeClassId} settings={focus.class_settings}
              disabled={planningBusy} onSaved={instructional_supports => setFocus(current => current && ({
                ...current, class_settings: { ...current.class_settings, instructional_supports },
              }))} />
          )}
          {activeClassId && focus?.class_settings?.student_slide_intro && (
            <ClassSlideIntro key={`intro-${activeClassId}`} classId={activeClassId} saved={focus.class_settings.student_slide_intro}
              disabled={planningBusy} onSaved={student_slide_intro => setFocus(current => current && ({
                ...current, class_settings: { ...current.class_settings, student_slide_intro },
              }))} />
          )}
          {activeClassId && focus?.class_settings?.student_slide_space && (
            <ClassSlideSpace key={`slide-space-${activeClassId}`} classId={activeClassId} saved={focus.class_settings.student_slide_space}
              disabled={planningBusy} onSaved={student_slide_space => setFocus(current => current && ({
                ...current, class_settings: { ...current.class_settings, student_slide_space },
              }))} />
          )}
          {activeClassId && focus?.class_settings?.worksheet_columns && (
            <ClassWorksheetColumns key={`columns-${activeClassId}`} classId={activeClassId} saved={focus.class_settings.worksheet_columns}
              disabled={planningBusy} onSaved={worksheet_columns => setFocus(current => current && ({
                ...current, class_settings: { ...current.class_settings, worksheet_columns },
              }))} />
          )}
          {activeClassId && focus?.class_settings?.worksheet_print_size && (
            <ClassPrintSize key={`size-${activeClassId}`} classId={activeClassId} saved={focus.class_settings.worksheet_print_size}
              disabled={planningBusy} onSaved={worksheet_print_size => setFocus(current => current && ({
                ...current, class_settings: { ...current.class_settings, worksheet_print_size },
              }))} />
          )}
          {activeClassId && focus?.class_settings?.answer_space && (
            <ClassAnswerSpace key={`space-${activeClassId}`} classId={activeClassId} saved={focus.class_settings.answer_space}
              disabled={planningBusy} onSaved={answer_space => setFocus(current => current && ({
                ...current, class_settings: { ...current.class_settings, answer_space },
              }))} />
          )}
        </div>

        <div id="next-week-schedule" tabIndex={-1} className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <h2 className="font-serif text-[20px]" style={{ color: 'var(--text-dark)' }}>Pack setup</h2>
          {!plan && !pack && (
            <div className="mt-3 rounded-xl p-3" style={{ background: 'var(--cream)' }}>
              <div className="flex flex-wrap gap-2">
                {[[1, 'Create a complete lesson'], [5, 'Create a complete unit']].map(([length, label]) => (
                  <button key={length} type="button" disabled={planningBusy || availableDayCount < Math.min(length, 2)}
                    className="rounded-xl bg-emerald-900 px-3 py-2 text-xs font-bold text-white disabled:opacity-50"
                    onClick={() => chooseCollection(length)}>{label}</button>
                ))}
              </div>
              <p className="text-xs mt-2" style={{ color: 'var(--text-mid)' }}>
                Start with a guide, warm-up, worksheet, notes, slides, practice, cards and checks for understanding.
                Choose one day or up to five available days. Adjust the pack below and review the outline before building.
              </p>
            </div>
          )}
          <div className="grid grid-cols-2 gap-3 mt-4">
            <label className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
              First day
              <input type="date" value={startDate} disabled={planningBusy} onChange={e => changeFirstDay(e.target.value)}
                className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
                style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }} />
            </label>
            <label className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
              Teaching days
              <select value={selectedDayCount} disabled={planningBusy || availableDayCount === 0}
                onChange={e => { setDays(Number(e.target.value)); resetPreview(); }}
                className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
                style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }}>
                {availableDayCount === 0 && <option value={0}>0 days</option>}
                {[1, 2, 3, 4, 5].slice(0, availableDayCount).map(d => <option key={d} value={d}>{d} day{d > 1 ? 's' : ''}</option>)}
              </select>
            </label>
          </div>
          {span.days.length > 0 && (
            <p className="mt-1 text-[11px]" style={{ color: 'var(--text-mid)' }}>Plans {dayList(span.days)}.</p>
          )}
          <label className="block mt-3 text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
            Class length
            <select value={periodLength || 50} disabled={planningBusy}
              onChange={e => saveClassSettings({ period_length_minutes: Number(e.target.value) })}
              className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
              style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }}>
              {[...new Set([...CLASS_LENGTHS, periodLength || 50])].sort((a, b) => a - b).map(minutes => (
                <option key={minutes} value={minutes}>{minutes} minutes</option>
              ))}
            </select>
            <span className="block mt-1 font-normal text-[11px]">
              Saved for this class. Each day opens with a {(periodLength || 50) >= 50 ? 10 : 5}-minute warm-up, then changes activity at least every 30 minutes.
            </span>
          </label>
          <div className="grid grid-cols-2 gap-2 mt-4">
            {MATERIALS.map(({ id, label, hint, icon: Icon }) => {
              const active = include.includes(id);
              return (
                <button key={id} onClick={() => toggleMaterial(id)}
                  className="flex items-start gap-2 rounded-xl px-3 py-2 text-[12px] font-bold text-left"
                  style={{
                    background: active ? 'var(--selection-bg)' : 'var(--cream)',
                    color: active ? 'var(--action-terracotta)' : 'var(--text-mid)',
                    border: active ? '1px solid var(--selection-border)' : '1px solid var(--border)',
                  }}>
                  <Icon className="w-4 h-4 mt-0.5 flex-shrink-0" />
                  <span>{label}<span className="block font-normal text-[11px]" style={{ color: 'var(--text-mid)' }}>{hint}</span></span>
                </button>
              );
            })}
          </div>
          {!plan && !pack && (!Object.keys(sourceDays).length ? (
            <CollectionChoices selected={collectionExtras} change={setCollectionExtras} disabled={planningBusy} />
          ) : <p className="mt-3 text-xs">Add optional materials in the preview on days without a source activity.</p>)}
          <p className="text-xs mt-3 leading-relaxed" style={{ color: 'var(--text-mid)' }}>
            The lesson plan is available in Word from the preview. Choose illustrations and adapted copies before approval.
            Student slides are for independent work. Teaching slides follow the lesson, or you can make them from a finished sheet later.
          </p>
          {sourcePilot && supportsHumanities(activeClass) && <PlannedHumanities days={practiceDays} grade={activeClass.grade_level} subject={activeClass.subject}
            busy={planningBusy} selections={sourceDays} onChange={next => { setSourceDays(next); resetPreview(); }} />}
          {testDays && <AssessmentPlanner week key={weekDate} classId={activeClassId} disabled={planningBusy}
            draft={assessmentDraft} result={assessment} onChange={next => { setAssessmentDraft(next); resetPreview(); }} />}
          {counts && countIds.length > 0 && (
            <fieldset className="mt-4" disabled={planningBusy}>
              <legend className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>Questions on each · class defaults</legend>
              <div className="grid grid-cols-2 gap-3 mt-1.5">
                {countIds.map(id => (
                  <label key={id} className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
                    {COUNT_LABELS[id]}
                    <select value={counts[id] || ''} onChange={e => saveClassSettings({ question_counts: { [id]: Number(e.target.value) } })}
                      className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
                      style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }}>
                      {[...new Set([...(countChoices[id] || []), counts[id]])].filter(Boolean).sort((a, b) => a - b).map(n => (
                        <option key={n} value={n}>{n} questions</option>
                      ))}
                    </select>
                  </label>
                ))}
              </div>
              <span className="block mt-1 text-[11px]" style={{ color: 'var(--text-mid)' }}>
                Saved for this class, and the planner can&apos;t change it. For one different sheet, tell Lulia below.
              </span>
            </fieldset>
          )}
          <label className="block mt-4 text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
            Level
            <select value={level} disabled={planningBusy} onChange={e => saveClassSettings({ level: e.target.value })}
              className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
              style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }}>
              {LEVELS.map(l => <option key={l.id} value={l.id}>{l.label}</option>)}
            </select>
            <span className="block mt-1 font-normal text-[11px]">
              {(LEVELS.find(l => l.id === level) || LEVELS[1]).hint}. Saved for this class.
            </span>
          </label>
          {showPractice && <PracticePreferences pack slides={hasStudentSlides} value={once} choices={practiceChoicesForWeek}
            saved={{ ...focus?.class_settings, level, question_counts: counts }} change={setPracticeDraft} disabled={planningBusy} />}
          <label className="block mt-4 text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>
            Printing
            <select value={printLook} disabled={planningBusy} onChange={e => saveClassSettings({ print_look: e.target.value })}
              className="mt-1 w-full rounded-xl px-3 py-2 text-[13px]"
              style={{ border: '1px solid var(--control-border)', background: 'var(--warm-card)', color: 'var(--text-dark)' }}>
              {PRINT_LOOKS.map(look => <option key={look.id} value={look.id}>{look.label}</option>)}
            </select>
            <span className="block mt-1 font-normal text-[11px]">
              {(PRINT_LOOKS.find(look => look.id === printLook) || PRINT_LOOKS[0]).hint} Saved for this class.
            </span>
          </label>
          <div className="mt-4">
            <p className="text-[12px] font-bold" style={{ color: 'var(--text-mid)' }}>Grouping on some days</p>
            <div className="flex flex-wrap gap-2 mt-1.5">
              {GROUPINGS.map(({ id, label }) => {
                const active = grouping.includes(id);
                return (
                  <button key={id} type="button" aria-pressed={active} disabled={planningBusy}
                    onClick={() => saveClassSettings({ grouping: active ? grouping.filter(g => g !== id) : [...grouping, id] })}
                    className="rounded-full px-3 py-1.5 text-[12px] font-bold disabled:opacity-50"
                    style={{
                      background: active ? 'var(--selection-bg)' : 'var(--warm-card)',
                      color: active ? 'var(--action-terracotta)' : 'var(--text-mid)',
                      border: active ? '1px solid var(--selection-border)' : '1px solid var(--border)',
                    }}>
                    {label}
                  </button>
                );
              })}
            </div>
            <p className="text-[11px] mt-1" style={{ color: 'var(--text-mid)' }}>
              Lulia puts these on about half the days. Say more in &quot;Anything else for this week?&quot;
            </p>
          </div>
          <PracticeOnSites classId={activeClassId} days={practiceDays} lines={practiceLines}
            onChange={next => { setPracticeLines(next); setPracticeNotice(''); }} disabled={planningBusy || practiceSaving}
            footer={practiceChanged ? (
              <button type="button" onClick={savePracticeToPreview} disabled={practiceSaving || planningBusy}
                className="action-primary mt-3 rounded-xl px-3 py-2 text-[12px] font-bold disabled:opacity-50">
                {practiceSaving ? 'Saving…' : 'Update this week’s preview'}
              </button>
            ) : practiceNotice ? (
              <p role="status" className="mt-2 text-[12px]" style={{ color: 'var(--text-mid)' }}>{practiceNotice}</p>
            ) : null} />
        </div>
      </section>

      </>}
      {dailyPlans.length > 0 && (
        <section className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>
                {packageMode === 'unit' ? 'Unit preview' : packageMode === 'lesson' ? 'Lesson preview' : 'Preview'}
              </h2>
              <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
                {pack ? 'This is the week you built. To change one day’s lesson, open the day.' : plan?.before_recap
                  ? 'You answered how last week went after this was built. Build the preview again and it will follow the new dates.'
                  : 'Review the week, then approve to build materials.'}
                {keptDays.length > 0 && ` ${dayNames(keptDays)} ${keptDays.length === 1 ? 'keeps' : 'keep'} what you built before; see your Calendar.`}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {canRevise && (
                packageMode ? <button type="button" className="px-3 py-2 text-sm font-bold underline"
                  disabled={planningBusy} aria-expanded={!!editSchedule}
                  onClick={() => setEditSchedule(editSchedule ? null : { firstDay: dailyPlans[0].date, days: dailyPlans.length })}>
                  Edit schedule
                </button> : <a href="#next-week-schedule" className="px-3 py-2 text-sm font-bold underline" style={{ color: 'var(--text-mid)' }}>Edit schedule</a>
              )}
              <WeekFiles planId={pack?.plan_id || plan?.plan_id} disabled={planningBusy}
                fileBase={`${activeClass?.name || 'Class'} - week of ${weekDate}`}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold disabled:opacity-50"
                style={{ background: 'var(--warm-card)', color: 'var(--text-dark)', border: '1px solid var(--control-border)' }} />
              {(!packageMode || !pack || restartEmpty) && <button onClick={approve} disabled={Boolean(diagrams.problem) || planningBusy || pack?.status === 'complete' || (!pack && copyCount > 40)}
                className="action-primary inline-flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-bold">
                {approving ? <Loader2 className="w-4 h-4 animate-spin" /> : <ArrowRight className="w-4 h-4" />}
                {restartEmpty ? 'Retry approved package' : replaced ? 'Approve & replace' : 'Approve & build'}
              </button>}
            </div>
          </div>
          {canRevise && packageMode && editSchedule && <fieldset disabled={planningBusy}
            className="mb-4 rounded-xl border border-[var(--border)] p-4 text-sm">
            <legend className="px-2 font-bold">Replan this week</legend>
            <p>Make a new outline from your original request and formats. Review any individual edits and supports again.</p>
            <div className="mt-3 flex flex-wrap items-end gap-3">
              <label>First day<select className="mt-1 block rounded-lg border p-2" value={editSchedule.firstDay}
                onChange={e => setEditSchedule({...editSchedule,firstDay:e.target.value})}>
                {schoolDates.map(day => <option key={day} value={day}>{plannedDays([day])[0]?.label}</option>)}
              </select></label>
              <label>Teaching days<select className="mt-1 block rounded-lg border p-2" value={editSchedule.days}
                onChange={e => setEditSchedule({...editSchedule,days:Number(e.target.value)})}>
                {[1,2,3,4,5].map(n => <option key={n} value={n}>{n}</option>)}
              </select></label>
              <button type="button" className="action-secondary rounded-xl px-3 py-2 font-bold" disabled={!focus}
                onClick={() => {
                  const dates = scheduleFor(editSchedule.firstDay, editSchedule.days, false).dates;
                  if (dates.length !== editSchedule.days) return setError('Choose a first day and length that fit this school week.');
                  try { reschedulePackage(savedShape.package_request, dates); } catch (e) { setError(e.message); return; }
                  preview(null, { proposal:{ firstDay:editSchedule.firstDay, teachingDays:dates.length, dates },
                    previousDates: dailyPlans.map(d => d.date) });
                }}>Preview new dates</button>
            </div>
          </fieldset>}
          {canRevise && savedShape?.by_lesson && (
            <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-emerald-950" aria-live="polite">
              <p className="text-sm font-bold">Your pack · {dailyPlans.reduce((n, d) => n + (d.work_orders?.length || 0), 0)} materials
                {copyCount > 0 && ` + ${copyCount} adapted ${copyCount === 1 ? 'copy' : 'copies'}`}</p>
              <p className="mt-1 text-xs leading-relaxed">Includes the formal lesson plan and private answer keys for scored work.
                Check the choices below before building. Materials stay in your account until you share them.</p>
            </div>
          )}
          {canRevise && savedShape?.by_lesson && (
            <PackageAppearance looks={PRINT_LOOKS} value={packageLook || savedShape.print_look || printLook}
              days={dailyPlans} change={setPackageLook} saved={printLook} disabled={planningBusy}
              remember={look => saveClassSettings({ print_look: look })} />
          )}
          {canRevise && dailyPlans.some(day => day.work_orders?.some(wo => wo.output_template_id === 'worksheet')) && (
            <fieldset className="mb-4 flex flex-wrap gap-x-4 gap-y-2 rounded-xl border border-[var(--border)] px-3 py-2"
              disabled={planningBusy}>
              <legend className="px-1 text-xs font-bold">Allow teaching illustrations on worksheets</legend>
              {dailyPlans.filter(day => day.work_orders?.some(wo => wo.output_template_id === 'worksheet')).map(day => (
                <label key={day.day} className="inline-flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={illustratedDays.includes(day.day)}
                    onChange={event => setIllustratedDays(days => event.target.checked ? [...days, day.day] : days.filter(d => d !== day.day))} />
                  {DAY_LABELS[day.day] || day.day}
                </label>
              ))}
            </fieldset>
          )}
          {canRevise && canPickDiagrams && (
            <SharedDiagrams key={diagramScopeId} plan={plan} classId={activeClassId} draft={diagramDraft}
              scope={diagramScopeId} change={setDiagramDraft} problem={diagrams.problem}
              names={DAY_LABELS} disabled={planningBusy} />
          )}
          {canRevise && <SupportChoices targets={targets} choices={versionChoices} change={setVersionChoices}
            disabled={planningBusy} names={DAY_LABELS} templateLabel={templateLabel} />}
          {canRevise && copyCount > 40 && <p role="alert" className="mb-4 text-sm font-bold text-red-900">
            Choose up to 40 adapted copies per package. Remove {copyCount - 40} before building.
          </p>}
          {canRevise && savedShape?.by_lesson && (
            <LessonOutline key={`${plan.plan_id}-${plan.revision || 0}`} days={dailyPlans} plan={plan} names={DAY_LABELS}
              templateLabel={templateLabel} disabled={planningBusy} saved={applyRevision} />
          )}
          <div className={`grid grid-cols-1 gap-3 ${['','','md:grid-cols-2','md:grid-cols-2 xl:grid-cols-3','md:grid-cols-2 xl:grid-cols-4'][dailyPlans.length] ?? 'md:grid-cols-2 xl:grid-cols-5'}`}>
            {dailyPlans.map(day => {
              const changed = changedDays.includes(String(day.day || '').toLowerCase().slice(0, 3));
              return (
                <button key={`${day.day}-${day.date}`} type="button" onClick={() => setOpenDay(day.day)}
                  aria-label={`Open ${DAY_LABELS[day.day] || day.day}: ${day.title || 'Lesson day'}`}
                  className="flex min-w-0 flex-col items-stretch rounded-xl p-4 text-left transition-colors hover:bg-black/5 [overflow-wrap:anywhere]"
                  style={{ background: 'var(--cream)', border: changed ? '2px solid var(--coral)' : '1px solid var(--border)' }}>
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--action-terracotta)' }}>
                      {day.date ? plannedDays([day.date])[0]?.label || day.date : day.day}
                    </div>
                    {changed && (
                      <span className="text-[9px] font-bold px-1.5 py-0.5 rounded-full text-white" style={{ background: 'var(--action-terracotta)' }}>
                        CHANGED
                      </span>
                    )}
                  </div>
                  <h3 className="font-serif text-[17px] mt-1" style={{ color: 'var(--text-dark)' }}>
                    {day.title || 'Lesson day'}
                  </h3>
                  {dayStory(day) && (
                    <p className="text-[12px] mt-1" style={{ color: 'var(--text-dark)' }}>
                      {dayStory(day).step && (
                        <span className="text-[10px] font-bold uppercase tracking-wider mr-1" style={{ color: 'var(--sage, #6BA08A)' }}>
                          {dayStory(day).step}
                        </span>
                      )}
                      {dayStory(day).question}
                    </p>
                  )}
                  {day.pacing_lesson && day.pacing_lesson.title !== day.title && (
                    <p className="text-[12px] mt-1 font-bold" style={{ color: 'var(--text-mid)' }}>{day.pacing_lesson.title}</p>
                  )}
                  {(day.learning_objectives || [])[0] && (
                    <p className="text-[12px] mt-1.5 font-semibold" style={{ color: 'var(--teal, #4E8C96)' }}>
                      {day.learning_objectives[0]}
                    </p>
                  )}
                  <p className="text-[12px] mt-2 line-clamp-4" style={{ color: 'var(--text-mid)' }}>
                    {(day.procedures || [])[0]?.description || day.objective || 'Standards-aligned lesson sequence'}
                  </p>
                  {day.pacing_lesson && !(day.standards || []).length && (
                    <p className="text-[11px] mt-3 font-semibold" style={{ color: 'var(--amber, #B45309)' }}>No standards. Open to add one.</p>
                  )}
                  {(day.standards || []).length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-3">
                      {day.standards.map(code => (
                        <span key={code} className="text-[10px] font-mono font-bold px-1.5 py-0.5 rounded" style={{ background: 'var(--warm-card)', color: 'var(--text-mid)' }}>
                          {code}
                        </span>
                      ))}
                    </div>
                  )}
                  <div className="flex flex-wrap gap-1 mt-2">
                    {(day.work_orders || []).map((wo, idx) => (
                      <span key={idx} className="text-[10px] px-2 py-0.5 rounded-full"
                        style={{ background: 'var(--warm-card)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                        {orderLabel(wo, savedShape?.assessment_plan)}
                      </span>
                    ))}
                  </div>
                  {practiceFor(planPractice, day).map((line, idx) => (
                    <p key={idx} className="text-[11px] mt-2 font-semibold" style={{ color: 'var(--text-mid)' }}>
                      Practice on {line.site_name}: {line.what}
                    </p>
                  ))}
                </button>
              );
            })}
          </div>

          {(plan?.focus_missing || []).length > 0 && (
            <p role="status" className="text-[13px] rounded-lg px-3 py-2 mt-4" style={{ background: 'var(--amber-bg, #FEF3C7)', color: 'var(--text-dark)' }}>
              Not in this week yet: <span className="font-mono font-bold">{plan.focus_missing.join(', ')}</span>. Tell Lulia where to add {plan.focus_missing.length === 1 ? 'it' : 'them'}.
            </p>
          )}

          {canRevise && (
            <ChangeBox id="week-change" chat={plan.chat || []} busy={revising} canUndo={Boolean(plan.can_undo)} onUndo={undoRevision} onSend={reviseWeek}
              busyText="Lulia is updating your week. A big change can take a minute."
              disabled={busy}
              placeholder='Try "start Wednesday and plan three days" or "make it more hands-on"'
              hint="Schedule requests show dates for you to confirm. Approve the preview when you’re ready to build materials."
              feedback={(scheduleFeedback || ownCard) && (
                <>
                  {scheduleFeedback && (
                    <ScheduleFeedback feedback={scheduleFeedback} applying={busy} disabled={planningBusy}
                      paced={pacedPreview} onApply={() => preview(null, scheduleFeedback)} onCancel={() => setScheduleFeedback(null)} />
                  )}
                  {ownCard && (
                    <OwnDaysCard card={ownCard} disabled={planningBusy || !focus || Boolean(focus?.failed)}
                      onKeep={keepOwnDays} onRebuild={rebuildWithoutOwnDays} onGiveBack={giveBackOwnDays}
                      onCancel={() => setOwnCard(null)} />
                  )}
                </>
              )} />
          )}
        </section>
      )}

      {shownDay && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50" onClick={() => setOpenDay(null)}>
          <div role="dialog" aria-modal="true" aria-labelledby="day-title"
            className="rounded-card p-6 w-full max-w-2xl mx-4 max-h-[88vh] overflow-y-auto"
            style={{ background: 'var(--warm-card)', boxShadow: '0 8px 32px rgba(60,40,20,0.2)' }}
            onClick={e => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--action-terracotta)' }}>
                  {DAY_LABELS[shownDay.day] || shownDay.day} {shownDay.date ? `· ${shownDay.date}` : ''}
                </div>
                <h3 id="day-title" className="font-serif text-[22px] mt-1" style={{ color: 'var(--text-dark)' }}>
                  {shownDay.title || 'Lesson day'}
                </h3>
                {shownDay.topic && shownDay.topic !== shownDay.title && (
                  <p className="text-[13px] mt-0.5" style={{ color: 'var(--text-mid)' }}>{shownDay.topic}</p>
                )}
                {dayStory(shownDay) && (
                  <div className="mt-2">
                    <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--sage, #6BA08A)' }}>
                      {storyHeading(dayStory(shownDay))}
                    </p>
                    <p className="text-[15px] font-semibold" style={{ color: 'var(--text-dark)' }}>{dayStory(shownDay).question}</p>
                    <p className="text-[12px]" style={{ color: 'var(--text-muted)' }}>The title of this day’s sheets.</p>
                  </div>
                )}
              </div>
              <button type="button" aria-label="Close" onClick={() => setOpenDay(null)} className="p-1 rounded-lg" style={{ color: 'var(--text-mid)' }}>
                <X className="w-5 h-5" />
              </button>
            </div>
            <SharedDetails day={shownDay} />
            {shownDay.pacing_lesson && (
              <div className="mt-3 rounded-xl px-3 py-2" style={{ background: 'var(--cream)' }}>
                <PacingLessonReference lesson={shownDay.pacing_lesson} />
                {(shownDay.hmh_covers || []).length > 0 && (
                  <p className="text-[12px] mt-1" style={{ color: 'var(--text-muted)' }}>
                    Lulia makes no {shownDay.hmh_covers.map((part) => (part === 'exit_ticket' ? 'exit ticket' : 'worksheet')).join(' or ')} for
                    this day: your HMH book covers {shownDay.hmh_covers.length > 1 ? 'them' : 'it'}.
                  </p>
                )}
              </div>
            )}
            <div className="mt-3 flex flex-wrap items-start justify-between gap-3 rounded-xl px-3 py-2"
              style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
              <div>
                <p className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--teal, #4E8C96)' }}>Learning objectives</p>
                {(shownDay.learning_objectives || []).length ? (
                  <ul className="mt-1 space-y-0.5">
                    {shownDay.learning_objectives.map(text => (
                      <li key={text} className="text-[14px] font-semibold" style={{ color: 'var(--text-dark)' }}>{text}</li>
                    ))}
                  </ul>
                ) : <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>None yet. Ask Lulia to add one below.</p>}
              </div>
              <button type="button" onClick={() => setBoardDay(shownDay)}
                className="action-primary rounded-xl px-3 py-2 text-[12px] font-bold">
                Present
              </button>
            </div>
            {shownDay.pacing_lesson && (
              <div className="mt-3">
                <LessonStandards codes={shownDay.standards} from={shownDay.pacing_lesson.standards_from} known={knownStandards} wordings
                  disabled={planningBusy}
                  onEdit={canRevise ? () => setEditingLesson({ ...shownDay.pacing_lesson, id: shownDay.pacing_lesson.lesson_id }) : null} />
              </div>
            )}
            <div className="flex flex-wrap gap-1.5 mt-3">
              {!shownDay.pacing_lesson && (shownDay.standards || []).map(code => (
                <span key={code} className="text-[11px] font-mono font-bold px-1.5 py-0.5 rounded" style={{ background: 'var(--cream)', color: 'var(--text-mid)' }}>
                  {code}
                </span>
              ))}
              {(shownDay.work_orders || []).map((wo, idx) => (
                <span key={idx} className="text-[11px] px-2 py-0.5 rounded-full" style={{ background: 'var(--warm-card)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                  {orderLabel(wo, savedShape?.assessment_plan)}
                </span>
              ))}
            </div>
            {/* What the plan has no sheet for, a teacher can still make: this lesson, on this day (Phase 160). */}
            <MakeForLesson classId={activeClassId} className="mt-3" dayName={DAY_LABELS[shownDay.day]}
              target={dayTarget(plan?.week_start_date || weekDate, shownDay, plan?.plan_id)} />
            {practiceFor(planPractice, shownDay).length > 0 && (
              <div className="mt-3 space-y-2" aria-label="Practice on your sites">
                {practiceFor(planPractice, shownDay).map((line, idx) => (
                  <div key={idx} className="flex flex-wrap items-center justify-between gap-2 rounded-xl px-3 py-2"
                    style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
                    <p className="text-[13px]" style={{ color: 'var(--text-dark)' }}>
                      <span className="font-bold">Practice on {line.site_name}:</span> {line.what}{line.ref ? ` (${line.ref})` : ''}
                    </p>
                    <div className="flex gap-3 text-[12px] font-bold">
                      {browser && ['ixl', 'quill'].includes(line.site) && (
                        <button type="button" style={{ color: 'var(--action-terracotta)' }} onClick={() => {
                          browser.open();
                          browser.task.command(`Assign this practice on ${line.site_name} for ${DAY_LABELS[line.day]}: ${line.what}${line.ref ? ` (${line.ref})` : ''}.`);
                        }}>
                          Assign in Chrome
                        </button>
                      )}
                      {line.url && (
                        <a href={line.url} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--action-terracotta)' }}>
                          Open {line.site_name}
                        </a>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
            {/* A built week changes a day at a time (Phase 197): the pack's box takes the request, started here. */}
            {lessonCanChange && lessonDraft(shownDay) && (
              <div className="mt-3 flex flex-wrap items-center justify-between gap-3 rounded-xl px-3 py-2"
                style={{ background: 'white', border: '1px solid var(--border)' }}>
                <p className="text-[12px] flex-1 min-w-[200px]" style={{ color: 'var(--text-mid)' }}>
                  Need a different lesson this day? Only {DAY_LABELS[shownDay.day] || 'this day'}’s lesson changes. Lulia makes again
                  the sheets the new lesson needs, and the next day’s warm-up when it reviews this lesson. Everything else
                  stays as you built it.
                </p>
                <button type="button" onClick={() => startLessonChange(shownDay)}
                  className="rounded-xl px-3 py-2 text-[12px] font-bold"
                  style={{ background: 'var(--cream)', color: 'var(--text-dark)', border: '1px solid var(--border)' }}>
                  Change this day’s lesson
                </button>
              </div>
            )}
            <ol className="mt-4 space-y-3">
              {(shownDay.procedures || []).map((step, index) => (
                <li key={index} className="rounded-xl px-4 py-3" style={{ background: 'var(--cream)' }}>
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-[13px] font-bold" style={{ color: 'var(--text-dark)' }}>{step.phase}</span>
                    <span className="text-[12px] flex-shrink-0" style={{ color: 'var(--text-muted)' }}>{step.duration_minutes} min</span>
                  </div>
                  <p className="text-[13px] mt-1" style={{ color: 'var(--text-mid)' }}>{step.description}</p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}

      {(approving || generatedAssignments.length > 0) && (
        <section className="rounded-card p-5" style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
          <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
            <div className="flex items-center gap-2">
              {shareable.length === generatedAssignments.length && <ShieldCheck className="w-5 h-5" style={{ color: 'var(--sage)' }} />}
              <h2 className="font-serif text-[22px]" style={{ color: 'var(--text-dark)' }}>
                Generated pack
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <ClassroomBatchButton preferredClassId={activeClassId} items={shareable} classroom={classroom} labelFor={templateLabel} />
              {(() => {
                const sheets = shareable.filter(item => item.status === 'complete' && item.assignment_id
                  && SLIDE_SOURCES.has(item.template) && !['exit_ticket', 'warm_up'].includes(item.template) && !slides[item.assignment_id]?.deckId);
                return sheets.length > 1 ? (
                  <button type="button" onClick={() => makeAllSlides(sheets)}
                    disabled={sheets.some(item => slides[item.assignment_id]?.busy)}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold disabled:opacity-50"
                    style={{ background: 'var(--warm-card)', color: 'var(--action-terracotta)', border: '1px solid var(--border)' }}>
                    <BookOpen className="w-3.5 h-3.5" /> Make slides for every worksheet
                  </button>
                ) : null;
              })()}
            </div>
          </div>
          {pack && <PackDiagrams key={pack.plan_id} pack={pack} names={DAY_LABELS} classId={activeClassId}
            disabled={planningBusy} changePack={changePack} />}
          {pack && <LessonDownloads pack={pack} classId={activeClassId} disabled={packBusy} />}
          {generatedAssignments.length === 0 ? (
            <div className="flex items-center gap-2 text-[13px]" style={{ color: 'var(--text-mid)' }}>
              {pack?.status === 'failed' ? 'Generation stopped before any materials were ready. Review the plan above before retrying.'
                : <><Loader2 className="w-4 h-4 animate-spin" /> Building materials...</>}
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {generatedAssignments.map(item => {
                const isComplete = item.status === 'complete';
                const ready = isComplete && !item.release_blocked;
                const retryBlocked = isComplete && item.release_blocked && item.can_retry_blocked === true
                  && ['complete', 'partial'].includes(pack?.status);
                const retryFailed = item.status === 'failed' && ['partial', 'failed'].includes(pack?.status);
                const anyBusy = Object.entries(artifactBusy).some(([key, value]) => (
                  value && key.startsWith(`${item.assignment_id}:`)
                ));
                return (
                <div key={item.assignment_id || `${item.day}-${item.template}`}
                  className="rounded-xl p-4" style={{ background: 'var(--cream)', border: changedSheets.includes(item.assignment_id) ? '2px solid var(--coral)' : '1px solid var(--border)' }}>
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-muted)' }}>
                        {DAY_LABELS[String(item.day || '').toLowerCase().slice(0, 3)] || item.day} · {item.template === 'quiz_test'
                          ? assessmentLabel(item.assessment_plan?.purpose || savedShape?.assessment_plan?.purpose) : templateLabel(item.template)}
                      </div>
                      <h3 className="font-serif text-[18px] mt-1" style={{ color: 'var(--text-dark)' }}>
                        {item.title || 'Material'}
                      </h3>
                    </div>
                    <span className="text-[11px] font-bold px-2 py-0.5 rounded-full"
                      style={{ background: ready ? 'var(--green-bg, #DCFCE7)' : '#FEF3C7', color: ready ? 'var(--green-text, #16A34A)' : 'var(--text-dark)' }}>
                      {item.release_blocked ? 'Needs review' : item.status}
                    </span>
                  </div>
                  {item.release_blocked && (
                    <p className="mt-3 text-sm">
                      {retryBlocked
                        ? 'A quality check found a problem. Retry just this material for a fresh check. Your original stays saved.'
                        : item.template === 'quiz_test'
                          ? 'Open the assessment to review flagged questions and recheck the answer key before sharing.'
                          : 'A quality check found a problem. Review this material before sharing.'}
                    </p>
                  )}
                  {packageMode && item.assignment_id && (retryFailed || retryBlocked) && (
                    <button type="button" className="action-secondary mt-3 rounded-xl px-3 py-2 text-sm font-bold"
                      disabled={packBusy || planningBusy || anyBusy}
                      onClick={() => changePack('retry/' + encodeURIComponent(item.assignment_id) + '?class_id=' + encodeURIComponent(activeClassId))}>
                      {retryBlocked ? 'Retry and recheck this material' : 'Retry this material'}
                    </button>
                  )}
                  {ready && !['teacher_guide', 'slide_deck', 'key_terms'].includes(item.template) && (
                    <div className="mt-3">
                      <QualityScorecard quality={item.quality} />
                    </div>
                  )}
                  {slides[item.assignment_id]?.error && (
                    <p role="alert" className="mt-2 text-[12px]" style={{ color: 'var(--red, #B91C1C)' }}>{slides[item.assignment_id].error}</p>
                  )}
                  {item.assignment_id && ready && (
                    <GoogleButtons assignmentId={item.assignment_id} templateId={item.template} className="mt-3"
                      deckId={slides[item.assignment_id]?.deckId || null}
                      onMakeSlides={SLIDE_SOURCES.has(item.template) ? () => makeSlides(item.assignment_id) : null}
                      disabled={anyBusy} />
                  )}
                  {item.assignment_id && isComplete && (
                    <div className="flex flex-wrap gap-2 mt-3">
                      <Link href={`/assignments/${item.assignment_id}${fromNextWeek(weekDate)}`}
                        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
                        style={{ background: 'var(--warm-card)', color: 'var(--text-mid)', border: '1px solid var(--border)' }}>
                        <FileText className="w-3.5 h-3.5" /> {item.release_blocked
                          ? item.template === 'quiz_test' ? 'Review assessment' : 'Review material'
                          : item.template === 'teacher_guide' ? 'Open' : 'Open/Edit'}
                      </Link>
                      {!['teacher_guide', 'vocab_cards'].includes(item.template) && (
                        <a href={`/assignments/${item.assignment_id}${fromNextWeek(weekDate)}&view=teacher`}
                          className="rounded-xl border border-[var(--border)] bg-white px-3 py-2 text-xs font-bold text-emerald-900">
                          {item.template === 'slide_deck' ? 'Teacher notes' : item.template === 'key_terms' ? 'Filled notes' : 'Review answer key'}
                        </a>
                      )}
                      {ready && item.template === 'teacher_guide' ? (
                        <button type="button" onClick={() => setBoardDay(dailyPlans.find(d => String(d.day || '').slice(0, 3).toLowerCase() === String(item.day || '').slice(0, 3).toLowerCase())
                          || { title: item.title, learning_objectives: [], procedures: [], guideId: item.assignment_id })}
                          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
                          style={{ background: 'var(--warm-card)', color: 'var(--action-terracotta)', border: '1px solid var(--coral)' }}>
                          <Presentation className="w-3.5 h-3.5" /> Present
                        </button>
                      ) : ready && item.template !== 'slide_deck' && <ClassroomDraftButton preferredClassId={activeClassId} assignmentId={item.assignment_id} classroom={classroom} title={item.title} />}
                      {item.support_copies?.length > 0 && (
                        <div className="w-full rounded-lg border border-[var(--border)] bg-white p-3 text-xs">
                          <p className="font-bold">Review adapted copies separately</p>
                          {item.support_copies.map(copy => (
                            <div className="mt-2 flex flex-wrap items-center gap-2" key={copy.profile}>
                              <span>{supportProfiles[copy.profile]}</span>
                              {copy.assignment_id ? <>
                                <Link className="font-bold text-emerald-900 underline" href={`/assignments/${copy.assignment_id}${fromNextWeek(weekDate)}`}>Open copy</Link>
                                <a className="font-bold text-emerald-900 underline" href={`/assignments/${copy.assignment_id}${fromNextWeek(weekDate)}&view=teacher`}>Review key</a>
                              </> : <span>Copy unavailable for this version</span>}
                            </div>
                          ))}
                        </div>
                      )}
                      {ready && item.template === 'student_slides' && (
                        <ExportMenu assignmentId={item.assignment_id} studentSlidesOnly label="Student slides"
                          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
                          style={{ background: 'var(--warm-card)', color: 'var(--action-terracotta)', border: '1px solid var(--coral)' }} />
                      )}
                      {ready && SLIDE_SOURCES.has(item.template) && (slides[item.assignment_id]?.deckId ? (
                        <Link href={`/assignments/${slides[item.assignment_id].deckId}${fromNextWeek(weekDate)}`}
                          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold"
                          style={{ background: 'var(--warm-card)', color: 'var(--action-terracotta)', border: '1px solid var(--coral)' }}>
                          <BookOpen className="w-3.5 h-3.5" /> Open slides
                        </Link>
                      ) : (
                        <button type="button" onClick={() => makeSlides(item.assignment_id)}
                          disabled={slides[item.assignment_id]?.busy}
                          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold disabled:opacity-50"
                          style={{ background: 'var(--warm-card)', color: 'var(--action-terracotta)', border: '1px solid var(--border)' }}>
                          {slides[item.assignment_id]?.busy ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <BookOpen className="w-3.5 h-3.5" />}
                          {slides[item.assignment_id]?.busy ? 'Making slides…' : 'Make slides'}
                        </button>
                      ))}
                      {(!packageMode || !item.release_blocked) && actionsFor(item.template).map(({ id, label, icon: Icon }) => {
                        const key = `${item.assignment_id}:${id}`;
                        return (
                          <button key={id}
                            onClick={() => reviseArtifact(item.assignment_id, id)}
                            disabled={anyBusy}
                            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-[12px] font-bold disabled:opacity-50"
                            style={{ background: 'var(--warm-card)', color: 'var(--action-terracotta)', border: '1px solid var(--border)' }}>
                            {artifactBusy[key] ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Icon className="w-3.5 h-3.5" />}
                            {label}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
                );
              })}
            </div>
          )}
          {pack && generatedAssignments.length > 0 && (
            <ChangeBox id="pack-change" title="Tell Lulia what to change in this pack" chat={pack.pack_chat || []} busy={packBusy} disabled={approving}
              canUndo={Boolean(pack.can_undo_pack)} onUndo={() => changePack('undo')} onSend={(message, pictures) => changePack('change', pictures?.length ? { message, pictures } : { message })}
              busyText="Lulia is changing your pack. A lesson or a few sheets can take a minute."
              draft={packDraft}
              placeholder={'Try "make Tuesday\u2019s worksheet easier" or "on Wednesday, make the lesson a review day"'}
              hint={approving ? 'You can change the pack when every sheet is made.'
                : 'Lulia changes only the sheets you name, and keeps the old version. To change a lesson, name its day: only the sheets that lesson changes are made again, and the other days\u2019 lessons stay. A sheet you printed or sent stays.'} />
          )}
        </section>
      )}
      {editingLesson && (
        <StandardsDialog classId={activeClassId} title={editingLesson.title} codes={editingLesson.target_standards || []}
          known={knownStandards} canReset={editingLesson.standards_from === 'teacher' && !dailyPlans.some(d => d.pacing_lesson?.lesson_id === editingLesson.id)}
          onSave={codes => saveLessonStandards(editingLesson.id, codes)} onClose={() => setEditingLesson(null)} />
      )}
      {boardDay && <BoardView day={boardDay} guideId={boardDay.guideId || guideForDay(generatedAssignments, boardDay.day)} className={activeClass?.name} onClose={() => setBoardDay(null)} />}
    </div>
  );
}
