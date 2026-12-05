import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import path from 'node:path';
import type { Manifest, MaterialFull, PredictionExam, Question } from '../src/types';

const DATA_DIR = path.resolve(__dirname, '../public/data');
const PUA_RE = /[\ue000-\uf8ff\ufffd]/;
const SEAL_CHAR_RE = /(?:^|\s)[密封线装订](?:\s|$|[（(])/;
const EMBEDDED_OPT_RE = /(?:\s|^)[A-F][.、．：:]\s*\S/;
const JUDGE_OPT_LEAK_RE = /[A-F4][.、．：:]\s*(?:正|错|对)|B[.、．]错误|A[.、．]正确|（\s*>/;
const LEAK_EXP_RE = /(?:解析\s*[：:]|解断\s*[：:]|简案|简茶|备案|答采|济案|签案|簽案|简答题|填空题|论述题)/;
const BROKEN_ROMAN_OCR_RE =
  /和川(?![\u4e00-\u9fa5])|[I1l|]\s*[，,、]\s*川(?![\u4e00-\u9fa5])|仅\s*[|！!]|仅\s*[I1l|]+\s*[和与及]\s*[|！!"川]|(?<![A-Za-z0-9"])"[.．、]\s*[\u4e00-\u9fa5]|1\s*[，,、]\s*"(?:\s*[，,、]|$)|"\s*[，,、]\s*"(?:\s*$|[，,、])|[I1l|]\s*[，,、和与及]\s*"(?:\s*$|[，,、和与及])|[|]\s*[1I]|[1I]\s*[|]|(?<![A-Za-z0-9])(?:1I|Il|lI)(?![A-Za-z0-9])|(?<![A-Za-z])l\s*[,，、]\s*I|和\s*[氏皿](?:\s|$)|皿\s*[，,、和与及]|山I|(?:仅\s*)?(?:(?<![A-Za-zI])I[、，,和\s]+I(?![A-Za-zIV])|(?<![A-Za-zI])II[、，,和\s]+II(?![A-Za-zI])|(?<![A-Za-zI])III[、，,和\s]+III(?![A-Za-zI]))/;
const OCR_TYPO_RE =
  /插\s*人|撒销|logzn|链是存储|\bDMIL\b|正确的的是|倾序|之闸|数据除|输人|人栈|闷桥|汁算机|二义树|叶于|最名为|週路|逋路|两段所协议|NetBI0S|（I0S）|(?<![A-Za-z0-9])(?:0S\s*I|1\/O)(?![A-Za-z0-9])/;
const CHOICE_LIKE_JUDGE_RE = /(?:是|为|有|指|称为|属于|包括)\s*[（(]\s*[）)]\s*[。.?？]?$/;
const DIAGRAM_REF_EXP_RE = /如下图|如图|见下图|由上图|如上图|左图|右图/;
const BANK_WATERMARK_RE =
  /费资料|资贷料|送秒杀|这秒杀|造秒杀|达秒杀|遠秒杀|抄杀|秒余|秒汆|注秒茶|道秒茶|多余技|事业资料|非业资料|罪业资料|业發料|产料下|资料下载|资料下[载报致我杀秋說楼鞍]|公众号|公众[多步乡时台行出分片吵等了]|会众多|公们步|第一考试[网区]|diyik|diyih|dirik|giyik|yikaos|yika0sh|kaoshi|kapshi|ka0shi|agsh3|gti\.cn|gsti\.cn|书i\.en|eyilai|tlai|ilais|ilnis|ilai8|betuCn|1041-Cn|技卫|技上|技防|技吗|技門|Jsiain|cy2a08|1C1ni8|1ni8|103ni8|xlni8|yilni8|站送提|这书就|跟个\s*報|e設个\s*報|wn\s+线\s+Les|中公[·•]?国企|中公金融|中公教育|师说教育|严正声明|翻印必究|盗用必究|正版授权|大学生求职|cnto[pn]|aznznogoa|qq群|q9群|免费交流|领密卷|报名专线|微信[12]/i;
