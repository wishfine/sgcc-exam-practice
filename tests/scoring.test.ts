import { describe, it, expect } from 'vitest';
import {
  applyAnswerToState,
  gradePredictionExam,
  isAnswerCorrect,
  normalizeUserAnswer,
} from '../src/utils/scoring';
import {
  createInitialUserState,
  exportUserStateJSON,
  parseImportedUserState,
} from '../src/utils/storage';
import type { PredictionExam, Question } from '../src/types';

describe('Answer Normalization & Grading Rules', () => {
  it('normalizes multi-choice answers deterministically regardless of order or duplicates', () => {
    expect(normalizeUserAnswer('d, b a b', 'multi')).toBe('ABD');
    expect(normalizeUserAnswer('', 'multi')).toBe('');
  });

  it('normalizes judge answers across Chinese and symbol variants', () => {
    expect(normalizeUserAnswer('正确', 'judge')).toBe('√');
    expect(normalizeUserAnswer('对', 'judge')).toBe('√');
    expect(normalizeUserAnswer('错误', 'judge')).toBe('×');
    expect(normalizeUserAnswer('错', 'judge')).toBe('×');
  });

  it('enforces strict SGCC multi-choice rule (partial or extra selection is wrong)', () => {
    const q = { type: 'multi' as const, answer: 'ABC' };
    expect(isAnswerCorrect(q, 'CBA')).toBe(true);
    expect(isAnswerCorrect(q, 'AB')).toBe(false);
    expect(isAnswerCorrect(q, 'ABCD')).toBe(false);
    expect(isAnswerCorrect(q, '')).toBe(false);
  });

  it('handles empty/unanswered questions safely', () => {
    expect(isAnswerCorrect({ type: 'single', answer: '' }, 'A')).toBe(false);
    expect(isAnswerCorrect({ type: 'single', answer: 'A' }, '')).toBe(false);
  });

  it('automatically tracks wrong book and masters after 2 consecutive correct answers', () => {
    const q: Question = {
      id: 'q_test_1',
      type: 'single',
      subject: 'ds',
      stem: '完全二叉树节点计算测试',
      options: [
        { key: 'A', text: '6' },
        { key: 'B', text: '7' },
      ],
      answer: 'B',
      explanation: 'log2(65)+1 = 7',
      sources: ['s1'],
      sourceNames: ['test'],
    };

    let state = createInitialUserState();
    // Wrong attempt -> recorded in wrongBook
    const r1 = applyAnswerToState(state, q, 'A', { keepSnapshot: true });
    expect(r1.isCorrect).toBe(false);
    expect(r1.next.wrongBook[q.id]?.wrongCount).toBe(1);
    expect(r1.next.wrongBook[q.id]?.mastered).toBe(false);
    expect(r1.next.wrongBook[q.id]?.snapshot?.id).toBe(q.id);

    // Second wrong attempt -> increments wrongCount
    const r2 = applyAnswerToState(r1.next, q, 'A');
    expect(r2.next.wrongBook[q.id]?.wrongCount).toBe(2);
    expect(r2.next.wrongBook[q.id]?.correctStreak).toBe(0);

    // First correct -> streak 1, still active
    const r3 = applyAnswerToState(r2.next, q, 'B');
    expect(r3.isCorrect).toBe(true);
    expect(r3.next.wrongBook[q.id]?.correctStreak).toBe(1);
    expect(r3.next.wrongBook[q.id]?.mastered).toBe(false);

    // Second consecutive correct -> auto-mastered!
    const r4 = applyAnswerToState(r3.next, q, 'B');
    expect(r4.next.wrongBook[q.id]?.correctStreak).toBe(2);
    expect(r4.next.wrongBook[q.id]?.mastered).toBe(true);
  });

  it('grades a prediction exam accurately across public and pro sections', () => {
    const mockExam: PredictionExam = {
      id: 'mock',
      title: 'Mock',
      subtitle: '',
      badge: '',
      focus: '',
      durationMinutes: 180,
      totalPoints: 3.5,
      totalQuestions: 5,
      questions: [
        { id: '1', num: 1, section: 'pub_single', points: 0.5, type: 'single', subject: 'culture', stem: 's1', options: [], answer: 'A', explanation: '', sources: [], sourceNames: [] },
        { id: '2', num: 2, section: 'pub_data', points: 0.5, type: 'single', subject: 'aptitude', stem: 's2', options: [], answer: 'B', explanation: '', sources: [], sourceNames: [] },
        { id: '3', num: 3, section: 'pro_single', points: 1.0, type: 'single', subject: 'ds', stem: 's3', options: [], answer: 'C', explanation: '', sources: [], sourceNames: [] },
        { id: '4', num: 4, section: 'pro_multi', points: 1.0, type: 'multi', subject: 'net', stem: 's4', options: [], answer: 'AB', explanation: '', sources: [], sourceNames: [] },
        { id: '5', num: 5, section: 'pro_judge', points: 0.5, type: 'judge', subject: 'os', stem: 's5', options: [], answer: '√', explanation: '', sources: [], sourceNames: [] },
      ],
    };

    const report = gradePredictionExam(mockExam, {
      '1': 'A',     // +0.5 pub
      '2': 'C',     // wrong pub
      '3': 'C',     // +1.0 pro
      '4': 'A',     // partial multi -> 0!
      '5': '√',     // +0.5 pro
    });
    expect(report.totalScore).toBe(2.0);
    expect(report.publicScore).toBe(0.5);
    expect(report.publicMax).toBe(1.0);
    expect(report.proScore).toBe(1.5);
    expect(report.proMax).toBe(2.5);
    expect(report.wrongQuestionIds).toEqual(['2', '4']);
  });

  it('marks keyless questions as ungraded without adding to wrongBook', () => {
    const q: Question = {
      id: 'q_no_key',
      type: 'single',
      subject: 'ds',
      stem: '无标准答案自测题',
      options: [{ key: 'A', text: '选项A' }, { key: 'B', text: '选项B' }],
      answer: '',
      explanation: '',
      sources: ['s_noans'],
      sourceNames: ['2022计算机类模拟卷一'],
    };
    const state = createInitialUserState();
    const res = applyAnswerToState(state, q, 'A');
    expect(res.next.records[q.id]?.ungraded).toBe(true);
    expect(res.next.wrongBook[q.id]).toBeUndefined();
  });

  it('round-trips exported state JSON, rejects null/array payloads, and migrates legacy notes', () => {
    const state = createInitialUserState();
    state.readMaterials.push('mat_1');
    state.notes['q_1'] = '核心口诀';
    const json = exportUserStateJSON(state);
    const restored = parseImportedUserState(json);
    expect(restored).not.toBeNull();
    expect(restored?.readMaterials).toEqual(['mat_1']);
    expect(restored?.notes['q_1']).toBe('核心口诀');

    // Legacy backup with note only in wrongBook migrates into top-level notes
    const legacy = JSON.stringify({
      records: {},
      wrongBook: {
        q_old: {
          questionId: 'q_old',
          subject: 'ds',
          wrongCount: 1,
          correctStreak: 0,
          lastWrongAnswer: 'A',
          lastWrongAt: 1,
          mastered: false,
          note: '旧版错题笔记',
        },
      },
      theme: 'invalid_theme',
      examTargetISO: 'not-a-date',
    });
    const migrated = parseImportedUserState(legacy);
    expect(migrated).not.toBeNull();
    expect(migrated?.notes['q_old']).toBe('旧版错题笔记');
    expect(migrated?.theme).toBe('light');
    expect(Number.isNaN(new Date(migrated!.examTargetISO).getTime())).toBe(false);

    // Malformed / null / array payloads MUST be rejected cleanly
    expect(parseImportedUserState('not valid json')).toBeNull();
    expect(parseImportedUserState('{"foo": 123}')).toBeNull();
    expect(parseImportedUserState('{"records": null, "wrongBook": null}')).toBeNull();
    expect(parseImportedUserState('{"records": [], "wrongBook": []}')).toBeNull();
    expect(parseImportedUserState('null')).toBeNull();
  });
});
