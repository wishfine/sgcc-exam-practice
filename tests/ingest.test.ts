import { describe, it, expect, afterEach } from 'vitest';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import type { Manifest, Question } from '../src/types';

const SCRIPT_PATH = path.resolve(__dirname, '../scripts/ingest_web_questions.py');
const REAL_MANIFEST_PATH = path.resolve(__dirname, '../public/data/manifest.json');

const tempDirs: string[] = [];

function createFixtureWorkspace() {
  const tmpRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'sgcc-ingest-test-'));
  tempDirs.push(tmpRoot);

  const dataDir = path.join(tmpRoot, 'data');
  const qDir = path.join(dataDir, 'questions');
  fs.mkdirSync(qDir, { recursive: true });

  const realManifest: Manifest = JSON.parse(fs.readFileSync(REAL_MANIFEST_PATH, 'utf-8'));

  const seedDs: Question[] = [
    {
      id: 'q_seed_ds_1',
      type: 'single',
      subject: 'ds',
      stem: '快速排序在平均情况下的时间复杂度为（ ）。',
      options: [
        { key: 'A', text: 'O(n)' },
        { key: 'B', text: 'O(nlog2n)' },
        { key: 'C', text: 'O(n^2)' },
        { key: 'D', text: 'O(log2n)' },
      ],
      answer: 'B',
      explanation: '快速排序的平均时间复杂度为 O(nlog2n)，最坏情况为 O(n^2)。',
      sources: ['src_seed'],
      sourceNames: ['基础题库'],
    },
  ];

  const subjectSeeds: Record<string, Question[]> = {
    ds: seedDs,
    net: [],
    os: [],
    coa: [],
    db: [],
    newtech: [],
    culture: [],
    aptitude: [],
  };

  for (const [sid, list] of Object.entries(subjectSeeds)) {
    fs.writeFileSync(path.join(qDir, `${sid}.json`), JSON.stringify(list), 'utf-8');
  }

  const fixtureManifest: Manifest = {
    totalQuestions: 1,
    rawQuestions: 1,
    answeredQuestions: 1,
    totalMaterials: 0,
    totalSourceFiles: 1,
    typeCounts: { single: 1 },
    subjects: realManifest.subjects.map((s) => ({
      ...s,
      count: s.id === 'ds' ? 1 : 0,
    })),
    sources: [
      {
        id: 'src_seed',
        name: '基础题库',
        group: '基础',
        relPath: 'seed.json',
        rawCount: 1,
        count: 1,
        subjects: ['ds'],
      },
    ],
    materials: [],
  };

  fs.writeFileSync(
    path.join(dataDir, 'manifest.json'),
    JSON.stringify(fixtureManifest, null, 2),
    'utf-8'
  );

  const ledgerPath = path.join(tmpRoot, 'web_collected_questions.json');
  fs.writeFileSync(ledgerPath, '[]', 'utf-8');

  return { tmpRoot, dataDir, qDir, ledgerPath };
}

function runIngest(args: string[]) {
  const stdout = execFileSync('python3', [SCRIPT_PATH, ...args], {
    encoding: 'utf-8',
  });
  return JSON.parse(stdout);
}

