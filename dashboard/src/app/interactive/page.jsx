'use client';
import { useEffect, useMemo, useState } from 'react';
import { Gamepad2, Copy, ExternalLink, Loader2, CheckCircle, Target, FileText, ChevronDown, Sparkles, Lightbulb, Trash2, Pencil } from 'lucide-react';
import { apiFetch } from '@/lib/api';
import { useClassContext } from '@/components/ClassContext';
import { useTopicSuggestions } from '@/lib/useTopicSuggestions';
import StandardsPickerModal from '@/components/StandardsPickerModal';
import AssignmentPicker from '@/components/AssignmentPicker';
import InteractiveResult from '@/components/InteractiveResult';
import EditActivityModal from '@/components/EditActivityModal';

// All 16 interactive activity templates, grouped by pedagogical purpose.
const TEMPLATE_GROUPS = [
  {
    group: 'Quick Assessment',
    templates: [
      { id: 'multiple_choice_quiz',    name: 'Multiple Choice Quiz',  desc: 'Click-to-answer with instant feedback' },
      { id: 'fill_in_blank',           name: 'Fill in the Blank',     desc: 'Type or click-from-word-bank answers' },
    ],
  },
  {
    group: 'Drag & Drop',
    templates: [
      { id: 'drag_drop_sort',          name: 'Drag & Drop Sort',      desc: 'Drag items into categories' },
      { id: 'drag_drop_sequence',      name: 'Sequence Order',        desc: 'Drag items into correct order' },
      { id: 'category_sort',           name: 'Category Sort',         desc: 'Drop items into buckets' },
      { id: 'matching_pairs',          name: 'Matching Pairs',        desc: 'Match items across two columns' },
    ],
  },
  {
    group: 'Study Tools',
    templates: [
      { id: 'click_to_reveal',         name: 'Click to Reveal',       desc: 'Click cards to reveal answers' },
      { id: 'flash_cards_interactive', name: 'Flashcards',            desc: 'Swipe to flip cards' },
    ],
  },
  {
    group: 'Puzzles',
    templates: [
      { id: 'word_search_interactive', name: 'Word Search',           desc: 'Find hidden words' },
      { id: 'crossword_interactive',   name: 'Crossword',             desc: 'Type answers into grid' },
    ],
  },
  {
    group: 'Subject-Specific',
    templates: [
      { id: 'number_line',             name: 'Number Line',           desc: 'Place values on a number line' },
      { id: 'slider_estimation',       name: 'Estimation Slider',     desc: 'Slide to estimate values' },
      { id: 'timeline_builder',        name: 'Timeline Builder',      desc: 'Drag events chronologically' },
      { id: 'hotspot_labeling',        name: 'Hotspot Labeling',      desc: 'Click to label diagram parts' },
      { id: 'label_diagram',           name: 'Label the Diagram',     desc: "Pick each numbered part's name from a dropdown" },
      { id: 'whiteboard_response',     name: 'Whiteboard Response',   desc: 'Free-text or drawing open response' },
    ],
  },
];
const FLAT_TEMPLATES = TEMPLATE_GROUPS.flatMap(g => g.templates);

// Activity-aware topic placeholders — what kind of input each type needs.
const TOPIC_PLACEHOLDERS = {
  multiple_choice_quiz:    'e.g. adding fractions with unlike denominators',
  fill_in_blank:           'e.g. past-tense verb conjugations',
  drag_drop_sort:          "e.g. sort nouns vs verbs, or rocks by type",
  drag_drop_sequence:      'e.g. steps of the water cycle',
  category_sort:           'e.g. solids, liquids, gases',
  matching_pairs:          'e.g. countries to capitals, terms to definitions',
  click_to_reveal:         'e.g. multiplication facts 1 to 12',
  flash_cards_interactive: 'e.g. Civil War key vocabulary',
  word_search_interactive: "Words or topic — e.g. 'igneous, sedimentary, metamorphic' or 'rock types'",
  crossword_interactive:   "Topic or word list — e.g. 'state capitals' or 'photosynthesis vocabulary'",
  number_line:             'e.g. fractions between 0 and 1',
  slider_estimation:       'e.g. classroom object lengths in cm',
  timeline_builder:        'e.g. Civil War battles 1861 to 1865',
  whiteboard_response:     "Open prompt — e.g. 'Explain how plants make food'",
  hotspot_labeling:        'e.g. parts of a plant cell',
  label_diagram:           'e.g. plant cell',
};