const PRED_WATERMARK_RE =
  /费资料|资贷料|秒杀|抄杀|秒余|秒汆|注秒茶|道秒茶|多余技|事业资料|非业资料|罪业资料|业發料|产料下|资料下载|公众号|公众[多步乡时台行出分片吵等了]|会众多|公们步|第一考试[网区]|diyik|diyih|dirik|giyik|yikaos|yika0sh|kaoshi|kapshi|ka0shi|agsh3|gti\.cn|gsti\.cn|书i\.en|eyilai|tlai|ilais|ilnis|ilai8|betuCn|1041-Cn|技卫|技上|技防|技吗|技門|Jsiain|cy2a08|1C1ni8|1ni8|103ni8|xlni8|yilni8|站送提|这书就|跟个\s*報|e設个\s*報|wn\s+线\s+Les|中公|师说|严正声明|微信\d|扫码|QQ群|qq群|cnto[pn]|aznznogoa|免费交流|答案及解析|【答案】|【解析】/i;

describe('Extracted Dataset & 3 Prediction Exams Integrity', () => {
  const manifest: Manifest = JSON.parse(
    fs.readFileSync(path.join(DATA_DIR, 'manifest.json'), 'utf-8')
  );

  it('manifest matches all sharded question files with strict option/answer/PUA/watermark/subject integrity', () => {
    let total = 0;
    const allIds = new Set<string>();
    const subjectSpotChecks = new Map<string, string[]>([
      ['数据库系统的数据独立性是指', []],
      ['串行总线与并行总线相比', []],
      ['一兆(1M)主存容量可表示成', []],
      ['关系模式设计不当所引起的问题', []],
      ['子模式 DDL 用来描述', []],
      ['1000BaseLX 使用的传输介质是', []],
      ['文件控制块(FCB)', []],
      ['任务作业的 JCB 就连成一串', []],
      ['关于数据仓库的描述正确的是', []],
      ['数据操纵语言（DML）的基本功能中', []],
    ]);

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

        for (const [needle, list] of subjectSpotChecks.entries()) {
          if (q.stem.includes(needle)) list.push(q.subject);
        }

        // Zero PUA symbols, zero seal margin chars, zero OCR watermarks & zero normalized OCR typos across the entire bank
        expect(q.stem).not.toMatch(PUA_RE);
        expect(q.explanation).not.toMatch(PUA_RE);
        expect(q.stem).not.toMatch(SEAL_CHAR_RE);
        expect(q.explanation).not.toMatch(SEAL_CHAR_RE);
        expect(q.stem).not.toMatch(BANK_WATERMARK_RE);
        expect(q.explanation).not.toMatch(BANK_WATERMARK_RE);
        expect(q.stem).not.toMatch(OCR_TYPO_RE);
        expect(q.explanation).not.toMatch(OCR_TYPO_RE);
        if (q.explanation.length > 10 && !/由第\s*\d+\s*题解析可知/.test(q.explanation)) {
          expect(q.explanation.slice(4)).not.toMatch(LEAK_EXP_RE);
        }

        if (q.type === 'single' || q.type === 'multi') {
          expect(q.options.length).toBeGreaterThanOrEqual(2);
          const keys = q.options.map((o) => o.key);
          expect(new Set(keys).size).toBe(keys.length);
          for (const o of q.options) {
            expect(o.text.trim().length).toBeGreaterThan(0);
            expect(o.text).not.toMatch(/答案及解析|【答案】|【解析】/);
            expect(o.text).not.toMatch(PUA_RE);
            expect(o.text).not.toMatch(SEAL_CHAR_RE);
            expect(o.text).not.toMatch(BANK_WATERMARK_RE);
            expect(o.text).not.toMatch(OCR_TYPO_RE);
            expect(o.text).not.toMatch(EMBEDDED_OPT_RE);
          }
          if (q.answer) {
            for (const ch of q.answer) {
              expect(keys).toContain(ch);
            }
            if (q.type === 'single') expect(q.answer.length).toBe(1);
            if (q.type === 'multi') expect(q.answer.length).toBeGreaterThanOrEqual(2);
          }
        }
        if (q.type === 'judge') {
          expect(q.stem).not.toMatch(JUDGE_OPT_LEAK_RE);
          if (q.answer) {
            expect(['√', '×']).toContain(q.answer);
          }
        }
        if (q.answer) {
          expect(q.explanation).not.toContain('原资料未附标准答案');
        }
      }
    }

    // Verify previously misclassified items are now under their true subjects
    expect(subjectSpotChecks.get('数据库系统的数据独立性是指')).toContain('db');
    expect(subjectSpotChecks.get('数据库系统的数据独立性是指')?.every((s) => s === 'db')).toBe(true);
    expect(subjectSpotChecks.get('串行总线与并行总线相比')).toEqual(['coa']);
    expect(subjectSpotChecks.get('一兆(1M)主存容量可表示成')).toEqual(['coa']);
    expect(subjectSpotChecks.get('关系模式设计不当所引起的问题')).toEqual(['db']);
    expect(subjectSpotChecks.get('子模式 DDL 用来描述')).toEqual(['db']);
    expect(subjectSpotChecks.get('1000BaseLX 使用的传输介质是')).toEqual(['net']);
    expect(subjectSpotChecks.get('文件控制块(FCB)')).toEqual(['os']);
    expect(subjectSpotChecks.get('任务作业的 JCB 就连成一串')).toEqual(['os']);
    expect(subjectSpotChecks.get('关于数据仓库的描述正确的是')).toEqual(['db']);
    expect(subjectSpotChecks.get('数据操纵语言（DML）的基本功能中')).toEqual(['db']);

    expect(total).toBe(manifest.totalQuestions);
    expect(total).toBeGreaterThan(6400);
  });

  it('all study materials exist in sharded files, are watermark-free & PUA-free, and properly categorized', () => {
    let total = 0;
    let foundDistributed = false;
    for (const s of manifest.subjects) {
      const file = path.join(DATA_DIR, 'materials', `${s.id}.json`);
      expect(fs.existsSync(file)).toBe(true);
      const mats: MaterialFull[] = JSON.parse(fs.readFileSync(file, 'utf-8'));
      total += mats.length;
      for (const m of mats) {
        expect(m.sections.length).toBeGreaterThan(0);
        const full = m.sections.map((sec) => `${sec.heading}\n${sec.content}`).join('\n');
        expect(full).not.toContain('严正声明：本资料未授权任何天猫店');
        expect(full).not.toContain('cntop400');
        expect(full).not.toContain('查询本资料正版授权');
        expect(full).not.toMatch(PUA_RE);
        expect(full).not.toMatch(BANK_WATERMARK_RE);
        expect(full).not.toMatch(OCR_TYPO_RE);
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

  it('3 prediction exams strictly follow SGCC 165-question / 100-point blueprint with 0 defects and 100% explanations', () => {
    const exams: PredictionExam[] = JSON.parse(
      fs.readFileSync(path.join(DATA_DIR, 'prediction_exams.json'), 'utf-8')
    );
    expect(exams.length).toBe(3);

    const seenIds = new Set<string>();
    const seenPrefixes = new Set<string>();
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
        const normStem = q.stem.replace(/[\s()（）【】[\].,。，、：:？?！!"'“”‘’_—-]+/g, '').toLowerCase();
        const pref = normStem.slice(0, 22);
        if (pref.length >= 16) {
          expect(seenPrefixes.has(pref)).toBe(false);
          seenPrefixes.add(pref);
        }
        counts[q.section] = (counts[q.section] ?? 0) + 1;
        sumPts += q.points;
        if (q.section.startsWith('pub_')) pubPts += q.points;
        else proPts += q.points;

        expect(q.answer.length).toBeGreaterThan(0);
        // 100% explanation coverage across all 495 prediction questions
        expect(q.explanation.trim().length).toBeGreaterThanOrEqual(12);
        expect(q.explanation).not.toContain('原资料未附标准答案');

        // Zero PUA, zero seal chars, zero leaked explanations, zero OCR watermark fragments,
        // zero broken Roman-numeral OCR patterns & zero OCR typos across all 495 prediction questions
        expect(q.explanation).not.toMatch(LEAK_EXP_RE);
        expect(q.explanation).not.toMatch(DIAGRAM_REF_EXP_RE);
        const fields = [q.stem, q.explanation, ...q.options.map((o) => o.text)];
        for (const ft of fields) {
          expect(ft).not.toMatch(PUA_RE);
          expect(ft).not.toMatch(SEAL_CHAR_RE);
          expect(ft).not.toMatch(PRED_WATERMARK_RE);
          expect(ft).not.toMatch(BROKEN_ROMAN_OCR_RE);
          expect(ft).not.toMatch(OCR_TYPO_RE);
        }

        if (q.section === 'pub_data') {
          expect(q.passage).toBeDefined();
          expect(q.passage?.table?.rows.length).toBeGreaterThanOrEqual(4);
        }
        if (q.type === 'single' || q.type === 'multi') {
          const keys = q.options.map((o) => o.key);
          expect(keys).toEqual(['A', 'B', 'C', 'D']);
          for (const o of q.options) {
            expect(o.text).not.toMatch(EMBEDDED_OPT_RE);
            expect(o.text.trim()).not.toBe(o.key);
          }
          for (const ch of q.answer) {
            expect(keys).toContain(ch);
          }
          if (q.explanation) {
            const m = q.explanation.match(/(?:故选|本题选|正确答案[为是]|答案选|因此，?选择)\s*([A-F]{1,6})(?![a-zA-Z0-9、和与及])/);
            if (m) {
              const expAns = Array.from(new Set(m[1].split(''))).sort().join('');
              expect(expAns).toBe(q.answer);
            }
            if (q.type === 'single') {
              const m2 = q.explanation.match(/(?:故|，|,)\s*([A-D])\s*选项正确/);
              if (m2) {
                expect(m2[1]).toBe(q.answer);
              }
            }
          }
        }
        if (q.type === 'judge') {
          expect(q.stem).not.toMatch(JUDGE_OPT_LEAK_RE);
          expect(q.stem.trim()).not.toMatch(CHOICE_LIKE_JUDGE_RE);
          expect(['√', '×']).toContain(q.answer);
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

  it('regression guards accurately detect corrupted Roman-numeral OCR & OCR typos without false positives', () => {
    const brokenRomanSamples = [
      '1.用户登录成功；I.设备分配；".启动程序执行。',
      'I，II和"',
      'II 和川',
      'I 和川',
      'I.提高 CPU 时钟频率|1.优 化数据通路结构川，对程序进行编译优化',
      '仅|和II',
      '仅|1和川',
      '仅1和！',
      '1，"，"',
      '仅 II、II',
      '1、1I、"、N',
    ];
    for (const s of brokenRomanSamples) {
      expect(s).toMatch(BROKEN_ROMAN_OCR_RE);
    }

    const validRomanAndProseSamples = [
      '仅 I、II',
      '仅 I、III 和 IV',
      'I、II 和 III',
      '仅Ⅰ、Ⅱ',
      '四川',
      '张北-胜利、川渝特高压交流',
      '鲁菜、粤菜和川菜',
      '“双高”、“双碳”',
      'INSERT INTO test1 VALUES(1,"abc")',
    ];
    for (const s of validRomanAndProseSamples) {
      expect(s).not.toMatch(BROKEN_ROMAN_OCR_RE);
    }

    const ocrTypoSamples = [
      '插人新数据',
      '插 人点',
      '撒销原语',
      'O（nlogzn）',
      '链是存储',
      '数据操纵语言（DMIL）',
      '正确的的是',
      '实现倾序',
      '非关系数据库之闸',
      'NOSQL，数据除通常用于分布式系统',
    ];
    for (const s of ocrTypoSamples) {
      expect(s).toMatch(OCR_TYPO_RE);
    }

    const cleanTypoSamples = [
      '插入新数据',
      '撤销原语',
      'O(nlog2n)',
      '链式存储',
      '数据操纵语言（DML）',
      '正确的是',
      '实现顺序',
      '非关系数据库之间',
      '数据库通常用于分布式系统',
    ];
    for (const s of cleanTypoSamples) {
      expect(s).not.toMatch(OCR_TYPO_RE);
    }
  });
});