afterEach(() => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop()!;
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

describe('Incremental Web Question Ingestion Pipeline', () => {
  it('accepts valid single/multi/judge candidates, skips exact & near duplicates, and rejects dirty items', () => {
    const { tmpRoot, dataDir, qDir, ledgerPath } = createFixtureWorkspace();
    const candidatesPath = path.join(tmpRoot, 'candidates.json');

    const candidates = [
      // 1. Valid single (culture)
      {
        type: 'single',
        subject: 'culture',
        stem: '国家电网有限公司“一体四翼”发展布局中的“一体”是指（ ）。',
        options: [
          { key: 'A', text: '电网业务' },
          { key: 'B', text: '金融业务' },
          { key: 'C', text: '国际业务' },
          { key: 'D', text: '装备制造' },
        ],
        answer: 'A',
        explanation: '国家电网“一体四翼”高质量发展布局中，“一体”是指电网业务，“四翼”包括金融、支撑产业、国际化与装备制造。',
        originUrl: 'https://example.com/sgcc-1',
      },
      // 2. Valid multi (net)
      {
        type: 'multi',
        subject: 'net',
        stem: '下列协议中工作在 TCP/IP 模型应用层的有（ ）。',
        options: [
          { key: 'A', text: 'HTTP' },
          { key: 'B', text: 'DNS' },
          { key: 'C', text: 'SMTP' },
          { key: 'D', text: 'ARP' },
        ],
        answer: 'CBA', // unsorted -> should normalize to ABC
        explanation: 'HTTP、DNS、SMTP 均工作在应用层，而 ARP 工作在网络接口层/网络层之间。',
      },
      // 3. Valid judge (os)
      {
        type: 'judge',
        subject: 'os',
        stem: '在请求分页存储管理系统中，页面置换算法中的 LRU 算法可能会产生 Belady 异常。',
        options: [],
        answer: 'F', // should normalize to ×
        explanation: 'LRU 属于栈类算法，满足包含性质，不会出现 Belady 异常；FIFO 算法才会出现 Belady 异常。',
      },
      // 4. Exact duplicate of seed DS question
      {
        type: 'single',
        subject: 'ds',
        stem: '快速排序在平均情况下的时间复杂度为（ ）。',
        options: [
          { key: 'A', text: 'O(n)' },
          { key: 'B', text: 'O(nlog2n)' },
          { key: 'C', text: 'O(n^2)' },
          { key: 'D', text: 'O(log2n)' },
        ],
        answer: 'B',
        explanation: '快速排序的平均时间复杂度为 O(nlog2n)，这是经典算法基础考点。',
      },
      // 5. Near-duplicate of seed DS question (SequenceMatcher >= 0.85)
      {
        type: 'single',
        subject: 'ds',
        stem: '快速排序算法在平均情况下的时间复杂度是（ ）。',
        options: [
          { key: 'A', text: 'O(n)' },
          { key: 'B', text: 'O(nlog2n)' },
          { key: 'C', text: 'O(n^2)' },
          { key: 'D', text: 'O(log2n)' },
        ],
        answer: 'B',
        explanation: '快速排序平均情况下时间复杂度为 O(nlog2n)，最坏为平方级复杂度。',
      },
      // 6. Duplicate within the SAME batch (matches candidate #1)
      {
        type: 'single',
        subject: 'culture',
        stem: '国家电网有限公司“一体四翼”发展布局中的“一体”是指（ ）。',
        options: [
          { key: 'A', text: '电网业务' },
          { key: 'B', text: '金融业务' },
          { key: 'C', text: '国际业务' },
          { key: 'D', text: '装备制造' },
        ],
        answer: 'A',
        explanation: '重复题目不应重复入库，应该被批内去重拦截。',
      },
      // 7. Dirty: watermark in stem
      {
        type: 'single',
        subject: 'coa',
        stem: '关注公众号免费资料：CPU 中负责指令译码的部件是（ ）。',
        options: [
          { key: 'A', text: '控制器' },
          { key: 'B', text: '运算器' },
          { key: 'C', text: '寄存器' },
          { key: 'D', text: '总线' },
        ],
        answer: 'A',
        explanation: '指令译码器位于 CPU 的控制器内部，负责解析当前指令的操作码。',
      },
      // 8. Dirty: PUA char
      {
        type: 'single',
        subject: 'coa',
        stem: '计算机中总线带宽等于总线宽度\uf0b4总线频率。',
        options: [
          { key: 'A', text: '正确' },
          { key: 'B', text: '错误' },
          { key: 'C', text: '不确定' },
          { key: 'D', text: '视情况而定' },
        ],
        answer: 'A',
        explanation: '总线带宽与总线位宽和工作频率成正比，这里包含未转义 PUA 字符应被拦截。',
      },
      // 9. Dirty: embedded option label
      {
        type: 'single',
        subject: 'db',
        stem: 'SQL 语言中用于删除基本表结构的语句是（ ）。',
        options: [
          { key: 'A', text: 'DELETE' },
          { key: 'B', text: 'DROP TABLE D.TRUNCATE' },
          { key: 'C', text: 'ALTER' },
          { key: 'D', text: 'REMOVE' },
        ],
        answer: 'B',
        explanation: 'DROP TABLE 用于彻底删除基本表的定义及其中存储的数据。',
      },
      // 10. Dirty: invalid answer key + short explanation
      {
        type: 'single',
        subject: 'db',
        stem: '关系模型中主码的属性取值不能为空，这体现了哪一类完整性约束？',
        options: [
          { key: 'A', text: '实体完整性' },
          { key: 'B', text: '参照完整性' },
          { key: 'C', text: '用户定义完整性' },
          { key: 'D', text: '域完整性' },
        ],
        answer: 'E',
        explanation: '太短了',
      },
    ];

    fs.writeFileSync(candidatesPath, JSON.stringify(candidates), 'utf-8');

    const summary = runIngest([
      candidatesPath,
      '--batch-tag',
      '2026-12-07',
      '--data-dir',
      dataDir,
      '--ledger',
      ledgerPath,
    ]);

    expect(summary.received).toBe(10);
    expect(summary.accepted).toBe(3);
    expect(summary.duplicates_skipped).toBe(3);
    expect(summary.invalid_rejected).toBe(4);
    expect(summary.total_questions_after).toBe(4);
    expect(summary.by_subject).toEqual({ culture: 1, net: 1, os: 1 });

    // Verify shards updated cleanly
    const cultureQs: Question[] = JSON.parse(fs.readFileSync(path.join(qDir, 'culture.json'), 'utf-8'));
    const netQs: Question[] = JSON.parse(fs.readFileSync(path.join(qDir, 'net.json'), 'utf-8'));
    const osQs: Question[] = JSON.parse(fs.readFileSync(path.join(qDir, 'os.json'), 'utf-8'));

    expect(cultureQs.length).toBe(1);
    expect(cultureQs[0].id.startsWith('q_web_')).toBe(true);
    expect(cultureQs[0].sources).toEqual(['src_web_incremental']);
    expect(cultureQs[0].sourceNames).toEqual(['全网定时增量题库（2026-12-07）']);

    expect(netQs.length).toBe(1);
    expect(netQs[0].answer).toBe('ABC');

    expect(osQs.length).toBe(1);
    expect(osQs[0].answer).toBe('×');
    expect(osQs[0].options).toEqual([]);

    // Verify manifest updated cleanly
    const updatedManifest: Manifest = JSON.parse(
      fs.readFileSync(path.join(dataDir, 'manifest.json'), 'utf-8')
    );
    expect(updatedManifest.totalQuestions).toBe(4);
    expect(updatedManifest.answeredQuestions).toBe(4);
    const webSrc = updatedManifest.sources.find((s) => s.id === 'src_web_incremental');
    expect(webSrc).toBeDefined();
    expect(webSrc?.name).toBe('全网定时增量题库');
    expect(webSrc?.count).toBe(3);
    expect(webSrc?.subjects).toEqual(['culture', 'net', 'os']);

    // Verify ledger persisted
    const ledger = JSON.parse(fs.readFileSync(ledgerPath, 'utf-8'));
    expect(ledger.length).toBe(3);
  });

  it('supports --dry-run without mutating shards/manifest/ledger and --rebuild-only idempotently', () => {
    const { tmpRoot, dataDir, qDir, ledgerPath } = createFixtureWorkspace();
    const candidatesPath = path.join(tmpRoot, 'candidates.json');

    const candidate = [
      {
        type: 'single',
        subject: 'newtech',
        stem: '国家电网“光明电力大模型”属于以下哪类人工智能技术？',
        options: [
          { key: 'A', text: '千亿级多模态大模型' },
          { key: 'B', text: '单模态决策树模型' },
          { key: 'C', text: '传统专家规则库' },
          { key: 'D', text: '静态线性回归模型' },
        ],
        answer: 'A',
        explanation: '光明电力大模型是我国电力行业首个千亿级多模态人工智能大模型。',
      },
    ];
    fs.writeFileSync(candidatesPath, JSON.stringify(candidate), 'utf-8');

    // Dry run should report accepted=1 without mutating files
    const drySummary = runIngest([
      candidatesPath,
      '--batch-tag',
      '2026-12-07',
      '--dry-run',
      '--data-dir',
      dataDir,
      '--ledger',
      ledgerPath,
    ]);
    expect(drySummary.dry_run).toBe(true);
    expect(drySummary.accepted).toBe(1);
    expect(drySummary.total_questions_after).toBe(1);
    expect(JSON.parse(fs.readFileSync(path.join(qDir, 'newtech.json'), 'utf-8'))).toEqual([]);
    expect(JSON.parse(fs.readFileSync(ledgerPath, 'utf-8'))).toEqual([]);

    // Real ingest
    const realSummary = runIngest([
      candidatesPath,
      '--batch-tag',
      '2026-12-07',
      '--data-dir',
      dataDir,
      '--ledger',
      ledgerPath,
    ]);
    expect(realSummary.accepted).toBe(1);
    expect(realSummary.total_questions_after).toBe(2);

    // Simulate clean shard reset (like after extract_all.py) and verify --rebuild-only restores it
    fs.writeFileSync(path.join(qDir, 'newtech.json'), '[]', 'utf-8');
    const rebuild1 = runIngest([
      '--rebuild-only',
      '--data-dir',
      dataDir,
      '--ledger',
      ledgerPath,
    ]);
    expect(rebuild1.reapplied).toBe(1);
    expect(rebuild1.total_questions_after).toBe(2);

    // Idempotent second rebuild
    const rebuild2 = runIngest([
      '--rebuild-only',
      '--data-dir',
      dataDir,
      '--ledger',
      ledgerPath,
    ]);
    expect(rebuild2.reapplied).toBe(0);
    expect(rebuild2.total_questions_after).toBe(2);
  });
});