// Label the Diagram is built from Lulia's diagram library, not generated:
// the teacher picks a drawing and its parts (DiagramPicker below).
const DIAGRAM_TEMPLATE = 'label_diagram';

export default function InteractivePage() {
  const { classes, activeClassId, teacherId } = useClassContext();
  const activeClass = classes.find(c => c.class_id === activeClassId);

  // Core state
  const [selectedTemplate, setSelectedTemplate] = useState(FLAT_TEMPLATES[0].id);
  const [topic, setTopic] = useState('');
  const [standardsCodes, setStandardsCodes] = useState([]);
  const [selectedAssignment, setSelectedAssignment] = useState(null);

  // UI state
  const [showStandardsPicker, setShowStandardsPicker] = useState(false);
  const [showAssignmentPicker, setShowAssignmentPicker] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState(null);
  const [lastResult, setLastResult] = useState(null);

  // Label the Diagram: the library's drawings, the one picked and its parts
  const [diagrams, setDiagrams] = useState(null);
  const [pickedDiagram, setPickedDiagram] = useState(null);
  const [pickedParts, setPickedParts] = useState([]);
  const isDiagram = selectedTemplate === DIAGRAM_TEMPLATE;
  useEffect(() => {
    if (!isDiagram || diagrams) return;
    apiFetch('/api/v1/interactive/diagrams')
      .then(d => setDiagrams(d.diagrams || []))
      .catch(() => setDiagrams([]));
  }, [isDiagram, diagrams]);
  function pickDiagram(d) {
    setPickedDiagram(d.id);
    setPickedParts(d.parts);
  }

  // Library
  const [activities, setActivities] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => { load(); }, []);
  function load() {
    apiFetch('/api/v1/interactive')
      .then(d => setActivities(d.activities || []))
      .catch(console.error)
      .finally(() => setLoading(false));
  }

  const selectedTemplateMeta = FLAT_TEMPLATES.find(t => t.id === selectedTemplate);
  const { suggestions } = useTopicSuggestions({
    activityType: selectedTemplate,
    topic,
    classId: activeClass?.class_id,
    teacherId: teacherId,
  });

  const canGenerate = useMemo(() => {
    if (generating) return false;
    if (selectedAssignment) return true;          // From-existing path
    if (isDiagram) return !!pickedDiagram && pickedParts.length >= 2;
    if (standardsCodes.length > 0) return true;   // Standards are a valid anchor on their own
    return topic.trim().length >= 3;
  }, [generating, selectedAssignment, topic, standardsCodes, isDiagram, pickedDiagram, pickedParts]);

  async function handleGenerate() {
    setGenerating(true);
    setGenerateError(null);
    setLastResult(null);

    try {
      let result;
      if (isDiagram && !selectedAssignment) {
        // Built from the diagram library: no model call
        result = await apiFetch('/api/v1/interactive/diagram-activity', {
          method: 'POST',
          body: JSON.stringify({
            diagram_id: pickedDiagram,
            parts: pickedParts,
            class_id: activeClass?.class_id,
          }),
        });
      } else if (selectedAssignment) {
        // From Existing path — unchanged backend call
        result = await apiFetch('/api/v1/interactive/generate', {
          method: 'POST',
          body: JSON.stringify({
            assignment_id: selectedAssignment.assignment_id,
            interactive_template_id: selectedTemplate,
            teacher_id: teacherId,
            class_id: activeClass?.class_id,
          }),
        });
      } else {
        // Unified prompt-style generation. We pass template_id, topic,
        // standards, subject, and grade EXPLICITLY so the backend doesn't
        // have to re-parse them from a prose prompt — that round-trip was
        // losing the crossword/number-line/etc. UI choice.
        const subject = activeClass?.subject || 'General';
        const grade = activeClass?.grade_level || '4';
        const trimmedTopic = topic.trim();
        const cleanTopic = trimmedTopic.startsWith('(from assignment)') ? '' : trimmedTopic;
        // A prose prompt is still sent for any legacy code paths / logging,
        // but the explicit fields are the source of truth.
        const synthPrompt =
          `${selectedTemplate} activity for Grade ${grade} ${subject}` +
          (standardsCodes.length ? ` aligned to ${standardsCodes.join(', ')}` : '') +
          (cleanTopic ? ` — topic: ${cleanTopic}` : '');
        result = await apiFetch('/api/v1/assistant/generate-from-prompt', {
          method: 'POST',
          body: JSON.stringify({
            prompt: synthPrompt,
            output_type: 'interactive',
            teacher_id: teacherId,
            class_id: activeClass?.class_id,
            template_id: selectedTemplate,
            topic: cleanTopic,
            standards: standardsCodes,
            subject,
            grade,
          }),
        });
      }

      // Extract the interactive bit out of whichever shape we got back
      const activity = result?.interactive || result;
      if (activity?.error) {
        setGenerateError(activity.error);
      } else if (activity?.activity_id) {
        setLastResult(activity);
        load(); // refresh library in background
      } else {
        setGenerateError('Generation returned an unexpected response. Try again?');
      }
    } catch (e) {
      setGenerateError(readableError(e) || 'Generation failed. Try again?');
    } finally {
      setGenerating(false);
    }
  }

  const pickAssignment = (a) => {
    setSelectedAssignment(a);
    setShowAssignmentPicker(false);
    // When using an existing assignment, the topic is implied by the assignment
    if (a?.title) setTopic(`(from assignment) ${a.title}`);
  };

  const clearAssignment = () => {
    setSelectedAssignment(null);
    setTopic('');
  };

  return (
    <div className="max-w-[1100px] mx-auto">
      {/* Header */}
      <div className="flex items-center justify-between mb-5 flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-[14px] flex items-center justify-center"
            style={{
              background: 'linear-gradient(135deg, var(--coral), var(--coral-light))',
              boxShadow: '0 4px 14px rgba(216,108,82,0.3)',
            }}>
            <Gamepad2 className="w-6 h-6 text-white" strokeWidth={2.5} />
          </div>
          <div>
            <h1 className="font-serif text-[28px] leading-tight" style={{ color: 'var(--text-dark)' }}>
              Interactive Activities
            </h1>
            <p className="text-[14px]" style={{ color: 'var(--text-mid)' }}>
              Web-based student activities with instant feedback. Pick a type, type a topic, refine until it's right.
            </p>
          </div>
        </div>
      </div>

      {/* Class context banner */}
      {activeClass && (
        <div className="flex items-center gap-2 mb-4 px-3 py-2 rounded-xl text-[12px] flex-wrap"
          style={{
            background: 'rgba(107,160,138,0.1)',
            border: '1px solid rgba(107,160,138,0.3)',
            color: 'var(--text-dark)',
          }}>
          <span className="font-bold uppercase tracking-wider text-[10px]" style={{ color: 'var(--sage)' }}>
            Generating for
          </span>
          <span className="font-semibold">{activeClass.name}</span>
          <span style={{ color: 'var(--text-light)' }}>·</span>
          <span style={{ color: 'var(--text-mid)' }}>
            Grade {activeClass.grade_level} {activeClass.subject}
          </span>
          {activeClass.state_code && (
            <>
              <span style={{ color: 'var(--text-light)' }}>·</span>
              <span style={{ color: 'var(--text-mid)' }}>{activeClass.state_code} standards</span>
            </>
          )}
        </div>
      )}

      {/* STEP 1 — Tile gallery */}
      <div className="rounded-card p-5 mb-4"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <div className="flex items-center gap-2 mb-1">
          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full"
            style={{ background: 'var(--coral)', color: 'white' }}>
            Step 1
          </span>
          <h2 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>
            Pick an activity type
          </h2>
        </div>
        <p className="text-[12px] mb-4" style={{ color: 'var(--text-mid)' }}>
          16 types grouped by purpose. Click any tile to select it.
        </p>

        <div className="space-y-4">
          {TEMPLATE_GROUPS.map(group => (
            <div key={group.group}>
              <div className="text-[10px] font-bold uppercase tracking-wider mb-2"
                style={{ color: 'var(--text-light)' }}>
                {group.group}
              </div>
              <div className="grid gap-2"
                style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))' }}>
                {group.templates.map(t => {
                  const active = selectedTemplate === t.id;
                  return (
                    <button key={t.id}
                      onClick={() => setSelectedTemplate(t.id)}
                      className="rounded-xl p-3 text-left relative transition-all"
                      style={{
                        background: active ? 'rgba(216,108,82,0.08)' : 'var(--cream)',
                        border: active ? '2px solid var(--coral)' : '2px solid transparent',
                        cursor: 'pointer',
                        boxShadow: active ? '0 2px 8px rgba(216,108,82,0.2)' : 'none',
                      }}>
                      {active && (
                        <div className="absolute top-2 right-2 w-5 h-5 rounded-full flex items-center justify-center"
                          style={{ background: 'var(--coral)' }}>
                          <CheckCircle className="w-3 h-3" style={{ color: 'white' }} strokeWidth={3} />
                        </div>
                      )}
                      <div className="text-[13px] font-bold mb-0.5 pr-6"
                        style={{ color: active ? 'var(--coral)' : 'var(--text-dark)' }}>
                        {t.name}
                      </div>
                      <div className="text-[11px]" style={{ color: 'var(--text-mid)' }}>
                        {t.desc}
                      </div>
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* STEP 2 — Topic + generate */}
      <div className="rounded-card p-5 mb-5"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <div className="flex items-center gap-2 mb-1">
          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded-full"
            style={{ background: 'var(--coral)', color: 'white' }}>
            Step 2
          </span>
          <h2 className="font-serif text-[18px]" style={{ color: 'var(--text-dark)' }}>
            What should it cover?
          </h2>
        </div>
        <p className="text-[12px] mb-3" style={{ color: 'var(--text-mid)' }}>
          {isDiagram
            ? 'Pick a drawing and the parts to label. Each number gets a dropdown of four words; nothing to drag.'
            : standardsCodes.length > 0
            ? 'Topic is optional when aligned to a standard — the standard itself defines what to cover.'
            : 'Describe the topic. Suggestions appear below to help you get specific.'}
        </p>

        {/* From-existing shortcut — shows when an assignment is selected */}
        {selectedAssignment && (
          <div className="mb-3 px-3 py-2 rounded-xl flex items-center gap-2 flex-wrap"
            style={{ background: 'rgba(78,140,150,0.1)', border: '1px solid rgba(78,140,150,0.3)' }}>
            <FileText className="w-4 h-4" style={{ color: 'var(--teal, #4E8C96)' }} />
            <span className="text-[12px] font-semibold" style={{ color: 'var(--text-dark)' }}>
              Using assignment: {selectedAssignment.title}
            </span>
            <button onClick={clearAssignment}
              className="ml-auto text-[11px] underline"
              style={{ color: 'var(--teal)', cursor: 'pointer' }}>
              Remove
            </button>
          </div>
        )}

        {/* Drawing picker — Label the Diagram */}
        {isDiagram && !selectedAssignment && (
          <DiagramPicker diagrams={diagrams} picked={pickedDiagram} onPick={pickDiagram}
            parts={pickedParts} onParts={setPickedParts} />
        )}

        {/* Topic textarea — hidden when using an existing assignment */}
        {!selectedAssignment && !isDiagram && (
          <>
            <textarea value={topic} onChange={e => setTopic(e.target.value)}
              placeholder={TOPIC_PLACEHOLDERS[selectedTemplate] || 'Describe the topic...'}
              rows={2}
              className="w-full rounded-xl p-3 text-[14px] outline-none resize-none"
              style={{
                border: '1px solid var(--border)', background: 'white',
                color: 'var(--text-dark)', fontFamily: "'Nunito', sans-serif",
              }} />

            {/* Inline suggestion pills (Pattern A) */}
            {suggestions.length > 0 && (
              <div className="flex items-center gap-2 mt-2 flex-wrap">
                <span className="flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider"
                  style={{ color: 'var(--sage)' }}>
                  <Lightbulb className="w-3 h-3" /> Get specific:
                </span>
                {suggestions.map(s => (
                  <button key={s} onClick={() => setTopic(s)}
                    className="text-[12px] px-3 py-1 rounded-full transition-all"
                    style={{
                      background: 'rgba(107,160,138,0.12)',
                      border: '1px solid rgba(107,160,138,0.4)',
                      color: 'var(--sage)',
                      cursor: 'pointer',
                      fontWeight: 600,
                    }}
                    onMouseEnter={e => { e.currentTarget.style.background = 'rgba(107,160,138,0.2)'; }}
                    onMouseLeave={e => { e.currentTarget.style.background = 'rgba(107,160,138,0.12)'; }}>
                    {s}
                  </button>
                ))}
              </div>
            )}
          </>
        )}

        {/* Secondary affordances — standards + existing */}
        <div className="flex items-center gap-2 mt-3 flex-wrap">
          {standardsCodes.map(code => (
            <span key={code} className="inline-flex items-center gap-1 text-[11px] px-2 py-1 rounded-full font-bold"
              style={{ background: 'rgba(78,140,150,0.12)', color: 'var(--teal, #4E8C96)' }}>
              {code}
              <button onClick={() => setStandardsCodes(prev => prev.filter(c => c !== code))}
                style={{ color: 'var(--teal)', fontSize: 14, lineHeight: 1, cursor: 'pointer' }}>
                ×
              </button>
            </span>
          ))}
          {!selectedAssignment && !isDiagram && (
            <button onClick={() => setShowStandardsPicker(true)}
              className="flex items-center gap-1.5 text-[11px] font-semibold px-3 py-1.5 rounded-full"
              style={{ border: '1px dashed var(--border)', background: 'white', color: 'var(--text-mid)', cursor: 'pointer' }}>
              <Target className="w-3 h-3" />
              {standardsCodes.length ? 'Add another standard' : 'Align to standard'}
            </button>
          )}
          {!selectedAssignment && (
            <button onClick={() => setShowAssignmentPicker(true)}
              className="flex items-center gap-1.5 text-[11px] font-semibold px-3 py-1.5 rounded-full"
              style={{ border: '1px dashed var(--border)', background: 'white', color: 'var(--text-mid)', cursor: 'pointer' }}>
              <FileText className="w-3 h-3" /> Use existing assignment
            </button>
          )}
        </div>

        {/* Generate button */}
        <button onClick={handleGenerate} disabled={!canGenerate}
          className="w-full mt-4 py-3 rounded-xl text-[14px] font-bold flex items-center justify-center gap-2"
          style={{
            background: canGenerate ? 'var(--coral)' : 'var(--coral-light)',
            color: 'white',
            cursor: canGenerate ? 'pointer' : 'not-allowed',
            opacity: canGenerate ? 1 : 0.6,
            boxShadow: canGenerate ? '0 4px 14px rgba(216,108,82,0.3)' : 'none',
          }}>
          {generating ? (
            <><Loader2 className="w-4 h-4 animate-spin" /> Generating...</>
          ) : (
            <><Sparkles className="w-4 h-4" /> Generate {selectedTemplateMeta?.name || 'activity'}</>
          )}
        </button>

        {generateError && (
          <div className="mt-3 p-3 rounded-xl text-[12px]"
            style={{ background: 'rgba(239,68,68,0.08)', border: '1px solid #FECACA', color: '#B91C1C' }}>
            {generateError}
          </div>
        )}
      </div>

      {/* Current result — live iframe preview + refinement chips */}
      {lastResult && (
        <InteractiveResult
          activity={lastResult}
          onResult={(newActivity) => { setLastResult(newActivity); load(); }}
        />
      )}

      {/* Recent activities */}
      <div className="rounded-card p-5"
        style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}>
        <h2 className="font-serif text-[18px] mb-3" style={{ color: 'var(--text-dark)' }}>
          Your recent activities
        </h2>
        {loading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {[1, 2, 3].map(i => (
              <div key={i} className="h-28 rounded-xl animate-pulse" style={{ background: 'var(--cream)' }} />
            ))}
          </div>
        ) : activities.length === 0 ? (
          <div className="text-center py-8">
            <Gamepad2 className="w-12 h-12 mx-auto mb-3" style={{ color: 'var(--text-light)' }} />
            <p className="text-[13px]" style={{ color: 'var(--text-mid)' }}>
              No activities yet. Pick a type and topic above to get started.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {activities.map(a => <ActivityCard key={a.activity_id} activity={a} onDeleted={load} />)}
          </div>
        )}
      </div>

      {/* Modals */}
      {showStandardsPicker && (
        <StandardsPickerModal
          subject={activeClass?.subject}
          gradeLevel={activeClass?.grade_level}
          stateCode={activeClass?.state_code}
          initialSelected={standardsCodes}
          onConfirm={(codes) => { setStandardsCodes(codes); setShowStandardsPicker(false); }}
          onClose={() => setShowStandardsPicker(false)} />
      )}

      {showAssignmentPicker && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-6"
          style={{ background: 'rgba(60,40,20,0.6)', backdropFilter: 'blur(4px)' }}
          onClick={() => setShowAssignmentPicker(false)}>
          <div className="rounded-card p-5 max-w-lg w-full"
            style={{ background: 'var(--warm-card)', border: '1px solid var(--border)' }}
            onClick={e => e.stopPropagation()}>
            <h3 className="font-serif text-[18px] mb-3" style={{ color: 'var(--text-dark)' }}>
              Pick an existing assignment
            </h3>
            <AssignmentPicker onSelect={pickAssignment} selected={selectedAssignment?.assignment_id} />
          </div>
        </div>
      )}
    </div>
  );
}


