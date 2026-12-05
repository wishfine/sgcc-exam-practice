import { useEffect, useMemo, useState } from 'react';
import {
  Bookmark,
  CheckCircle2,
  XCircle,
  Flag,
  BookOpen,
  AlertCircle,
  Eye,
  StickyNote,
  Check,
  Sparkles,
} from 'lucide-react';
import type { Question, WrongItem } from '../types';
import { QUESTION_TYPE_LABEL, SUBJECT_LABEL } from '../utils/dataLoader';
import { isAnswerCorrect, normalizeUserAnswer } from '../utils/scoring';

export type CardMode = 'practice' | 'recite' | 'exam' | 'review';

interface QuestionCardProps {
  question: Question;
  indexLabel?: string;
  pointsLabel?: string;
  mode: CardMode;
  userAnswer?: string;
  isBookmarked?: boolean;
  isFlagged?: boolean;
  wrongItem?: WrongItem;
  note?: string;
  onSelectAnswer?: (answer: string) => void;
  onToggleBookmark?: () => void;
  onToggleFlag?: () => void;
  onManualAddWrong?: () => void;
  onMarkMastered?: () => void;
  onUpdateNote?: (note: string) => void;
  onNext?: () => void;
  onPrev?: () => void;
  enableKeyboard?: boolean;
}

