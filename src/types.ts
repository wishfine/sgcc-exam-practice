export type SubjectId =
  | 'ds'
  | 'net'
  | 'os'
  | 'coa'
  | 'db'
  | 'newtech'
  | 'culture'
  | 'aptitude';

export type QuestionType = 'single' | 'multi' | 'judge' | 'blank';

export interface QuestionOption {
  key: string;
  text: string;
}

export interface DataPassage {
  id: string;
  title: string;
  content: string;
  table?: {
    headers: string[];
    rows: string[][];
  };
}

export interface Question {
  id: string;
  type: QuestionType;
  subject: SubjectId;
  stem: string;
  options: QuestionOption[];
  answer: string;
  explanation: string;
  sources: string[];
  sourceNames: string[];
  passage?: DataPassage;
  tag?: string;
}

export type ExamSectionKey =
  | 'pub_single'
  | 'pub_data'
  | 'pro_single'
  | 'pro_multi'
  | 'pro_judge';

export interface PredictionQuestion extends Question {
  num: number;
  section: ExamSectionKey;
  points: number;
}

export interface PredictionExam {
  id: string;
  title: string;
  subtitle: string;
  badge: string;
  focus: string;
  durationMinutes: number;
  totalPoints: number;
  totalQuestions: number;
  questions: PredictionQuestion[];
}

export interface SubjectMeta {
  id: SubjectId;
  name: string;
  short: string;
  group: 'pro' | 'pub';
  color: string;
  count: number;
}

export interface SourceMeta {
  id: string;
  name: string;
  group: string;
  relPath: string;
  rawCount: number;
  count: number;
  subjects?: SubjectId[];
}

export interface MaterialMeta {
  id: string;
  title: string;
  category: string;
  subject: SubjectId;
  charCount: number;
  sectionCount: number;
  preview: string;
}

export interface MaterialSection {
  heading: string;
  content: string;
}

export interface MaterialFull extends MaterialMeta {
  relPath: string;
  sections: MaterialSection[];
}

export interface Manifest {
  totalQuestions: number;
  rawQuestions: number;
  answeredQuestions: number;
  totalMaterials: number;
  totalSourceFiles: number;
  typeCounts: Record<string, number>;
  subjects: SubjectMeta[];
  sources: SourceMeta[];
  materials: MaterialMeta[];
}

export interface PracticeRecord {
  questionId: string;
  subject: SubjectId;
  userAnswer: string;
  isCorrect: boolean;
  /** True when the original source lacked a standard answer key (excluded from accuracy denominator) */
  ungraded?: boolean;
  answeredAt: number;
}

export interface WrongItem {
  questionId: string;
  subject: SubjectId;
  wrongCount: number;
  correctStreak: number;
  lastWrongAnswer: string;
  lastWrongAt: number;
  mastered: boolean;
  note: string;
  /** Snapshot for prediction-exam-only questions not present in main bank shards */
  snapshot?: Question;
}

export interface ExamSessionState {
  examId: string;
  startedAt: number;
  remainingSeconds: number;
  answers: Record<string, string>;
  flagged: string[];
  submitted: boolean;
  submittedAt?: number;
  score?: number;
  /** Question IDs already imported into wrongBook for this submission (prevents double-counting) */
  importedWrongIds?: string[];
}

export interface UserState {
  records: Record<string, PracticeRecord>;
  wrongBook: Record<string, WrongItem>;
  bookmarks: Record<string, { questionId: string; subject: SubjectId; addedAt: number; snapshot?: Question }>;
  /** Personal study notes for ANY question (correct, wrong, recited, or bookmarked) */
  notes: Record<string, string>;
  readMaterials: string[];
  starredMaterials: string[];
  examSessions: Record<string, ExamSessionState>;
  examTargetISO: string;
  theme: 'light' | 'dark' | 'paper';
  lastPracticeFilter?: {
    subject: SubjectId | 'all';
    sourceId: string;
    type: QuestionType | 'all';
  };
}

export type AppTab = 'dashboard' | 'practice' | 'exams' | 'wrongbook' | 'materials';