function ActivityCard({ activity: a, onDeleted }) {
  const [copied, setCopied] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [editing, setEditing] = useState(false);
  const templateLabel = FLAT_TEMPLATES.find(t => t.id === a.interactive_template_id)?.name
    || (a.interactive_template_id || '').replace(/_/g, ' ');
  // Hotspot labeling is a black-box SVG/image artifact; editing it isn't
  // meaningful — user explicitly excluded it from the edit feature.
  // Label the Diagram is drawn from the diagram library; its answers are
  // the drawing's parts, so it is not edited either.
  const isEditable = !['hotspot_labeling', 'label_diagram'].includes(a.interactive_template_id);

  function copyCode() {
    navigator.clipboard?.writeText(a.access_code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  async function handleDelete() {
    const title = a.content_json?.title || 'this activity';
    if (!window.confirm(`Delete "${title}"? This can't be undone.`)) return;
    try {
      setDeleting(true);
      await apiFetch(`/api/v1/interactive/${a.activity_id}`, { method: 'DELETE' });
      onDeleted?.();
    } catch (e) {
      alert('Delete failed: ' + (e?.message || 'unknown error'));
      setDeleting(false);
    }
  }

  const status = a.status || 'draft';
  const statusColors = {
    live:   { bg: 'rgba(107,160,138,0.12)', fg: 'var(--sage)' },
    draft:  { bg: 'rgba(218,176,78,0.12)',  fg: 'var(--mustard, #DAB04E)' },
    failed: { bg: 'rgba(239,68,68,0.08)',   fg: '#B91C1C' },
  }[status] || { bg: 'var(--cream)', fg: 'var(--text-mid)' };

  return (
    <div className="rounded-xl p-3"
      style={{ background: 'var(--cream)', border: '1px solid var(--border)' }}>
      <div className="flex items-start justify-between mb-1.5 gap-2">
        <span className="text-[10px] font-bold uppercase tracking-wider truncate"
          style={{ color: 'var(--coral)' }}>
          {templateLabel}
        </span>
        <span className="text-[10px] px-1.5 py-0.5 rounded-full font-bold uppercase flex-shrink-0"
          style={{ background: statusColors.bg, color: statusColors.fg }}>
          {status}
        </span>
      </div>
      <p className="text-[13px] font-bold mb-2 line-clamp-2" style={{ color: 'var(--text-dark)' }}>
        {a.content_json?.title || 'Activity'}
      </p>
      <div className="flex items-center gap-2">
        <span className="text-[11px] font-mono font-bold px-2 py-1 rounded-md"
          style={{ background: 'white', color: 'var(--coral)', border: '1px solid var(--border)' }}>
          {a.access_code}
        </span>
        <button onClick={copyCode} title="Copy code"
          className="p-1 rounded-md" style={{ color: 'var(--text-mid)', cursor: 'pointer' }}>
          {copied ? <CheckCircle className="w-3.5 h-3.5" style={{ color: 'var(--sage)' }} /> : <Copy className="w-3.5 h-3.5" />}
        </button>
        {a.access_url && (
          <a href={a.access_url} target="_blank" rel="noopener" title="Open activity"
            className="p-1 rounded-md ml-auto" style={{ color: 'var(--text-mid)' }}>
            <ExternalLink className="w-3.5 h-3.5" />
          </a>
        )}
        {isEditable && (
          <button onClick={() => setEditing(true)} title="Edit activity"
            className="p-1 rounded-md" style={{ color: 'var(--text-mid)' }}>
            <Pencil className="w-3.5 h-3.5" />
          </button>
        )}
        <button onClick={handleDelete} disabled={deleting} title="Delete activity"
          className="p-1 rounded-md" style={{ color: '#B91C1C', cursor: deleting ? 'default' : 'pointer', opacity: deleting ? 0.4 : 1 }}>
          {deleting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Trash2 className="w-3.5 h-3.5" />}
        </button>
      </div>
      {editing && (
        <EditActivityModal
          activity={a}
          onClose={() => setEditing(false)}
          onSaved={() => { setEditing(false); onDeleted?.(); /* same reload hook */ }}
        />
      )}
    </div>
  );
}

// The API's error text without the "API 400: {...}" wrapper apiFetch adds.
function readableError(e) {
  const msg = e?.message || '';
  const m = msg.match(/^API \d+: ([\s\S]*)$/);
  if (!m) return msg;
  try { return JSON.parse(m[1]).error || msg; } catch { return m[1] || msg; }
}

// Label the Diagram: Lulia's library drawings as cards, then the parts of the
// picked one as toggles (all on to start). Numbers follow the drawing: the
// left side top to bottom, then the right side.
function DiagramPicker({ diagrams, picked, onPick, parts, onParts }) {
  if (diagrams === null) {
    return (
      <div className="flex items-center gap-2 text-[12px] py-3" style={{ color: 'var(--text-mid)' }}>
        <Loader2 className="w-4 h-4 animate-spin" /> Loading drawings...
      </div>
    );
  }
  if (!diagrams.length) {
    return (
      <div className="text-[12px] py-3" style={{ color: 'var(--text-mid)' }}>
        No drawings are available right now.
      </div>
    );
  }
  const current = diagrams.find(d => d.id === picked);
  // Functional update, so quick taps in a row each see the last one's result
  const toggle = (p) => onParts(prev => (
    prev.includes(p)
      ? prev.filter(x => x !== p)
      : current.parts.filter(x => x === p || prev.includes(x))
  ));
  return (
    <div>
      <div className="grid gap-3"
        style={{ gridTemplateColumns: 'repeat(auto-fill, minmax(170px, 1fr))' }}>
        {diagrams.map(d => {
          const active = d.id === picked;
          return (
            <button key={d.id} onClick={() => onPick(d)}
              className="rounded-xl p-2 text-left transition-all"
              style={{
                background: active ? 'rgba(216,108,82,0.08)' : 'white',
                border: active ? '2px solid var(--coral)' : '2px solid var(--border)',
                cursor: 'pointer',
              }}>
              <div className="rounded-lg flex items-center justify-center mb-2"
                style={{ height: 110, background: 'var(--cream)' }}>
                <img src={d.image} alt="" style={{ maxHeight: 100, maxWidth: '100%', objectFit: 'contain' }} />
              </div>
              <div className="text-[13px] font-bold" style={{ color: active ? 'var(--coral)' : 'var(--text-dark)' }}>
                {d.title}
              </div>
              <div className="text-[11px]" style={{ color: 'var(--text-mid)' }}>
                {d.parts.length} parts
              </div>
            </button>
          );
        })}
      </div>

      {current && (
        <div className="mt-3">
          <div className="flex items-center gap-2 mb-2">
            <span className="text-[11px] font-bold uppercase tracking-wider" style={{ color: 'var(--text-mid)' }}>
              Parts to label: {parts.length} of {current.parts.length}
            </span>
            <button onClick={() => onParts(current.parts)}
              className="text-[11px] underline" style={{ color: 'var(--teal)', cursor: 'pointer' }}>
              All
            </button>
            <button onClick={() => onParts([])}
              className="text-[11px] underline" style={{ color: 'var(--teal)', cursor: 'pointer' }}>
              None
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {current.parts.map(p => {
              const on = parts.includes(p);
              return (
                <button key={p} onClick={() => toggle(p)}
                  className="text-[12px] px-3 py-1 rounded-full font-semibold"
                  style={{
                    background: on ? 'rgba(107,160,138,0.15)' : 'white',
                    border: on ? '1px solid var(--sage)' : '1px dashed var(--border)',
                    color: on ? 'var(--text-dark)' : 'var(--text-light)',
                    cursor: 'pointer',
                  }}>
                  {on ? '✓ ' : ''}{p}
                </button>
              );
            })}
          </div>
          {parts.length < 2 && (
            <div className="text-[11px] mt-2" style={{ color: '#B91C1C' }}>Pick at least 2 parts.</div>
          )}
        </div>
      )}
    </div>
  );
}
