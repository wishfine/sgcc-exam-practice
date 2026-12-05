import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Clock,
  Play,
  RotateCcw,
  CheckCircle2,
  Award,
  ChevronLeft,
  ChevronRight,
  Pause,
  Send,
  AlertTriangle,
  BookMarked,
  Loader2,
  Info,
  ArrowLeft,
} from 'lucide-react';
import type {
  ExamSectionKey,
  ExamSessionState,
  PredictionExam,
  Question,
  UserState,
} from '../types';
import { loadPredictionExams, SUBJECT_LABEL } from '../utils/dataLoader';
import { gradePredictionExam } from '../utils/scoring';
import { QuestionCard } from './QuestionCard';

interface PredictionExamsViewProps {
  userState: UserState;
  onUpdateSession: (
    examId: string,
    session: ExamSessionState | ((prev: ExamSessionState | undefined) => ExamSessionState | undefined)
  ) => void;
  onImportWrongsToBook: (questions: Question[], answers: Record<string, string>) => number;
  onToggleBookmark: (q: Question) => void;
  onUpdateNote: (qid: string, note: string) => void;
}

const SECTION_TABS: { key: ExamSectionKey; label: string; range: string; pts: string }[] = [
  { key: 'pub_single', label: '公共综合单选', range: '1–30', pts: '15分' },
  { key: 'pub_data', label: '公共资料分析', range: '31–40', pts: '5分' },
  { key: 'pro_single', label: '专业单选题', range: '41–110', pts: '40分' },
  { key: 'pro_multi', label: '专业多选题', range: '111–135', pts: '25分' },
  { key: 'pro_judge', label: '专业判断题', range: '136–165', pts: '15分' },
];

