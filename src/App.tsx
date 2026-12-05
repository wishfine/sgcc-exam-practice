import { useCallback, useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Zap,
  FileSpreadsheet,
  BookMarked,
  BookOpen,
  Sun,
  Moon,
  ScrollText,
  Loader2,
  AlertCircle,
} from 'lucide-react';
import type {
  AppTab,
  ExamSessionState,
  Manifest,
  Question,
  SubjectId,
  UserState,
} from './types';
import { loadManifest } from './utils/dataLoader';
import { applyAnswerToState, normalizeUserAnswer } from './utils/scoring';
import { loadUserState, saveUserState } from './utils/storage';
import { CountdownBadge } from './components/CountdownBadge';
import { DashboardView } from './components/DashboardView';
import { PracticeView } from './components/PracticeView';
import { PredictionExamsView } from './components/PredictionExamsView';
import { WrongBookView } from './components/WrongBookView';
import { MaterialsView } from './components/MaterialsView';

export function App() {
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [error, setError] = useState<string>('');
  const [tab, setTab] = useState<AppTab>('dashboard');
  const [userState, setUserState] = useState<UserState>(() => loadUserState());

  // Preset state when navigating from Dashboard / Materials to Practice
  const [practicePreset, setPracticePreset] = useState<{
    subject: SubjectId | 'all';
    sourceId: string;
    recite: boolean;
    nonce: number;
  }>({ subject: 'all', sourceId: 'all', recite: false, nonce: 0 });

  useEffect(() => {
    loadManifest()
      .then((m) => setManifest(m))
      .catch((e) => setError(String(e)));
  }, []);

  // Persist userState and apply theme attribute to <html>
  useEffect(() => {
    saveUserState(userState);
    document.documentElement.setAttribute('data-theme', userState.theme);
  }, [userState]);

  const activeWrongCount = Object.values(userState.wrongBook).filter((w) => !w.mastered).length;

  const handleNavigate = useCallback(
    (
      nextTab: AppTab,
      preset?: { subject?: SubjectId | 'all'; sourceId?: string; recite?: boolean }
    ) => {
      if (nextTab === 'practice' && preset) {
        setPracticePreset((p) => ({
          subject: preset.subject ?? 'all',
          sourceId: preset.sourceId ?? 'all',
          recite: preset.recite ?? false,
          nonce: p.nonce + 1,
        }));
      }
      setTab(nextTab);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    },
    []
  );

  const needsSnapshot = (q: Question) =>
    q.id.startsWith('pred_') || q.sources.includes('pred_custom');

  const handleAnswer = useCallback((question: Question, rawAnswer: string) => {
    setUserState((prev) =>
      applyAnswerToState(prev, question, rawAnswer, { keepSnapshot: needsSnapshot(question) }).next
    );
  }, []);

  const handleToggleBookmark = useCallback((question: Question) => {
    setUserState((prev) => {
      const nextBm = { ...prev.bookmarks };
      if (nextBm[question.id]) {
        delete nextBm[question.id];
      } else {
        nextBm[question.id] = {
          questionId: question.id,
          subject: question.subject,
          addedAt: Date.now(),
          ...(needsSnapshot(question) ? { snapshot: question } : {}),
        };
      }
      return { ...prev, bookmarks: nextBm };
    });
  }, []);

  const handleManualAddWrong = useCallback((question: Question) => {
    setUserState((prev) => {
      const existing = prev.wrongBook[question.id];
      const existingNote = prev.notes[question.id] ?? existing?.note ?? '';
      return {
        ...prev,
        wrongBook: {
          ...prev.wrongBook,
          [question.id]: {
            questionId: question.id,
            subject: question.subject,
            wrongCount: (existing?.wrongCount ?? 0) + 1,
            correctStreak: 0,
            lastWrongAnswer: existing?.lastWrongAnswer ?? '手动标记',
            lastWrongAt: Date.now(),
            mastered: false,
            note: existingNote,
            ...(needsSnapshot(question) ? { snapshot: question } : existing?.snapshot ? { snapshot: existing.snapshot } : {}),
          },
        },
      };
    });
  }, []);

  const handleMarkMastered = useCallback((questionId: string, mastered = true) => {
    setUserState((prev) => {
      const item = prev.wrongBook[questionId];
      if (!item) return prev;
      return {
        ...prev,
        wrongBook: {
          ...prev.wrongBook,
          [questionId]: { ...item, mastered },
        },
      };
    });
  }, []);

  const handleDeleteWrong = useCallback((questionId: string) => {
    setUserState((prev) => {
      const next = { ...prev.wrongBook };
      delete next[questionId];
      return { ...prev, wrongBook: next };
    });
  }, []);

  const handleUpdateNote = useCallback((questionId: string, note: string) => {
    setUserState((prev) => {
      const nextNotes = { ...prev.notes };
      if (note.trim()) {
        nextNotes[questionId] = note;
      } else {
        delete nextNotes[questionId];
      }
      const existing = prev.wrongBook[questionId];
      return {
        ...prev,
        notes: nextNotes,
        wrongBook: existing
          ? {
              ...prev.wrongBook,
              [questionId]: { ...existing, note },
            }
          : prev.wrongBook,
      };
    });
  }, []);

  const handleClearRecord = useCallback((questionId: string) => {
    setUserState((prev) => {
      const next = { ...prev.records };
      delete next[questionId];
      return { ...prev, records: next };
    });
  }, []);

  const handleUpdateExamSession = useCallback(
    (
      examId: string,
      sessionOrUpdater:
        | ExamSessionState
        | ((prev: ExamSessionState | undefined) => ExamSessionState | undefined)
    ) => {
      setUserState((prev) => {
        const nextSess =
          typeof sessionOrUpdater === 'function'
            ? sessionOrUpdater(prev.examSessions[examId])
            : sessionOrUpdater;
        if (!nextSess) return prev;
        return {
          ...prev,
          examSessions: {
            ...prev.examSessions,
            [examId]: nextSess,
          },
        };
      });
    },
    []
  );

  const handleImportExamWrongs = useCallback(
    (questions: Question[], answers: Record<string, string>): number => {
      if (questions.length === 0) return 0;
      const now = Date.now();
      setUserState((prev) => {
        const nextWb = { ...prev.wrongBook };
        for (const q of questions) {
          const existing = nextWb[q.id];
          const ua = normalizeUserAnswer(answers[q.id] ?? '', q.type);
          nextWb[q.id] = {
            questionId: q.id,
            subject: q.subject,
            wrongCount: (existing?.wrongCount ?? 0) + 1,
            correctStreak: 0,
            lastWrongAnswer: ua || '未作答',
            lastWrongAt: now,
            mastered: false,
            note: prev.notes[q.id] ?? existing?.note ?? '',
            ...(needsSnapshot(q) ? { snapshot: q } : existing?.snapshot ? { snapshot: existing.snapshot } : {}),
          };
        }
        return { ...prev, wrongBook: nextWb };
      });
      return questions.length;
    },
    []
  );

  const handleToggleMaterialRead = useCallback((matId: string) => {
    setUserState((prev) => {
      const exists = prev.readMaterials.includes(matId);
      return {
        ...prev,
        readMaterials: exists
          ? prev.readMaterials.filter((id) => id !== matId)
          : [...prev.readMaterials, matId],
      };
    });
  }, []);

  const handleToggleMaterialStar = useCallback((matId: string) => {
    setUserState((prev) => {
      const exists = prev.starredMaterials.includes(matId);
      return {
        ...prev,
        starredMaterials: exists
          ? prev.starredMaterials.filter((id) => id !== matId)
          : [...prev.starredMaterials, matId],
      };
    });
  }, []);

  const cycleTheme = () => {
    setUserState((prev) => {
      const order: UserState['theme'][] = ['light', 'paper', 'dark'];
      const idx = order.indexOf(prev.theme);
      return { ...prev, theme: order[(idx + 1) % order.length] };
    });
  };

  const navItems: { id: AppTab; label: string; icon: typeof Zap; badge?: number }[] = [
    { id: 'dashboard', label: '冲刺总览', icon: LayoutDashboard },
    { id: 'practice', label: '纯享刷题', icon: Zap },
    { id: 'exams', label: '3套预测卷', icon: FileSpreadsheet },
    { id: 'wrongbook', label: '错题本', icon: BookMarked, badge: activeWrongCount },
    { id: 'materials', label: '全套资料', icon: BookOpen },
  ];

  const themeLabel =
    userState.theme === 'dark' ? '深夜护眼' : userState.theme === 'paper' ? '纸感护眼' : '纯净浅色';

  return (
    <div className="min-h-screen flex flex-col pb-20 md:pb-8">
      {/* Top Navigation Bar */}
      <header className="sticky top-0 z-30 card-surface border-x-0 border-t-0 backdrop-blur-md">
        <div className="max-w-7xl mx-auto px-3 sm:px-6 h-14 sm:h-16 flex items-center justify-between gap-3">
          {/* Brand */}
          <button
            onClick={() => handleNavigate('dashboard')}
            className="flex items-center gap-2.5 text-left shrink-0 cursor-pointer"
          >
            <div className="w-8 h-8 rounded-xl bg-emerald-600 text-white flex items-center justify-center font-black text-sm shadow-xs">
              电
            </div>
            <div className="hidden sm:block leading-tight">
              <div className="font-bold text-sm text-main">国网纯享刷题</div>
              <div className="text-[10px] text-mute">计算机类全量题库 · 冲刺站</div>
            </div>
          </button>

          {/* Desktop Center Nav */}
          <nav className="hidden md:flex items-center gap-1">
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => handleNavigate(item.id)}
                  className={`relative inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold transition cursor-pointer ${
                    active
                      ? 'bg-emerald-600 text-white shadow-xs'
                      : 'text-sub hover:text-main hover:bg-black/5 dark:hover:bg-white/5'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                  {item.badge !== undefined && item.badge > 0 && (
                    <span
                      className={`ml-0.5 px-1.5 py-0.2 rounded-full text-[10px] font-mono font-bold ${
                        active ? 'bg-white text-rose-600' : 'bg-rose-600 text-white'
                      }`}
                    >
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>

          {/* Right Controls: Countdown + Theme Switch */}
          <div className="flex items-center gap-2 shrink-0">
            <CountdownBadge
              targetISO={userState.examTargetISO}
              onChangeTarget={(iso) => setUserState((prev) => ({ ...prev, examTargetISO: iso }))}
              compact
            />
            <button
              onClick={cycleTheme}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl border border-line text-xs font-medium text-sub hover:text-main transition cursor-pointer"
              title={`当前：${themeLabel}，点击切换主题`}
            >
              {userState.theme === 'dark' ? (
                <Moon className="w-3.5 h-3.5 text-amber-300" />
              ) : userState.theme === 'paper' ? (
                <ScrollText className="w-3.5 h-3.5 text-amber-700" />
              ) : (
                <Sun className="w-3.5 h-3.5 text-emerald-600" />
              )}
              <span className="hidden lg:inline">{themeLabel}</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 max-w-7xl w-full mx-auto px-3 sm:px-6 py-5 sm:py-6">
        {error ? (
          <div className="card-surface rounded-2xl p-8 text-center space-y-2 text-rose-600">
            <AlertCircle className="w-8 h-8 mx-auto" />
            <div className="font-bold">题库索引加载失败</div>
            <div className="text-xs text-mute">{error}</div>
          </div>
        ) : !manifest ? (
          <div className="card-surface rounded-2xl p-16 flex flex-col items-center justify-center gap-3 text-mute">
            <Loader2 className="w-8 h-8 animate-spin text-emerald-600" />
            <span className="text-sm font-medium">正在加载国家电网全量题库与资料...</span>
          </div>
        ) : (
          <>
            {tab === 'dashboard' && (
              <DashboardView
                manifest={manifest}
                userState={userState}
                onNavigate={handleNavigate}
                onImportState={(imported) => setUserState(imported)}
              />
            )}
            {tab === 'practice' && (
              <PracticeView
                key={`practice-${practicePreset.nonce}`}
                manifest={manifest}
                userState={userState}
                initialSubject={practicePreset.subject}
                initialSourceId={practicePreset.sourceId}
                initialRecite={practicePreset.recite}
                onAnswer={handleAnswer}
                onToggleBookmark={handleToggleBookmark}
                onManualAddWrong={handleManualAddWrong}
                onMarkMastered={(qid) => handleMarkMastered(qid, true)}
                onUpdateNote={handleUpdateNote}
                onClearRecord={handleClearRecord}
              />
            )}
            {tab === 'exams' && (
              <PredictionExamsView
                userState={userState}
                onUpdateSession={handleUpdateExamSession}
                onImportWrongsToBook={handleImportExamWrongs}
                onToggleBookmark={handleToggleBookmark}
                onUpdateNote={handleUpdateNote}
              />
            )}
            {tab === 'wrongbook' && (
              <WrongBookView
                manifest={manifest}
                userState={userState}
                onAnswer={handleAnswer}
                onToggleBookmark={handleToggleBookmark}
                onMarkMastered={handleMarkMastered}
                onDeleteWrong={handleDeleteWrong}
                onUpdateNote={handleUpdateNote}
              />
            )}
            {tab === 'materials' && (
              <MaterialsView
                manifest={manifest}
                userState={userState}
                onToggleRead={handleToggleMaterialRead}
                onToggleStar={handleToggleMaterialStar}
                onJumpPracticeSubject={(subj) =>
                  handleNavigate('practice', { subject: subj, sourceId: 'all' })
                }
              />
            )}
          </>
        )}
      </main>

      {/* Mobile Bottom Tab Bar */}
      <nav className="md:hidden fixed bottom-0 inset-x-0 z-30 card-surface border-x-0 border-b-0 px-1 py-1.5 flex items-center justify-around">
        {navItems.map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => handleNavigate(item.id)}
              className={`relative flex flex-col items-center gap-0.5 px-2.5 py-1 rounded-xl text-[10px] font-semibold transition cursor-pointer ${
                active ? 'text-emerald-600' : 'text-mute'
              }`}
            >
              <Icon className="w-5 h-5" />
              <span>{item.label}</span>
              {item.badge !== undefined && item.badge > 0 && (
                <span className="absolute -top-0.5 right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-rose-600 text-white text-[9px] font-mono font-bold flex items-center justify-center">
                  {item.badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>
    </div>
  );
}

export default App;
