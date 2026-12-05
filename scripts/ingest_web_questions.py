#!/usr/bin/env python3
"""
Incremental web-collected question ingestion & cross-bank deduplication tool.

Safely validates, cleans, deduplicates (exact + near-duplicate SequenceMatcher >= 0.85),
and appends newly collected SGCC Computer Science / Public Knowledge questions into
public/data/questions/<subject>.json and public/data/manifest.json under an independent
source (`src_web_incremental` / `全网定时增量题库`), without touching existing bank IDs
or `public/data/prediction_exams.json`.

Usage:
  python3 scripts/ingest_web_questions.py <candidates.json> [--batch-tag YYYY-MM-DD] [--dry-run] [--data-dir <dir>] [--ledger <file>]
  python3 scripts/ingest_web_questions.py --rebuild-only [--data-dir <dir>] [--ledger <file>]
"""
from __future__ import annotations

import argparse
import datetime
import difflib
import hashlib
import json
import os
import re
import sys
import tempfile
from collections import Counter
from typing import Any

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_DIR = os.path.abspath(os.path.join(SCRIPT_DIR, "..", "public", "data"))
DEFAULT_LEDGER = os.path.join(SCRIPT_DIR, "web_collected_questions.json")

SUBJECT_IDS = ("ds", "net", "os", "coa", "db", "newtech", "culture", "aptitude")
VALID_TYPES = ("single", "multi", "judge")

SOURCE_ID = "src_web_incremental"
SOURCE_NAME = "全网定时增量题库"
SOURCE_GROUP = "全网定时增量"
SOURCE_REL_PATH = "scripts/web_collected_questions.json"

# Validation regexes aligned strictly with tests/dataset.test.ts
PUA_RE = re.compile(r"[\ue000-\uf8ff\ufffd]")
SEAL_CHAR_RE = re.compile(r"(?:^|\s)[密封线装订](?:\s|$|[（(])")
EMBEDDED_OPT_RE = re.compile(r"(?:\s|^)[A-F][.、．：:]\s*\S")
JUDGE_OPT_LEAK_RE = re.compile(r"[A-F4][.、．：:]\s*(?:正|错|对)|B[.、．]错误|A[.、．]正确|（\s*>")
LEAK_EXP_RE = re.compile(r"(?:解析\s*[：:]|解断\s*[：:]|简案|简茶|备案|答采|济案|签案|簽案|简答题|填空题|论述题)")
BROKEN_ROMAN_OCR_RE = re.compile(
    r'和川(?![\u4e00-\u9fa5])|[I1l|]\s*[，,、]\s*川(?![\u4e00-\u9fa5])|仅\s*[|！!]|'
    r'仅\s*[I1l|]+\s*[和与及]\s*[|！!"川]|(?<![A-Za-z0-9"])"[.．、]\s*[\u4e00-\u9fa5]|'
    r'1\s*[，,、]\s*"(?:\s*[，,、]|$)|"\s*[，,、]\s*"(?:\s*$|[，,、])|'
    r'[I1l|]\s*[，,、和与及]\s*"(?:\s*$|[，,、和与及])|[|]\s*[1I]|[1I]\s*[|]|'
    r'(?<![A-Za-z0-9])(?:1I|Il|lI)(?![A-Za-z0-9])|(?<![A-Za-z])l\s*[,，、]\s*I|'
    r'和\s*[氏皿](?:\s|$)|皿\s*[，,、和与及]|山I|'
    r'(?:仅\s*)?(?:(?<![A-Za-zI])I[、，,和\s]+I(?![A-Za-zIV])|(?<![A-Za-zI])II[、，,和\s]+II(?![A-Za-zI])|(?<![A-Za-zI])III[、，,和\s]+III(?![A-Za-zI]))'
)
OCR_TYPO_RE = re.compile(
    r"插\s*人|撒销|logzn|链是存储|\bDMIL\b|正确的的是|倾序|之闸|数据除|输人|人栈|"
    r"闷桥|汁算机|二义树|叶于|最名为|週路|逋路|两段所协议|NetBI0S|（I0S）|"
    r"(?<![A-Za-z0-9])(?:0S\s*I|1/O)(?![A-Za-z0-9])"
)
BANK_WATERMARK_RE = re.compile(
    r"费资料|资贷料|送秒杀|这秒杀|造秒杀|达秒杀|遠秒杀|抄杀|秒余|秒汆|注秒茶|道秒茶|多余技|"
    r"事业资料|非业资料|罪业资料|业發料|产料下|资料下载|资料下[载报致我杀秋說楼鞍]|"
    r"公众号|公众[多步乡时台行出分片吵等了]|会众多|公们步|第一考试[网区]|"
    r"diyik|diyih|dirik|giyik|yikaos|yika0sh|kaoshi|kapshi|ka0shi|agsh3|"
    r"gti\.cn|gsti\.cn|书i\.en|eyilai|tlai|ilais|ilnis|ilai8|betuCn|1041-Cn|"
    r"技卫|技上|技防|技吗|技門|Jsiain|cy2a08|1C1ni8|1ni8|103ni8|xlni8|yilni8|"
    r"站送提|这书就|跟个\s*報|e設个\s*報|wn\s+线\s+Les|中公[·•]?国企|中公金融|中公教育|"
    r"师说教育|严正声明|翻印必究|盗用必究|正版授权|大学生求职|cnto[pn]|aznznogoa|"
    r"qq群|q9群|免费交流|领密卷|报名专线|微信[12]",
    re.I,
)


