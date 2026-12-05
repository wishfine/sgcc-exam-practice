import type { UserState } from '../types';

const STORAGE_KEY = 'sgcc_exam_practice_state_v1';

function isPlainObject(v: unknown): v is Record<string, unknown> {
  return typeof v === 'object' && v !== null && !Array.isArray(v);
}

/** Default exam countdown: tomorrow at 15:00 local time */
export function getDefaultExamTargetISO(): string {
  const now = new Date();
  const target = new Date(now);
  target.setDate(target.getDate() + 1);
  target.setHours(15, 0, 0, 0);
  return target.toISOString();
}

export function createInitialUserState(): UserState {
  return {
    records: {},
    wrongBook: {},
    bookmarks: {},
    notes: {},
    readMaterials: [],
    starredMaterials: [],
    examSessions: {},
    examTargetISO: getDefaultExamTargetISO(),
    theme: 'light',
  };
}

function hydrateState(candidate: Record<string, unknown>): UserState {
  const base = createInitialUserState();
  const wrongBook = isPlainObject(candidate.wrongBook)
    ? (candidate.wrongBook as UserState['wrongBook'])
    : {};
  const rawNotes = isPlainObject(candidate.notes)
    ? (candidate.notes as Record<string, string>)
    : {};
  // Migrate any legacy notes stored only inside wrongBook into top-level notes
  const mergedNotes: Record<string, string> = { ...rawNotes };
  for (const [qid, item] of Object.entries(wrongBook)) {
    if (item && typeof item.note === 'string' && item.note && !mergedNotes[qid]) {
      mergedNotes[qid] = item.note;
    }
  }

  const rawIso = typeof candidate.examTargetISO === 'string' ? candidate.examTargetISO : '';
  const validIso = rawIso && !Number.isNaN(new Date(rawIso).getTime()) ? rawIso : base.examTargetISO;

  return {
    ...base,
    records: isPlainObject(candidate.records) ? (candidate.records as UserState['records']) : {},
    wrongBook,
    bookmarks: isPlainObject(candidate.bookmarks)
      ? (candidate.bookmarks as UserState['bookmarks'])
      : {},
    notes: mergedNotes,
    readMaterials: Array.isArray(candidate.readMaterials)
      ? candidate.readMaterials.filter((x): x is string => typeof x === 'string')
      : [],
    starredMaterials: Array.isArray(candidate.starredMaterials)
      ? candidate.starredMaterials.filter((x): x is string => typeof x === 'string')
      : [],
    examSessions: isPlainObject(candidate.examSessions)
      ? (candidate.examSessions as UserState['examSessions'])
      : {},
    theme:
      candidate.theme === 'dark' || candidate.theme === 'paper' || candidate.theme === 'light'
        ? candidate.theme
        : 'light',
    examTargetISO: validIso,
  };
}

export function loadUserState(): UserState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return createInitialUserState();
    const parsed: unknown = JSON.parse(raw);
    if (!isPlainObject(parsed)) return createInitialUserState();
    return hydrateState(parsed);
  } catch {
    return createInitialUserState();
  }
}

/** Compact non-essential bank snapshots if localStorage approaches quota */
function compactSnapshots(state: UserState): UserState {
  const keepPredOnly = <T extends { questionId: string; snapshot?: { sources?: string[] } }>(
    map: Record<string, T>
  ): Record<string, T> => {
    const out: Record<string, T> = {};
    for (const [k, v] of Object.entries(map)) {
      const isPredCustom =
        k.startsWith('pred_') || Boolean(v.snapshot?.sources?.includes('pred_custom'));
      if (isPredCustom) {
        out[k] = v;
      } else {
        const { snapshot: _drop, ...rest } = v;
        out[k] = rest as T;
      }
    }
    return out;
  };
  return {
    ...state,
    wrongBook: keepPredOnly(state.wrongBook),
    bookmarks: keepPredOnly(state.bookmarks),
  };
}

export function saveUserState(state: UserState): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // QuotaExceededError fallback: strip redundant bank snapshots and retry once
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(compactSnapshots(state)));
    } catch {
      // Ignore unrecoverable storage restrictions (e.g. private mode)
    }
  }
}

export function exportUserStateJSON(state: UserState): string {
  return JSON.stringify(
    {
      exportedAt: new Date().toISOString(),
      version: 1,
      state,
    },
    null,
    2
  );
}

export function parseImportedUserState(jsonText: string): UserState | null {
  try {
    const parsed: unknown = JSON.parse(jsonText);
    const candidate =
      isPlainObject(parsed) && isPlainObject(parsed.state) ? parsed.state : parsed;
    if (!isPlainObject(candidate)) return null;
    if (!isPlainObject(candidate.wrongBook) && !isPlainObject(candidate.records)) {
      return null;
    }
    return hydrateState(candidate);
  } catch {
    return null;
  }
}
