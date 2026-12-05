import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import type { Manifest, MaterialFull, PredictionExam, Question } from '../src/types';

const DATA_DIR = path.resolve(__dirname, '../public/data');

describe('Extracted Dataset & 3 Prediction Exams Integrity', () => {
  const manifest: Manifest = JSON.parse(
    fs.readFileSync(path.join(DATA_DIR, 'manifest.json'), 'utf-8')
  );

  it('manifest matches all sharded question files with strict option/answer integrity', () => {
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
          const keys = q.options.map((o) => o.key);
          expect(new Set(keys).size).toBe(keys.length);
          for (const o of q.options) {
            expect(o.text.trim().length).toBeGreaterThan(0);
            expect(o.text).not.toMatch(/答案及解析|【答案】|【解析】/);
          }
          if (q.answer) {
            for (const ch of q.answer) {
              expect(keys).toContain(ch);
            }
            if (q.type === 'single') expect(q.answer.length).toBe(1);
            if (q.type === 'multi') expect(q.answer.length).toBeGreaterThanOrEqual(2);
          }
        }
        if (q.type === 'judge' && q.answer) {
          expect(['√', '×']).toContain(q.answer);
        }
        if (q.answer) {
          expect(q.explanation).not.toContain('原资料未附标准答案');
        }
      }
    }
    expect(total).toBe(manifest.totalQuestions);
    expect(total).toBeGreaterThan(6400);
  });

  it('all study materials exist in sharded files, are watermark-free, and properly categorized', () => {
    let total = 0;
    let foundDistributed = false;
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
        if (m.title.includes('分布式数据处理基础')) {
          foundDistributed = true;
          expect(m.subject).toBe('newtech');
          expect(m.category).toBe('信息新技术考点精析');
        }
      }
    }
    expect(foundDistributed).toBe(true);
    expect(total).toBe(manifest.totalMaterials);
    expect(total).toBeGreaterThanOrEqual(78);
  });

  it('3 prediction exams strictly follow SGCC 165-question / 100-point blueprint with 0 duplicates and 0 quality defects', () => {
    const exams: PredictionExam[] = JSON.parse(
      fs.readFileSync(path.join(DATA_DIR, 'prediction_exams.json'), 'utf-8')
    );
    expect(exams.length).toBe(3);

    const watermarkRe = /中公|师说|严正声明|微信\d|扫码|QQ群|qq群|cnto[pn]|aznznogoa|diyikaoshi|公考事业|免费交流|答案及解析|【答案】|【解析】/i;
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
        const combined = `${q.stem} ${q.explanation} ${q.options.map((o) => o.text).join(' ')}`;
        expect(combined).not.toMatch(watermarkRe);
        expect(q.explanation).not.toContain('原资料未附标准答案');

        if (q.section === 'pub_data') {
          expect(q.passage).toBeDefined();
          expect(q.passage?.table?.rows.length).toBeGreaterThanOrEqual(4);
        }
        if (q.type === 'single' || q.type === 'multi') {
          const keys = q.options.map((o) => o.key);
          for (const ch of q.answer) {
            expect(keys).toContain(ch);
          }
          if (q.explanation) {
            const m = q.explanation.match(/(?:故选|本题选|正确答案[为是]|答案选|因此，?选择)\s*([A-F]{1,6})(?![a-zA-Z0-9、和与及])/);
            if (m) {
              const expAns = Array.from(new Set(m[1].split(''))).sort().join('');
              expect(expAns).toBe(q.answer);
            }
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