function formatTimer(sec: number): string {
  const s = Math.max(0, sec);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${pad(h)}:${pad(m)}:${pad(rem)}`;
}

export function PredictionExamsView({
  userState,
  onUpdateSession,
  onImportWrongsToBook,
  onToggleBookmark,
  onUpdateNote,
}: PredictionExamsViewProps) {
  const [exams, setExams] = useState<PredictionExam[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeExamId, setActiveExamId] = useState<string | null>(null);
  const [currentIdx, setCurrentIdx] = useState(0);
  const [paused, setPaused] = useState(false);
  const [reviewOnlyWrong, setReviewOnlyWrong] = useState(true);
  const [confirmSubmitOpen, setConfirmSubmitOpen] = useState(false);
  const [importedBanner, setImportedBanner] = useState<string>('');

  useEffect(() => {
    loadPredictionExams()
      .then((list) => {
        setExams(list);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  const activeExam = useMemo(
    () => exams.find((e) => e.id === activeExamId) ?? null,
    [exams, activeExamId]
  );

  const session: ExamSessionState | null = activeExam
    ? userState.examSessions[activeExam.id] ?? null
    : null;

  const activeExamRef = useRef<PredictionExam | null>(activeExam);
  activeExamRef.current = activeExam;
  const sessionRef = useRef<ExamSessionState | null>(session);
  sessionRef.current = session;

  // Live 1-second CBT countdown timer — keyed ONLY on examId / submitted / paused so
  // clicking answers or flagging NEVER resets or freezes the 1-second interval!
  const isRunning = Boolean(activeExam && session && !session.submitted && !paused);
  useEffect(() => {
    if (!isRunning || !activeExamId) return;
    const id = window.setInterval(() => {
      const curExam = activeExamRef.current;
      const curSess = sessionRef.current;
      if (!curExam || !curSess || curSess.submitted) return;
      const nextRem = Math.max(0, curSess.remainingSeconds - 1);
      if (nextRem === 0) {
        // Auto-submit with full parity: grade + auto-import answered wrong questions!
        const grade = gradePredictionExam(curExam, curSess.answers);
        const already = new Set(curSess.importedWrongIds ?? []);
        const answeredWrongs = curExam.questions.filter(
          (q) =>
            Boolean(curSess.answers[q.id]) &&
            grade.wrongQuestionIds.includes(q.id) &&
            !already.has(q.id)
        );
        if (answeredWrongs.length > 0) {
          onImportWrongsToBook(answeredWrongs, curSess.answers);
        }
        const importedIds = Array.from(new Set([...already, ...answeredWrongs.map((q) => q.id)]));
        onUpdateSession(curExam.id, (prev) =>
          prev
            ? {
                ...prev,
                remainingSeconds: 0,
                submitted: true,
                submittedAt: Date.now(),
                score: grade.totalScore,
                importedWrongIds: importedIds,
              }
            : prev
        );
      } else {
        onUpdateSession(curExam.id, (prev) =>
          prev && !prev.submitted ? { ...prev, remainingSeconds: nextRem } : prev
        );
      }
    }, 1000);
    return () => window.clearInterval(id);
  }, [isRunning, activeExamId, onUpdateSession, onImportWrongsToBook]);

  const startOrResumeExam = (exam: PredictionExam, forceReset = false) => {
    const existing = userState.examSessions[exam.id];
    if (!existing || forceReset) {
      onUpdateSession(exam.id, {
        examId: exam.id,
        startedAt: Date.now(),
        remainingSeconds: exam.durationMinutes * 60,
        answers: {},
        flagged: [],
        submitted: false,
      });
    }
    setActiveExamId(exam.id);
    setCurrentIdx(0);
    setPaused(false);
    setConfirmSubmitOpen(false);
    setImportedBanner('');
  };

  if (loading) {
    return (
      <div className="card-surface rounded-2xl p-12 flex flex-col items-center justify-center gap-3 text-mute">
        <Loader2 className="w-7 h-7 animate-spin text-emerald-600" />
        <span className="text-sm">正在加载 3 套全真预测卷...</span>
      </div>
    );
  }

  // ==================== EXAM LOBBY ====================
  if (!activeExam || !session) {
    return (
      <div className="space-y-6">
        {/* Official Blueprint Composition Card */}
        <div className="card-surface rounded-2xl p-5 sm:p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-lg font-bold text-main flex items-center gap-2">
                <Info className="w-5 h-5 text-emerald-600" />
                国家电网计算机类笔试 · 真实题目构成与分值占比（2025–2026统考标准）
              </h2>
              <p className="text-xs text-mute mt-1">
                全国统一机考 · 总题量 165 题 · 满分 100 分 · 时长 180 分钟 · 专业知识占 80%（80分）+ 公共与行业知识占 20%（20分）
              </p>
            </div>
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300">
              3套卷 495 题 · 0 重复
            </span>
          </div>

          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full text-xs sm:text-sm border-collapse">
              <thead>
                <tr className="subtle-surface text-main">
                  <th className="px-3.5 py-2.5 text-left font-semibold border-b border-line">考试模块</th>
                  <th className="px-3.5 py-2.5 text-left font-semibold border-b border-line">题型</th>
                  <th className="px-3.5 py-2.5 text-left font-semibold border-b border-line">题量</th>
                  <th className="px-3.5 py-2.5 text-left font-semibold border-b border-line">分值规则</th>
                  <th className="px-3.5 py-2.5 text-left font-semibold border-b border-line">小计</th>
                  <th className="px-3.5 py-2.5 text-left font-semibold border-b border-line">考查内容与科目占比</th>
                </tr>
              </thead>
              <tbody className="text-sub">
                <tr className="border-b border-line">
                  <td className="px-3.5 py-2.5 font-semibold text-main" rowSpan={2}>
                    公共与行业知识<br />
                    <span className="text-xs font-normal text-rose-600">20分（占20%）</span>
                  </td>
                  <td className="px-3.5 py-2.5">综合单选题</td>
                  <td className="px-3.5 py-2.5 font-mono">30题</td>
                  <td className="px-3.5 py-2.5">0.5分/题</td>
                  <td className="px-3.5 py-2.5 font-mono font-semibold text-main">15分</td>
                  <td className="px-3.5 py-2.5">行测14题 + 国网企化/电力能源战略11题 + 2025-2026形势政策5题</td>
                </tr>
                <tr className="border-b border-line">
                  <td className="px-3.5 py-2.5">资料分析题</td>
                  <td className="px-3.5 py-2.5 font-mono">2篇×5=10题</td>
                  <td className="px-3.5 py-2.5">0.5分/题</td>
                  <td className="px-3.5 py-2.5 font-mono font-semibold text-main">5分</td>
                  <td className="px-3.5 py-2.5">能源电力与数字经济统计表格计算分析（全部含完整数据表）</td>
                </tr>
                <tr className="border-b border-line">
                  <td className="px-3.5 py-2.5 font-semibold text-main" rowSpan={3}>
                    计算机专业知识<br />
                    <span className="text-xs font-normal text-emerald-600">80分（占80%）</span>
                  </td>
                  <td className="px-3.5 py-2.5">专业单选题</td>
                  <td className="px-3.5 py-2.5 font-mono">70题</td>
                  <td className="px-3.5 py-2.5">60题×0.5分 + 10题×1.0分</td>
                  <td className="px-3.5 py-2.5 font-mono font-semibold text-main">40分</td>
                  <td className="px-3.5 py-2.5" rowSpan={3}>
                    数据结构与算法（~19% · 24题）· 计算机网络（~18.5% · 23题）· 操作系统（~17% · 21题）· 计组与体系结构（~17% · 21题）· 数据库系统（~16% · 20题）· 信息新技术与安全（~12.5% · 16题）
                  </td>
                </tr>
                <tr className="border-b border-line">
                  <td className="px-3.5 py-2.5">专业多选题</td>
                  <td className="px-3.5 py-2.5 font-mono">25题</td>
                  <td className="px-3.5 py-2.5">1.0分/题（多/少/错选0分）</td>
                  <td className="px-3.5 py-2.5 font-mono font-semibold text-main">25分</td>
                </tr>
                <tr>
                  <td className="px-3.5 py-2.5">专业判断题</td>
                  <td className="px-3.5 py-2.5 font-mono">30题</td>
                  <td className="px-3.5 py-2.5">0.5分/题</td>
                  <td className="px-3.5 py-2.5 font-mono font-semibold text-main">15分</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        {/* 3 Prediction Exam Cards */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {exams.map((exam) => {
            const sess = userState.examSessions[exam.id];
            const answered = sess ? Object.values(sess.answers).filter(Boolean).length : 0;
            const isSubmitted = Boolean(sess?.submitted);
            const inProgress = Boolean(sess && !sess.submitted && answered > 0);

            return (
              <div
                key={exam.id}
                className="card-surface rounded-2xl p-5 flex flex-col justify-between gap-4 hover:border-emerald-500/60 transition"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <span
                      className="px-2.5 py-1 rounded-lg text-xs font-bold"
                      style={{ backgroundColor: 'var(--accent-soft)', color: 'var(--accent)' }}
                    >
                      {exam.badge}
                    </span>
                    <span className="text-xs text-mute font-mono">
                      165题 · 100分 · 180分钟
                    </span>
                  </div>

                  <div>
                    <h3 className="font-bold text-base text-main leading-snug">{exam.title}</h3>
                    <p className="text-xs text-emerald-700 dark:text-emerald-400 font-medium mt-1">
                      {exam.subtitle}
                    </p>
                  </div>

                  <p className="text-xs text-sub leading-relaxed">{exam.focus}</p>

                  {isSubmitted && sess && (
                    <div className="rounded-xl p-3 bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-between">
                      <span className="text-xs font-medium text-emerald-700 dark:text-emerald-300 flex items-center gap-1.5">
                        <Award className="w-4 h-4" />
                        已完成交卷
                      </span>
                      <span className="font-mono font-bold text-lg text-emerald-700 dark:text-emerald-300">
                        {sess.score ?? 0} <span className="text-xs font-normal">/ 100分</span>
                      </span>
                    </div>
                  )}

                  {inProgress && sess && (
                    <div className="rounded-xl p-3 bg-amber-500/10 border border-amber-500/30 flex items-center justify-between text-xs text-amber-700 dark:text-amber-300">
                      <span>已作答 {answered} / 165 题</span>
                      <span className="font-mono">剩余 {formatTimer(sess.remainingSeconds)}</span>
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-2 pt-2 border-t border-line">
                  {isSubmitted ? (
                    <>
                      <button
                        onClick={() => startOrResumeExam(exam, false)}
                        className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition cursor-pointer"
                      >
                        查看成绩报告 & 解析
                      </button>
                      <button
                        onClick={() => startOrResumeExam(exam, true)}
                        className="px-3 py-2.5 rounded-xl border border-line text-xs font-medium text-sub hover:text-main transition cursor-pointer"
                        title="重新作答本套预测卷"
                      >
                        <RotateCcw className="w-4 h-4" />
                      </button>
                    </>
                  ) : inProgress ? (
                    <>
                      <button
                        onClick={() => startOrResumeExam(exam, false)}
                        className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition inline-flex items-center justify-center gap-1.5 cursor-pointer"
                      >
                        <Play className="w-3.5 h-3.5" />
                        继续机考
                      </button>
                      <button
                        onClick={() => startOrResumeExam(exam, true)}
                        className="px-3 py-2.5 rounded-xl border border-line text-xs font-medium text-sub hover:text-main transition cursor-pointer"
                        title="重置重新开始"
                      >
                        <RotateCcw className="w-4 h-4" />
                      </button>
                    </>
                  ) : (
                    <button
                      onClick={() => startOrResumeExam(exam, false)}
                      className="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 transition inline-flex items-center justify-center gap-1.5 cursor-pointer"
                    >
                      <Play className="w-3.5 h-3.5" />
                      开始全真模拟机考
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  // ==================== SUBMITTED GRADE REPORT & REVIEW ====================
  if (session.submitted) {
    const report = gradePredictionExam(activeExam, session.answers);
    const reviewQuestions = reviewOnlyWrong
      ? activeExam.questions.filter((q) => report.wrongQuestionIds.includes(q.id))
      : activeExam.questions;

    const alreadyImported = new Set(session.importedWrongIds ?? []);
    const remainingWrongs = activeExam.questions.filter(
      (q) => report.wrongQuestionIds.includes(q.id) && !alreadyImported.has(q.id)
    );

    const handleImportAllWrong = () => {
      if (remainingWrongs.length === 0) {
        setImportedBanner('本卷所有错题/未答题均已同步至错题本，无需重复导入。');
        return;
      }
      const added = onImportWrongsToBook(remainingWrongs, session.answers);
      onUpdateSession(activeExam.id, (prev) =>
        prev
          ? {
              ...prev,
              importedWrongIds: Array.from(
                new Set([...(prev.importedWrongIds ?? []), ...remainingWrongs.map((q) => q.id)])
              ),
            }
          : prev
      );
      setImportedBanner(`已将本卷剩余 ${added} 道错题/未答题同步至错题本！`);
    };

    return (
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <button
            onClick={() => setActiveExamId(null)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl card-surface text-xs font-semibold text-main hover:border-emerald-500/50 transition cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" />
            返回 3 套预测卷列表
          </button>

          <div className="flex items-center gap-2">
            <button
              onClick={handleImportAllWrong}
              disabled={remainingWrongs.length === 0}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700 disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer"
            >
              <BookMarked className="w-3.5 h-3.5" />
              {remainingWrongs.length === 0
                ? '本卷错题已全部入本'
                : alreadyImported.size > 0
                  ? `将其余 ${remainingWrongs.length} 道未答题加入错题本`
                  : `一键将 ${remainingWrongs.length} 道错题加入错题本`}
            </button>
            <button
              onClick={() => startOrResumeExam(activeExam, true)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-line text-xs font-medium text-sub hover:text-main cursor-pointer"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              重考本卷
            </button>
          </div>
        </div>

        {importedBanner && (
          <div className="rounded-xl px-4 py-3 bg-emerald-500/15 border border-emerald-500/40 text-emerald-700 dark:text-emerald-300 text-sm font-medium flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4" />
            {importedBanner}
          </div>
        )}

        {/* Score Summary Dashboard */}
        <div className="card-surface rounded-2xl p-6 space-y-5">
          <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-5 border-b border-line">
            <div>
              <span className="text-xs font-semibold text-emerald-600">{activeExam.title}</span>
              <h2 className="text-xl font-bold text-main mt-1">全真机考成绩诊断报告</h2>
              <p className="text-xs text-mute mt-1">
                作答 {report.answeredCount} / {report.totalQuestions} 题 · 答对 {report.correctCount} 题 · 答错/未答 {report.wrongCount} 题
              </p>
            </div>
            <div className="flex items-center gap-4">
              <div className="text-center px-5 py-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/30">
                <div className="text-3xl font-extrabold font-mono text-emerald-600 dark:text-emerald-400">
                  {report.totalScore}
                </div>
                <div className="text-xs text-mute">总分 / 100</div>
              </div>
              <div className="space-y-1 text-xs">
                <div className="text-sub">
                  公共知识（20%）：<strong className="font-mono text-main">{report.publicScore} / {report.publicMax}</strong>
                </div>
                <div className="text-sub">
                  专业知识（80%）：<strong className="font-mono text-main">{report.proScore} / {report.proMax}</strong>
                </div>
                <div className="text-emerald-600 font-medium">
                  {report.totalScore >= 75
                    ? '🔥 非常有竞争力（高分梯队）'
                    : report.totalScore >= 60
                      ? '✅ 稳健过线水平，冲刺多选可破75+'
                      : '⚡ 重点复盘下方失分科目与多选题'}
                </div>
              </div>
            </div>
          </div>

          {/* Section Breakdown */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div>
              <h3 className="text-xs font-bold text-main uppercase tracking-wider mb-2.5">按题型得分明细</h3>
              <div className="space-y-2">
                {report.sections.map((s) => {
                  const pct = s.maxPoints > 0 ? Math.round((s.earnedPoints / s.maxPoints) * 100) : 0;
                  return (
                    <div key={s.key} className="rounded-xl p-3 subtle-surface space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-semibold text-main">{s.label}</span>
                        <span className="font-mono text-sub">
                          对 {s.correct}/{s.total} 题 · <strong className="text-main">{s.earnedPoints}/{s.maxPoints}分</strong> ({pct}%)
                        </span>
                      </div>
                      <div className="h-1.5 rounded-full card-surface overflow-hidden">
                        <div
                          className="h-full rounded-full bg-emerald-500 transition-all"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div>
              <h3 className="text-xs font-bold text-main uppercase tracking-wider mb-2.5">按科目得分明细（薄弱项一眼定位）</h3>
              <div className="space-y-2">
                {report.bySubject
                  .slice()
                  .sort((a, b) => a.earnedPoints / (a.maxPoints || 1) - b.earnedPoints / (b.maxPoints || 1))
                  .map((sub) => {
                    const pct = sub.maxPoints > 0 ? Math.round((sub.earnedPoints / sub.maxPoints) * 100) : 0;
                    return (
                      <div key={sub.subject} className="rounded-xl p-3 subtle-surface space-y-1.5">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-semibold text-main">{SUBJECT_LABEL[sub.subject]}</span>
                          <span className="font-mono text-sub">
                            对 {sub.correct}/{sub.total} · <strong className={pct < 60 ? 'text-rose-600' : 'text-main'}>{pct}%</strong>
                          </span>
                        </div>
                        <div className="h-1.5 rounded-full card-surface overflow-hidden">
                          <div
                            className={`h-full rounded-full ${pct < 60 ? 'bg-rose-500' : 'bg-emerald-500'}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
              </div>
            </div>
          </div>
        </div>

        {/* Review Filter Toggle */}
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-main text-sm">
            逐题复盘解析（当前显示 {reviewQuestions.length} 题）
          </h3>
          <div className="inline-flex rounded-xl p-1 card-surface text-xs">
            <button
              onClick={() => setReviewOnlyWrong(true)}
              className={`px-3 py-1.5 rounded-lg font-medium transition cursor-pointer ${
                reviewOnlyWrong ? 'bg-rose-600 text-white' : 'text-sub'
              }`}
            >
              仅看错题/未答 ({report.wrongCount})
            </button>
            <button
              onClick={() => setReviewOnlyWrong(false)}
              className={`px-3 py-1.5 rounded-lg font-medium transition cursor-pointer ${
                !reviewOnlyWrong ? 'bg-emerald-600 text-white' : 'text-sub'
              }`}
            >
              查看全部 165 题
            </button>
          </div>
        </div>

        <div className="space-y-4">
          {reviewQuestions.slice(0, 60).map((q) => (
            <QuestionCard
              key={q.id}
              question={q}
              indexLabel={`第 ${q.num} 题`}
              pointsLabel={`${q.points}分`}
              mode="review"
              userAnswer={session.answers[q.id] ?? ''}
              isBookmarked={Boolean(userState.bookmarks[q.id])}
              wrongItem={userState.wrongBook[q.id]}
              note={userState.notes[q.id] ?? userState.wrongBook[q.id]?.note ?? ''}
              onToggleBookmark={() => onToggleBookmark(q)}
              onUpdateNote={(note) => onUpdateNote(q.id, note)}
            />
          ))}
          {reviewQuestions.length > 60 && (
            <ReviewPaginator
              questions={reviewQuestions.slice(60)}
              session={session}
              userState={userState}
              onToggleBookmark={onToggleBookmark}
              onUpdateNote={onUpdateNote}
            />
          )}
        </div>
      </div>
    );
  }

  // ==================== ACTIVE CBT EXAM RUNNER ====================
  const curQ = activeExam.questions[currentIdx];
  const answeredCount = Object.values(session.answers).filter(Boolean).length;

  const handleSelectExamAnswer = (ans: string) => {
    onUpdateSession(activeExam.id, (prev) =>
      prev
        ? {
            ...prev,
            answers: {
              ...prev.answers,
              [curQ.id]: ans,
            },
          }
        : prev
    );
  };

  const handleToggleFlag = () => {
    onUpdateSession(activeExam.id, (prev) => {
      if (!prev) return prev;
      const exists = prev.flagged.includes(curQ.id);
      return {
        ...prev,
        flagged: exists ? prev.flagged.filter((id) => id !== curQ.id) : [...prev.flagged, curQ.id],
      };
    });
  };

  const handleSubmitExam = () => {
    const grade = gradePredictionExam(activeExam, session.answers);
    const already = new Set(session.importedWrongIds ?? []);
    const answeredWrongs = activeExam.questions.filter(
      (q) => Boolean(session.answers[q.id]) && grade.wrongQuestionIds.includes(q.id) && !already.has(q.id)
    );
    if (answeredWrongs.length > 0) {
      onImportWrongsToBook(answeredWrongs, session.answers);
    }
    const importedIds = Array.from(new Set([...already, ...answeredWrongs.map((q) => q.id)]));
    onUpdateSession(activeExam.id, (prev) =>
      prev
        ? {
            ...prev,
            submitted: true,
            submittedAt: Date.now(),
            score: grade.totalScore,
            importedWrongIds: importedIds,
          }
        : prev
    );
    setConfirmSubmitOpen(false);
  };

  const jumpToSection = (sec: ExamSectionKey) => {
    const idx = activeExam.questions.findIndex((q) => q.section === sec);
    if (idx >= 0) setCurrentIdx(idx);
  };

  return (
    <div className="space-y-4">
      {/* Sticky CBT Header — offset below main sticky navbar so it never slides underneath */}
      <div className="card-surface rounded-2xl p-3.5 sm:p-4 sticky top-14 sm:top-16 z-20 shadow-xs space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <button
              onClick={() => setActiveExamId(null)}
              className="p-1.5 rounded-lg border border-line text-sub hover:text-main cursor-pointer"
              title="保存进度并返回列表"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <div>
              <div className="font-bold text-sm text-main">{activeExam.title}</div>
              <div className="text-[11px] text-mute">
                已答 <strong className="text-emerald-600 font-mono">{answeredCount}</strong> / 165 · 已标记 {session.flagged.length} 题
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl font-mono text-sm font-bold border ${
                session.remainingSeconds < 900
                  ? 'bg-rose-500/15 border-rose-500/40 text-rose-600'
                  : 'subtle-surface border-line text-main'
              }`}
            >
              <Clock className="w-4 h-4 text-emerald-600" />
              {formatTimer(session.remainingSeconds)}
            </div>
            <button
              onClick={() => setPaused((v) => !v)}
              className="p-2 rounded-xl border border-line text-sub hover:text-main cursor-pointer"
              title={paused ? '继续计时' : '暂停计时'}
            >
              {paused ? <Play className="w-4 h-4" /> : <Pause className="w-4 h-4" />}
            </button>
            <button
              onClick={() => setConfirmSubmitOpen(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 transition cursor-pointer"
            >
              <Send className="w-3.5 h-3.5" />
              交卷评分
            </button>
          </div>
        </div>

        {/* Section Jump Tabs */}
        <div className="flex flex-wrap gap-1.5 pt-2 border-t border-line">
          {SECTION_TABS.map((tab) => {
            const active = curQ.section === tab.key;
            return (
              <button
                key={tab.key}
                onClick={() => jumpToSection(tab.key)}
                className={`px-2.5 py-1 rounded-lg text-xs font-medium transition cursor-pointer ${
                  active
                    ? 'bg-emerald-600 text-white'
                    : 'subtle-surface text-sub hover:text-main'
                }`}
              >
                {tab.label} <span className="opacity-75">({tab.range} · {tab.pts})</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Question + CBT Palette */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <div className="lg:col-span-8 space-y-4">
          <QuestionCard
            question={curQ}
            indexLabel={`第 ${curQ.num} 题 / 165`}
            pointsLabel={`${curQ.points}分`}
            mode="exam"
            userAnswer={session.answers[curQ.id] ?? ''}
            isFlagged={session.flagged.includes(curQ.id)}
            isBookmarked={Boolean(userState.bookmarks[curQ.id])}
            onSelectAnswer={handleSelectExamAnswer}
            onToggleFlag={handleToggleFlag}
            onToggleBookmark={() => onToggleBookmark(curQ)}
            onPrev={() => setCurrentIdx((i) => Math.max(0, i - 1))}
            onNext={() => setCurrentIdx((i) => Math.min(activeExam.questions.length - 1, i + 1))}
            enableKeyboard={!confirmSubmitOpen}
          />

          <div className="card-surface rounded-2xl px-4 py-3 flex items-center justify-between">
            <button
              onClick={() => setCurrentIdx((i) => Math.max(0, i - 1))}
              disabled={currentIdx === 0}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-line text-sm font-medium text-main disabled:opacity-35 cursor-pointer"
            >
              <ChevronLeft className="w-4 h-4" />
              上一题
            </button>
            <span className="text-xs text-mute">
              {curQ.type === 'multi' ? '多选题点击即自动保存选项' : '选择后自动保存，交卷统一出分'}
            </span>
            <button
              onClick={() => setCurrentIdx((i) => Math.min(activeExam.questions.length - 1, i + 1))}
              disabled={currentIdx >= activeExam.questions.length - 1}
              className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 disabled:opacity-35 cursor-pointer"
            >
              下一题
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Right Full 165-Question CBT Answer Sheet */}
        <div className="lg:col-span-4 card-surface rounded-2xl p-4 space-y-3 lg:sticky lg:top-48">
          <div className="flex items-center justify-between text-xs font-bold text-main">
            <span>全卷答题卡（165题）</span>
            <span className="font-mono text-mute">未答 {165 - answeredCount}</span>
          </div>
          <div className="max-h-[440px] overflow-y-auto space-y-3 pr-1">
            {SECTION_TABS.map((sec) => {
              const secQs = activeExam.questions.filter((q) => q.section === sec.key);
              return (
                <div key={sec.key}>
                  <div className="text-[11px] font-semibold text-mute mb-1.5">
                    {sec.label}（{sec.pts}）
                  </div>
                  <div className="grid grid-cols-6 sm:grid-cols-10 lg:grid-cols-6 gap-1">
                    {secQs.map((q) => {
                      const idx = q.num - 1;
                      const done = Boolean(session.answers[q.id]);
                      const flagged = session.flagged.includes(q.id);
                      const isCur = idx === currentIdx;
                      let cls = 'subtle-surface text-sub border-transparent';
                      if (flagged) cls = 'bg-amber-400/35 text-amber-900 dark:text-amber-200 border-amber-500/70 font-semibold';
                      else if (done) cls = 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-300 border-emerald-500/40';
                      if (isCur) cls += ' ring-2 ring-emerald-500 font-bold';
                      return (
                        <button
                          key={q.id}
                          onClick={() => setCurrentIdx(idx)}
                          className={`h-7 rounded text-[11px] font-mono border transition cursor-pointer ${cls}`}
                        >
                          {q.num}
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>
          <div className="flex items-center gap-3 text-[11px] text-mute pt-2 border-t border-line">
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-xs bg-emerald-500/35" /> 已答
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-xs bg-amber-400/50 border border-amber-500/70" /> 已标记
            </span>
            <span className="inline-flex items-center gap-1">
              <span className="w-2.5 h-2.5 rounded-xs subtle-surface border border-line" /> 未答
            </span>
          </div>
        </div>
      </div>

      {/* Submit Confirmation Modal */}
      {confirmSubmitOpen && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="card-surface rounded-2xl max-w-md w-full p-6 space-y-4 shadow-xl">
            <div className="flex items-start gap-3">
              <AlertTriangle className="w-6 h-6 text-amber-500 shrink-0 mt-0.5" />
              <div className="space-y-1">
                <h3 className="font-bold text-base text-main">确认提交本套预测卷？</h3>
                <p className="text-sm text-sub">
                  你已完成 <strong className="text-main font-mono">{answeredCount} / 165</strong> 题
                  {answeredCount < 165 && `（还有 ${165 - answeredCount} 题未作答）`}。
                  提交后立即按国网标准规则评分，已做错的题将自动同步到错题本。
                </p>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setConfirmSubmitOpen(false)}
                className="px-4 py-2 rounded-xl border border-line text-sm font-medium text-sub hover:text-main cursor-pointer"
              >
                继续检查
              </button>
              <button
                onClick={handleSubmitExam}
                className="px-5 py-2 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 cursor-pointer"
              >
                确认交卷评分
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function ReviewPaginator({
  questions,
  session,
  userState,
  onToggleBookmark,
  onUpdateNote,
}: {
  questions: PredictionExam['questions'];
  session: ExamSessionState;
  userState: UserState;
  onToggleBookmark: (q: Question) => void;
  onUpdateNote: (qid: string, note: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  if (!expanded) {
    return (
      <div className="text-center py-4">
        <button
          onClick={() => setExpanded(true)}
          className="px-5 py-2.5 rounded-xl card-surface text-sm font-semibold text-emerald-600 hover:border-emerald-500 transition cursor-pointer"
        >
          展开剩余 {questions.length} 道题目解析
        </button>
      </div>
    );
  }
  return (
    <>
      {questions.map((q) => (
        <QuestionCard
          key={q.id}
          question={q}
          indexLabel={`第 ${q.num} 题`}
          pointsLabel={`${q.points}分`}
          mode="review"
          userAnswer={session.answers[q.id] ?? ''}
          isBookmarked={Boolean(userState.bookmarks[q.id])}
          wrongItem={userState.wrongBook[q.id]}
          note={userState.notes[q.id] ?? userState.wrongBook[q.id]?.note ?? ''}
          onToggleBookmark={() => onToggleBookmark(q)}
          onUpdateNote={(note) => onUpdateNote(q.id, note)}
        />
      ))}
    </>
  );
}
