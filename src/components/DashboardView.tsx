import { useRef, useState } from 'react';
import {
  Zap,
  Target,
  BookMarked,
  FileSpreadsheet,
  BookOpen,
  ArrowRight,
  Download,
  Upload,
  CheckCircle2,
  AlertCircle,
  Flame,
  Layers,
} from 'lucide-react';
import type { AppTab, Manifest, SubjectId, UserState } from '../types';
import { exportUserStateJSON, parseImportedUserState } from '../utils/storage';

interface DashboardViewProps {
  manifest: Manifest;
  userState: UserState;
  onNavigate: (tab: AppTab, preset?: { subject?: SubjectId | 'all'; sourceId?: string; recite?: boolean }) => void;
  onImportState: (state: UserState) => void;
}

export function DashboardView({ manifest, userState, onNavigate, onImportState }: DashboardViewProps) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [importStatus, setImportStatus] = useState<{ ok: boolean; text: string } | null>(null);

  const recordsArr = Object.values(userState.records);
  const totalPracticed = recordsArr.length;
  const gradedRecords = recordsArr.filter((r) => !r.ungraded);
  const totalCorrect = gradedRecords.filter((r) => r.isCorrect).length;
  const accuracy = gradedRecords.length > 0 ? Math.round((totalCorrect / gradedRecords.length) * 100) : 0;

  const activeWrongCount = Object.values(userState.wrongBook).filter((w) => !w.mastered).length;
  const masteredWrongCount = Object.values(userState.wrongBook).filter((w) => w.mastered).length;
  const bookmarkCount = Object.keys(userState.bookmarks).length;

  const subjectPracticedMap = new Map<SubjectId, { done: number; graded: number; correct: number }>();
  for (const r of recordsArr) {
    const cur = subjectPracticedMap.get(r.subject) ?? { done: 0, graded: 0, correct: 0 };
    cur.done += 1;
    if (!r.ungraded) {
      cur.graded += 1;
      if (r.isCorrect) cur.correct += 1;
    }
    subjectPracticedMap.set(r.subject, cur);
  }

  // Find the high-priority 790-question official public bank source ID
  const officialPubSource = manifest.sources.find((s) => s.name.includes('重点看'));
  const latestRealExamSource = manifest.sources.find((s) => s.name.includes('2022年国家电网'));

  const handleExport = () => {
    const json = exportUserStateJSON(userState);
    const blob = new Blob([json], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `sgcc-exam-progress-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    const parsed = parseImportedUserState(text);
    if (parsed) {
      onImportState(parsed);
      setImportStatus({ ok: true, text: '学习记录与错题本导入成功！' });
    } else {
      setImportStatus({ ok: false, text: '导入失败：文件格式不正确' });
    }
    e.target.value = '';
    setTimeout(() => setImportStatus(null), 3500);
  };

  return (
    <div className="space-y-6">
      {/* Hero Banner */}
      <div className="relative overflow-hidden rounded-2xl p-6 sm:p-8 text-white bg-gradient-to-br from-emerald-700 via-teal-700 to-slate-900 shadow-sm">
        <div className="relative z-10 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-white/15 backdrop-blur-xs text-xs font-medium">
              <Flame className="w-3.5 h-3.5 text-amber-300" />
              <span>已收录全部 {manifest.totalSourceFiles} 份资料 · {manifest.totalQuestions.toLocaleString()} 道去重真题/题库 + 3套165题预测卷</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight">
              国家电网计算机类 · 考前纯享冲刺站
            </h1>
            <p className="text-emerald-100/90 text-sm sm:text-base leading-relaxed">
              零广告干扰、全键盘极速刷题、背题速记、自动错题本与180分钟全真机考模拟。考前稳住节奏，专业80%抓牢、公共20%稳拿！
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5 shrink-0">
            <button
              onClick={() => onNavigate('practice')}
              className="px-5 py-2.5 rounded-xl bg-white text-emerald-800 font-semibold text-sm hover:bg-emerald-50 transition inline-flex items-center gap-2 shadow-xs cursor-pointer"
            >
              <Zap className="w-4 h-4" />
              立即开始纯享刷题
            </button>
            <button
              onClick={() => onNavigate('exams')}
              className="px-5 py-2.5 rounded-xl bg-emerald-500/25 border border-white/25 text-white font-semibold text-sm hover:bg-emerald-500/35 transition inline-flex items-center gap-2 cursor-pointer"
            >
              <FileSpreadsheet className="w-4 h-4" />
              3套全真预测卷
            </button>
          </div>
        </div>
      </div>

      {/* KPI Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
        <div className="card-surface rounded-2xl p-4 sm:p-5">
          <div className="flex items-center justify-between text-mute text-xs mb-2">
            <span>全量题库规模</span>
            <Layers className="w-4 h-4 text-emerald-600" />
          </div>
          <div className="text-2xl font-bold text-main font-mono">
            {manifest.totalQuestions.toLocaleString()}
          </div>
          <div className="text-xs text-mute mt-1">
            含答案 {manifest.answeredQuestions.toLocaleString()} 题 · 495预测题
          </div>
        </div>

        <div className="card-surface rounded-2xl p-4 sm:p-5">
          <div className="flex items-center justify-between text-mute text-xs mb-2">
            <span>已刷题数 / 正确率</span>
            <Target className="w-4 h-4 text-sky-600" />
          </div>
          <div className="flex items-baseline gap-2">
            <span className="text-2xl font-bold text-main font-mono">{totalPracticed}</span>
            <span className="text-sm font-semibold text-emerald-600">
              {gradedRecords.length > 0 ? `${accuracy}%` : '--'}
            </span>
          </div>
          <div className="text-xs text-mute mt-1">
            答对 {totalCorrect} 题 · 收藏 {bookmarkCount} 题
          </div>
        </div>

        <button
          onClick={() => onNavigate('wrongbook')}
          className="text-left card-surface rounded-2xl p-4 sm:p-5 hover:border-rose-400/60 transition cursor-pointer"
        >
          <div className="flex items-center justify-between text-mute text-xs mb-2">
            <span>错题本（待消灭）</span>
            <BookMarked className="w-4 h-4 text-rose-500" />
          </div>
          <div className="text-2xl font-bold text-rose-600 dark:text-rose-400 font-mono">
            {activeWrongCount}
          </div>
          <div className="text-xs text-mute mt-1">
            已斩题 {masteredWrongCount} 题 · 点击去重刷 →
          </div>
        </button>

        <button
          onClick={() => onNavigate('materials')}
          className="text-left card-surface rounded-2xl p-4 sm:p-5 hover:border-emerald-400/60 transition cursor-pointer"
        >
          <div className="flex items-center justify-between text-mute text-xs mb-2">
            <span>全套资料精析</span>
            <BookOpen className="w-4 h-4 text-amber-600" />
          </div>
          <div className="text-2xl font-bold text-main font-mono">
            {userState.readMaterials.length}
            <span className="text-sm font-normal text-mute"> / {manifest.totalMaterials}</span>
          </div>
          <div className="text-xs text-mute mt-1">
            考点全解 + 学霸笔记 + 速记手册
          </div>
        </button>
      </div>

      {/* High-Efficiency Last-Minute Sprint Shortcuts */}
      <div>
        <h2 className="text-sm font-bold text-main uppercase tracking-wider mb-3">
          考前冲刺直通车
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {officialPubSource && (
            <button
              onClick={() =>
                onNavigate('practice', {
                  subject: 'culture',
                  sourceId: officialPubSource.id,
                  recite: true,
                })
              }
              className="group text-left card-surface rounded-2xl p-4 hover:border-emerald-500/60 transition cursor-pointer"
            >
              <div className="text-xs font-semibold text-rose-600 dark:text-rose-400 mb-1">
                🔥 必背送分模块 · 背题模式
              </div>
              <div className="font-bold text-main text-sm mb-1 group-hover:text-emerald-600 transition">
                重点看！公共与行业知识 {officialPubSource.count} 题
              </div>
              <p className="text-xs text-mute leading-relaxed">
                直接高亮答案速过企化、战略与2025最新时政，半小时拿稳公共高分。
              </p>
            </button>
          )}

          <button
            onClick={() => onNavigate('exams')}
            className="group text-left card-surface rounded-2xl p-4 hover:border-emerald-500/60 transition cursor-pointer"
          >
            <div className="text-xs font-semibold text-emerald-600 mb-1">
              🎯 严格对标真实考纲占比
            </div>
            <div className="font-bold text-main text-sm mb-1 group-hover:text-emerald-600 transition">
              3套全真预测卷（165题/100分）
            </div>
            <p className="text-xs text-mute leading-relaxed">
              公共20% + 专业80%，180分钟倒计时自动批改，含2025-2026押题与行业资料分析。
            </p>
          </button>

          {latestRealExamSource && (
            <button
              onClick={() =>
                onNavigate('practice', {
                  subject: 'all',
                  sourceId: latestRealExamSource.id,
                  recite: false,
                })
              }
              className="group text-left card-surface rounded-2xl p-4 hover:border-emerald-500/60 transition cursor-pointer"
            >
              <div className="text-xs font-semibold text-sky-600 mb-1">
                📜 2014–2023 全套历年真题
              </div>
              <div className="font-bold text-main text-sm mb-1 group-hover:text-emerald-600 transition">
                刷 2022 计算机类真题
              </div>
              <p className="text-xs text-mute leading-relaxed">
                含扫描版真题高精度提取与江西真题，感受国网真实命题风格与难度。
              </p>
            </button>
          )}

          <button
            onClick={() => onNavigate('wrongbook')}
            className="group text-left card-surface rounded-2xl p-4 hover:border-rose-500/60 transition cursor-pointer"
          >
            <div className="text-xs font-semibold text-amber-600 mb-1">
              ⚡ 考前清零最高效
            </div>
            <div className="font-bold text-main text-sm mb-1 group-hover:text-rose-600 transition">
              错题本重刷 & 斩题（{activeWrongCount} 题）
            </div>
            <p className="text-xs text-mute leading-relaxed">
              自动汇总刷题与预测卷错题，连续答对2次自动斩题，考前重点查漏补缺。
            </p>
          </button>
        </div>
      </div>

      {/* 8-Subject Progress Grid */}
      <div>
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-sm font-bold text-main uppercase tracking-wider">
            分科目题库进度（点击科目直接开刷）
          </h2>
          <span className="text-xs text-mute">专业课 6 科占 80% · 公共课 2 科占 20%</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {manifest.subjects.map((subj) => {
            const stat = subjectPracticedMap.get(subj.id) ?? { done: 0, graded: 0, correct: 0 };
            const pct = subj.count > 0 ? Math.min(100, Math.round((stat.done / subj.count) * 100)) : 0;
            const acc = stat.graded > 0 ? Math.round((stat.correct / stat.graded) * 100) : null;
            return (
              <button
                key={subj.id}
                onClick={() => onNavigate('practice', { subject: subj.id, sourceId: 'all' })}
                className="group text-left card-surface rounded-2xl p-4 hover:border-emerald-500/60 transition cursor-pointer"
              >
                <div className="flex items-center justify-between mb-2">
                  <span
                    className="px-2 py-0.5 rounded text-[11px] font-semibold"
                    style={{
                      backgroundColor: `${subj.color}18`,
                      color: subj.color,
                    }}
                  >
                    {subj.group === 'pro' ? '专业 80%' : '公共 20%'}
                  </span>
                  <ArrowRight className="w-4 h-4 text-mute group-hover:text-emerald-600 group-hover:translate-x-0.5 transition" />
                </div>
                <div className="font-bold text-main text-sm mb-1">{subj.name}</div>
                <div className="flex items-center justify-between text-xs text-mute mb-2">
                  <span>
                    已刷 <strong className="text-main font-mono">{stat.done}</strong> / {subj.count}
                  </span>
                  {acc !== null && (
                    <span className="text-emerald-600 font-medium">正确率 {acc}%</span>
                  )}
                </div>
                <div className="h-1.5 rounded-full subtle-surface overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-300"
                    style={{ width: `${Math.max(pct, stat.done > 0 ? 4 : 0)}%`, backgroundColor: subj.color }}
                  />
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Data Backup / Sync Strip */}
      <div className="card-surface rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="text-xs text-sub">
          <strong className="text-main">本地自动保存：</strong>
          所有刷题记录、错题本、笔记与预测卷进度实时保存在浏览器本地，支持导出 JSON 备份或跨设备导入。
          {importStatus && (
            <span
              className={`ml-2 inline-flex items-center gap-1 font-semibold ${
                importStatus.ok ? 'text-emerald-600' : 'text-rose-600'
              }`}
            >
              {importStatus.ok ? (
                <CheckCircle2 className="w-3.5 h-3.5" />
              ) : (
                <AlertCircle className="w-3.5 h-3.5" />
              )}
              {importStatus.text}
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleExport}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-line text-sub hover:text-main hover:border-emerald-500/50 transition cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" />
            导出进度/错题本
          </button>
          <button
            onClick={() => fileRef.current?.click()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-line text-sub hover:text-main hover:border-emerald-500/50 transition cursor-pointer"
          >
            <Upload className="w-3.5 h-3.5" />
            导入备份
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json"
            onChange={handleImportFile}
            className="hidden"
          />
        </div>
      </div>
    </div>
  );
}
