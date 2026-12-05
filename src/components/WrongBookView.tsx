import { useEffect, useMemo, useState } from 'react';
import {
  Play,
  Check,
  Trash2,
  RotateCcw,
  Bookmark,
  BookOpen,
  AlertCircle,
  ChevronLeft,
  ChevronRight,
  ArrowLeft,
  Loader2,
  CheckCircle2,
} from 'lucide-react';
import type { Manifest, Question, SubjectId, UserState } from '../types';
import { loadAllQuestions, loadPredictionExams, QUESTION_TYPE_LABEL, SUBJECT_LABEL } from '../utils/dataLoader';
import { normalizeUserAnswer } from '../utils/scoring';
import { QuestionCard } from './QuestionCard';

interface WrongBookViewProps {
  manifest: Manifest;
  userState: UserState;
  onAnswer: (q: Question, userAnswer: string) => void;
  onToggleBookmark: (q: Question) => void;
  onMarkMastered: (qid: string, mastered: boolean) => void;
  onDeleteWrong: (qid: string) => void;
  onUpdateNote: (qid: string, note: string) => void;
}

type BookTab = 'active' | 'mastered' | 'bookmarks';

export function WrongBookView({
  manifest,
  userState,
  onAnswer,
  onToggleBookmark,
  onMarkMastered,
  onDeleteWrong,
  onUpdateNote,
}: WrongBookViewProps) {
  const [subTab, setSubTab] = useState<BookTab>('active');
  const [subject, setSubject] = useState<SubjectId | 'all'>('all');
  const [sortBy, setSortBy] = useState<'count' | 'recent'>('count');
  const [questionMap, setQuestionMap] = useState<Map<string, Question>>(new Map());
  const [loading, setLoading] = useState(true);

  // Focused drill mode over current filtered wrong/bookmarked questions
  const [drillList, setDrillList] = useState<Question[] | null>(null);
  const [drillModeLabel, setDrillModeLabel] = useState<'wrong' | 'bookmarks'>('wrong');
  const [drillIdx, setDrillIdx] = useState(0);
  const [drillAnswers, setDrillAnswers] = useState<Record<string, string>>({});

  useEffect(() => {
    let mounted = true;
    Promise.all([loadAllQuestions(), loadPredictionExams()])
      .then(([allQs, exams]) => {
        if (!mounted) return;
        const m = new Map<string, Question>();
        for (const q of allQs) m.set(q.id, q);
        for (const ex of exams) {
          for (const q of ex.questions) {
            if (!m.has(q.id)) m.set(q.id, q);
          }
        }
        setQuestionMap(m);
        setLoading(false);
      })
      .catch(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const activeResolved = useMemo(
    () =>
      Object.values(userState.wrongBook)
        .filter((w) => !w.mastered)
        .sort((a, b) =>
          sortBy === 'count'
            ? b.wrongCount - a.wrongCount || b.lastWrongAt - a.lastWrongAt
            : b.lastWrongAt - a.lastWrongAt
        )
        .map((w) => ({
          question: questionMap.get(w.questionId) ?? w.snapshot ?? null,
          wrong: w,
        }))
        .filter((x): x is { question: Question; wrong: NonNullable<typeof x.wrong> } => x.question !== null),
    [userState.wrongBook, sortBy, questionMap]
  );

  const masteredResolved = useMemo(
    () =>
      Object.values(userState.wrongBook)
        .filter((w) => w.mastered)
        .sort((a, b) =>
          sortBy === 'count'
            ? b.wrongCount - a.wrongCount || b.lastWrongAt - a.lastWrongAt
            : b.lastWrongAt - a.lastWrongAt
        )
        .map((w) => ({
          question: questionMap.get(w.questionId) ?? w.snapshot ?? null,
          wrong: w,
        }))
        .filter((x): x is { question: Question; wrong: NonNullable<typeof x.wrong> } => x.question !== null),
    [userState.wrongBook, sortBy, questionMap]
  );

  const bookmarkResolved = useMemo(
    () =>
      Object.values(userState.bookmarks)
        .sort((a, b) => b.addedAt - a.addedAt)
        .map((b) => ({
          question: questionMap.get(b.questionId) ?? b.snapshot ?? null,
          wrong: userState.wrongBook[b.questionId],
        }))
        .filter((x): x is { question: Question; wrong: typeof x.wrong } => x.question !== null),
    [userState.bookmarks, questionMap, userState.wrongBook]
  );

  const currentTabList = useMemo(() => {
    if (subTab === 'active') return activeResolved;
    if (subTab === 'mastered') return masteredResolved;
    return bookmarkResolved;
  }, [subTab, activeResolved, masteredResolved, bookmarkResolved]);

  const tabTotalCount = currentTabList.length;

  const tabSubjectCounts = useMemo(() => {
    const counts: Partial<Record<SubjectId, number>> = {};
    for (const item of currentTabList) {
      const subj = item.question.subject;
      counts[subj] = (counts[subj] ?? 0) + 1;
    }
    return counts;
  }, [currentTabList]);

  const tabLabel =
    subTab === 'active'
      ? '待消灭错题'
      : subTab === 'mastered'
        ? '已斩题'
        : '收藏题目';

  const resolvedItems = useMemo(
    () =>
      subject === 'all'
        ? currentTabList
        : currentTabList.filter((item) => item.question.subject === subject),
    [currentTabList, subject]
  );

  const startDrill = () => {
    if (resolvedItems.length === 0) return;
    setDrillList(resolvedItems.map((x) => x.question));
    setDrillModeLabel(subTab === 'bookmarks' ? 'bookmarks' : 'wrong');
    setDrillIdx(0);
    setDrillAnswers({});
  };

  if (loading) {
    return (
      <div className="card-surface rounded-2xl p-12 flex flex-col items-center justify-center gap-3 text-mute">
        <Loader2 className="w-7 h-7 animate-spin text-emerald-600" />
        <span className="text-sm">正在载入错题本与收藏夹...</span>
      </div>
    );
  }

  // ==================== FOCUSED WRONG-QUESTION DRILL MODE ====================
  if (drillList && drillList.length > 0) {
    const curQ = drillList[drillIdx];
    const ua = drillAnswers[curQ.id] ?? '';
    return (
      <div className="max-w-4xl mx-auto space-y-4">
        <div className="card-surface rounded-2xl px-4 py-3 flex items-center justify-between">
          <button
            onClick={() => setDrillList(null)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-main hover:text-emerald-600 cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" />
            退出重刷，返回错题本
          </button>
          <div className="text-xs text-sub">
            {drillModeLabel === 'bookmarks' ? '收藏夹专练' : '错题集中清零'} ·{' '}
            <strong className="font-mono text-main">{drillIdx + 1} / {drillList.length}</strong>
            {drillModeLabel === 'wrong' && (
              <span className="ml-2 text-emerald-600 hidden sm:inline">（连续答对2次自动斩题）</span>
            )}
          </div>
        </div>

        <QuestionCard
          question={curQ}
          indexLabel={`${drillModeLabel === 'bookmarks' ? '收藏' : '错题'} #${drillIdx + 1} / ${drillList.length}`}
          mode="practice"
          userAnswer={ua}
          isBookmarked={Boolean(userState.bookmarks[curQ.id])}
          wrongItem={userState.wrongBook[curQ.id]}
          note={userState.notes[curQ.id] ?? userState.wrongBook[curQ.id]?.note ?? ''}
          onSelectAnswer={(ans) => {
            setDrillAnswers((prev) => ({ ...prev, [curQ.id]: ans }));
            onAnswer(curQ, ans);
          }}
          onToggleBookmark={() => onToggleBookmark(curQ)}
          onMarkMastered={() => onMarkMastered(curQ.id, true)}
          onUpdateNote={(note) => onUpdateNote(curQ.id, note)}
          onPrev={() => setDrillIdx((i) => Math.max(0, i - 1))}
          onNext={() => setDrillIdx((i) => Math.min(drillList.length - 1, i + 1))}
          enableKeyboard
        />

        <div className="card-surface rounded-2xl px-4 py-3 flex items-center justify-between">
          <button
            onClick={() => setDrillIdx((i) => Math.max(0, i - 1))}
            disabled={drillIdx === 0}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-line text-sm font-medium text-main disabled:opacity-35 cursor-pointer"
          >
            <ChevronLeft className="w-4 h-4" />
            上一题
          </button>
          {ua && (
            <button
              onClick={() =>
                setDrillAnswers((prev) => {
                  const n = { ...prev };
                  delete n[curQ.id];
                  return n;
                })
              }
              className="inline-flex items-center gap-1 text-xs text-sub hover:text-main cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              再做一次
            </button>
          )}
          <button
            onClick={() => setDrillIdx((i) => Math.min(drillList.length - 1, i + 1))}
            disabled={drillIdx >= drillList.length - 1}
            className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 disabled:opacity-35 cursor-pointer"
          >
            下一题
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    );
  }

  // ==================== WRONG BOOK & BOOKMARKS LIST ====================
  return (
    <div className="space-y-4">
      <div className="card-surface rounded-2xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-xl p-1 subtle-surface text-xs font-semibold">
            <button
              onClick={() => setSubTab('active')}
              className={`px-3.5 py-1.5 rounded-lg transition cursor-pointer ${
                subTab === 'active' ? 'bg-rose-600 text-white' : 'text-sub hover:text-main'
              }`}
            >
              待消灭错题 ({activeResolved.length})
            </button>
            <button
              onClick={() => setSubTab('mastered')}
              className={`px-3.5 py-1.5 rounded-lg transition cursor-pointer ${
                subTab === 'mastered' ? 'bg-emerald-600 text-white' : 'text-sub hover:text-main'
              }`}
            >
              已斩题 ({masteredResolved.length})
            </button>
            <button
              onClick={() => setSubTab('bookmarks')}
              className={`px-3.5 py-1.5 rounded-lg transition cursor-pointer ${
                subTab === 'bookmarks' ? 'bg-amber-600 text-white' : 'text-sub hover:text-main'
              }`}
            >
              我的收藏 ({bookmarkResolved.length})
            </button>
          </div>

          <div className="flex items-center gap-2">
            {subTab !== 'bookmarks' && (
              <select
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as 'count' | 'recent')}
                className="px-3 py-2 rounded-xl text-xs card-surface text-main"
              >
                <option value="count">按错题次数从高到低</option>
                <option value="recent">按最近出错时间</option>
              </select>
            )}
            <button
              onClick={startDrill}
              disabled={resolvedItems.length === 0}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 disabled:opacity-40 disabled:cursor-not-allowed transition cursor-pointer"
            >
              <Play className="w-3.5 h-3.5" />
              重刷当前 {resolvedItems.length} 题
            </button>
          </div>
        </div>

        {/* Subject filter pills */}
        <div className="flex flex-wrap gap-1.5">
          <button
            onClick={() => setSubject('all')}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition cursor-pointer ${
              subject === 'all' ? 'bg-emerald-600 text-white' : 'subtle-surface text-sub hover:text-main'
            }`}
          >
            全部科目{tabTotalCount > 0 ? ` (${tabTotalCount})` : ''}
          </button>
          {manifest.subjects.map((s) => {
            const cnt = tabSubjectCounts[s.id] ?? 0;
            return (
              <button
                key={s.id}
                onClick={() => setSubject(s.id)}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition cursor-pointer ${
                  subject === s.id ? 'bg-emerald-600 text-white' : 'subtle-surface text-sub hover:text-main'
                }`}
              >
                {s.short}
                {cnt > 0 ? ` (${cnt})` : ''}
              </button>
            );
          })}
        </div>
      </div>

      {resolvedItems.length === 0 ? (
        <div className="card-surface rounded-2xl p-12 text-center space-y-3">
          <div className="w-12 h-12 rounded-2xl subtle-surface mx-auto flex items-center justify-center text-emerald-600 mb-2">
            {subTab === 'active' ? <CheckCircle2 className="w-6 h-6" /> : subTab === 'bookmarks' ? <Bookmark className="w-6 h-6" /> : <AlertCircle className="w-6 h-6" />}
          </div>
          {subject !== 'all' && tabTotalCount > 0 ? (
            <>
              <div className="font-bold text-main">
                「{SUBJECT_LABEL[subject]}」下暂无{tabLabel}
              </div>
              <p className="text-xs text-mute">
                当前「{tabLabel}」在其他科目中共有 {tabTotalCount} 道题目，因科目筛选暂未显示。
              </p>
              <div className="pt-1">
                <button
                  onClick={() => setSubject('all')}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 transition cursor-pointer"
                >
                  查看全部科目（{tabTotalCount} 题）
                </button>
              </div>
            </>
          ) : (
            <>
              <div className="font-bold text-main">
                {subTab === 'active'
                  ? '太棒了！当前没有待消灭的错题'
                  : subTab === 'mastered'
                    ? '还没有已斩题记录'
                    : '收藏夹为空'}
              </div>
              <p className="text-xs text-mute">
                {subTab === 'active'
                  ? '刷题或完成预测卷时，答错的题目会自动收入这里供考前精准复盘。'
                  : '在刷题页面点击「收藏」或「斩题」即可在这里管理。'}
              </p>
            </>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {resolvedItems.map(({ question, wrong }) => (
            <div key={question.id} className="card-surface rounded-2xl p-4 sm:p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span
                    className="px-2 py-0.5 rounded font-semibold"
                    style={{ backgroundColor: 'var(--accent-soft)', color: 'var(--accent)' }}
                  >
                    {QUESTION_TYPE_LABEL[question.type]}
                  </span>
                  <span className="px-2 py-0.5 rounded subtle-surface text-sub">
                    {SUBJECT_LABEL[question.subject]}
                  </span>
                  {wrong && (
                    <span className="px-2 py-0.5 rounded bg-rose-500/15 text-rose-600 dark:text-rose-300 font-semibold">
                      累计错 {wrong.wrongCount} 次 · 上次选 {wrong.lastWrongAnswer === '__FORGOT__' ? '未记住' : wrong.lastWrongAnswer || '未答'}
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-1.5">
                  {subTab === 'active' && wrong && (
                    <button
                      onClick={() => onMarkMastered(question.id, true)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 cursor-pointer"
                    >
                      <Check className="w-3.5 h-3.5" />
                      斩题
                    </button>
                  )}
                  {subTab === 'mastered' && wrong && (
                    <button
                      onClick={() => onMarkMastered(question.id, false)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-line text-xs text-sub hover:text-main cursor-pointer"
                    >
                      <RotateCcw className="w-3.5 h-3.5" />
                      移回待重刷
                    </button>
                  )}
                  {subTab === 'bookmarks' ? (
                    <button
                      onClick={() => onToggleBookmark(question)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg border border-line text-xs text-mute hover:text-rose-600 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                      取消收藏
                    </button>
                  ) : (
                    wrong && (
                      <button
                        onClick={() => onDeleteWrong(question.id)}
                        className="p-1.5 rounded-lg border border-line text-mute hover:text-rose-600 cursor-pointer"
                        title="从错题本删除"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )
                  )}
                </div>
              </div>

              {question.passage && (
                <div className="rounded-xl p-3.5 subtle-surface border border-line text-xs space-y-2">
                  <div className="flex items-center gap-1.5 font-semibold text-main">
                    <BookOpen className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                    <span>{question.passage.title}</span>
                  </div>
                  <p className="text-sub leading-relaxed">{question.passage.content}</p>
                  {question.passage.table && (
                    <div className="overflow-x-auto rounded-lg border border-line">
                      <table className="w-full text-[11px] border-collapse">
                        <thead>
                          <tr className="bg-emerald-600/10 text-main">
                            {question.passage.table.headers.map((h, i) => (
                              <th key={i} className="px-2.5 py-1.5 text-left font-semibold border-b border-line whitespace-nowrap">
                                {h}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {question.passage.table.rows.map((row, ri) => (
                            <tr key={ri} className="border-b last:border-b-0 border-line">
                              {row.map((cell, ci) => (
                                <td
                                  key={ci}
                                  className={`px-2.5 py-1 whitespace-nowrap ${
                                    ci === 0 ? 'font-medium text-main' : 'font-mono text-sub'
                                  }`}
                                >
                                  {cell}
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              )}

              <div className="text-sm sm:text-[15px] font-medium text-main leading-relaxed whitespace-pre-line">
                {question.stem}
              </div>

              {question.options.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-xs">
                  {question.options.map((o) => {
                    const normAns = normalizeUserAnswer(question.answer, question.type);
                    const isAns =
                      question.type === 'multi'
                        ? normAns.includes(o.key)
                        : normAns === o.key;
                    return (
                      <div
                        key={o.key}
                        className={`px-3 py-1.5 rounded-lg border ${
                          isAns
                            ? 'bg-emerald-500/10 border-emerald-500/40 text-emerald-800 dark:text-emerald-200 font-medium'
                            : 'subtle-surface border-transparent text-sub'
                        }`}
                      >
                        <strong className="mr-1.5">{o.key}.</strong>
                        {o.text}
                      </div>
                    );
                  })}
                </div>
              )}

              <div className="rounded-xl p-3 subtle-surface text-xs space-y-1.5">
                <div className="font-semibold text-emerald-700 dark:text-emerald-400">
                  标准答案：{question.answer || '原资料未附标准答案'}
                </div>
                {question.explanation && (
                  <div className="text-sub leading-relaxed">
                    解析：{question.explanation.replace(/^[，,。.、\s]*(?:【解析】|答案解析|解析)\s*[：:]?\s*/, '')}
                  </div>
                )}
              </div>

              <SyncedNoteInput
                value={userState.notes[question.id] ?? wrong?.note ?? ''}
                onSave={(val) => onUpdateNote(question.id, val)}
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function SyncedNoteInput({ value, onSave }: { value: string; onSave: (v: string) => void }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => {
    setDraft(value);
  }, [value]);
  return (
    <input
      type="text"
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => onSave(draft)}
      placeholder="📝 添加易错笔记/记忆口诀（输入后点击空白自动保存）..."
      className="w-full px-3 py-2 rounded-xl text-xs card-surface text-main placeholder:text-mute focus:outline-none focus:border-emerald-500"
    />
  );
}