def atomic_write_json(path: str, payload: Any, pretty: bool = False) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            if pretty:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            else:
                json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def normalize_stem(stem: str) -> str:
    return re.sub(r"[\s\(\)（）【】\[\].,。，、：:？?！!\"'“”‘’_—\-]+", "", stem).lower()


def compute_dedup_key(qtype: str, stem: str, options: list[dict[str, str]]) -> tuple[str, str]:
    norm = normalize_stem(stem)
    key = f"{qtype}::{norm[:100]}"
    if len(norm) < 22 and qtype in ("single", "multi") and options:
        opt_sig = re.sub(r"[\s.,。，、：:]+", "", options[0]["text"]).lower()[:16]
        key = f"{key}::{opt_sig}"
    return key, norm


def normalize_judge_answer(raw: str) -> str:
    s = (raw or "").strip().upper()
    if s in ("√", "T", "TRUE", "对", "正确", "A"):
        return "√"
    if s in ("×", "F", "FALSE", "错", "错误", "B"):
        return "×"
    return ""


def normalize_options(raw_opts: Any) -> list[dict[str, str]]:
    if not isinstance(raw_opts, list):
        return []
    out: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    for idx, item in enumerate(raw_opts):
        if isinstance(item, dict):
            key = str(item.get("key", "")).strip().upper()
            text = re.sub(r"\s+", " ", str(item.get("text", ""))).strip()
        elif isinstance(item, str):
            m = re.match(r"^\s*([A-Fa-f])\s*[.、．:：)]\s*(.+)$", item)
            if m:
                key = m.group(1).upper()
                text = re.sub(r"\s+", " ", m.group(2)).strip()
            else:
                key = chr(ord("A") + idx)
                text = re.sub(r"\s+", " ", item).strip()
        else:
            continue
        # Strip accidental leading option label inside text if it matches the key
        text = re.sub(rf"^{re.escape(key)}[.、．:：]\s*", "", text).strip()
        if not key or key not in "ABCDEF" or key in seen_keys or not text:
            continue
        seen_keys.add(key)
        out.append({"key": key, "text": text})
    return out


