import type { Manifest, MaterialFull, PredictionExam, Question, SubjectId } from '../types';

const ALL_SUBJECTS: SubjectId[] = [
  'ds',
  'net',
  'os',
  'coa',
  'db',
  'newtech',
  'culture',
  'aptitude',
];

let manifestPromise: Promise<Manifest> | null = null;
let predictionPromise: Promise<PredictionExam[]> | null = null;
const questionCache = new Map<SubjectId, Promise<Question[]>>();
const materialCache = new Map<SubjectId, Promise<MaterialFull[]>>();

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`加载数据失败 (${res.status}): ${url}`);
  }
  return res.json() as Promise<T>;
}

export function loadManifest(): Promise<Manifest> {
  if (!manifestPromise) {
    manifestPromise = fetchJson<Manifest>('./data/manifest.json');
  }
  return manifestPromise;
}

export function loadSubjectQuestions(subject: SubjectId): Promise<Question[]> {
  let p = questionCache.get(subject);
  if (!p) {
    p = fetchJson<Question[]>(`./data/questions/${subject}.json`);
    questionCache.set(subject, p);
  }
  return p;
}

export async function loadAllQuestions(): Promise<Question[]> {
  const shards = await Promise.all(ALL_SUBJECTS.map((s) => loadSubjectQuestions(s)));
  return shards.flat();
}

export function loadSubjectMaterials(subject: SubjectId): Promise<MaterialFull[]> {
  let p = materialCache.get(subject);
  if (!p) {
    p = fetchJson<MaterialFull[]>(`./data/materials/${subject}.json`);
    materialCache.set(subject, p);
  }
  return p;
}

export async function loadAllMaterials(): Promise<MaterialFull[]> {
  const shards = await Promise.all(ALL_SUBJECTS.map((s) => loadSubjectMaterials(s)));
  return shards.flat();
}

export function loadPredictionExams(): Promise<PredictionExam[]> {
  if (!predictionPromise) {
    predictionPromise = fetchJson<PredictionExam[]>('./data/prediction_exams.json');
  }
  return predictionPromise;
}

export const SUBJECT_LABEL: Record<SubjectId, string> = {
  ds: '数据结构与算法',
  net: '计算机网络',
  os: '操作系统',
  coa: '计组与体系结构',
  db: '数据库系统',
  newtech: '信息新技术',
  culture: '企化/战略/时政',
  aptitude: '一般能力（行测）',
};

export const QUESTION_TYPE_LABEL: Record<string, string> = {
  single: '单选题',
  multi: '多选题',
  judge: '判断题',
  blank: '速记填空',
};
