import type { UserState } from '../types';

const STORAGE_KEY = 'sgcc_exam_practice_state_v1';

/** Default exam countdown: tomorrow at 15:00 local time (2026-12-06T15:00:00+08:00 if today is Dec 5, or next 15:00 +1d) */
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
    readMaterials: [],
    starredMaterials: [],
    examSessions: {},
    examTargetISO: getDefaultExamTargetISO(),
    theme: 'light',
  };
}

export function loadUserState(): UserState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return createInitialUserState();
    const parsed = JSON.parse(raw) as Partial<UserState>;
    const base = createInitialUserState();
    return {
      ...base,
      ...parsed,
      records: parsed.records ?? {},
      wrongBook: parsed.wrongBook ?? {},
      bookmarks: parsed.bookmarks ?? {},
      readMaterials: Array.isArray(parsed.readMaterials) ? parsed.readMaterials : [],
      starredMaterials: Array.isArray(parsed.starredMaterials) ? parsed.starredMaterials : [],
      examSessions: parsed.examSessions ?? {},
      theme: parsed.theme === 'dark' || parsed.theme === 'paper' ? parsed.theme : 'light',
      examTargetISO: parsed.examTargetISO || base.examTargetISO,
    };
  } catch {
    return createInitialUserState();
  }
}

export function saveUserState(state: UserState): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // Ignore quota errors gracefully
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
    const parsed = JSON.parse(jsonText);
    const candidate = parsed?.state ?? parsed;
    if (!candidate || typeof candidate !== 'object') return null;
    if (typeof candidate.wrongBook !== 'object' && typeof candidate.records !== 'object') {
      return null;
    }
    const base = createInitialUserState();
    return {
      ...base,
      ...candidate,
      records: candidate.records ?? {},
      wrongBook: candidate.wrongBook ?? {},
      bookmarks: candidate.bookmarks ?? {},
      readMaterials: Array.isArray(candidate.readMaterials) ? candidate.readMaterials : [],
      starredMaterials: Array.isArray(candidate.starredMaterials) ? candidate.starredMaterials : [],
      examSessions: candidate.examSessions ?? {},
    };
  } catch {
    return null;
  }
}
