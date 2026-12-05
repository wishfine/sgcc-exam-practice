import type {
  ExamSectionKey,
  PredictionExam,
  Question,
  QuestionType,
  SubjectId,
  UserState,
} from '../types';

export function normalizeUserAnswer(raw: string, type: QuestionType): string {
  const s = (raw || '').trim();
  if (!s) return '';
  if (type === 'judge') {
    if (s === '√' || s === '对' || s === '正确' || s.toUpperCase() === 'T') return '√';
    if (s === '×' || s === '错' || s === '错误' || s.toUpperCase() === 'F') return '×';
    return s;
  }
  if (type === 'multi') {
    const letters = Array.from(new Set(s.toUpperCase().replace(/[^A-F]/g, '').split('')));
    letters.sort();
    return letters.join('');
  }
  if (type === 'single') {
    const m = s.toUpperCase().match(/[A-F]/);
    return m ? m[0] : s;
  }
  return s;
}

export function isAnswerCorrect(question: Pick<Question, 'type' | 'answer'>, userAnswer: string): boolean {
  if (!question.answer) return false;
  const expected = normalizeUserAnswer(question.answer, question.type);
  const actual = normalizeUserAnswer(userAnswer, question.type);
  if (!expected || !actual) return false;
  if (question.type === 'blank') {
    const clean = (t: string) => t.replace(/[\s，,、；;。.\-—()（）]/g, '').toLowerCase();
    return clean(actual) === clean(expected);
  }
  return actual === expected;
}

export interface SectionGrade {
  key: ExamSectionKey;
  label: string;
  total: number;
  answered: number;
  correct: number;
  maxPoints: number;
  earnedPoints: number;
}

export interface SubjectGrade {
  subject: SubjectId;
  total: number;
  correct: number;
  maxPoints: number;
  earnedPoints: number;
}

export interface ExamGradeReport {
  totalQuestions: number;
  answeredCount: number;
  correctCount: number;
  wrongCount: number;
  unansweredCount: number;
  totalScore: number;
  maxScore: number;
  publicScore: number;
  publicMax: number;
  proScore: number;
  proMax: number;
  sections: SectionGrade[];
  bySubject: SubjectGrade[];
  wrongQuestionIds: string[];
}

const SECTION_LABELS: Record<ExamSectionKey, string> = {
  pub_single: '公共综合单选',
  pub_data: '公共资料分析',
  pro_single: '专业单选题',
  pro_multi: '专业多选题',
  pro_judge: '专业判断题',
};

const SECTION_ORDER: ExamSectionKey[] = [
  'pub_single',
  'pub_data',
  'pro_single',
  'pro_multi',
  'pro_judge',
];

export function gradePredictionExam(
  exam: PredictionExam,
  answers: Record<string, string>
): ExamGradeReport {
  const secMap = new Map<ExamSectionKey, SectionGrade>();
  for (const k of SECTION_ORDER) {
    secMap.set(k, {
      key: k,
      label: SECTION_LABELS[k],
      total: 0,
      answered: 0,
      correct: 0,
      maxPoints: 0,
      earnedPoints: 0,
    });
  }

  const subjMap = new Map<SubjectId, SubjectGrade>();
  let answeredCount = 0;
  let correctCount = 0;
  let totalScore = 0;
  let maxScore = 0;
  let publicScore = 0;
  let publicMax = 0;
  let proScore = 0;
  let proMax = 0;
  const wrongQuestionIds: string[] = [];

  for (const q of exam.questions) {
    const ua = answers[q.id] || '';
    const hasAns = ua.trim().length > 0;
    const ok = hasAns && isAnswerCorrect(q, ua);
    const pts = ok ? q.points : 0;

    maxScore += q.points;
    totalScore += pts;
    if (hasAns) answeredCount += 1;
    if (ok) correctCount += 1;
    else wrongQuestionIds.push(q.id);

    const isPub = q.section === 'pub_single' || q.section === 'pub_data';
    if (isPub) {
      publicMax += q.points;
      publicScore += pts;
    } else {
      proMax += q.points;
      proScore += pts;
    }

    const sg = secMap.get(q.section)!;
    sg.total += 1;
    sg.maxPoints += q.points;
    if (hasAns) sg.answered += 1;
    if (ok) {
      sg.correct += 1;
      sg.earnedPoints += pts;
    }

    let sub = subjMap.get(q.subject);
    if (!sub) {
      sub = { subject: q.subject, total: 0, correct: 0, maxPoints: 0, earnedPoints: 0 };
      subjMap.set(q.subject, sub);
    }
    sub.total += 1;
    sub.maxPoints += q.points;
    if (ok) {
      sub.correct += 1;
      sub.earnedPoints += pts;
    }
  }

  const round1 = (n: number) => Math.round(n * 10) / 10;

  return {
    totalQuestions: exam.questions.length,
    answeredCount,
    correctCount,
    wrongCount: exam.questions.length - correctCount,
    unansweredCount: exam.questions.length - answeredCount,
    totalScore: round1(totalScore),
    maxScore: round1(maxScore),
    publicScore: round1(publicScore),
    publicMax: round1(publicMax),
    proScore: round1(proScore),
    proMax: round1(proMax),
    sections: SECTION_ORDER.map((k) => {
      const s = secMap.get(k)!;
      return { ...s, maxPoints: round1(s.maxPoints), earnedPoints: round1(s.earnedPoints) };
    }),
    bySubject: Array.from(subjMap.values()).map((s) => ({
      ...s,
      maxPoints: round1(s.maxPoints),
      earnedPoints: round1(s.earnedPoints),
    })),
    wrongQuestionIds,
  };
}

export function applyAnswerToState(
  prev: UserState,
  question: Question,
  rawUserAnswer: string,
  options?: { keepSnapshot?: boolean; autoMasterAfterStreak?: number }
): { next: UserState; isCorrect: boolean } {
  const userAnswer = normalizeUserAnswer(rawUserAnswer, question.type);
  const hasKey = Boolean(question.answer);
  const ok = hasKey ? isAnswerCorrect(question, userAnswer) : true;
  const now = Date.now();

  const nextRecords = {
    ...prev.records,
    [question.id]: {
      questionId: question.id,
      subject: question.subject,
      userAnswer,
      isCorrect: ok,
      ...(hasKey ? {} : { ungraded: true }),
      answeredAt: now,
    },
  };

  const nextWrongBook = { ...prev.wrongBook };
  if (hasKey && !ok) {
    const existing = nextWrongBook[question.id];
    const existingNote = prev.notes?.[question.id] ?? existing?.note ?? '';
    nextWrongBook[question.id] = {
      questionId: question.id,
      subject: question.subject,
      wrongCount: (existing?.wrongCount ?? 0) + 1,
      correctStreak: 0,
      lastWrongAnswer: userAnswer,
      lastWrongAt: now,
      mastered: false,
      note: existingNote,
      snapshot: options?.keepSnapshot ? question : existing?.snapshot,
    };
  } else if (hasKey && ok && nextWrongBook[question.id]) {
    const existing = nextWrongBook[question.id];
    const streak = (existing.correctStreak ?? 0) + 1;
    const threshold = options?.autoMasterAfterStreak ?? 2;
    nextWrongBook[question.id] = {
      ...existing,
      correctStreak: streak,
      mastered: existing.mastered || streak >= threshold,
    };
  }

  return {
    next: {
      ...prev,
      records: nextRecords,
      wrongBook: nextWrongBook,
    },
    isCorrect: ok,
  };
}
