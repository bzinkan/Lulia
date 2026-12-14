'use client';
import { ReaderResult } from './ReaderSourceReview';
import GoogleIcon from '@/components/GoogleIcon';
import { FileText, Loader2, CheckCircle2, AlertCircle, Sparkles, Upload } from 'lucide-react';
import { generationDelayed, generationMessage } from '@/lib/generationProgress.mjs';
import { isSlides } from '@/lib/materialView.mjs';
import WorksheetCard from '@/components/worksheets/WorksheetCard';
import { ChatPictures } from '@/components/chat/ChatPicture';
import { videoHost, videoReply } from '@/lib/createVideo.mjs';

const STATUS_ICON = {
  generating: <Loader2 className="w-3.5 h-3.5 animate-spin" />,
  complete: <CheckCircle2 className="w-3.5 h-3.5" />,
  failed: <AlertCircle className="w-3.5 h-3.5" />,
  unavailable: <AlertCircle className="w-3.5 h-3.5" />,
};

/** The buttons a reply offers; the primary one first. */
function Actions({ actions, busy, onAction }) {
  const primary = actions.find((a) => a.primary);
  const others = actions.filter((a) => !a.primary);
  if (!actions.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {primary && (
        <button
          type="button"
          disabled={!!busy}
          onClick={() => onAction(primary)}
          className="action-primary flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-[12.5px] font-extrabold"
        >
          {primary.type === 'google' ? <GoogleIcon product={primary.kind} size={16} onColor /> :
            primary.type === 'own_sheet' || primary.type === 'file_quiz' ? <Upload className="w-3.5 h-3.5" /> : <Sparkles className="w-3.5 h-3.5" />}
          {primary.label}
        </button>
      )}
      {others.map((a) => (
        <button
          key={`${a.type}-${a.template_id || ''}-${a.label}`}
          type="button"
          disabled={!!busy}
          onClick={() => onAction(a)}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11.5px] font-bold disabled:opacity-60"
          style={{
            background: a.type === 'save_class' || a.type === 'diagram_activity' ? 'var(--warm-card)' : 'var(--cream)',
            border: `1px solid ${a.type === 'save_class' ? 'var(--sage)' : a.type === 'diagram_activity' ? 'var(--teal)' : 'var(--border)'}`,
            color: a.type === 'save_class' ? 'var(--sage)' : a.type === 'diagram_activity' ? 'var(--teal)' : 'var(--text-mid)',
          }}
        >
          {a.type === 'google' && <GoogleIcon product={a.kind} size={16} />}
          {a.label}
        </button>
      ))}
    </div>
  );
}

/** Ready-made sheets, with Preview and Use. */
function ShelfCards({ cards, busy, onPreview, onUse, onDownload, onPrint }) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-2">
      {cards.map((ws) => (
        <WorksheetCard
          key={ws.activity_id}
          compact
          worksheet={ws}
          busy={!!busy}
          onPreview={() => onPreview(ws)}
          onUse={() => onUse(ws)}
          onDownload={(w, format) => onDownload?.(w, format)}
          onPrint={onPrint}
        />
      ))}
    </div>
  );
}

/**
 * One turn of the Create conversation. A teacher turn is a coral bubble; a
 * Lulia turn is a cream bubble whose parts are things: standard codes, shelf
 * cards (Preview / Use), action buttons ("Make a fresh worksheet"), and an
 * artifact chip that selects the sheet in the pane.
 */
