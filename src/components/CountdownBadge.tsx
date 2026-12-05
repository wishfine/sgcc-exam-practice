import { useEffect, useState } from 'react';
import { Clock, Edit3, Check, X } from 'lucide-react';

interface CountdownBadgeProps {
  targetISO: string;
  onChangeTarget: (iso: string) => void;
  compact?: boolean;
}

function formatRemaining(ms: number) {
  if (ms <= 0) return { done: true, text: '考试时间已到，沉着应考，必胜！' };
  const totalSec = Math.floor(ms / 1000);
  const days = Math.floor(totalSec / 86400);
  const hours = Math.floor((totalSec % 86400) / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  if (days > 0) {
    return { done: false, text: `${days}天 ${pad(hours)}:${pad(mins)}:${pad(secs)}` };
  }
  return { done: false, text: `${pad(hours)}:${pad(mins)}:${pad(secs)}` };
}

function toDatetimeLocalValue(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function CountdownBadge({ targetISO, onChangeTarget, compact }: CountdownBadgeProps) {
  const [now, setNow] = useState(() => Date.now());
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(() => toDatetimeLocalValue(targetISO));

  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const targetMs = new Date(targetISO).getTime();
  const rem = formatRemaining(targetMs - now);

  const handleSave = () => {
    if (draft) {
      const parsed = new Date(draft);
      if (!Number.isNaN(parsed.getTime())) {
        onChangeTarget(parsed.toISOString());
      }
    }
    setEditing(false);
  };

  if (editing) {
    return (
      <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg card-surface text-xs">
        <input
          type="datetime-local"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') handleSave();
            if (e.key === 'Escape') setEditing(false);
          }}
          className="bg-transparent text-main border border-line rounded px-1.5 py-0.5 text-xs focus:outline-none focus:border-emerald-500"
        />
        <button
          onClick={handleSave}
          className="p-1 rounded bg-emerald-600 text-white hover:bg-emerald-700 cursor-pointer"
          title="保存考试时间"
        >
          <Check className="w-3.5 h-3.5" />
        </button>
        <button
          onClick={() => setEditing(false)}
          className="p-1 rounded border border-line text-mute hover:text-main cursor-pointer"
          title="取消"
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
    );
  }

  return (
    <button
      onClick={() => {
        setDraft(toDatetimeLocalValue(targetISO));
        setEditing(true);
      }}
      className="group flex items-center gap-2 px-3 py-1.5 rounded-full text-xs font-medium border transition cursor-pointer"
      style={{
        backgroundColor: 'var(--accent-soft)',
        borderColor: 'var(--accent-border)',
        color: 'var(--accent)',
      }}
      title="点击自定义开考时间"
    >
      <Clock className="w-3.5 h-3.5 shrink-0" />
      <span className="whitespace-nowrap">
        {!compact && <span className="opacity-80 mr-1">距开考</span>}
        <span className="font-mono font-semibold tabular-nums">{rem.text}</span>
      </span>
      <Edit3 className="w-3 h-3 opacity-0 group-hover:opacity-75 transition" />
    </button>
  );
}
