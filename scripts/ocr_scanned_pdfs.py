#!/usr/bin/env python3
"""Fast parallel OCR of all 11 scanned PDFs using macOS Apple Vision + pypdfium2 + watermark cleanup."""
import os
import sys
import io
import json
import time
import hashlib
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
import pypdfium2 as pdfium
from PIL import Image
import Vision
import Quartz
from Foundation import NSData

ROOT = "/Users/wishfine/Documents/电网/电网"
CACHE_DIR = "/Users/wishfine/Documents/电网/sgcc-exam-practice/scripts/ocr_cache"

# (rel_path, is_two_col_landscape, gray_thresh, top_crop, bottom_crop, scale)
SCANNED_PDFS = [
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/1、2022年国家电网-计算机类真题.pdf", True, 175, 0.055, 0.935, 2.0),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/2、2021年国家电网-计算机类真题.pdf", True, 175, 0.055, 0.935, 2.0),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/3、2020年国家电网-计算机类真题.pdf", True, 175, 0.055, 0.935, 2.0),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/4、2019年国家电网-计算机类真题.pdf", True, 175, 0.055, 0.935, 2.0),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/5、2018年国家电网-计算机类真题.pdf", True, 175, 0.055, 0.935, 2.0),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/6、2017年国家电网-计算机类真题.pdf", True, 175, 0.055, 0.935, 2.0),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/真题/（全新）国网江西电力招聘（计算机类）近年考试真题汇总（含解析）.pdf", False, 195, 0.0, 1.0, 1.4),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/知识点与题本/2021年电网1000题题本-计算机类-145页.pdf", False, 195, 0.0, 0.96, 1.8),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/知识点与题本/2021年电网1000题题本-计算机类-答案版-91页.pdf", False, 195, 0.0, 0.96, 1.8),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/知识点与题本/2021电网学霸笔记--计算机类.pdf", False, 200, 0.0, 0.97, 1.8),
    ("02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/知识点与题本/2021考点速记手册--计算机类.pdf", False, 200, 0.0, 0.97, 1.8),
]


def clean_watermark(pil_img: Image.Image, thresh: int) -> Image.Image:
    arr = np.array(pil_img.convert("RGB"))
    mx = arr.max(axis=2)
    mn = arr.min(axis=2)
    mask = (mn > thresh) & ((mx - mn) < 35)
    arr[mask] = 255
    return Image.fromarray(arr)


def ocr_pil(pil_img: Image.Image) -> str:
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    raw = buf.getvalue()
    data = NSData.dataWithBytes_length_(raw, len(raw))
    src = Quartz.CGImageSourceCreateWithData(data, None)
    if src is None:
        return ""
    cg = Quartz.CGImageSourceCreateImageAtIndex(src, 0, None)
    if cg is None:
        return ""
    req = Vision.VNRecognizeTextRequest.alloc().init()
    req.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    req.setRecognitionLanguages_(["zh-Hans", "en-US"])
    req.setUsesLanguageCorrection_(True)
    h = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    ok, _ = h.performRequests_error_([req], None)
    if not ok:
        return ""
    items = []
    for o in (req.results() or []):
        c = o.topCandidates_(1)
        if not c or len(c) == 0:
            continue
        bb = o.boundingBox()
        items.append((bb.origin.y + bb.size.height / 2.0, bb.origin.x, str(c[0].string())))
    items.sort(key=lambda t: (-t[0], t[1]))
    lines, cur, cy = [], [], None
    for y, x, s in items:
        if cy is None or abs(y - cy) < 0.012:
            cur.append((x, s))
            if cy is None:
                cy = y
        else:
            lines.append(" ".join(t[1] for t in sorted(cur)))
            cur, cy = [(x, s)], y
    if cur:
        lines.append(" ".join(t[1] for t in sorted(cur)))
    return "\n".join(lines)


def ocr_chunk(args):
    pdf_path, page_indices, two_col, thresh, top_crop, bot_crop, scale = args
    doc = pdfium.PdfDocument(pdf_path)
    out = {}
    for idx in page_indices:
        page = doc[idx]
        im = page.render(scale=scale).to_pil()
        w, h = im.size
        y0 = int(h * top_crop)
        y1 = int(h * bot_crop)
        if two_col and w > h:
            left = clean_watermark(im.crop((int(w * 0.03), y0, int(w * 0.50), y1)), thresh)
            right = clean_watermark(im.crop((int(w * 0.50), y0, int(w * 0.97), y1)), thresh)
            txt = ocr_pil(left) + "\n" + ocr_pil(right)
        else:
            cropped = clean_watermark(im.crop((0, y0, w, y1)), thresh)
            txt = ocr_pil(cropped)
        out[idx] = txt
        page.close()
    doc.close()
    return out


def ocr_one(spec, workers=8):
    rel_path, two_col, thresh, top_crop, bot_crop, scale = spec
    os.makedirs(CACHE_DIR, exist_ok=True)
    key = hashlib.md5(rel_path.encode("utf-8")).hexdigest()[:12]
    out_path = os.path.join(CACHE_DIR, f"{key}.json")
    if os.path.exists(out_path):
        print(f"[SKIP] {os.path.basename(rel_path)}", flush=True)
        return out_path

    full_path = os.path.join(ROOT, rel_path)
    doc = pdfium.PdfDocument(full_path)
    n_pages = len(doc)
    doc.close()

    t0 = time.time()
    chunk_size = max(1, (n_pages + workers * 2 - 1) // (workers * 2))
    chunks = [
        (full_path, list(range(s, min(n_pages, s + chunk_size))), two_col, thresh, top_crop, bot_crop, scale)
        for s in range(0, n_pages, chunk_size)
    ]
    pages_text = [""] * n_pages
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(ocr_chunk, c) for c in chunks]
        for fut in as_completed(futs):
            for idx, txt in fut.result().items():
                pages_text[idx] = txt

    payload = {
        "rel_path": rel_path,
        "page_count": n_pages,
        "pages": pages_text,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    total_chars = sum(len(p) for p in pages_text)
    print(f"[DONE] {os.path.basename(rel_path)} ({n_pages}p, {total_chars} chars, {time.time()-t0:.1f}s)", flush=True)
    return out_path


def main():
    t_all = time.time()
    for spec in SCANNED_PDFS:
        ocr_one(spec, workers=8)
    print(f"ALL 11 SCANNED PDFs OCR DONE in {time.time()-t_all:.1f}s", flush=True)


if __name__ == "__main__":
    main()