export default function TurnMessage({
  message, artifacts = {}, selectedArtifactId, busy,
  videoEnabled = false, latest = false,
  onAction, onPreview, onUse, onDownload, onPrint, onShowArtifact,
}) {
  if (message.role === 'teacher') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[82%] rounded-2xl rounded-br-md px-3.5 py-2 text-[13.5px] leading-relaxed text-white" style={{ background: 'var(--coral)' }}>
          <ChatPictures ids={message.pictures} />
          {message.text && <span className="[overflow-wrap:anywhere]">{message.text}</span>}
        </div>
      </div>
    );
  }

  const artifact = message.artifact_id ? artifacts[message.artifact_id] : null;
  const delayed = generationDelayed(artifact);
  const slides = isSlides(artifact);
  const material = slides ? 'Slides' : 'Worksheet';
  const codes = message.codes || [];
  const cards = message.cards || [];
  const { preview, actions: offered } = videoReply(message, videoEnabled, latest);
  const actions = offered.filter(action => (
    artifact || !message.artifact_id || action.assignment_id !== message.artifact_id
  ));
  // A made sheet comes first; the ready-made sheets that match it and its other formats are notes under it (Phase 130).
  const made = message.kind === 'make' && !!message.artifact_id && !actions.some(a => a.type === 'from_video');
  const shelf = { cards, busy, onPreview, onUse, onDownload, onPrint };

  return (
    <div className="flex justify-start">
      <div className="max-w-[92%] min-w-0 flex flex-col gap-2.5">
        <div
          className="rounded-2xl rounded-bl-md px-3.5 py-2.5 text-[13.5px] leading-relaxed"
          style={{ background: 'var(--cream)', color: 'var(--text-dark)', border: '1px solid var(--border)' }}
        >
          {message.kind === 'error' && <AlertCircle className="inline w-3.5 h-3.5 mr-1 -mt-0.5" style={{ color: 'var(--coral)' }} />}
          {generationMessage(message)}
          <ReaderResult message={message} busy={busy} onShowArtifact={onShowArtifact} />
          {preview && <a className="cw-link block mt-1" target="_blank" rel="noopener noreferrer" href={preview}>
            Watch on {videoHost(preview)}
          </a>}
        </div>

        {codes.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {codes.map((c) => (
              <span
                key={c.code}
                title={c.description || ''}
                className="text-[10.5px] font-extrabold px-2 py-0.5 rounded-md"
                style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', color: 'var(--text-mid)' }}
              >
                {c.short || c.code}
              </span>
            ))}
          </div>
        )}

        {!made && cards.length > 0 && <ShelfCards {...shelf} />}
        {!made && <Actions actions={actions} busy={busy} onAction={onAction} />}

        {artifact && (
          <button
            type="button"
            disabled={!!busy}
            onClick={() => onShowArtifact(message.artifact_id)}
            className="flex items-center gap-2 px-3 py-2 rounded-xl text-left transition-colors"
            style={{
              background: 'var(--warm-card)',
              border: `1px solid ${selectedArtifactId === message.artifact_id ? 'var(--teal)' : 'var(--border)'}`,
            }}
          >
            <span className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0" style={{ background: 'rgba(78,140,150,0.12)', color: 'var(--teal)' }}>
              <FileText className="w-4 h-4" />
            </span>
            <span className="min-w-0">
              <span className="block text-[12.5px] font-bold truncate" style={{ color: 'var(--text-dark)' }}>
                {artifact?.status === 'unavailable' ? 'Material unavailable' : delayed ? `${material} ${slides ? 'are' : 'is'} taking longer than usual` : artifact?.status === 'failed' ? material + ' could not be created' : (artifact?.title || 'Your sheet')}
              </span>
              <span className="flex items-center gap-1 text-[11px]" style={{ color: 'var(--text-light)' }}>
                {delayed ? <AlertCircle className="w-3.5 h-3.5" /> : STATUS_ICON[artifact?.status] || null}
                {artifact?.status === 'unavailable' ? artifact.error : delayed ? 'View generation status' : artifact?.status === 'generating'
                  ? (artifact?.stage_label || 'Starting…')
                  : artifact?.status === 'failed'
                    ? 'Generation failed'
                    : `${artifact?.template_label || 'Sheet'}${artifact?.version > 1 ? ` · v${artifact.version}` : ''}${artifact?.slide_count ? ` · ${artifact.slide_count} slides` : artifact?.question_count ? ` · ${artifact.question_count} ${artifact?.output_template_id === 'label_diagram' ? 'parts' : 'questions'}` : ''}`}
              </span>
            </span>
          </button>
        )}

        {made && cards.length > 0 && (
          <details className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
            <summary className="cursor-pointer font-bold">
              {cards.length === 1 ? '1 ready-made sheet also matches' : `${cards.length} ready-made sheets also match`}
            </summary>
            <div className="mt-2"><ShelfCards {...shelf} /></div>
          </details>
        )}
        {made && actions.length > 0 && (
          <details className="text-[12px]" style={{ color: 'var(--text-mid)' }}>
            <summary className="cursor-pointer font-bold">Make something else on this topic</summary>
            <div className="mt-2"><Actions actions={actions} busy={busy} onAction={onAction} /></div>
          </details>
        )}
      </div>
    </div>
  );
}
