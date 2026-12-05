import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import type { Manifest, MaterialFull, PredictionExam, Question } from '../src/types';

const DATA_DIR = path.resolve(__dirname, '../public/data');

describe('Extracted Dataset & 3 Prediction Exams Integrity', () => {
  const manifest: Manifest = JSON.parse(
    fs.readFileSync(path.join(DATA_DIR, 'manifest.json'), 'utf-8')
  );

  it('manifest matches all sharded question files with zero empty stems', () => {
    let total = 0;
    const allIds = new Set<string>();
    for (const s of manifest.subjects) {
      const file = path.join(DATA_DIR, 'questions', `${s.id}.json`);
      expect(fs.existsSync(file)).toBe(true);
      const qs: Question[] = JSON.parse(fs.readFileSync(file, 'utf-8'));
      expect(qs.length).toBe(s.count);
      total += qs.length;
      for (const q of qs) {
        expect(q.stem.trim().length).toBeGreaterThanOrEqual(4);
        expect(allIds.has(q.id)).toBe(false);
        allIds.add(q.id);
        if (q.type === 'single' || q.type === 'multi') {
          expect(q.options.length).toBeGreaterThanOrEqual(2);
        }
      }
    }
    expect(total).toBe(manifest.totalQuestions);
    expect(total).toBeGreaterThan(5000);
  });

  it('all study materials exist in sharded files and are watermark-free', () => {
    let total = 0;
    for (const s of manifest.subjects) {
      const file = path.join(DATA_DIR, 'materials', `${s.id}.json`);
      expect(fs.existsSync(file)).toBe(true);
      const mats: MaterialFull[] = JSON.parse(fs.readFileSync(file, 'utf-8'));
      total += mats.length;
      for (const m of mats) {
        expect(m.sections.length).toBeGreaterThan(0);
        const full = m.sections.map((sec) => sec.content).join('\n');
        expect(full).not.toContain('严正声明：本资料未授权任何天猫店');
        expect(full).not.toContain('cntop400');
      }
    }
    expect(total).toBe(manifest.totalMaterials);
    expect(total).toBeGreaterThanOrEqual(75);
  });

  it('3 prediction exams strictly follow SGCC 165-question / 100-point blueprint with 0 duplicates', () => {
    const exams: PredictionExam[] = JSON.parse(
      fs.readFileSync(path.join(DATA_DIR, 'prediction_exams.json'), 'utf-8')
    );
    expect(exams.length).toBe(3);

    const seenIds = new Set<string>();
    for (const exam of exams) {
      expect(exam.durationMinutes).toBe(180);
      expect(exam.questions.length).toBe(165);

      const counts: Record<string, number> = {};
      let sumPts = 0;
      let pubPts = 0;
      let proPts = 0;

      for (const q of exam.questions) {
        expect(seenIds.has(q.id)).toBe(false);
        seenIds.add(q.id);
        counts[q.section] = (counts[q.section] ?? 0) + 1;
        sumPts += q.points;
        if (q.section.startsWith('pub_')) pubPts += q.points;
        else proPts += q.points;

        expect(q.answer.length).toBeGreaterThan(0);
        if (q.section === 'pub_data') {
          expect(q.passage).toBeDefined();
          expect(q.passage?.table?.rows.length).toBeGreaterThanOrEqual(4);
        }
        if (q.type === 'single' || q.type === 'multi') {
          const keys = q.options.map((o) => o.key);
          for (const ch of q.answer) {
            expect(keys).toContain(ch);
          }
        }
      }

      expect(Math.round(sumPts * 10) / 10).toBe(100);
      expect(Math.round(pubPts * 10) / 10).toBe(20);
      expect(Math.round(proPts * 10) / 10).toBe(80);
      expect(counts.pub_single).toBe(30);
      expect(counts.pub_data).toBe(10);
      expect(counts.pro_single).toBe(70);
      expect(counts.pro_multi).toBe(25);
      expect(counts.pro_judge).toBe(30);
    }
    expect(seenIds.size).toBe(495);
  });
});
