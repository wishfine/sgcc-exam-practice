import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react';
import {
  Search,
  BookOpen,
  CheckCircle2,
  Star,
  ArrowRight,
  Type,
  Loader2,
  X,
  FileText,
} from 'lucide-react';
import type { Manifest, MaterialFull, SubjectId, UserState } from '../types';
import { loadSubjectMaterials, SUBJECT_LABEL } from '../utils/dataLoader';

interface MaterialsViewProps {
  manifest: Manifest;
  userState: UserState;
  onToggleRead: (materialId: string) => void;
  onToggleStar: (materialId: string) => void;
  onJumpPracticeSubject: (subject: SubjectId) => void;
}

function escapeRegExp(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function renderHighlighted(text: string, query: string): ReactNode {
  const kw = query.trim();
  if (!kw || !text) return text;
  const re = new RegExp(`(${escapeRegExp(kw)})`, 'gi');
  const parts = text.split(re);
  if (parts.length <= 1) return text;
  const kwLower = kw.toLowerCase();
  return parts.map((part, idx) =>
    part.toLowerCase() === kwLower ? (
      <mark
        key={idx}
        className="bg-amber-300/80 dark:bg-amber-400/35 text-main rounded px-0.5 font-medium ring-1 ring-amber-400/40 dark:ring-amber-400/30"
      >
        {part}
      </mark>
    ) : (
      part
    )
  );
}

function countOccurrences(text: string, query: string): number {
  const kw = query.trim();
  if (!kw || !text) return 0;
  const re = new RegExp(escapeRegExp(kw), 'gi');
  return text.match(re)?.length ?? 0;
}

export function MaterialsView({
  manifest,
  userState,
  onToggleRead,
  onToggleStar,
  onJumpPracticeSubject,
}: MaterialsViewProps) {
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [keyword, setKeyword] = useState('');
  const [selectedMatId, setSelectedMatId] = useState<string>(manifest.materials[0]?.id ?? '');
  const [fullDoc, setFullDoc] = useState<MaterialFull | null>(null);
  const [loadingDoc, setLoadingDoc] = useState(false);
  const [fontSize, setFontSize] = useState<'sm' | 'base' | 'lg'>('base');
  const articleRef = useRef<HTMLElement>(null);

  const categories = useMemo(() => {
    const map = new Map<string, number>();
    for (const m of manifest.materials) {
      map.set(m.category, (map.get(m.category) ?? 0) + 1);
    }
    return Array.from(map.entries());
  }, [manifest.materials]);

  const filteredList = useMemo(() => {
    const kw = keyword.trim().toLowerCase();
    return manifest.materials.filter((m) => {
      if (selectedCategory !== 'all' && m.category !== selectedCategory) return false;
      if (kw) {
        const hay = `${m.title} ${m.category} ${m.preview}`.toLowerCase();
        if (!hay.includes(kw)) return false;
      }
      return true;
    });
  }, [manifest.materials, selectedCategory, keyword]);

  // Load full text of selected material lazily by subject shard
  useEffect(() => {
    const meta = manifest.materials.find((m) => m.id === selectedMatId);
    if (!meta) return;
    let mounted = true;
    setLoadingDoc(true);
    loadSubjectMaterials(meta.subject)
      .then((docs) => {
        if (!mounted) return;
        setFullDoc(docs.find((d) => d.id === meta.id) ?? null);
        setLoadingDoc(false);
      })
      .catch(() => {
        if (mounted) setLoadingDoc(false);
      });
    return () => {
      mounted = false;
    };
  }, [selectedMatId, manifest.materials]);

  const trimmedKeyword = keyword.trim();

  const docMatchCount = useMemo(() => {
    if (!fullDoc || !trimmedKeyword) return 0;
    let total = countOccurrences(fullDoc.title, trimmedKeyword);
    for (const sec of fullDoc.sections) {
      total += countOccurrences(sec.heading, trimmedKeyword);
      total += countOccurrences(sec.content, trimmedKeyword);
    }
    return total;
  }, [fullDoc, trimmedKeyword]);

  const isRead = fullDoc ? userState.readMaterials.includes(fullDoc.id) : false;
  const isStarred = fullDoc ? userState.starredMaterials.includes(fullDoc.id) : false;

  const fontClass =
    fontSize === 'sm'
      ? 'text-[13.5px] leading-relaxed'
      : fontSize === 'lg'
        ? 'text-[17px] leading-loose'
        : 'text-[15px] leading-relaxed';

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
      {/* Left Material Catalog */}
      <div className="lg:col-span-4 card-surface rounded-2xl p-4 space-y-3 lg:sticky lg:top-20">
        <div className="flex items-center justify-between">
          <h2 className="font-bold text-sm text-main flex items-center gap-1.5">
            <BookOpen className="w-4 h-4 text-emerald-600" />
            全套资料目录（{manifest.totalMaterials} 份）
          </h2>
          <span className="text-xs text-mute font-mono">
            已读 {userState.readMaterials.length}/{manifest.totalMaterials}
          </span>
        </div>

        <div className="relative">
          <Search className="w-3.5 h-3.5 text-mute absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            placeholder="搜索考点、笔记、企化、速记..."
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

        <select
          aria-label="按资料分类筛选"
          value={selectedCategory}
          onChange={(e) => setSelectedCategory(e.target.value)}
          className="w-full px-3 py-2 rounded-xl text-xs card-surface text-main focus:outline-none focus:border-emerald-500"
        >
          <option value="all">全部分类（{manifest.totalMaterials}份）</option>
          {categories.map(([cat, cnt]) => (
            <option key={cat} value={cat}>
              {cat}（{cnt}份）
            </option>
          ))}
        </select>

        <div className="max-h-[540px] overflow-y-auto space-y-1.5 pr-1">
          {filteredList.map((m) => {
            const active = m.id === selectedMatId;
            const read = userState.readMaterials.includes(m.id);
            const starred = userState.starredMaterials.includes(m.id);
            return (
              <button
                key={m.id}
                onClick={() => setSelectedMatId(m.id)}
                className={`w-full text-left p-3 rounded-xl border transition cursor-pointer ${
                  active
                    ? 'border-emerald-500 bg-emerald-500/10'
                    : 'border-transparent subtle-surface hover:border-line'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className={`text-xs font-semibold leading-snug ${active ? 'text-emerald-700 dark:text-emerald-300' : 'text-main'}`}>
                    {renderHighlighted(m.title, trimmedKeyword)}
                  </span>
                  <div className="flex items-center gap-1 shrink-0 mt-0.5">
                    {starred && <Star className="w-3.5 h-3.5 text-amber-500 fill-current" />}
                    {read && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />}
                  </div>
                </div>
                <div className="flex items-center justify-between text-[11px] text-mute mt-1">
                  <span>{m.category}</span>
                  <span className="font-mono">{(m.charCount / 1000).toFixed(1)}k字</span>
                </div>
              </button>
            );
          })}
          {filteredList.length === 0 && (
            <div className="text-center py-8 text-xs text-mute">没有匹配的资料</div>
          )}
        </div>
      </div>

      {/* Right Clean Reader */}
      <div className="lg:col-span-8 card-surface rounded-2xl p-5 sm:p-7 min-h-[600px]">
        {loadingDoc ? (
          <div className="py-24 flex flex-col items-center justify-center gap-3 text-mute">
            <Loader2 className="w-7 h-7 animate-spin text-emerald-600" />
            <span className="text-sm">正在展开资料全文...</span>
          </div>
        ) : !fullDoc ? (
          <div className="py-24 text-center text-mute text-sm">请从左侧选择一份复习资料</div>
        ) : (
          <article ref={articleRef} className="space-y-6">
            {/* Reader Header */}
            <header className="pb-4 border-b border-line space-y-3">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span
                  className="px-2.5 py-0.5 rounded-md font-semibold"
                  style={{ backgroundColor: 'var(--accent-soft)', color: 'var(--accent)' }}
                >
                  {renderHighlighted(fullDoc.category, trimmedKeyword)}
                </span>
                <span className="px-2.5 py-0.5 rounded-md subtle-surface text-sub">
                  {SUBJECT_LABEL[fullDoc.subject]}
                </span>
                <span className="text-mute font-mono">
                  约 {fullDoc.charCount.toLocaleString()} 字 · {fullDoc.sectionCount} 个知识小节
                </span>
              </div>

              <h1 className="text-xl sm:text-2xl font-bold text-main leading-snug">
                {renderHighlighted(fullDoc.title, trimmedKeyword)}
              </h1>

              {trimmedKeyword && (
                <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs">
                  <span className="text-main">
                    {docMatchCount > 0 ? (
                      <>
                        当前文档命中 <strong className="font-mono text-amber-700 dark:text-amber-300">{docMatchCount}</strong> 处「{trimmedKeyword}」，已在正文高亮标出
                      </>
                    ) : (
                      <>当前文档正文未命中「{trimmedKeyword}」</>
                    )}
                  </span>
                  <div className="flex items-center gap-1.5">
                    {docMatchCount > 0 && (
                      <button
                        onClick={() =>
                          articleRef.current
                            ?.querySelector('section mark, h1 mark')
                            ?.scrollIntoView({ behavior: 'smooth', block: 'center' })
                        }
                        className="px-2.5 py-1 rounded-lg bg-amber-600 text-white font-semibold hover:bg-amber-700 transition cursor-pointer"
                      >
                        定位首处
                      </button>
                    )}
                    {docMatchCount === 0 && filteredList.length > 0 && filteredList[0].id !== fullDoc.id && (
                      <button
                        onClick={() => setSelectedMatId(filteredList[0].id)}
                        className="px-2.5 py-1 rounded-lg bg-amber-600 text-white font-semibold hover:bg-amber-700 transition cursor-pointer"
                      >
                        查看匹配文档
                      </button>
                    )}
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() => onToggleRead(fullDoc.id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer ${
                      isRead
                        ? 'bg-emerald-600 text-white border-emerald-600'
                        : 'border-line text-sub hover:text-main'
                    }`}
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {isRead ? '已学完' : '标记已学完'}
                  </button>

                  <button
                    onClick={() => onToggleStar(fullDoc.id)}
                    className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border transition cursor-pointer ${
                      isStarred
                        ? 'bg-amber-500/15 border-amber-500/40 text-amber-700 dark:text-amber-300'
                        : 'border-line text-sub hover:text-main'
                    }`}
                  >
                    <Star className={`w-3.5 h-3.5 ${isStarred ? 'fill-current' : ''}`} />
                    {isStarred ? '已星标' : '星标重点'}
                  </button>

                  <button
                    onClick={() => onJumpPracticeSubject(fullDoc.subject)}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-500/25 transition cursor-pointer"
                  >
                    去刷「{SUBJECT_LABEL[fullDoc.subject]}」题库
                    <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                </div>

                <div className="inline-flex items-center gap-1 px-2 py-1 rounded-xl subtle-surface text-xs">
                  <Type className="w-3.5 h-3.5 text-mute mr-1" />
                  {(['sm', 'base', 'lg'] as const).map((sz, i) => (
                    <button
                      key={sz}
                      onClick={() => setFontSize(sz)}
                      className={`px-2 py-0.5 rounded font-medium cursor-pointer ${
                        fontSize === sz ? 'card-surface text-emerald-600 font-bold' : 'text-mute'
                      }`}
                    >
                      {['小', '中', '大'][i]}
                    </button>
                  ))}
                </div>
              </div>
            </header>

            {/* Quick Section Jump TOC (when >= 4 sections) */}
            {fullDoc.sections.length >= 4 && (
              <div className="rounded-xl p-3.5 subtle-surface border border-line">
                <div className="text-xs font-bold text-main mb-2 flex items-center gap-1.5">
                  <FileText className="w-3.5 h-3.5 text-emerald-600" />
                  本篇知识导航
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {fullDoc.sections.slice(0, 24).map((sec, idx) => (
                    <a
                      key={idx}
                      href={`#mat-sec-${idx}`}
                      className="px-2.5 py-1 rounded-lg text-[11px] card-surface text-sub hover:text-emerald-600 transition truncate max-w-[220px]"
                    >
                      {renderHighlighted(sec.heading, trimmedKeyword)}
                    </a>
                  ))}
                </div>
              </div>
            )}

            {/* Structured Content Sections */}
            <div className="space-y-6">
              {fullDoc.sections.map((sec, idx) => (
                <section key={idx} id={`mat-sec-${idx}`} className="scroll-mt-24 space-y-2">
                  <h3 className="text-base font-bold text-main flex items-center gap-2">
                    <span className="w-1 h-4 rounded-full bg-emerald-600 shrink-0" />
                    {renderHighlighted(sec.heading, trimmedKeyword)}
                  </h3>
                  <div className={`text-sub whitespace-pre-line ${fontClass}`}>
                    {renderHighlighted(sec.content, trimmedKeyword)}
                  </div>
                </section>
              ))}
            </div>
          </article>
        )}
      </div>
    </div>
  );
}