export function QuestionCard({
  question,
  indexLabel,
  pointsLabel,
  mode,
  userAnswer = '',
  isBookmarked = false,
  isFlagged = false,
  wrongItem,
  note,
  onSelectAnswer,
  onToggleBookmark,
  onToggleFlag,
  onManualAddWrong,
  onMarkMastered,
  onUpdateNote,
  onNext,
  onPrev,
  enableKeyboard = false,
}: QuestionCardProps) {
  const resolvedNote = note ?? wrongItem?.note ?? '';
  const [multiDraft, setMultiDraft] = useState<string[]>([]);
  const [blankRevealed, setBlankRevealed] = useState(false);
  const [noteOpen, setNoteOpen] = useState(Boolean(resolvedNote));
  const [noteDraft, setNoteDraft] = useState(resolvedNote);

  // Reset local interaction draft when switching to a different question
  useEffect(() => {
    if (question.type === 'multi') {
      const init = userAnswer ? userAnswer.split('').filter((c) => /[A-F]/.test(c)) : [];
      setMultiDraft(init);
    } else {
      setMultiDraft([]);
    }
    setBlankRevealed(false);
    setNoteDraft(resolvedNote);
    setNoteOpen(Boolean(resolvedNote));
  }, [question.id, userAnswer, question.type, resolvedNote]);

  const hasAnswered = Boolean(userAnswer && userAnswer.trim().length > 0);
  const showSolution =
    mode === 'recite' ||
    mode === 'review' ||
    (mode === 'practice' && hasAnswered) ||
    (mode === 'practice' && question.type === 'blank' && blankRevealed);

  const normalizedExpected = useMemo(
    () => normalizeUserAnswer(question.answer, question.type),
    [question.answer, question.type]
  );
  const normalizedUser = useMemo(
    () => normalizeUserAnswer(userAnswer, question.type),
    [userAnswer, question.type]
  );
  const correct = hasAnswered && Boolean(question.answer) && isAnswerCorrect(question, userAnswer);

  const handleOptionClick = (optKey: string) => {
    if (mode === 'recite' || mode === 'review') return;
    if (mode === 'practice' && hasAnswered) return;

    if (question.type === 'multi') {
      const next = multiDraft.includes(optKey)
        ? multiDraft.filter((k) => k !== optKey)
        : [...multiDraft, optKey].sort();
      setMultiDraft(next);
      if (mode === 'exam') {
        onSelectAnswer?.(next.join(''));
      }
      return;
    }

    onSelectAnswer?.(optKey);
  };

  const handleConfirmMulti = () => {
    if (multiDraft.length === 0) return;
    onSelectAnswer?.([...multiDraft].sort().join(''));
  };

  // Keyboard shortcuts for high-speed pure practice
  useEffect(() => {
    if (!enableKeyboard) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;

      if (e.key === 'ArrowRight') {
        e.preventDefault();
        onNext?.();
        return;
      }
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        onPrev?.();
        return;
      }
      if (e.key.toLowerCase() === 'f') {
        e.preventDefault();
        onToggleBookmark?.();
        return;
      }
      if (e.key === 'Enter') {
        if (question.type === 'multi' && mode === 'practice' && !hasAnswered && multiDraft.length > 0) {
          e.preventDefault();
          handleConfirmMulti();
        } else if (hasAnswered || mode === 'recite' || mode === 'review') {
          e.preventDefault();
          onNext?.();
        }
        return;
      }
      if (e.key === ' ' && question.type === 'blank' && mode === 'practice' && !hasAnswered) {
        e.preventDefault();
        setBlankRevealed((v) => !v);
        return;
      }

      if ((mode === 'exam' || (mode === 'practice' && !hasAnswered)) && question.options.length > 0) {
        const keyMap: Record<string, number> = {
          '1': 0, '2': 1, '3': 2, '4': 3, '5': 4, '6': 5,
          a: 0, b: 1, c: 2, d: 3, e: 4, f: 5,
        };
        const idx = keyMap[e.key.toLowerCase()];
        if (idx !== undefined && question.options[idx]) {
          e.preventDefault();
          handleOptionClick(question.options[idx].key);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [enableKeyboard, question, mode, hasAnswered, multiDraft, onNext, onPrev, onToggleBookmark]);

  const activeSelection = question.type === 'multi' && (mode === 'exam' || !hasAnswered)
    ? multiDraft
    : normalizedUser
      ? question.type === 'multi'
        ? normalizedUser.split('')
        : [normalizedUser]
      : [];

  return (
    <div className="card-surface rounded-2xl p-5 sm:p-7 shadow-xs transition-all">
      {/* Header Metadata Row */}
      <div className="flex flex-wrap items-center justify-between gap-2 pb-4 mb-4 border-b border-line">
        <div className="flex flex-wrap items-center gap-2">
          {indexLabel && (
            <span className="font-mono text-sm font-bold text-main mr-1">{indexLabel}</span>
          )}
          <span
            className="px-2.5 py-0.5 rounded-md text-xs font-semibold"
            style={{ backgroundColor: 'var(--accent-soft)', color: 'var(--accent)' }}
          >
            {QUESTION_TYPE_LABEL[question.type] ?? question.type}
          </span>
          <span className="px-2.5 py-0.5 rounded-md text-xs font-medium subtle-surface text-sub">
            {SUBJECT_LABEL[question.subject] ?? question.subject}
          </span>
          {pointsLabel && (
            <span className="px-2 py-0.5 rounded-md text-xs font-semibold bg-amber-500/15 text-amber-700 dark:text-amber-300">
              {pointsLabel}
            </span>
          )}
          {question.tag && (
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium bg-sky-500/15 text-sky-700 dark:text-sky-300">
              <Sparkles className="w-3 h-3" />
              {question.tag}
            </span>
          )}
          {wrongItem && !wrongItem.mastered && (
            <span className="px-2 py-0.5 rounded-md text-xs font-medium bg-rose-500/15 text-rose-600 dark:text-rose-300">
              错{wrongItem.wrongCount}次
            </span>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          {onToggleFlag && (
            <button
              onClick={onToggleFlag}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border transition cursor-pointer ${
                isFlagged
                  ? 'bg-amber-500/15 border-amber-500/40 text-amber-700 dark:text-amber-300'
                  : 'border-line text-mute hover:text-main'
              }`}
              title="标记此题以便交卷前复查"
            >
              <Flag className="w-3.5 h-3.5" />
              {isFlagged ? '已标记' : '标记'}
            </button>
          )}
          {onToggleBookmark && (
            <button
              onClick={onToggleBookmark}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border transition cursor-pointer ${
                isBookmarked
                  ? 'bg-amber-500/15 border-amber-500/40 text-amber-700 dark:text-amber-300'
                  : 'border-line text-mute hover:text-main'
              }`}
              title="收藏题目 (快捷键 F)"
            >
              <Bookmark className={`w-3.5 h-3.5 ${isBookmarked ? 'fill-current' : ''}`} />
              {isBookmarked ? '已收藏' : '收藏'}
            </button>
          )}
          {onManualAddWrong && (!wrongItem || wrongItem.mastered) && mode !== 'exam' && (
            <button
              onClick={onManualAddWrong}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium border border-line text-mute hover:text-rose-600 hover:border-rose-300 transition cursor-pointer"
              title="手动加入错题本"
            >
              <AlertCircle className="w-3.5 h-3.5" />
              记入错题
            </button>
          )}
          {onMarkMastered && wrongItem && !wrongItem.mastered && mode !== 'exam' && (
            <button
              onClick={onMarkMastered}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-medium bg-emerald-600 text-white hover:bg-emerald-700 transition cursor-pointer"
              title="标记为已掌握（斩题）"
            >
              <Check className="w-3.5 h-3.5" />
              斩题
            </button>
          )}
        </div>
      </div>

      {/* Data Analysis Structured Passage & Table */}
      {question.passage && (
        <div className="mb-5 rounded-xl p-4 subtle-surface border border-line text-sm">
          <div className="flex items-center gap-1.5 font-semibold text-main mb-2">
            <BookOpen className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>{question.passage.title}</span>
          </div>
          <p className="text-sub leading-relaxed mb-3">{question.passage.content}</p>
          {question.passage.table && (
            <div className="overflow-x-auto rounded-lg border border-line">
              <table className="w-full text-xs sm:text-sm border-collapse">
                <thead>
                  <tr className="bg-emerald-600/10 text-main">
                    {question.passage.table.headers.map((h, i) => (
                      <th key={i} className="px-3 py-2 text-left font-semibold border-b border-line whitespace-nowrap">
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
                          className={`px-3 py-1.5 whitespace-nowrap ${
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

      {/* Question Stem */}
      <div className="text-base sm:text-[17px] leading-relaxed font-medium text-main whitespace-pre-line mb-5">
        {question.stem}
      </div>

      {/* Options (Single / Multi / Judge) */}
      {question.type !== 'blank' && question.options.length > 0 && (
        <div className="space-y-2.5">
          {question.options.map((opt) => {
            const isSelected = activeSelection.includes(opt.key);
            const isCorrectOpt =
              question.type === 'multi'
                ? normalizedExpected.includes(opt.key)
                : normalizedExpected === opt.key;

            let borderClass = 'border-line hover:border-emerald-500/60';
            let bgStyle = '';
            let badgeClass = 'subtle-surface text-sub';

            if (showSolution && question.answer) {
              if (isCorrectOpt) {
                borderClass = 'border-emerald-500 ring-1 ring-emerald-500/30';
                bgStyle = 'bg-emerald-500/10';
                badgeClass = 'bg-emerald-600 text-white';
              } else if (isSelected && !isCorrectOpt) {
                borderClass = 'border-rose-500 ring-1 ring-rose-500/30';
                bgStyle = 'bg-rose-500/10';
                badgeClass = 'bg-rose-600 text-white';
              }
            } else if (isSelected) {
              borderClass = 'border-emerald-600 ring-1 ring-emerald-500/30';
              bgStyle = 'bg-emerald-500/10';
              badgeClass = 'bg-emerald-600 text-white';
            }

            return (
              <button
                key={opt.key}
                type="button"
                onClick={() => handleOptionClick(opt.key)}
                disabled={mode === 'recite' || mode === 'review' || (mode === 'practice' && hasAnswered)}
                className={`w-full text-left flex items-start gap-3 px-4 py-3.5 rounded-xl border transition-all ${borderClass} ${bgStyle} ${
                  mode === 'recite' || mode === 'review' || (mode === 'practice' && hasAnswered)
                    ? 'cursor-default'
                    : 'cursor-pointer active:scale-[0.995]'
                }`}
              >
                <span
                  className={`w-7 h-7 rounded-lg flex items-center justify-center text-xs font-bold shrink-0 mt-0.5 transition ${badgeClass}`}
                >
                  {opt.key}
                </span>
                <span className="flex-1 text-sm sm:text-[15px] leading-relaxed text-main">
                  {opt.text}
                </span>
                {showSolution && question.answer && isCorrectOpt && (
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
                )}
                {showSolution && question.answer && isSelected && !isCorrectOpt && (
                  <XCircle className="w-5 h-5 text-rose-500 shrink-0 mt-0.5" />
                )}
              </button>
            );
          })}

          {/* Multi-choice Confirm Button in Practice Mode */}
          {question.type === 'multi' && mode === 'practice' && !hasAnswered && (
            <div className="pt-2 flex items-center justify-between">
              <span className="text-xs text-mute">
                多选题（多选、少选、错选均不得分）· 已选：{multiDraft.length ? multiDraft.join('') : '无'}
              </span>
              <button
                type="button"
                onClick={handleConfirmMulti}
                disabled={multiDraft.length === 0}
                className="px-5 py-2 rounded-xl text-sm font-semibold bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-40 disabled:cursor-not-allowed transition cursor-pointer"
              >
                确认提交 (Enter)
              </button>
            </div>
          )}
        </div>
      )}

      {/* Blank Flashcard Self-Test */}
      {question.type === 'blank' && mode === 'practice' && !hasAnswered && (
        <div className="pt-2">
          {!blankRevealed ? (
            <button
              type="button"
              onClick={() => setBlankRevealed(true)}
              className="w-full py-3 rounded-xl border border-dashed border-emerald-500/50 text-emerald-700 dark:text-emerald-300 font-medium text-sm hover:bg-emerald-500/10 transition flex items-center justify-center gap-2 cursor-pointer"
            >
              <Eye className="w-4 h-4" />
              点击或按空格键查看速记答案
            </button>
          ) : (
            <div className="flex flex-wrap items-center gap-3 pt-2">
              <button
                type="button"
                onClick={() => onSelectAnswer?.(question.answer || '__REMEMBERED__')}
                className="flex-1 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition cursor-pointer"
              >
                ✓ 我记住了（算答对）
              </button>
              <button
                type="button"
                onClick={() => onSelectAnswer?.('__FORGOT__')}
                className="flex-1 py-2.5 rounded-xl bg-rose-600 text-white text-sm font-semibold hover:bg-rose-700 transition cursor-pointer"
              >
                ✗ 没记住（自动加入错题本）
              </button>
            </div>
          )}
        </div>
      )}

      {/* Solution & Explanation Box */}
      {showSolution && (
        <div className="mt-5 rounded-xl p-4 subtle-surface border border-line space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold">
              {mode === 'recite' ? (
                <span className="text-emerald-600 dark:text-emerald-400">
                  参考答案：{question.answer || '原卷无标准答案（自测巩固）'}
                </span>
              ) : !question.answer ? (
                <span className="text-amber-600 dark:text-amber-400">
                  已记录你的选择：{normalizedUser}（原资料未附标准答案）
                </span>
              ) : correct ? (
                <span className="inline-flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400">
                  <CheckCircle2 className="w-4 h-4" />
                  回答正确！标准答案：{question.answer}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-rose-600 dark:text-rose-400">
                  <XCircle className="w-4 h-4" />
                  {hasAnswered
                    ? `回答错误（你的选择：${userAnswer === '__FORGOT__' ? '未记住' : normalizedUser}），标准答案：${question.answer}`
                    : `未作答，标准答案：${question.answer}`}
                </span>
              )}
            </div>

            {onUpdateNote && (
              <button
                type="button"
                onClick={() => setNoteOpen((v) => !v)}
                className="inline-flex items-center gap-1 text-xs text-mute hover:text-main cursor-pointer"
              >
                <StickyNote className="w-3.5 h-3.5" />
                {noteOpen ? '收起笔记' : '记笔记'}
              </button>
            )}
          </div>

          {question.explanation && (
            <div className="text-sm leading-relaxed text-sub pt-1 border-t border-line">
              <span className="font-semibold text-main mr-1.5">解析：</span>
              {question.explanation.replace(/^[，,。.、\s]*(?:【解析】|答案解析|解析)\s*[：:]?\s*/, '')}
            </div>
          )}

          {question.sourceNames && question.sourceNames.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1 text-[11px] text-mute">
              <span>出处：</span>
              {question.sourceNames.slice(0, 3).map((sn, i) => (
                <span key={i} className="px-2 py-0.5 rounded card-surface truncate max-w-[260px]">
                  {sn}
                </span>
              ))}
              {question.sourceNames.length > 3 && (
                <span>等 {question.sourceNames.length} 份资料</span>
              )}
            </div>
          )}

          {noteOpen && onUpdateNote && (
            <div className="pt-2 border-t border-line space-y-1.5">
              <textarea
                rows={2}
                value={noteDraft}
                onChange={(e) => setNoteDraft(e.target.value)}
                onBlur={() => onUpdateNote(noteDraft)}
                placeholder="记录这道题的易错点、口诀或公式（失焦自动保存，支持所有题目）..."
                className="w-full rounded-lg p-2.5 text-xs card-surface text-main placeholder:text-mute focus:outline-none focus:border-emerald-500"
              />
            </div>
          )}
        </div>
      )}
    </div>
  );
}
