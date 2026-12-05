import { useEffect, useMemo, useState } from 'react';
import {
  Search,
  Shuffle,
  Eye,
  ChevronLeft,
  ChevronRight,
  Grid,
  X,
  RotateCcw,
  Maximize2,
  Minimize2,
  Filter,
  Loader2,
} from 'lucide-react';
import type { Manifest, Question, QuestionType, SubjectId, UserState } from '../types';
import { loadAllQuestions, loadSubjectQuestions } from '../utils/dataLoader';
import { QuestionCard } from './QuestionCard';

interface PracticeViewProps {
  manifest: Manifest;
  userState: UserState;
  initialSubject?: SubjectId | 'all';
  initialSourceId?: string;
  initialRecite?: boolean;
  onAnswer: (question: Question, userAnswer: string) => void;
  onToggleBookmark: (question: Question) => void;
  onManualAddWrong: (question: Question) => void;
  onMarkMastered: (questionId: string) => void;
  onUpdateNote: (questionId: string, note: string) => void;
  onClearRecord: (questionId: string) => void;
}

type StatusFilter = 'all' | 'unanswered' | 'wrong' | 'bookmarked';

export function PracticeView({
  manifest,
  userState,
  initialSubject = 'all',
  initialSourceId = 'all',
  initialRecite = false,
  onAnswer,
  onToggleBookmark,
  onManualAddWrong,
  onMarkMastered,
  onUpdateNote,
  onClearRecord,
}: PracticeViewProps) {
  const [subject, setSubject] = useState<SubjectId | 'all'>(initialSubject);
  const [sourceId, setSourceId] = useState<string>(initialSourceId);
  const [qType, setQType] = useState<QuestionType | 'all'>('all');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [keyword, setKeyword] = useState('');
  const [reciteMode, setReciteMode] = useState(initialRecite);
  const [shuffled, setShuffled] = useState(false);
  const [shuffleSeed, setShuffleSeed] = useState(1);
  const [focusMode, setFocusMode] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [filtersOpen, setFiltersOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 768 : true
  );

  const [pool, setPool] = useState<Question[]>([]);
  const [loading, setLoading] = useState(true);
  const [currentIndex, setCurrentIndex] = useState(0);
  // Session-local answers so user can re-attempt a question even if previously answered
  const [sessionAnswers, setSessionAnswers] = useState<Record<string, string>>({});
  // Pin questions interacted with under active status filters (e.g. 'unanswered'/'wrong'/'bookmarked')
  // so answering or mastering a question NEVER causes it to vanish before reading the explanation!
  const [pinnedIds, setPinnedIds] = useState<Record<string, true>>({});

  // Sync preset updates from Dashboard navigation
  useEffect(() => {
    setSubject(initialSubject);
    setSourceId(initialSourceId);
    setReciteMode(initialRecite);
    setPinnedIds({});
    setCurrentIndex(0);
  }, [initialSubject, initialSourceId, initialRecite]);

  // Reset pinned items whenever user changes filter criteria
  useEffect(() => {
    setPinnedIds({});
  }, [subject, sourceId, qType, statusFilter, keyword]);

  // Load questions for chosen subject (or all shards)
  useEffect(() => {
    let active = true;
    setLoading(true);
    const loader = subject === 'all' ? loadAllQuestions() : loadSubjectQuestions(subject);
    loader
      .then((qs) => {
        if (!active) return;
        setPool(qs);
        setLoading(false);
      })
      .catch(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [subject]);

  // Group sources cleanly for dropdown
  const groupedSources = useMemo(() => {
    const groups = new Map<string, typeof manifest.sources>();
    for (const src of manifest.sources) {
      const list = groups.get(src.group) ?? [];
      list.push(src);
      groups.set(src.group, list);
    }
    return Array.from(groups.entries());
  }, [manifest.sources]);

  // Apply filters + optional shuffle
  const filtered = useMemo(() => {
    const kw = keyword.trim().toLowerCase();
    let list = pool.filter((q) => {
      if (sourceId !== 'all' && !q.sources.includes(sourceId)) return false;
      if (qType !== 'all' && q.type !== qType) return false;
      const isPinned = Boolean(pinnedIds[q.id]);
      if (!isPinned) {
        if (statusFilter === 'unanswered' && userState.records[q.id]) return false;
        if (statusFilter === 'wrong') {
          const w = userState.wrongBook[q.id];
          if (!w || w.mastered) return false;
        }
        if (statusFilter === 'bookmarked' && !userState.bookmarks[q.id]) return false;
      }
      if (kw) {
        const hay = `${q.stem} ${q.options.map((o) => o.text).join(' ')} ${q.explanation}`.toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });

    if (shuffled) {
      // Deterministic Fisher-Yates shuffle keyed by shuffleSeed
      const copy = [...list];
      let s = shuffleSeed * 2654435761;
      for (let i = copy.length - 1; i > 0; i--) {
        s = (s * 1664525 + 1013904223) >>> 0;
        const j = s % (i + 1);
        [copy[i], copy[j]] = [copy[j], copy[i]];
      }
      list = copy;
    }
    return list;
  }, [pool, sourceId, qType, statusFilter, keyword, shuffled, shuffleSeed, pinnedIds, userState.records, userState.wrongBook, userState.bookmarks]);

  // Keep currentIndex within bounds when filters narrow list
  useEffect(() => {
    if (currentIndex >= filtered.length && filtered.length > 0) {
      setCurrentIndex(0);
    }
  }, [filtered.length, currentIndex]);

  const currentQuestion = filtered[currentIndex] ?? null;

  const activeUserAnswer = currentQuestion
    ? sessionAnswers[currentQuestion.id] ?? userState.records[currentQuestion.id]?.userAnswer ?? ''
    : '';

  const pinCurrent = (qid: string) => {
    if (statusFilter !== 'all') {
      setPinnedIds((prev) => (prev[qid] ? prev : { ...prev, [qid]: true }));
    }
  };

  const handleSelectAnswer = (ans: string) => {
    if (!currentQuestion) return;
    pinCurrent(currentQuestion.id);
    setSessionAnswers((prev) => ({ ...prev, [currentQuestion.id]: ans }));
    onAnswer(currentQuestion, ans);
  };

  const handleRedoCurrent = () => {
    if (!currentQuestion) return;
    setSessionAnswers((prev) => {
      const next = { ...prev };
      delete next[currentQuestion.id];
      return next;
    });
    onClearRecord(currentQuestion.id);
  };

  const handlePrev = () => setCurrentIndex((i) => Math.max(0, i - 1));
  const handleNext = () => setCurrentIndex((i) => Math.min(filtered.length - 1, i + 1));

  // Pagination window for large question palettes (e.g. 5,504 questions -> show 100 per page!)
  const PALETTE_PAGE_SIZE = 100;
  const palettePage = Math.floor(currentIndex / PALETTE_PAGE_SIZE);
  const paletteStart = palettePage * PALETTE_PAGE_SIZE;
  const paletteSlice = filtered.slice(paletteStart, paletteStart + PALETTE_PAGE_SIZE);

  return (
    <div className={`space-y-4 ${focusMode ? 'max-w-3xl mx-auto' : ''}`}>
      {/* Top Toolbar */}
      <div className="card-surface rounded-2xl p-3.5 sm:p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setReciteMode((v) => !v)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer ${
                reciteMode
                  ? 'bg-emerald-600 text-white border-emerald-600'
                  : 'border-line text-sub hover:text-main'
              }`}
            >
              <Eye className="w-3.5 h-3.5" />
              {reciteMode ? '背题模式（已开）' : '背题模式'}
            </button>

            <button
              onClick={() => {
                if (!shuffled) {
                  setShuffled(true);
                  setShuffleSeed((s) => s + 1);
                  setCurrentIndex(0);
                } else {
                  setShuffled(false);
                  setCurrentIndex(0);
                }
              }}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer ${
                shuffled
                  ? 'bg-sky-600 text-white border-sky-600'
                  : 'border-line text-sub hover:text-main'
              }`}
            >
              <Shuffle className="w-3.5 h-3.5" />
              {shuffled ? '乱序刷题中' : '随机乱序'}
            </button>

            <button
              onClick={() => setFocusMode((v) => !v)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer ${
                focusMode
                  ? 'bg-violet-600 text-white border-violet-600'
                  : 'border-line text-sub hover:text-main'
              }`}
              title="隐藏筛选栏，专注纯享刷题"
            >
              {focusMode ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
              {focusMode ? '退出专注' : '纯享专注'}
            </button>

            {!focusMode && (
              <button
                onClick={() => setFiltersOpen((v) => !v)}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl text-xs font-medium border border-line text-mute hover:text-main cursor-pointer"
              >
                <Filter className="w-3.5 h-3.5" />
                {filtersOpen ? '收起筛选' : '展开筛选'}
              </button>
            )}
          </div>

          <div className="flex items-center gap-2">
            <span className="text-xs text-mute font-mono">
              当前筛选 <strong className="text-main">{filtered.length}</strong> 题
            </span>
            <button
              onClick={() => setPaletteOpen((v) => !v)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border border-line text-sub hover:text-main cursor-pointer"
            >
              <Grid className="w-3.5 h-3.5" />
              答题卡
            </button>
          </div>
        </div>

        {/* Collapsible Filter Matrix */}
        {!focusMode && filtersOpen && (
          <div className="space-y-3 pt-2 border-t border-line">
            {/* Subject Pills */}
            <div className="flex flex-wrap gap-1.5">
              <button
                onClick={() => {
                  setSubject('all');
                  setCurrentIndex(0);
                }}
                className={`px-3 py-1 rounded-lg text-xs font-medium transition cursor-pointer ${
                  subject === 'all'
                    ? 'bg-emerald-600 text-white'
                    : 'subtle-surface text-sub hover:text-main'
                }`}
              >
                全部科目 ({manifest.totalQuestions})
              </button>
              {manifest.subjects.map((s) => (
                <button
                  key={s.id}
                  onClick={() => {
                    setSubject(s.id);
                    setSourceId('all');
                    setCurrentIndex(0);
                  }}
                  className={`px-3 py-1 rounded-lg text-xs font-medium transition cursor-pointer ${
                    subject === s.id
                      ? 'bg-emerald-600 text-white'
                      : 'subtle-surface text-sub hover:text-main'
                  }`}
                >
                  {s.short} ({s.count})
                </button>
              ))}
            </div>

            {/* Secondary Filter Row: Source Set + Type + Status + Search */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
              <select
                aria-label="按来源套卷筛选"
                value={sourceId}
                onChange={(e) => {
                  const val = e.target.value;
                  setSourceId(val);
                  if (val !== 'all' && subject !== 'all') {
                    // Always switch to 'all' if the chosen source does not belong to the currently selected subject
                    // (or spans multiple subjects) so selecting ANY source in the dropdown never yields 0 questions!
                    const chosen = manifest.sources.find((x) => x.id === val);
                    if (
                      chosen &&
                      (!chosen.subjects ||
                        !chosen.subjects.includes(subject) ||
                        chosen.subjects.length > 1)
                    ) {
                      setSubject('all');
                    }
                  }
                  setCurrentIndex(0);
                }}
                className="px-3 py-2 rounded-xl text-xs card-surface text-main focus:outline-none focus:border-emerald-500"
              >
                <option value="all">全部套卷来源（{manifest.sources.length} 份题库）</option>
                {groupedSources.map(([grp, list]) => (
                  <optgroup key={grp} label={`—— ${grp} ——`}>
                    {list.map((src) => (
                      <option key={src.id} value={src.id}>
                        {src.name}（{src.count}题）
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>

              <select
                aria-label="按题型筛选"
                value={qType}
                onChange={(e) => {
                  setQType(e.target.value as QuestionType | 'all');
                  setCurrentIndex(0);
                }}
                className="px-3 py-2 rounded-xl text-xs card-surface text-main focus:outline-none focus:border-emerald-500"
              >
                <option value="all">全部题型</option>
                <option value="single">单选题 ({manifest.typeCounts.single ?? 0})</option>
                <option value="multi">多选题 ({manifest.typeCounts.multi ?? 0})</option>
                <option value="judge">判断题 ({manifest.typeCounts.judge ?? 0})</option>
                <option value="blank">速记填空 ({manifest.typeCounts.blank ?? 0})</option>
              </select>

              <select
                aria-label="按做题状态筛选"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value as StatusFilter);
                  setCurrentIndex(0);
                }}
                className="px-3 py-2 rounded-xl text-xs card-surface text-main focus:outline-none focus:border-emerald-500"
              >
                <option value="all">全部状态</option>
                <option value="unanswered">仅看未做</option>
                <option value="wrong">仅看错题</option>
                <option value="bookmarked">仅看收藏</option>
              </select>

              <div className="relative">
                <Search className="w-3.5 h-3.5 text-mute absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={keyword}
                  onChange={(e) => {
                    setKeyword(e.target.value);
                    setCurrentIndex(0);
                  }}
                  placeholder="搜索题干 / 选项 / 解析..."
                  className="w-full pl-8 pr-7 py-2 rounded-xl text-xs card-surface text-main placeholder:text-mute focus:outline-none focus:border-emerald-500"
                />
                {keyword && (
                  <button
                    onClick={() => setKeyword('')}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-mute hover:text-main cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Main Question Stage + Optional Palette */}
      {loading ? (
        <div className="card-surface rounded-2xl p-12 flex flex-col items-center justify-center gap-3 text-mute">
          <Loader2 className="w-7 h-7 animate-spin text-emerald-600" />
          <span className="text-sm">正在加载题库...</span>
        </div>
      ) : !currentQuestion ? (
        <div className="card-surface rounded-2xl p-12 text-center space-y-3">
          <div className="text-lg font-semibold text-main">当前筛选条件下暂无题目</div>
          <p className="text-sm text-mute">尝试切换科目、套卷或清空搜索关键词</p>
          <button
            onClick={() => {
              setSubject('all');
              setSourceId('all');
              setQType('all');
              setStatusFilter('all');
              setKeyword('');
            }}
            className="px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 cursor-pointer"
          >
            重置全部筛选
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          <div className={paletteOpen ? 'lg:col-span-8 space-y-4' : 'lg:col-span-12 max-w-4xl mx-auto w-full space-y-4'}>
            <QuestionCard
              question={currentQuestion}
              indexLabel={`#${currentIndex + 1} / ${filtered.length}`}
              mode={reciteMode ? 'recite' : 'practice'}
              userAnswer={activeUserAnswer}
              isBookmarked={Boolean(userState.bookmarks[currentQuestion.id])}
              wrongItem={userState.wrongBook[currentQuestion.id]}
              note={userState.notes[currentQuestion.id] ?? userState.wrongBook[currentQuestion.id]?.note ?? ''}
              onSelectAnswer={handleSelectAnswer}
              onToggleBookmark={() => {
                pinCurrent(currentQuestion.id);
                onToggleBookmark(currentQuestion);
              }}
              onManualAddWrong={() => onManualAddWrong(currentQuestion)}
              onMarkMastered={() => {
                pinCurrent(currentQuestion.id);
                onMarkMastered(currentQuestion.id);
              }}
              onUpdateNote={(note) => onUpdateNote(currentQuestion.id, note)}
              onNext={handleNext}
              onPrev={handlePrev}
              enableKeyboard
            />

            {/* Bottom Navigation Bar */}
            <div className="card-surface rounded-2xl px-4 py-3 flex flex-wrap items-center justify-between gap-2">
              <button
                onClick={handlePrev}
                disabled={currentIndex === 0}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-sm font-medium border border-line text-main hover:border-emerald-500/50 disabled:opacity-35 disabled:cursor-not-allowed transition cursor-pointer"
              >
                <ChevronLeft className="w-4 h-4" />
                上一题
              </button>

              <div className="flex items-center gap-2 text-xs text-mute">
                {activeUserAnswer && !reciteMode && (
                  <button
                    onClick={handleRedoCurrent}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-line text-sub hover:text-main cursor-pointer"
                    title="清除本题作答记录重新做"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    重做本题
                  </button>
                )}
                <span className="hidden sm:inline">快捷键：A-D 选答案 · Enter 下一题 · ←/→ 切题 · F 收藏</span>
              </div>

              <button
                onClick={handleNext}
                disabled={currentIndex >= filtered.length - 1}
                className="inline-flex items-center gap-1.5 px-5 py-2 rounded-xl text-sm font-semibold bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-35 disabled:cursor-not-allowed transition cursor-pointer"
              >
                下一题
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Side Question Palette */}
          {paletteOpen && (
            <div className="lg:col-span-4 card-surface rounded-2xl p-4 space-y-3 lg:sticky lg:top-20">
              <div className="flex items-center justify-between">
                <span className="font-bold text-sm text-main">
                  答题卡 ({paletteStart + 1}–{Math.min(filtered.length, paletteStart + PALETTE_PAGE_SIZE)} / {filtered.length})
                </span>
                <button
                  onClick={() => setPaletteOpen(false)}
                  className="text-mute hover:text-main cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>

              {filtered.length > PALETTE_PAGE_SIZE && (
                <div className="flex items-center justify-between text-xs">
                  <button
                    disabled={palettePage === 0}
                    onClick={() => setCurrentIndex(Math.max(0, (palettePage - 1) * PALETTE_PAGE_SIZE))}
                    className="px-2 py-1 rounded border border-line disabled:opacity-40 cursor-pointer"
                  >
                    上100题
                  </button>
                  <span className="text-mute">
                    第 {palettePage + 1} / {Math.ceil(filtered.length / PALETTE_PAGE_SIZE)} 组
                  </span>
                  <button
                    disabled={(palettePage + 1) * PALETTE_PAGE_SIZE >= filtered.length}
                    onClick={() => setCurrentIndex((palettePage + 1) * PALETTE_PAGE_SIZE)}
                    className="px-2 py-1 rounded border border-line disabled:opacity-40 cursor-pointer"
                  >
                    下100题
                  </button>
                </div>
              )}

              <div className="grid grid-cols-5 sm:grid-cols-8 lg:grid-cols-5 gap-1.5 max-h-[420px] overflow-y-auto pr-1">
                {paletteSlice.map((q, offset) => {
                  const idx = paletteStart + offset;
                  const rec = userState.records[q.id];
                  const isCur = idx === currentIndex;
                  let cls = 'subtle-surface text-sub hover:border-emerald-500';
                  if (rec) {
                    cls = rec.isCorrect
                      ? 'bg-emerald-500/20 text-emerald-700 dark:text-emerald-300 border-emerald-500/40'
                      : 'bg-rose-500/20 text-rose-700 dark:text-rose-300 border-rose-500/40';
                  }
                  if (isCur) {
                    cls += ' ring-2 ring-emerald-500 font-bold';
                  }
                  return (
                    <button
                      key={q.id}
                      onClick={() => setCurrentIndex(idx)}
                      className={`h-8 rounded-lg text-xs font-mono border border-transparent transition cursor-pointer ${cls}`}
                    >
                      {idx + 1}
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center gap-3 text-[11px] text-mute pt-2 border-t border-line">
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-xs bg-emerald-500/40" /> 答对
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-xs bg-rose-500/40" /> 答错
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="w-2.5 h-2.5 rounded-xs subtle-surface border border-line" /> 未做
                </span>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
