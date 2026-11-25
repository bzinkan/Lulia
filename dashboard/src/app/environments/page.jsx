'use client';
import { dashboardReturn } from '@/lib/browserReturn.mjs';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { Plus } from 'lucide-react';
import { useClassContext } from '@/components/ClassContext';
import { useAuth } from '@/components/AuthContext';
import { getSubjectIcon } from '@/lib/subjectIcons';
import ClassFormModal from '@/components/ClassFormModal';
import ClassEmptyState from '@/components/ClassEmptyState';

// The "Home" picker: choose which grade/subject environment to work in (or create
// one). Entering an environment sets it active and drops into its Overview.
export default function EnvironmentsPage() {
  const router = useRouter();
  const { teacher } = useAuth();
  const { classes, loading, setActiveClassId, createClass } = useClassContext();
  const [showModal, setShowModal] = useState(false);

  function enter(cls) {
    setActiveClassId(cls.class_id);
    router.push(dashboardReturn());
  }

  if (loading) {
    return <div className="p-8 text-sm" style={{ color: 'var(--text-mid)' }}>Loading…</div>;
  }

  const firstName = teacher?.name ? teacher.name.split(' ')[0] : null;

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold" style={{ color: 'var(--text-dark)' }}>
          {firstName ? `Welcome back, ${firstName}` : 'Your environments'}
        </h1>
        <p className="text-sm mt-1" style={{ color: 'var(--text-mid)' }}>
          Choose a grade/subject environment to work in. Each one keeps its own library, content, and community.
        </p>
      </div>

      {classes.length === 0 ? (
        <ClassEmptyState onCreate={() => setShowModal(true)} />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {classes.map(cls => {
            const Icon = getSubjectIcon(cls.subject);
            return (
              <button
                key={cls.class_id}
                onClick={() => enter(cls)}
                className="text-left rounded-2xl p-5 transition-shadow hover:shadow-md"
                style={{ background: 'var(--warm-card)', border: '1px solid var(--border)', cursor: 'pointer' }}
              >
                <div className="flex items-center justify-between mb-3">
                  <span className="w-11 h-11 rounded-xl flex items-center justify-center" style={{ background: 'var(--cream)' }}>
                    <Icon className="w-5 h-5" style={{ color: 'var(--coral)' }} />
                  </span>
                  <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full" style={{ background: 'var(--cream)', color: 'var(--coral)' }}>
                    Grade {cls.grade_level}
                  </span>
                </div>
                <div className="font-semibold" style={{ color: 'var(--text-dark)' }}>{cls.name}</div>
                <div className="text-xs mt-0.5" style={{ color: 'var(--text-light)' }}>
                  {cls.subject}{cls.period ? ` · ${cls.period}` : ''}
                </div>
                <div className="text-xs mt-3 font-medium" style={{ color: 'var(--coral)' }}>Enter →</div>
              </button>
            );
          })}

          <button
            onClick={() => setShowModal(true)}
            className="rounded-2xl p-5 flex flex-col items-center justify-center gap-2 transition-colors hover:bg-[var(--cream)]"
            style={{ background: 'transparent', border: '2px dashed var(--border)', color: 'var(--text-mid)', cursor: 'pointer', minHeight: 160 }}
          >
            <Plus className="w-6 h-6" />
            <span className="text-sm font-medium">New environment</span>
          </button>
        </div>
      )}

      {showModal && (
        <ClassFormModal
          existingClass={null}
          onSubmit={async (payload) => { await createClass(payload); router.push(dashboardReturn()); }}
          onClose={() => setShowModal(false)}
        />
      )}
    </div>
  );
}