def normalize_passage(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    title = re.sub(r"\s+", " ", str(raw.get("title", ""))).strip()
    content = re.sub(r"\s+", " ", str(raw.get("content", ""))).strip()
    if not title or not content:
        return None
    pid = str(raw.get("id", "")).strip() or "p_web_" + hashlib.md5((title + content).encode("utf-8")).hexdigest()[:8]
    passage: dict[str, Any] = {"id": pid, "title": title, "content": content}
    table = raw.get("table")
    if isinstance(table, dict):
        headers = [str(h).strip() for h in table.get("headers", []) if str(h).strip()]
        rows = [[str(c).strip() for c in r] for r in table.get("rows", []) if isinstance(r, list)]
        if headers and rows:
            passage["table"] = {"headers": headers, "rows": rows}
    return passage


def validate_text_clean(text: str, field_name: str, is_explanation: bool = False) -> str | None:
    if PUA_RE.search(text):
        return f"{field_name}:contains_pua"
    if SEAL_CHAR_RE.search(text):
        return f"{field_name}:contains_seal_char"
    if BANK_WATERMARK_RE.search(text):
        return f"{field_name}:contains_watermark"
    if OCR_TYPO_RE.search(text):
        return f"{field_name}:contains_ocr_typo"
    if BROKEN_ROMAN_OCR_RE.search(text):
        return f"{field_name}:broken_roman_ocr"
    if is_explanation and len(text) > 10 and not re.search(r"由第\s*\d+\s*题解析可知", text):
        if LEAK_EXP_RE.search(text[4:]):
            return "explanation:leaked_header"
    return None


def validate_and_build_candidate(
    raw: Any, batch_tag: str, collected_at: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None, str, str]:
    """
    Returns (question_obj, ledger_obj, reject_reason, dedup_key, norm_stem).
    """
    if not isinstance(raw, dict):
        return None, None, "not_an_object", "", ""

    qtype = str(raw.get("type", "")).strip().lower()
    if qtype not in VALID_TYPES:
        return None, None, "invalid_type", "", ""

    subject = str(raw.get("subject", "")).strip().lower()
    if subject not in SUBJECT_IDS:
        return None, None, "invalid_subject", "", ""

    stem = re.sub(r"\s+", " ", str(raw.get("stem", ""))).strip()
    if len(stem) < 6:
        return None, None, "stem_too_short", "", ""

    explanation = re.sub(r"\s+", " ", str(raw.get("explanation", ""))).strip()
    if len(explanation) < 12:
        return None, None, "explanation_too_short", "", ""

    if "原资料未附标准答案" in explanation:
        return None, None, "placeholder_explanation", "", ""

    for field_name, txt, is_exp in (
        ("stem", stem, False),
        ("explanation", explanation, True),
    ):
        err = validate_text_clean(txt, field_name, is_explanation=is_exp)
        if err:
            return None, None, err, "", ""

    options: list[dict[str, str]] = []
    answer = ""
    raw_ans = str(raw.get("answer", "")).strip()

    if qtype == "judge":
        if JUDGE_OPT_LEAK_RE.search(stem):
            return None, None, "judge_option_leak", "", ""
        answer = normalize_judge_answer(raw_ans)
        if answer not in ("√", "×"):
            return None, None, "invalid_judge_answer", "", ""
    else:
        options = normalize_options(raw.get("options"))
        if len(options) < 4:
            return None, None, "insufficient_options", "", ""
        keys = [o["key"] for o in options]
        for o in options:
            if re.search(r"答案及解析|【答案】|【解析】", o["text"]):
                return None, None, "option_leaked_answer_header", "", ""
            if EMBEDDED_OPT_RE.search(o["text"]):
                return None, None, "option_embedded_label", "", ""
            err = validate_text_clean(o["text"], f"option_{o['key']}")
            if err:
                return None, None, err, "", ""

        letters = sorted(set(re.findall(r"[A-F]", raw_ans.upper())))
        if not letters or any(ch not in keys for ch in letters):
            return None, None, "answer_outside_options", "", ""
        if qtype == "single":
            if len(letters) != 1:
                return None, None, "single_answer_count_invalid", "", ""
            answer = letters[0]
        else:
            if len(letters) < 2:
                return None, None, "multi_answer_too_few", "", ""
            answer = "".join(letters)

    dedup_key, norm_stem = compute_dedup_key(qtype, stem, options)
    qid = "q_web_" + hashlib.md5(dedup_key.encode("utf-8")).hexdigest()[:10]
    tag = re.sub(r"\s+", " ", str(raw.get("tag", ""))).strip() or f"全网增量 · {batch_tag}"
    origin_url = str(raw.get("originUrl", "")).strip()
    passage = normalize_passage(raw.get("passage"))

    q_obj: dict[str, Any] = {
        "id": qid,
        "type": qtype,
        "subject": subject,
        "stem": stem,
        "options": options,
        "answer": answer,
        "explanation": explanation,
        "sources": [SOURCE_ID],
        "sourceNames": [f"{SOURCE_NAME}（{batch_tag}）"],
        "tag": tag,
    }
    if passage:
        q_obj["passage"] = passage

    ledger_obj = {
        **q_obj,
        "batchTag": batch_tag,
        "collectedAt": collected_at,
        **({"originUrl": origin_url} if origin_url else {}),
    }
    return q_obj, ledger_obj, None, dedup_key, norm_stem


def load_shards(data_dir: str) -> dict[str, list[dict[str, Any]]]:
    shards: dict[str, list[dict[str, Any]]] = {}
    q_dir = os.path.join(data_dir, "questions")
    for sid in SUBJECT_IDS:
        p = os.path.join(q_dir, f"{sid}.json")
        if os.path.exists(p):
            with open(p, "r", encoding="utf-8") as f:
                shards[sid] = json.load(f)
        else:
            shards[sid] = []
    return shards


def is_duplicate(
    qtype: str,
    subject: str,
    dedup_key: str,
    norm_stem: str,
    qid: str,
    seen_ids: set[str],
    seen_keys: set[str],
    norms_by_type_subj: dict[tuple[str, str], list[str]],
) -> bool:
    if qid in seen_ids or dedup_key in seen_keys:
        return True
    prefix = norm_stem[:120]
    for existing_norm in norms_by_type_subj.get((qtype, subject), []):
        if abs(len(prefix) - len(existing_norm)) > max(12, int(0.3 * max(len(prefix), len(existing_norm)))):
            continue
        if difflib.SequenceMatcher(None, prefix, existing_norm).ratio() >= 0.85:
            return True
    return False


def update_manifest(
    data_dir: str,
    shards: dict[str, list[dict[str, Any]]],
    added_raw: int = 0,
) -> dict[str, Any]:
    manifest_path = os.path.join(data_dir, "manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    total_questions = 0
    answered_questions = 0
    type_counts: Counter[str] = Counter()
    web_count = 0
    web_subjects: set[str] = set()

    for sm in manifest.get("subjects", []):
        sid = sm["id"]
        qs = shards.get(sid, [])
        sm["count"] = len(qs)
        total_questions += len(qs)
        for q in qs:
            type_counts[q["type"]] += 1
            if q.get("answer"):
                answered_questions += 1
            if SOURCE_ID in q.get("sources", []):
                web_count += 1
                web_subjects.add(sid)

    manifest["totalQuestions"] = total_questions
    manifest["answeredQuestions"] = answered_questions
    manifest["typeCounts"] = dict(type_counts)
    prev_raw = int(manifest.get("rawQuestions", total_questions))
    manifest["rawQuestions"] = max(total_questions, prev_raw + added_raw)

    sources = [s for s in manifest.get("sources", []) if s.get("id") != SOURCE_ID]
    if web_count > 0:
        sources.append({
            "id": SOURCE_ID,
            "name": SOURCE_NAME,
            "group": SOURCE_GROUP,
            "relPath": SOURCE_REL_PATH,
            "rawCount": web_count,
            "count": web_count,
            "subjects": sorted(web_subjects),
        })
        sources.sort(key=lambda x: (x.get("group", ""), x.get("name", "")))
    manifest["sources"] = sources

    atomic_write_json(manifest_path, manifest, pretty=True)
    return manifest


def strip_ledger_metadata(entry: dict[str, Any]) -> dict[str, Any]:
    return {
        k: v
        for k, v in entry.items()
        if k not in ("batchTag", "collectedAt", "originUrl")
    }


def ingest_candidates(
    candidates: list[Any],
    data_dir: str,
    ledger_path: str,
    batch_tag: str,
    dry_run: bool = False,
) -> dict[str, Any]:
    shards = load_shards(data_dir)
    ledger: list[dict[str, Any]] = []
    if os.path.exists(ledger_path):
        with open(ledger_path, "r", encoding="utf-8") as f:
            ledger = json.load(f)

    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    norms_by_type_subj: dict[tuple[str, str], list[str]] = {}

    for sid, qs in shards.items():
        for q in qs:
            seen_ids.add(q["id"])
            dk, ns = compute_dedup_key(q["type"], q["stem"], q.get("options", []))
            seen_keys.add(dk)
            norms_by_type_subj.setdefault((q["type"], sid), []).append(ns[:120])

    for entry in ledger:
        seen_ids.add(entry["id"])
        dk, ns = compute_dedup_key(entry["type"], entry["stem"], entry.get("options", []))
        seen_keys.add(dk)
        norms_by_type_subj.setdefault((entry["type"], entry["subject"]), []).append(ns[:120])

    collected_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    accepted_q: list[dict[str, Any]] = []
    accepted_ledger: list[dict[str, Any]] = []
    duplicates_skipped = 0
    invalid_rejected = 0
    rejection_reasons: Counter[str] = Counter()
    by_subject: Counter[str] = Counter()

    for raw in candidates:
        q_obj, l_obj, reason, dk, ns = validate_and_build_candidate(raw, batch_tag, collected_at)
        if reason or not q_obj or not l_obj:
            invalid_rejected += 1
            rejection_reasons[reason or "unknown"] += 1
            continue

        if is_duplicate(
            q_obj["type"],
            q_obj["subject"],
            dk,
            ns,
            q_obj["id"],
            seen_ids,
            seen_keys,
            norms_by_type_subj,
        ):
            duplicates_skipped += 1
            continue

        seen_ids.add(q_obj["id"])
        seen_keys.add(dk)
        norms_by_type_subj.setdefault((q_obj["type"], q_obj["subject"]), []).append(ns[:120])
        accepted_q.append(q_obj)
        accepted_ledger.append(l_obj)
        by_subject[q_obj["subject"]] += 1

    total_after = sum(len(v) for v in shards.values())
    if not dry_run and accepted_q:
        touched_subjects: set[str] = set()
        for q in accepted_q:
            shards[q["subject"]].append(q)
            touched_subjects.add(q["subject"])

        q_dir = os.path.join(data_dir, "questions")
        for sid in sorted(touched_subjects):
            atomic_write_json(os.path.join(q_dir, f"{sid}.json"), shards[sid], pretty=False)

        ledger.extend(accepted_ledger)
        atomic_write_json(ledger_path, ledger, pretty=True)
        manifest = update_manifest(data_dir, shards, added_raw=len(accepted_q))
        total_after = manifest["totalQuestions"]

    return {
        "received": len(candidates),
        "accepted": len(accepted_q),
        "duplicates_skipped": duplicates_skipped,
        "invalid_rejected": invalid_rejected,
        "rejection_reasons": dict(rejection_reasons),
        "by_subject": dict(by_subject),
        "total_questions_after": total_after,
        "dry_run": dry_run,
    }


def rebuild_from_ledger(data_dir: str = DEFAULT_DATA_DIR, ledger_path: str = DEFAULT_LEDGER) -> dict[str, Any]:
    if not os.path.exists(ledger_path):
        return {"reapplied": 0, "total_questions_after": sum(len(v) for v in load_shards(data_dir).values())}

    with open(ledger_path, "r", encoding="utf-8") as f:
        ledger = json.load(f)

    if not ledger:
        shards = load_shards(data_dir)
        return {"reapplied": 0, "total_questions_after": sum(len(v) for v in shards.values())}

    shards = load_shards(data_dir)
    seen_ids: set[str] = set()
    seen_keys: set[str] = set()
    norms_by_type_subj: dict[tuple[str, str], list[str]] = {}
    for sid, qs in shards.items():
        for q in qs:
            seen_ids.add(q["id"])
            dk, ns = compute_dedup_key(q["type"], q["stem"], q.get("options", []))
            seen_keys.add(dk)
            norms_by_type_subj.setdefault((q["type"], sid), []).append(ns[:120])

    reapplied = 0
    touched: set[str] = set()
    for entry in ledger:
        q = strip_ledger_metadata(entry)
        dk, ns = compute_dedup_key(q["type"], q["stem"], q.get("options", []))
        if is_duplicate(
            q["type"],
            q["subject"],
            dk,
            ns,
            q["id"],
            seen_ids,
            seen_keys,
            norms_by_type_subj,
        ):
            continue
        seen_ids.add(q["id"])
        seen_keys.add(dk)
        norms_by_type_subj.setdefault((q["type"], q["subject"]), []).append(ns[:120])
        shards[q["subject"]].append(q)
        touched.add(q["subject"])
        reapplied += 1

    if reapplied > 0:
        q_dir = os.path.join(data_dir, "questions")
        for sid in sorted(touched):
            atomic_write_json(os.path.join(q_dir, f"{sid}.json"), shards[sid], pretty=False)
        manifest = update_manifest(data_dir, shards, added_raw=reapplied)
        total_after = manifest["totalQuestions"]
    else:
        total_after = sum(len(v) for v in shards.values())

    return {"reapplied": reapplied, "total_questions_after": total_after}


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest validated & deduplicated web SGCC questions into the bank.")
    parser.add_argument("candidates", nargs="?", help="Path to JSON file containing candidate questions list (or {'questions': [...]})")
    parser.add_argument("--batch-tag", default=datetime.date.today().isoformat(), help="Batch tag date label (default: today YYYY-MM-DD)")
    parser.add_argument("--dry-run", action="store_true", help="Validate & deduplicate without modifying shards, manifest, or ledger")
    parser.add_argument("--rebuild-only", action="store_true", help="Re-apply existing ledger items onto shards and manifest idempotently")
    parser.add_argument("--data-dir", default=DEFAULT_DATA_DIR, help="Path to public/data directory")
    parser.add_argument("--ledger", default=DEFAULT_LEDGER, help="Path to web_collected_questions.json ledger")
    args = parser.parse_args()

    if args.rebuild_only:
        summary = rebuild_from_ledger(data_dir=args.data_dir, ledger_path=args.ledger)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    if not args.candidates:
        parser.error("candidates JSON path is required unless --rebuild-only is passed")

    with open(args.candidates, "r", encoding="utf-8") as f:
        raw_payload = json.load(f)

    if isinstance(raw_payload, dict) and isinstance(raw_payload.get("questions"), list):
        candidates = raw_payload["questions"]
    elif isinstance(raw_payload, list):
        candidates = raw_payload
    else:
        print(json.dumps({"error": "Input JSON must be a list or an object with a 'questions' array"}, ensure_ascii=False))
        return 1

    summary = ingest_candidates(
        candidates=candidates,
        data_dir=args.data_dir,
        ledger_path=args.ledger,
        batch_tag=args.batch_tag,
        dry_run=args.dry_run,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
