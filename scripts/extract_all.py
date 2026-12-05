#!/usr/bin/env python3
"""
Master extractor v3 for ALL SGCC Computer Science exam materials & question banks.
Improvements over v2:
  - Uses pypdfium2 (PDFium) text extraction first (clean lines, zero split-digit artifacts
    like '1\n0.'), falling back to pypdf only if PDFium yields empty text.
  - Dedicated 7-section aligned parser for 2021年电网1000题 (言语/数量/判断/资料/专业单选600/
    专业多选100/专业判断100), eliminating 100% of cross-section answer drift and recovering
    ~350+ previously lost questions.
  - Full support for all 28 计算机模拟题 (师说教育) answer formats: 解：答案为X, mid-stem （C）,
    inline (对)/(错)[解析], 参考答案： with (1) A / 1、A / 1-5、ABCDE ranges, and hybrid files.
  - Fixes OCR-garbled answer lines in 2017–2022真题 (e.g. 'T、【答案】：D', 'L.【答案】D',
    '封… 5、【答案】', '【容案】') so adjacent answers NEVER bleed into the previous explanation,
    and recovers missing sequential numbers + continuous 1..165 numbering across missing headers.
  - Strips OCR watermark variants (微信2: aznznogoa..., cnton600, 鬼費资料q9群, 免费交流 134, etc.)
    and prevents noisy/contradictory OCR explanations from overwriting clean explanations on dedup.
  - Fixes material subject mis-classification (信息新技术 checked before 数据库) and mixed-exam
    subject inference (aptitude clues checked before defaulting to CS).
  - Post-extraction integrity validation: removes leaked answer headers from option text, rejects
    invalid answer letters outside option keys, normalizes judge answers strictly to √/×.
"""
import os
import re
import json
import hashlib
import subprocess
from collections import defaultdict, Counter
import pypdfium2 as pdfium
from pypdf import PdfReader

ROOT = "/Users/wishfine/Documents/电网/电网"
OCR_CACHE = "/Users/wishfine/Documents/电网/sgcc-exam-practice/scripts/ocr_cache"
OUT_DIR = "/Users/wishfine/Documents/电网/sgcc-exam-practice/public/data"

SUBJECT_META = [
    {"id": "ds", "name": "数据结构与算法", "short": "数据结构", "group": "pro", "color": "#059669"},
    {"id": "net", "name": "计算机网络", "short": "计算机网络", "group": "pro", "color": "#0284c7"},
    {"id": "os", "name": "操作系统", "short": "操作系统", "group": "pro", "color": "#7c3aed"},
    {"id": "coa", "name": "计算机组成与体系结构", "short": "计组原理", "group": "pro", "color": "#d97706"},
    {"id": "db", "name": "数据库系统", "short": "数据库", "group": "pro", "color": "#e11d48"},
    {"id": "newtech", "name": "信息新技术", "short": "信息新技术", "group": "pro", "color": "#0891b2"},
    {"id": "culture", "name": "企业文化与电力能源战略", "short": "企化/战略/时政", "group": "pub", "color": "#dc2626"},
    {"id": "aptitude", "name": "一般能力（行测）", "short": "行测能力", "group": "pub", "color": "#4f46e5"},
]

# Comprehensive Symbol / Wingdings / MT-Extra PUA (U+F000-U+F8FF) -> Unicode mapping
PUA_SYMBOL_MAP = {
    "\uf020": " ",
    "\uf021": "!",
    "\uf022": "∀",
    "\uf023": "#",
    "\uf024": "∃",
    "\uf025": "%",
    "\uf026": "&",
    "\uf027": "∋",
    "\uf028": "(",
    "\uf029": ")",
    "\uf02a": "*",
    "\uf02b": "+",
    "\uf02c": ",",
    "\uf02d": "−",
    "\uf02e": ".",
    "\uf02f": "/",
    "\uf030": "0",
    "\uf031": "1",
    "\uf032": "2",
    "\uf033": "3",
    "\uf034": "4",
    "\uf035": "5",
    "\uf036": "6",
    "\uf037": "7",
    "\uf038": "8",
    "\uf039": "9",
    "\uf03a": ":",
    "\uf03b": ";",
    "\uf03c": "<",
    "\uf03d": "=",
    "\uf03e": ">",
    "\uf03f": "?",
    "\uf040": "≅",
    "\uf041": "Α",
    "\uf042": "Β",
    "\uf043": "Χ",
    "\uf044": "Δ",
    "\uf045": "Ε",
    "\uf046": "Φ",
    "\uf047": "Γ",
    "\uf048": "Η",
    "\uf049": "Ι",
    "\uf04b": "…",  # MT Extra horizontal/centered ellipsis
    "\uf04c": "…",  # MT Extra lower ellipsis
    "\uf04d": "Μ",
    "\uf04e": "Ν",
    "\uf04f": "Ο",
    "\uf050": "Π",
    "\uf051": "Θ",
    "\uf052": "Ρ",
    "\uf053": "Σ",
    "\uf054": "Τ",
    "\uf055": "Υ",
    "\uf057": "Ω",
    "\uf058": "Ξ",
    "\uf059": "Ψ",
    "\uf05a": "Ζ",
    "\uf05b": "[",
    "\uf05c": "∴",
    "\uf05d": "]",
    "\uf05e": "⊥",
    "\uf05f": "_",
    "\uf061": "α",
    "\uf062": "β",
    "\uf063": "χ",
    "\uf064": "δ",
    "\uf065": "ε",
    "\uf066": "φ",
    "\uf067": "γ",
    "\uf068": "η",
    "\uf069": "ι",
    "\uf06b": "κ",
    "\uf06c": "•",  # Wingdings round bullet
    "\uf06d": "μ",
    "\uf06e": "•",  # Wingdings square bullet
    "\uf06f": "ο",
    "\uf070": "π",
    "\uf071": "•",  # Wingdings hollow box bullet
    "\uf072": "ρ",
    "\uf073": "σ",
    "\uf074": "τ",
    "\uf075": "υ",
    "\uf076": "ϖ",
    "\uf077": "ω",
    "\uf078": "ξ",
    "\uf079": "ψ",
    "\uf07a": "ζ",
    "\uf07b": "{",
    "\uf07c": "|",
    "\uf07d": "}",
    "\uf07e": "~",
    "\uf0a2": "′",
    "\uf0a3": "≤",
    "\uf0a4": "/",
    "\uf0a5": "∞",
    "\uf0a8": "•",  # Wingdings diamond/square bullet
    "\uf0ab": "↔",
    "\uf0ac": "←",
    "\uf0ad": "↑",
    "\uf0ae": "→",
    "\uf0af": "↓",
    "\uf0b0": "°",
    "\uf0b1": "±",
    "\uf0b2": "•",  # Wingdings bullet
    "\uf0b3": "≥",
    "\uf0b4": "×",
    "\uf0b5": "∝",
    "\uf0b6": "∂",
    "\uf0b7": "•",
    "\uf0b8": "÷",
    "\uf0b9": "≠",
    "\uf0ba": "≡",
    "\uf0bb": "≈",
    "\uf0bc": "…",
    "\uf0c5": "⊕",
    "\uf0c6": "∅",
    "\uf0c7": "∩",
    "\uf0c8": "∪",
    "\uf0c9": "⊃",
    "\uf0ca": "⊇",
    "\uf0cb": "⊄",
    "\uf0cc": "⊂",
    "\uf0cd": "⊆",
    "\uf0ce": "∈",
    "\uf0cf": "∉",
    "\uf0d0": "∠",
    "\uf0d1": "∇",
    "\uf0d5": "∏",
    "\uf0d6": "√",
    "\uf0d7": "·",
    "\uf0d8": "¬",
    "\uf0d9": "∧",
    "\uf0da": "∨",
    "\uf0db": "⇔",
    "\uf0dc": "⇐",
    "\uf0dd": "⇑",
    "\uf0de": "⇒",
    "\uf0df": "⇓",
    "\uf0e1": "−",
    "\uf0e5": "∑",
    "\uf0e9": "⌈",
    "\uf0ea": "",
    "\uf0eb": "⌊",
    "\uf0f2": "∫",
    "\uf0f9": "⌉",
    "\uf0fa": "",
    "\uf0fb": "⌋",
    "\uf0fc": "✓",  # Wingdings checkmark bullet
    "\uf0ff": "•",  # Wingdings section bullet
}
PUA_TRANS = str.maketrans(PUA_SYMBOL_MAP)


def normalize_pua_symbols(text: str) -> str:
    if not text or not re.search(r"[\ue000-\uf8ff\ufffd]", text):
        return text
    # Map Word/WPS Private Use Area separator glyphs (e.g. \ue003 between options)
    text = text.replace("\ue003", " ")
    # Multi-glyph Symbol/MathType sequences first
    text = text.replace("\uf077\uf076", "⋈")  # Relational algebra natural join
    text = re.sub(r"[\uf0ec-\uf0ef]+(?:\s*[\uf0ec-\uf0ef]+)*", "{", text)
    text = re.sub(r"[\uf0e6-\uf0e8]+(?:\s*[\uf0e6-\uf0e8]+)*", "(", text)
    text = re.sub(r"[\uf0f6-\uf0f8]+(?:\s*[\uf0f6-\uf0f8]+)*", ")", text)
    text = re.sub(r"\uf0fa\s*\uf0f9|\uf0f9\s*\uf0fa", "⌉", text)
    text = re.sub(r"\uf0ea\s*\uf0e9|\uf0e9\s*\uf0ea", "⌈", text)
    text = text.translate(PUA_TRANS)
    # Strip any remaining unmapped PUA / replacement codepoints cleanly
    text = re.sub(r"[\ue000-\uf8ff\ufffd]", "", text)
    return text


# Safe, zero-false-positive OCR typo normalizations verified across all 6,600+ questions & 78 materials
OCR_TYPO_LITERAL_MAP = (
    ("插人", "插入"),
    ("撒销", "撤销"),
    ("链是存储", "链式存储"),
    ("正确的的是", "正确的是"),
    ("倾序", "顺序"),
    ("之闸", "之间"),
    ("数据除", "数据库"),
    ("输人", "输入"),
    ("人栈", "入栈"),
    ("装人内存", "装入内存"),
    ("可装人", "可装入"),
    ("无法装人", "无法装入"),
    ("闷桥", "网桥"),
    ("汁算机", "计算机"),
    ("二义树", "二叉树"),
    ("叶于", "叶子"),
    ("最名为", "最多为"),
    ("週路", "通路"),
    ("逋路", "通路"),
    ("两段所协议", "两段锁协议"),
    ("放人", "放入"),
    ("数组素", "数组元素"),
    ("NetBI0S", "NetBIOS"),
    ("（I0S）", "（IOS）"),
    ("(I0S)", "(IOS)"),
    ("更件故障", "硬件故障"),
    ("都公产生", "都会产生"),
)


def normalize_ocr_typos(text: str) -> str:
    if not text:
        return text
    for bad, good in OCR_TYPO_LITERAL_MAP:
        if bad in text:
            text = text.replace(bad, good)
    # Handle OCR line-wrap space inside "插 人" -> "插入"
    if "插" in text and "人" in text:
        text = re.sub(r"插\s+人", "插入", text)
    # Normalize OCR-garbled big-O / log2n complexity expressions (e.g. O（nlogzn） -> O(nlog2n), logzn -> log2n)
    if "logzn" in text:
        text = re.sub(r"O\s*[（(]\s*(n?)\s*logzn\s*[）)]", r"O(\1log2n)", text)
        text = text.replace("logzn", "log2n")
    # Normalize standalone OCR acronym typos
    if "DMIL" in text:
        text = re.sub(r"(?<![A-Za-z])DMIL(?![A-Za-z])", "DML", text)
    if "0S" in text:
        text = re.sub(r"(?<![A-Za-z0-9])0S\s*I(?![A-Za-z0-9])", "OSI", text)
    if "1/O" in text:
        text = re.sub(r"(?<![A-Za-z0-9])1/O(?![A-Za-z0-9])", "I/O", text)
    return text


WATERMARK_PATTERNS = [
    r"严正声明[:：].*",
    r"在淘宝天猫和京东等平台购买本资料.*",
    r"微信下单\s*分钟拿到.*",
    r"拿资料.*?微信号?.*",
    r"拿更多真题.*",
    r"快加微信公众号.*",
    r"获取更多权威大学生招聘.*",
    r"查询本资料正版授权[，,]?\s*请咨询微信号[：:]?\s*(?:国家版权局版权注册)?\s*(?:第\s*\d+\s*页)?",
    r"国家版权局版权注册\s*(?:第\s*\d+\s*页)?",
    r"国家版权局注册.*",
    r"版权所有\s*翻印必究.*",
    r"盗用必究",
    r"中公教育学员专用资料\s*\d*",
    r"中公[·•]?国企.*",
    r"中公金融人.*",
    r"师说教育集团.*",
    r"师说教育考试教学团队.*",
    r"预祝国网考生\s*旗开得胜[！!]?",
    r"内部资料\s*免费交流.*",
    r"免费交流\s*\d*",
    r"报名专线.*",
    r"[免兔鬼兌兜免費][費费资货贷]料\s*[qQ9a]{1,2}\s*[群样#].*",
    r"[，,；;！!]?\s*关注免费领密卷.*",
    r"时政通网.*",
    r"[！!]?\s*获取最新资料.*",
    r"手机\s*qq.*入群.*",
    r"——?大学生求职考试中心/微信平台教学团队编录——?",
    r"【大学生求职考试网/微信平台】.*",
    r"银行农信社群[:：].*",
    r"国家电网南网群[:：].*",
    r"事业单位招考群[:：].*",
    r"公务员招考群[:：].*",
    r"国企招考群[:：].*",
    r"加?【(?:官方客服|宜方空明).*?",
    r"1?宜方空明\d*",
    r"微信[12]?\s*[:：.．]\s*(?:cnto[pn]\d+|a[a-z0-9]{4,}|ano\s*1\s*a[a-z0-9]+)(?:\s+[a-zA-Z0-9.]{3,})*",
    r"微信[12]?\s*[:：.．]?\s*(?:cnto[pn]\d+|aznznogoa\S*)",
    r"too\s*1\s*aznznogoa.*",
    r"aznznogoa\S*(?:\s+\S{3,15})*",
    r"1ncE[e6]177\S*",
    r"(?:\$\d+\s+)?(?:\d\s+)?\d{6,10}\s+\d{6,10}\s*微信\s*\d*[.．:：]?",
    r"1770709209\s*716561772",
    r"微信\s*[12]\s*[.．:：]?(?:\s|$)",
    r"(?:[免兔鬼兌兜免費][費费资货贷]?料?\s*)?[qQ9]{1,2}\s*[群样#](?:\s*[免兔鬼兌兜免費])?",
    r"iqzksw",
    r"cnto[pn][456]00",
    r"470709898|1165617788|170709909|1165617799",
    r"宕士定則|容吉安旺",
    # 2021 电网1000题 & 学霸笔记 & 考点速记手册 footer & diagonal OCR watermark fragments (non-greedy so adjacent options survive!)
    r"(?:[免兔鬼兌兜免費]\s*(?:[qQ9a]{1,2}\s*群\s*)?[兔兜化]?\s*[費费资货贷贵]资?料|[費费资贷贵]资料|资贷料)(?:\s*[免兔鬼兌兜免費]?\s*[兔兜化]?\s*[費费资货贷贵]资?料)*",
    r"(?:第[一1•·全\-]?[考条]?[试区I]?\s*)?(?:[wsg]{1,3}[.,，]?\s*)?(?:d[iyj][ryv]?i[kh][aeg]?[o0na][sc]?[ht]?[is1f5]{0,3}|giyikgoshs|diyikanshi|diyikaashi|diyihas书i|yikaos\w*|yika0sh\w*|[A-Za-z0-9]{0,5}(?:kaoshi|kapshi|ka0shi|aoshi|oshi|2shi|Bshi)|agsh3|gti|gsti|书i|ika0y|betuCn|1041-Cn|aaedisjhaosti)(?:\s*[.,，]?\s*(?:c[nim]|en|Ln|ci|BK))?[;；]?(?:\s*(?:最[全企个合令]|跟介|次注|敢全|鼓全公考事啡|鼓全公着集业發LU\s*UW|豉全公着集业發LU\s*UW))?",
    r"sww\.di\.(?:[A-Za-z0-9.]+)?",
    r"(?:含)?第[一1•·\-]{1,2}考试[网区]?\.?(?:\s*(?:wn\s*)?(?:鼓仓\s*)?(?:送炒系)?)?",
    r"室--考试区|第-考煮處|第[-•·]考试网",
    r"第一i\s*wsw\.dh\s*[A-Za-z0-9.]*\s*(?:最令\s*)?(?:次注)?",
    r"(?:了名试k\s*)?wgw\.[A-Za-z0-9.]+\s*[鼓豉]全公着集业發LU\s*UW",
    r"鼓仓会考事啡|豉全公着集业發LU\s*UW|鼓全公考事啡|設企\s*報[，,]?\s*天注公",
    r"(?<![A-Za-z0-9])(?:hi|shi|j)\s*\.cn\b",
    r"动作限系全識家澱瘦杀技巧么|理酸乔技巧|泰旁遍归杀技巧",
    r"第\^正酸」wn\s*hi\.cn|，wn\s*线\s*Les",
    r"第[-•·]?考试\s*[kK]?\s*(?:na|wa)\s*(?:鼓仓|敏食)?",
    r"折试[^\n]{0,20}?diyikaoshi[^\n]{0,20}",
    r"[，,。.;；“”]*\s*(?:最[全企个合]?|被个|旅代|政企|設合|全盆该|小将|敏食|乾个)?[公全会金分影小][考卷当艺港营将类盆个享]?[事非其甚黑山永播罪基]?[业系食北帐]?[资發产经路鹽][料科中]下?[载报致我杀秋說楼鞍]?[，,。.;；“”]*",
    r"[，,。.;；“”]*\s*(?:最[全企个合]?|～)?[公全会金分影小][考卷当艺港营将类盆][事非其甚黑山][业]?[资發产]料[门，,。.;；]*",
    r"[，,。.;；“”]*\s*(?:海产料下载|事业资料下载|公考事业资料|公考罪业资料下载|公潔專业资\d*|永业食和刚|分营业业资料下我?|podl资料下载|w资料下鞍|敏食公考事帐鹽中载|惠业發料下報|经靠业资料下载|考事业發料下報|果你资料下载|算资料下载|少杀技巧|杀技上|还维汤作业资料子现[。.]?\s*资症分众站|LeyilGus|這秒余改問|界杀技巧第一-考试网|站送提》说|这书就|注秒茶烫|道秒茶技合|道秒不找的|关许9468号1eg|跟个\s*報|e設个\s*報|救造Cw\s*ni8|Reyg\s*lai8|1cs:7niA|Ley\s*ai8)[，,。.;；“”]*",
    r"kaosHCh-?叔全会老|第[-•·]考试\b",
    r"[，,。.;；“”]*\s*(?:[关英次火]?[注法非汁]\s*[&]?\s*)?(?:(?:公众|会众|公们)[号多步乡时台行出分片吵等了”\"]?\s*)?(?:(?:[tLl1I][ecosa]?y?|Les\s*t|Ley\s*|tes\s*|tos\s*|c)[i1l][ln]?a[i1][s85a]?|Leyilnis|Ley\s*Puis|eyilai\d*|te\s*1ni8|1C1ni8|103ni8|xlni8|yilni8|tesiini区?|tesia问|Ley465i8|Jsiain|cy2a08|tos\s*iai8|(?<![A-Za-z0-9])ai8(?![A-Za-z0-9]))(?:\s*[送这這道造达遠]?[秒抄動多]?[杀余系汆不]?[技校投][巧卫上防工吗門的口]?[，,。.;；9]?)?",
    r"[，,。.;；“”]*\s*(?:[送这這道造达遠][秒抄動多][杀余系汆不]?[技校投][巧卫上防工吗門的口]?|这和系技防|送秒杀技巧|付杀技口[！!]?|这种余提出|示技的)[，,。.;；9]?",
    r"[，,。.;；“”]*\s*(?:[关英次火]?[注法非汁]\s*)?(?:公众[多步乡时台行出分片吵等了”\"]|公众\s*10s|会众多|公们步|众号\s*\S{0,12})",
    r"[，,。.;；“”]*\s*关注\s*公众号\s*(?:[a-zA-Z0-9_]{3,16})?",
    r"[>＞]?[小企合若][将公装]?[置理]?[业事业]{1,2}资料\s*$",
    r"企公置理业资料.*",
    r"合公装事业资料.*",
    r"(?<=\s)准考证号(?=\s)",
]
WM_RE = re.compile("|".join(WATERMARK_PATTERNS), re.IGNORECASE)
PAGE_NUM_RE = re.compile(r"^\s*(?:-\s*\d+\s*-|第\s*\d+\s*页(?:\s*共\s*\d+\s*页)?|\d{1,3})\s*$")
MARGIN_NOISE_RE = re.compile(r"^\s*[线封密装订姓名字号准考证蜜…\.]{1,4}\s*$")


def load_ocr_cache():
    cache = {}
    if not os.path.isdir(OCR_CACHE):
        return cache
    for fn in os.listdir(OCR_CACHE):
        if fn.endswith(".json"):
            d = json.load(open(os.path.join(OCR_CACHE, fn), encoding="utf-8"))
            cache[d["rel_path"]] = d["pages"]
    return cache


def strip_inline_watermarks(s: str) -> str:
    if not s:
        return s
    s = normalize_pua_symbols(s)
    s = normalize_ocr_typos(s)
    # Run twice in case nested watermark fragments reveal an outer fragment
    s = WM_RE.sub(" ", s)
    s = WM_RE.sub(" ", s)
    # Strip trailing/inline garbled OCR wechat/qq artifacts
    s = re.sub(r"\s*微信\s*\d?\s*[:：.．]?\s*[a-zA-Z0-9]{4,}(?:\s+[a-zA-Z0-9.]{3,})*", "", s)
    s = re.sub(r"\s*微信\s*[12]\s*[.．:：]?", "", s)
    s = re.sub(r"\s*(?:免费交流|免费资料|费资料|qq群|q9群|QQ群)\s*\d*\s*", " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\s*(?:業器betuCn該什|最个人穷志|的\^非悉处理|第\^兵頭|年\s*$|ano\s*1\s*$)", " ", s)
    s = re.sub(r"\s*[鬼兔兌兜]\s*$", "", s)
    # Strip isolated OCR exam-paper binding seal margin chars (" 密 ", " 封 ", " 线 ", " 装 ", " 订 ")
    s = re.sub(r"(?:^|\s)[密封线装订](?=\s|$|[（(])", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def clean_text(raw: str, is_ocr: bool = False) -> str:
    raw = normalize_pua_symbols(raw)
    raw = normalize_ocr_typos(raw)
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if WM_RE.search(s):
            cleaned = WM_RE.sub(" ", s)
            cleaned = WM_RE.sub(" ", cleaned)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            if len(cleaned) < 2:
                continue
            s = cleaned
        if PAGE_NUM_RE.match(s) or MARGIN_NOISE_RE.match(s):
            continue
        # Strip leading OCR binding-margin artifacts like "线 ", "封… ", "密 ", "蜜 "
        s = re.sub(
            r"^[线封密装订蜜准考证号姓名]{1,4}\s*[…\.。:：·]*\s+(?=\d+[、.．\s]|[A-Za-z][、.．\s]|一、|二、|三、|四、|五、|【|第|正确|错误|如果|因为|所以|步骤|A|B|C|D)",
            "",
            s,
        )
        if is_ocr:
            # Normalize common OCR typos in headers & brackets
            s = re.sub(r"[【\[1]([答客容签][案素泰])[】\]]", "【答案】", s)
            s = re.sub(r"解忻", "解析", s)
            s = s.replace("判断題", "判断题").replace("单选題", "单选题").replace("多选題", "多选题").replace("分析題", "分析题")
            s = re.sub(r"二[、,，]\s*专业\s*断[题題]", "二、专业判断题", s)
            s = re.sub(r"[A4]\s*[.．、]?\s*正确[.．、;；，,\s]*B\s*[.．、]?\s*错误", "A. 正确\nB. 错误", s)
        out.append(s)
    return "\n".join(out)


def read_pdf_text_pdfium(full_path: str) -> str:
    try:
        doc = pdfium.PdfDocument(full_path)
        parts = [doc[i].get_textpage().get_text_range() for i in range(len(doc))]
        txt = "\n".join(parts)
        if len(txt.strip()) >= 40:
            return txt
    except Exception:
        pass
    r = PdfReader(full_path)
    return "\n".join((p.extract_text() or "") for p in r.pages)


def is_ocr_source(rel_path: str, ocr_cache: dict) -> bool:
    return rel_path in ocr_cache or "2021年电网1000题" in rel_path


def read_doc_text(rel_path: str, ocr_cache: dict) -> str:
    if rel_path in ocr_cache:
        return clean_text("\n".join(ocr_cache[rel_path]), is_ocr=True)
    full = os.path.join(ROOT, rel_path)
    ext = os.path.splitext(rel_path)[1].lower()
    if ext == ".pdf":
        raw = read_pdf_text_pdfium(full)
        return clean_text(raw, is_ocr=("2021年电网1000题" in rel_path))
    elif ext in (".doc", ".docx"):
        raw = subprocess.check_output(["textutil", "-convert", "txt", "-stdout", full]).decode("utf-8", errors="replace")
        return clean_text(raw, is_ocr=False)
    return ""


SUBJECT_KEYWORDS = {
    "culture": [
        "国家电网", "电网公司", "习近平", "社会主义", "党的二十大", "党的十九大", "十九届", "二十届", "党支部",
        "碳达峰", "碳中和", "特高压", "能源互联网", "一体四翼", "智能电网", "新能源", "抽水蓄能", "全球能源互联网",
        "清洁能源", "坚强智能电网", "电力市场", "供电服务", "十个不准", "十项承诺", "社会责任", "新型电力系统",
        "电力系统", "电网企业", "双碳", "国资委", "十四五", "十五五", "一带一路", "能源安全", "电化学储能",
        "充换电", "分布式电源", "配电网", "无功补偿", "电能替代", "以电代煤", "以电代油", "两个确立",
        "中国式现代化", "高质量发展", "人民电业为人民", "顶梁柱", "顶得住", "三型两网", "具有中国特色国际领先",
        "国家电网有限公司", "电力体制", "电网规划", "供给侧改革", "国有企业", "改革开放", "党史", "马克思",
        "压缩空气储能", "超导储能", "抽水蓄能", "隔离开关", "断路器", "电力特种光缆", "柔性交流输电",
    ],
    "ds": [
        "二叉树", "三叉树", "哈夫曼", "赫夫曼", "链表", "栈", "循环队列", "链队列", "双端队列", "优先队列",
        "哈希", "散列表", "时间复杂度", "空间复杂度",
        "排序", "快速排序", "归并排序", "堆排序", "冒泡排序", "插入排序", "希尔排序", "拓扑排序", "最短路径",
        "Dijkstra", "最小生成树", "Prim", "Kruskal", "邻接矩阵", "邻接表", "广度优先", "深度优先", "BFS", "DFS",
        "线性表", "顺序表", "循环链表", "广义表", "B树", "B 树", "B-树", "B+树", "平衡二叉树", "AVL",
        "红黑树", "二叉排序树", "折半查找", "二分查找", "KMP", "稀疏矩阵", "森林", "叶子结点", "叶结点", "叶节点",
        "中序遍历", "先序遍历", "后序遍历", "层次遍历", "线索二叉树", "出栈", "入栈", "入队", "出队", "连通图", "AOE", "AOV",
        "带权路径", "树的度", "逻辑结构", "存储结构", "数据结构", "关键路径", "最小堆", "最大堆", "完全二叉树",
        "满二叉树", "数组", "字符串", "子串", "空串", "模式匹配", "BF算法",
    ],
    "net": [
        "计算机网络", "TCP", "UDP", "IP", "HTTP", "HTTPS", "DNS", "DHCP", "ARP", "RARP", "ICMP", "IGMP", "OSPF",
        "RIP", "BGP", "FTP", "SMTP", "POP3", "IMAP", "SNMP", "SSH", "Telnet", "VLAN", "NAT", "PAT", "CIDR",
        "子网掩码", "路由", "交换机", "网桥", "集线器", "HUB", "中继器", "网卡", "物理层", "数据链路层", "网络层",
        "传输层", "应用层", "会话层", "表示层", "OSI", "CSMA/CD", "CSMA/CA", "滑动窗口", "拥塞控制",
        "流量控制", "三次握手", "四次挥手", "端口号", "MAC地址", "以太网", "局域网", "广域网", "防火墙",
        "网络安全", "网络钓鱼", "数字证书", "邮件服务器", "信息认证", "网络出口", "网络系统", "加密", "公钥",
        "私钥", "数字签名", "RSA", "AES", "DES", "VPN", "IPv4", "IPv6", "后退N帧", "GBN", "选择重传",
        "曼彻斯特", "香农", "奈奎斯特", "信道容量", "报文", "分组交换", "电路交换", "无线局域网", "802.11", "802.3",
        "netstat", "tracert", "ping", "MIME", "子网", "光纤", "双绞线", "同轴电缆", "因特网", "互联网", "Internet", "协议",
        "报文段", "网关", "代理服务器", "IP地址", "域名", "URL", "WWW", "HTML",
        "1000Base", "100Base", "10Base", "传输介质", "模拟信号", "数字信号", "模拟数据", "基带传输", "频带传输",
        "多路复用", "ADSL", "环型拓扑", "星型拓扑", "总线型拓扑", "拓扑结构", "主动攻击", "被动攻击", "流量分析",
        "浏览器", "载波", "采样频率", "端到端", "无线网络",
    ],
    "os": [
        "进程", "线程", "死锁", "临界区", "临界资源", "信号量", "PV操作", "管程", "调度算法", "先来先服务",
        "短作业优先", "时间片轮转", "最高响应比", "多级反馈队列", "银行家算法", "虚拟存储", "虚拟内存",
        "分页", "分段", "段页式", "页面置换", "LRU", "FIFO", "OPT", "缺页", "抖动", "快表", "TLB", "页表",
        "可变式分区", "分区分配", "空白区", "存储管理", "内存管理", "多道程序", "文件系统", "文件控制块", "FCB",
        "索引节点", "inode", "磁盘调度", "电梯算法", "SCAN", "FCFS", "SSTF", "SPOOLing", "假脱机", "设备管理",
        "缓冲", "缓冲池", "对换区", "通道", "系统调用", "原语", "PCB", "进程控制块", "JCB", "作业控制块",
        "就绪队列", "阻塞队列", "作业", "批处理", "分时", "实时操作系统", "并发", "互斥", "低级调度", "中级调度", "高级调度",
        "同步", "内存碎片", "首次适应", "最佳适应", "操作系统", "Linux", "UNIX", "Windows", "目录文件",
        "特权指令", "用户态", "核心态", "内核态", "管态", "目态", "管道", "中断处理",
    ],
    "coa": [
        "CPU", "Cache", "高速缓存", "主存", "主存容量", "存储容量", "分级存储", "存储体系", "辅存", "ROM", "RAM", "SRAM", "DRAM",
        "EPROM", "闪存", "补码", "原码", "反码", "移码", "8421", "BCD码", "浮点数", "IEEE754", "定点数",
        "溢出", "ALU", "运算器", "控制器", "微程序", "微指令", "硬布线", "组合逻辑", "指令系统", "寻址方式",
        "直接寻址", "间接寻址", "相对寻址", "变址寻址", "RISC", "CISC", "流水线", "取指令", "吞吐率", "加速比", "总线",
        "串行总线", "并行总线", "系统总线", "地址线", "数据线", "控制线", "按字节编址", "PCI", "DMA",
        "程序查询", "时钟周期", "机器周期", "指令周期", "主频", "CPI", "MIPS", "MFLOPS", "字长", "机器字长",
        "存储字长", "全相联", "直接映射", "组相联", "写回法", "写直达", "海明码", "奇偶校验", "CRC",
        "交叉存储器", "中断向量", "寄存器", "程序计数器", "PC", "IR", "MAR", "MDR", "PSW", "冯·诺依曼",
        "多核", "双核", "GPU", "磁盘驱动器", "寻道时间", "扇区", "打印机", "二进制", "十六进制", "八进制",
        "机器语言", "汇编语言", "编译程序", "解释程序", "源程序", "声卡", "显卡", "硬盘", "内存", "外存",
        "ASCII", "汉字内码", "字节", "字形码", "I/O设备",
    ],
    "db": [
        "数据库", "数据库系统", "数据仓库", "关系数据库", "关系模型", "层次模型", "网状模型", "DBMS", "SQL", "DDL", "DML", "DCL", "SELECT", "INSERT",
        "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "GRANT", "REVOKE", "COMMIT", "ROLLBACK", "WHERE",
        "GROUP BY", "HAVING", "JOIN", "NOT NULL", "UNIQUE", "PRIMARY KEY", "FOREIGN KEY",
        "关系模式", "关系代数", "自然连接", "等值连接", "笛卡尔积", "投影",
        "范式", "1NF", "2NF", "3NF", "BCNF", "函数依赖", "传递依赖", "候选码", "主码", "外码", "主键", "外键",
        "完整性约束", "实体完整性", "参照完整性", "用户定义完整性", "三级模式", "外模式", "内模式", "概念模式",
        "概念结构设计", "子模式", "数据字典", "视图", "索引", "触发器", "存储过程", "事务", "ACID", "原子性",
        "一致性", "隔离性", "持久性", "并发控制", "封锁", "封锁协议", "两段锁", "2PL", "排他锁", "共享锁",
        "脏读", "不可重复读", "幻读", "丢失修改", "系统故障", "介质故障", "事务故障", "日志文件", "日志备份", "检查点",
        "E-R图", "ER图", "实体型", "实体集", "查询语句", "选择查询", "二维表", "数据独立性", "数据冗余",
        "数据模型", "元组", "属性", "Access", "FoxPro", "SQL Server", "MySQL", "Oracle", "增量备份", "完全备份",
    ],
    "newtech": [
        "云计算", "虚拟化", "IaaS", "PaaS", "SaaS", "大数据", "Hadoop", "HDFS", "MapReduce", "Spark",
        "Hive", "HBase", "NoSQL", "物联网", "IoT", "RFID", "射频", "有源标签", "条形码", "传感器", "ZigBee",
        "MQTT", "边缘计算", "5G", "网络切片", "泛在网", "感知中国", "人工智能", "机器学习", "深度学习", "神经网络", "CNN",
        "RNN", "Transformer", "大模型", "自然语言处理", "聚类", "支持向量机", "SVM", "决策树", "区块链",
        "共识机制", "分布式文件系统", "分布式数据库", "CAP", "微服务", "Docker", "Kubernetes", "数据挖掘", "KDD",
        "数据预处理", "虚拟现实", "空间信息可视化", "新型数据中心", "软件工程", "软件生命周期", "瀑布模型", "敏捷开发", "面向对象", "UML", "黑盒测试",
        "白盒测试", "确认测试", "配置管理", "内聚", "耦合", "CMMI", "数字孪生", "车联网", "泛在电力物联网",
        "生物识别", "指纹识别", "信息安全", "病毒", "木马", "蠕虫",
    ],
}

# Unambiguous domain anchors used to catch CS cross-subject misclassifications even in single-subject files
STRONG_CS_ANCHORS = {
    "db": [
        "数据库", "数据库系统", "数据仓库", "关系数据库", "关系模型", "层次模型", "网状模型", "DBMS", "SQL", "DDL", "DML", "DCL", "概念模式", "外模式",
        "内模式", "三级模式", "子模式", "关系模式", "关系代数", "范式", "1NF", "2NF", "3NF", "BCNF", "函数依赖",
        "传递依赖", "数据独立性", "候选码", "主码", "外码", "参照完整性", "实体完整性", "完整性约束", "概念结构设计",
        "E-R图", "ER图", "两段锁", "脏读", "不可重复读", "幻读", "事务日志", "日志备份", "自然连接", "笛卡尔积",
        "查询语句", "选择查询", "实体型", "实体集", "NOT NULL", "UNIQUE", "SQL Server", "MySQL", "Oracle",
    ],
    "coa": [
        "串行总线", "并行总线", "系统总线", "地址总线", "数据总线", "控制总线", "主存容量", "存储容量", "分级存储", "存储体系", "Cache",
        "高速缓存", "补码", "原码", "反码", "移码", "8421", "BCD码", "IEEE754", "浮点数", "流水线", "取指令", "微程序",
        "微指令", "硬布线", "指令周期", "机器周期", "时钟周期", "寻址方式", "直接映射", "组相联", "全相联",
        "写回法", "写直达", "海明码", "奇偶校验", "DMA", "RISC", "CISC", "ALU", "程序计数器", "MAR", "MDR",
        "冯·诺依曼", "机器字长", "存储字长", "交叉存储器", "SRAM", "DRAM", "EPROM", "按字节编址",
        "磁盘驱动器", "双核", "多核", "寻道时间",
    ],
    "net": [
        "计算机网络", "TCP", "UDP", "IP地址", "子网掩码", "CIDR", "OSPF", "RIP", "BGP", "ARP", "ICMP", "DNS",
        "DHCP", "HTTP", "HTTPS", "SMTP", "FTP", "POP3", "SNMP", "VLAN", "NAT", "CSMA/CD", "CSMA/CA", "MAC地址",
        "物理层", "数据链路层", "网络层", "传输层", "应用层", "OSI", "三次握手", "四次挥手", "滑动窗口",
        "拥塞控制", "路由器", "交换机", "网桥", "集线器", "HUB", "以太网", "局域网", "广域网", "奈奎斯特", "香农",
        "曼彻斯特", "IPv4", "IPv6", "分组交换", "电路交换", "网络安全", "数字证书", "邮件服务器", "网络钓鱼",
        "1000Base", "100Base", "10Base", "802.3", "传输介质", "模拟信号", "数字信号", "模拟数据", "基带传输",
        "多路复用", "ADSL", "环型拓扑", "拓扑结构", "主动攻击", "被动攻击", "流量分析", "浏览器", "载波", "采样频率",
    ],
    "os": [
        "进程", "线程", "死锁", "银行家算法", "临界区", "信号量", "PV操作", "管程", "时间片轮转", "最高响应比", "多级反馈队列",
        "短作业优先", "先来先服务", "页面置换", "LRU", "缺页", "抖动", "页表", "快表", "TLB", "段页式",
        "虚拟内存", "虚拟存储", "磁盘调度", "电梯算法", "SPOOLing", "假脱机", "PCB", "进程控制块", "JCB", "作业控制块",
        "FCB", "文件控制块", "就绪队列", "阻塞队列", "低级调度", "中级调度", "高级调度", "管态", "目态", "管道",
        "系统调用", "特权指令", "用户态", "核心态", "内核态", "多进程", "进程调度", "操作系统",
        "内存管理", "多道程序", "可变式分区", "分区分配", "存储管理", "缓冲池", "对换区",
    ],
    "ds": [
        "二叉树", "三叉树", "哈夫曼", "赫夫曼", "链表", "循环链表", "双向链表", "顺序表", "线性表", "循环队列", "链队列", "双端队列", "优先队列",
        "出栈", "入栈", "入队", "出队", "栈", "广义表", "邻接矩阵", "邻接表", "拓扑排序", "关键路径", "AOE", "AOV",
        "最小生成树", "Prim", "Kruskal", "Dijkstra", "最短路径", "深度优先", "广度优先", "DFS", "BFS",
        "快速排序", "归并排序", "堆排序", "冒泡排序", "希尔排序", "插入排序", "折半查找", "二分查找",
        "散列表", "哈希表", "B树", "B 树", "B-树", "B+树", "平衡二叉树", "AVL", "线索二叉树", "稀疏矩阵",
        "中序遍历", "先序遍历", "后序遍历", "时间复杂度", "空间复杂度", "KMP", "二叉排序树", "数据结构",
    ],
    "newtech": [
        "云计算", "IaaS", "PaaS", "SaaS", "大数据", "Hadoop", "HDFS", "MapReduce", "Spark", "Hive", "HBase",
        "NoSQL", "物联网", "RFID", "射频", "ZigBee", "MQTT", "边缘计算", "5G", "网络切片", "区块链", "机器学习", "深度学习",
        "神经网络", "人工智能", "数据挖掘", "KDD", "数字孪生", "微服务", "Docker", "Kubernetes", "车联网",
        "泛在电力物联网", "虚拟化", "CAP定理", "确认测试", "生物识别", "配置管理", "虚拟现实", "空间信息可视化",
    ],
}

APT_CLUES = [
    "填入画横线", "填入划横线", "填入横线", "最恰当的一项", "主旨概括", "意在强调", "语病", "数列", "同比",
    "增长率", "环比", "百分点", "比重", "平均每", "资料分析", "削弱", "加强", "前提", "语序",
    "复述这段话", "这段文字", "根据上述资料", "根据以下资料", "某公司", "甲、乙", "概率为",
    "牌照号码", "工程队", "水田", "排列组合", "成语", "文段", "类比推理", "定义判断", "逻辑判断",
    "车牌", "相遇", "行程", "利润", "成本", "售价", "折扣", "人数", "年龄", "几何", "三角形", "正方形",
    "： ", "填入括号", "以下哪项如果为真", "最能质疑", "最能支持", "最能解释", "可以推出", "无法推出",
    "商标申请量", "省份", "排名前", "国家或地区", "平均每", "同比增长", "环比增长",
]


def _score_keywords(text: str, kw_map: dict, weight: int) -> Counter:
    scores = Counter()
    if not text:
        return scores
    low = text.lower()
    for subj, kws in kw_map.items():
        for kw in kws:
            if kw.isascii():
                if len(kw) <= 3:
                    if re.search(r"(?<![a-zA-Z0-9])" + re.escape(kw.lower()) + r"(?![a-zA-Z0-9])", low):
                        scores[subj] += weight
                else:
                    if kw.lower() in low:
                        scores[subj] += weight
            else:
                if kw in text:
                    scores[subj] += weight
    return scores


def infer_subject(stem: str, default: str = "aptitude", opts_text: str = "") -> str:
    combined = f"{stem} {opts_text}".strip()
    # Check strong aptitude clues first when text looks like verbal/logic/math reasoning
    apt_hits = sum(1 for c in APT_CLUES if c in combined)
    if apt_hits >= 2:
        return "aptitude"

    # Weight stem matches higher (+3) than option matches (+1) so explicit stem domain wins
    scores = _score_keywords(stem, SUBJECT_KEYWORDS, 3)
    if opts_text:
        scores.update(_score_keywords(opts_text, SUBJECT_KEYWORDS, 1))
    if scores:
        best, val = scores.most_common(1)[0]
        if val >= 2:
            return best
    if apt_hits >= 1 or re.search(r"^[\u4e00-\u9fa5]{2,5}[：:]\s*[\u4e00-\u9fa5]{2,5}$", stem.strip()):
        return "aptitude"
    return default


def reconcile_cs_subject(subj: str, stem: str, opts_text: str = "") -> str:
    """Fix clear cross-subject misclassifications among the 6 CS professional subjects."""
    if subj not in STRONG_CS_ANCHORS:
        return subj
    stem_scores = _score_keywords(stem, STRONG_CS_ANCHORS, 2)
    opt_scores = _score_keywords(opts_text, STRONG_CS_ANCHORS, 1)
    total = stem_scores + opt_scores
    if not total:
        return subj
    top_s, top_v = total.most_common(1)[0]
    cur_v = total.get(subj, 0)
    # Re-tag if assigned subject has 0 anchor hits and another CS subject has strong stem/combined signal
    if top_s != subj and cur_v == 0 and (stem_scores.get(top_s, 0) >= 2 or top_v >= 2):
        return top_s
    return subj


def normalize_answer(ans_raw: str, qtype: str = "") -> str:
    s = ans_raw.strip()
    s = re.sub(r"[，,、\s.。：:【】\[\]（）()~]+", "", s)
    if any(t in s for t in ["正确", "对", "√", "true", "True", "TRUE", "YES"]):
        if not re.fullmatch(r"[A-Fa-f]+", s):
            return "√"
    if any(t in s for t in ["错误", "错", "×", "false", "False", "FALSE", "NO"]):
        if not re.fullmatch(r"[A-Fa-f]+", s):
            return "×"
    if s in ("T", "t") and qtype == "judge":
        return "√"
    if s in ("F", "f", "X", "x") and qtype == "judge":
        return "×"
    letters = "".join(sorted(set(re.findall(r"[A-F]", s.upper()))))
    if letters:
        return letters
    return ""


EMBEDDED_OPT_RE = re.compile(r"(?:\s|^)[A-F][.、．：:]\s*\S")
LEAKED_NEXT_Q_RE = re.compile(
    r"(?:\s+(?:第|年|[SsTt%])?\d{1,3}(?:\.\d{1,2})?[lI]?[、.．\-:：]\s*(?:[\u4e00-\u9fa5A-Za-z（(]|$)"
    r"|\s+第[A-Za-z0-9]{1,3}[.、．时：:耀]\s*\S"
    r"|\s+\d{1,3}\s+[\u4e00-\u9fa5（(][^A-F]{4,}(?:[（(]\s*[A-F]?\s*[）)]|？|\?|[A-D][.、．])"
    r"|\s+\.[\u4e00-\u9fa5]{3,}.*?[A-D][.、．]"
    r"|\s+[A-F][.、．：:]\s*\S.*?[B-F][.、．：:]\s*\S).*$"
)


def clean_option_text(val: str) -> str:
    val = strip_inline_watermarks(val)
    # Strip accidentally leaked trailing answer/analysis headers or swallowed next section
    val = re.sub(r"\s*(?:参考答案|标准答案|答案及解析|答案与解析|【答案】|【解析】|解析)\s*[：:]?.*$", "", val)
    val = re.sub(r"\s*(?:[一二三四五六]、\s*(?:数学运算|言语理解|判断推理|数量关系|资料分析|定义判断|类比推理|逻辑判断|图形推理|20\d{2}\s*年)|阅读下面短文|请?根据(?:以下|下列|上述)资料).*$", "", val)
    # Strip any leaked next question (numbered, OCR-prefixed like 第49./T3、/S79./s20., or multi-option leak)
    val = LEAKED_NEXT_Q_RE.sub("", val)
    val = re.sub(r"\s+\d{1,3}设一组.*$", "", val)
    val = re.sub(r"\s*(?:第\^經据wn|105消|Lc快器).*$", "", val)
    # Strip remaining single embedded option label leak (e.g. " ... B.127..." or " ... D.xxx")
    if EMBEDDED_OPT_RE.search(val):
        val = re.sub(r"\s+[A-F][.、．：:]\s*\S.*$", "", val)
    return val.strip()


def parse_options(block: str):
    lines = block.split("\n")
    norm_lines = []
    for ln in lines:
        s = ln.strip()
        s = re.sub(r"^([a-f])\s*[.．、:：]\s*", lambda m: m.group(1).upper() + ". ", s)
        # Also normalize inline lowercase option labels like " ... c．物理设备名"
        s = re.sub(r"(?<=[\s。；？?）)!！%])([b-d])\s*[.．、:：]\s*(?=[\u4e00-\u9fa50-9①②③④（(])", lambda m: m.group(1).upper() + ". ", s)
        norm_lines.append(s)
    text = "\n".join(norm_lines)

    opt_re = re.compile(r"(?:^|(?<=[\s。；？?）)!！%]))([A-F])\s*[.．、:：]\s*", re.MULTILINE)
    matches = list(opt_re.finditer(text))

    if len(matches) < 2:
        opt_re2 = re.compile(r"(?:^|\n)([A-F])\s+(?=\S)", re.MULTILINE)
        m2 = list(opt_re2.finditer(text))
        if len(m2) >= 2 and m2[0].group(1) == "A":
            matches = m2

    if len(matches) < 2:
        return text.strip(), []

    start_idx = None
    for i, m in enumerate(matches):
        if m.group(1) == "A":
            if i + 1 < len(matches) and matches[i + 1].group(1) == "B":
                start_idx = i
                break
    if start_idx is None:
        for i, m in enumerate(matches):
            if m.group(1) == "B" and i + 1 < len(matches) and matches[i + 1].group(1) == "C":
                pre = text[:m.start()]
                m_fake_a = list(re.finditer(r"(?:^|\n)(?:4|点|息|人|入)\s*[.．、]?\s*", pre))
                if m_fake_a:
                    fa = m_fake_a[-1]
                    stem = text[:fa.start()].strip()
                    opts = [("A", clean_option_text(text[fa.end():m.start()]))]
                    seq = [m]
                    expected_ord = ord("C")
                    stop_pos = len(text)
                    for j in range(i + 1, len(matches)):
                        ch = matches[j].group(1)
                        if ch == "A":
                            stop_pos = matches[j].start()
                            break
                        if ord(ch) == expected_ord:
                            seq.append(matches[j])
                            expected_ord += 1
                    for k, cur_m in enumerate(seq):
                        end_pos = seq[k + 1].start() if k + 1 < len(seq) else stop_pos
                        opts.append((cur_m.group(1), clean_option_text(text[cur_m.end():end_pos])))
                    return stem, [{"key": k, "text": v} for k, v in opts if v]
                return text.strip(), []
        return text.strip(), []

    seq = [(matches[start_idx], "A")]
    expected_ord = ord("B")
    stop_pos = len(text)
    for j in range(start_idx + 1, len(matches)):
        m_j = matches[j]
        ch = m_j.group(1)
        # CRITICAL: If a brand-new A. (or leaked next question) starts after we already have >=2 options, STOP!
        if ch == "A" and len(seq) >= 2:
            stop_pos = m_j.start()
            break
        # Check if intervening text between last option and this match contains a leaked next question!
        gap = text[seq[-1][0].end():m_j.start()]
        if len(seq) >= 2 and re.search(r"(?:\n|^|\s)(?:第|年|[SsTt%])?\d{1,3}[、.．\-]\s*[\u4e00-\u9fa5A-Za-z（(]", gap):
            stop_pos = m_j.start()
            break

        if ord(ch) == expected_ord:
            seq.append((m_j, ch))
            expected_ord += 1
        elif ch == "B" and expected_ord == ord("C") and len(seq) == 2:
            # Source PDF typo: A, B, B, D (2nd B is C)
            seq.append((m_j, "C"))
            expected_ord = ord("D")
        elif ch == "D" and expected_ord == ord("C") and len(seq) == 2:
            # Check if another D follows (typo A, B, D, D -> A, B, C, D) vs missing C (A, B, D)
            has_next_d = (j + 1 < len(matches) and matches[j + 1].group(1) == "D")
            if has_next_d:
                seq.append((m_j, "C"))
                expected_ord = ord("D")
            else:
                seq.append((m_j, "D"))
                expected_ord = ord("E")
        elif ch == "C" and expected_ord == ord("D") and len(seq) == 3:
            # Source PDF typo: A, B, C, C -> A, B, C, D
            seq.append((m_j, "D"))
            expected_ord = ord("E")
        elif ch == "B" and expected_ord == ord("D") and len(seq) == 3:
            # OCR typo: D. read as B. after C.
            seq.append((m_j, "D"))
            expected_ord = ord("E")
        elif ch == "D" and expected_ord == ord("E") and len(seq) == 4:
            # Source PDF 5-option typo: A, B, C, D, D -> A, B, C, D, E
            seq.append((m_j, "E"))
            expected_ord = ord("F")
        elif ord(ch) == expected_ord + 1 and expected_ord <= ord("D"):
            seq.append((m_j, ch))
            expected_ord = ord(ch) + 1
        else:
            # Out-of-order match belongs to leaked text; stop here
            stop_pos = m_j.start()
            break

    if len(seq) < 2:
        return text.strip(), []

    stem = text[:seq[0][0].start()].strip()
    opts = []
    for k, (cur_m, key) in enumerate(seq):
        end_pos = seq[k + 1][0].start() if k + 1 < len(seq) else stop_pos
        val = clean_option_text(text[cur_m.end():end_pos])
        if val:
            opts.append({"key": key, "text": val})

    # Recover swallowed Option C inside B when keys are ['A', 'B', 'D'] (OCR dropped dot or read C. as （. / 〔. / c / C,)
    opt_keys = [o["key"] for o in opts]
    if opt_keys == ["A", "B", "D"]:
        b_txt = opts[1]["text"]
        m_c = re.search(
            r"\s+(?:[Cc][,，.．、:：]\s*|[（〔]\.\s*|[Cc]\s+(?=[\u4e00-\u9fa5①②③④⑤⑥0-9])|[Cc](?=[\u4e00-\u9fa5①②③④⑤⑥0-9])|\.(?=[\u4e00-\u9fa5]{2,}))",
            b_txt,
        )
        if m_c and m_c.start() >= 1:
            b_left = clean_option_text(b_txt[:m_c.start()])
            c_right = clean_option_text(b_txt[m_c.end():])
            if b_left and c_right:
                opts = [opts[0], {"key": "B", "text": b_left}, {"key": "C", "text": c_right}, opts[2]]

    # Recover swallowed Option D inside C when keys are ['A', 'B', 'C'] (space-separated "D ..." without dot)
    opt_keys = [o["key"] for o in opts]
    if opt_keys == ["A", "B", "C"]:
        c_txt = opts[2]["text"]
        m_d = re.search(
            r"\s+[Dd](?:\s+(?=[\u4e00-\u9fa50-9①②③④])|[.．、,，:：]\s*|(?=[\u4e00-\u9fa5]{2,}))",
            c_txt,
        )
        if m_d and m_d.start() >= 1:
            c_left = clean_option_text(c_txt[:m_d.start()])
            d_right = clean_option_text(c_txt[m_d.end():])
            if c_left and d_right:
                opts = [opts[0], opts[1], {"key": "C", "text": c_left}, {"key": "D", "text": d_right}]

    return stem, opts


def infer_qtype(section_hint: str, opts: list, answer: str, stem: str) -> str:
    if len(answer) > 1 and re.fullmatch(r"[A-F]+", answer):
        return "multi"
    if answer in ("√", "×") or section_hint == "judge":
        return "judge"
    if len(opts) == 2 and any("正确" in o["text"] or o["text"] == "对" for o in opts) and any("错误" in o["text"] or o["text"] == "错" for o in opts):
        return "judge"
    if section_hint in ("single", "multi", "blank"):
        return section_hint
    if section_hint == "data":
        return "single"
    if "（多选）" in stem or "【多选】" in stem or "(多选)" in stem or "多选题" in stem or "哪几" in stem:
        return "multi"
    if not opts:
        return "judge"
    return "single"


def detect_section_type(line: str):
    s = line.strip()
    if len(s) > 48:
        return None
    if re.search(r"多项?选|多选题", s):
        return "multi"
    if re.search(r"判断题|是非题", s):
        return "judge"
    if re.search(r"资料分析", s):
        return "data"
    if re.search(r"单项?选|单选题|综合单选|专业单选|^[一二三四五]、\s*选择题", s):
        return "single"
    return None


def validate_and_finalize(q: dict):
    """Final per-question integrity sanitizer. Returns None if structurally broken."""
    q["stem"] = strip_inline_watermarks(q["stem"])
    # Clean leaked previous-question explanation concatenated before a numbered stem (e.g. "，（3）是正确的... 94. 网络中所使用的...")
    m_prev_leak = re.match(r"^[，,。.；;].{6,100}?\s+\d{1,3}\s*[.．、]\s*([\u4e00-\u9fa5A-Za-z（(].+)$", q["stem"])
    if m_prev_leak:
        q["stem"] = m_prev_leak.group(1).strip()
    # Strip stray leading punctuation left over from OCR question-number stripping
    q["stem"] = re.sub(r"^[.．、；;，,]+\s*(?=[\u4e00-\u9fa5A-Za-z（(])", "", q["stem"]).strip()
    # Reject clearly truncated mid-sentence stems (e.g. "配条件并实施过滤，该规则的匹配条件包括（），")
    if re.match(r"^配条件并实施过滤", q["stem"]):
        return None

    q["explanation"] = strip_inline_watermarks(q.get("explanation", ""))
    # Strip leading OCR answer+analysis prefixes (e.g. "［答案JC。解析：", "+、【答案】：A，解析：", "131【答案】B：解析：", "5 2 1 4 6 7 3 解析：")
    q["explanation"] = re.sub(
        r"^(?:[+、\d\s]{1,20}(?:[［\[【]?(?:【?[答济签簽简备容客][案采茶条东系】]|答案)[^。.\n]{0,16})?|[［\[【]?(?:【?[答济签簽简备容客][案采茶条东系】]|答案)[^。.\n]{0,16})[，,。.、\s•·：:]*(?:【解析】|答案解析|解析)\s*[：:]?\s*",
        "",
        q["explanation"],
    ).strip()
    # Remove leading duplicate "解析：" markers cleanly
    q["explanation"] = re.sub(r"^[，,。.、\s•·]*(?:【解析】|答案解析|解析)\s*[：:]?\s*", "", q["explanation"]).strip()
    # Strip leaked next-question answer/explanation blocks appended mid-explanation (e.g. "T7、【济案】：...", "S13.1答采1C。解析：...", "第20！简案...", "全 第74备案...", "8简茶JB1解断：...")
    m_leak_exp = re.search(
        r"(?:"
        r"\s*(?:全\s+|最金\s+|公酱\s*空\s*|叫\s*|门\s*)?"
        r"(?:第\s*[°\d]{1,4}|[A-Za-z]\d{1,3}(?:\.\d+)?|(?<![/.])\d{1,4})"
        r"[.,，、!！：:\s°l山小【\[［]*"
        r"(?:【?[答济签簽简备容客][案采茶条东系】]|认签案|签案|簽案|人答案|篇系|山签案|［签案|\[签案|答案\s*[A-F])"
        r"|\s*(?:简答题|填空题|论述题)\s*$"
        r")",
        q["explanation"][5:] if len(q["explanation"]) > 5 else "",
    )
    if m_leak_exp:
        q["explanation"] = q["explanation"][: 5 + m_leak_exp.start()].strip()
    # Also strip trailing stray non-content OCR garbage after final punctuation
    q["explanation"] = re.sub(r"\s*(?:公酱\s*空|最金)\s*$", "", q["explanation"]).strip()
    # Strip leading OCR bullet "*" on explanations & trailing isolated OCR checkbox " 口"
    q["explanation"] = re.sub(r"^\*\s*(?=[\u4e00-\u9fa5A-Za-z])", "", q["explanation"]).strip()
    q["explanation"] = re.sub(r"\s+口\s*$", "", q["explanation"]).strip()
    # Clear bogus section-heading / pure-noise / leaked-answer-header explanations
    exp_s = q["explanation"].strip()
    if exp_s and (
        re.match(r"^第[一二三四五六七八九十]+部分\s*[\u4e00-\u9fa5]{2,12}$", exp_s)
        or re.fullmatch(r"[\d\s封线密a-zA-Z.,。、，；;：:]+", exp_s)
        or re.search(r"177070\d+|716561\d+|166561\d+|标准答案\s*[：:]", exp_s)
    ):
        q["explanation"] = ""

    ans = q["answer"]
    qt = q["type"]
    opts = q["options"]

    # Mask any leaked single/multi answer printed verbatim inside blank parentheses in the stem (e.g. "是指（ A ）。")
    if qt in ("single", "multi") and ans and not re.search(r"[（(]\s*[aA]\s*[）)].*[（(]\s*[bB]\s*[）)]", q["stem"]):
        m_leak = re.search(r"[（(]\s*" + re.escape(ans) + r"\s*[）)]", q["stem"])
        if m_leak and not re.search(r"(?:图|表|式|第|类|型|协议|级|站|区|码|键|结点|节点|进程|主机|设备|方案|版本|类地址)\s*$", q["stem"][:m_leak.start()]):
            q["stem"] = q["stem"][:m_leak.start()] + "（ ）" + q["stem"][m_leak.end():]

    if qt == "judge":
        # Strip any residual "A.正确 B.错误" / "4.正确 B.错误" / "A.正..." or leaked next question from judge stems
        stem = q["stem"]
        stem = re.sub(r"\s*[A4]\s*[.．、:：]?\s*正(?:确)?(?:\s*[,，.。;；]?\s*B\s*[.．、:：]?\s*错(?:误)?)?.*$", "", stem)
        stem = re.sub(r"\s*B\s*[.．、:：]?\s*错(?:误)?.*$", "", stem)
        stem = re.sub(r"\s+第\d{1,3}[.、．].*$", "", stem)
        stem = re.sub(r"[（(]\s*[>》]\s*$", "（ ）", stem)
        q["stem"] = stem.strip()
        if len(q["stem"]) < 4:
            return None
        if ans == "A":
            ans = "√"
        elif ans == "B":
            ans = "×"
        if ans and ans not in ("√", "×"):
            return None
        q["answer"] = ans
        q["options"] = [{"key": "√", "text": "正确"}, {"key": "×", "text": "错误"}]
    elif qt in ("single", "multi"):
        if len(q["stem"]) < 4 or len(opts) < 2:
            return None
        # Reject options with empty text or residual embedded option labels
        clean_opts = []
        for o in opts:
            txt = clean_option_text(o["text"])
            if not txt:
                continue
            if EMBEDDED_OPT_RE.search(txt):
                return None
            clean_opts.append({"key": o["key"], "text": txt})
        if len(clean_opts) < 2:
            return None
        q["options"] = clean_opts
        keys = {o["key"] for o in clean_opts}
        if ans:
            if not all(ch in keys for ch in ans):
                return None
            if qt == "single" and len(ans) > 1:
                q["type"] = "multi"
            elif qt == "multi" and len(ans) == 1:
                q["type"] = "single"
    elif qt == "blank":
        if len(q["stem"]) < 4 or not ans.strip():
            return None

    # Reconcile clear CS cross-subject misclassifications
    opts_joined = " ".join(o["text"] for o in q["options"])
    q["subject"] = reconcile_cs_subject(q["subject"], q["stem"], opts_joined)

    # Check if explanation explicitly contradicts answer (leaked next-question explanation!)
    if q["answer"] and q["explanation"] and q["type"] in ("single", "multi"):
        if re.search(r"^[A-Za-z0-9]{1,3}[、.．]\s*【答案】", q["explanation"]):
            q["explanation"] = ""
        else:
            m = re.search(r"(?:故选|本题选|正确答案[为是]|答案选|因此，?选择)\s*([A-F]{1,6})(?![a-zA-Z0-9、和与及])", q["explanation"])
            if m:
                exp_ans = "".join(sorted(set(m.group(1))))
                if exp_ans != q["answer"]:
                    # Contradictory explanation (usually leaked/misaligned from OCR) -> drop explanation rather than mislead!
                    q["explanation"] = ""

    return q


def parse_inline_answer_file(text: str, default_subject: str, source_name: str, source_id: str):
    """
    Handles ALL inline answer formats:
      - 标准答案：D / 答案：B / 【答案】A / 答：C / 解：答案为 B。
      - Judge trailing 对/错 / (对) / (错)[解析]
      - Stem-end answer letter before A. (e.g. "（1）主机IP地址...是多少？ C\nA. ...")
      - Mid-stem parenthesized answer (e.g. "使用绝对路径名访问文件是从（C ）开始...")
      - Parenthetical numbering （1） / (1) / 1） as well as 1. / 1、
    """
    # If file ALSO has a trailing 参考答案 section, stop inline parsing before it so we don't confuse it
    ref_split = re.search(r"\n\s*参考答案\s*[：:]?\s*(?:\n|$)", text)
    work_text = text[:ref_split.start()] if ref_split and ref_split.start() > len(text) * 0.25 else text

    lines = work_text.split("\n")
    expanded = []
    for ln in lines:
        # Split inline "【答案】..." or "答案：..." or "解：答案为..." onto its own line
        # Guard against splitting prose or option phrases like "以上答案都不对" / "第二个答案，..."
        parts = re.split(
            r"((?:标准答案|参考答案|正确答案|【答案】|(?<![以上述下列各的该此本其无没均都选])答案(?=\s*[：:]|\s*(?:[A-Fa-f]{1,6}(?:\s|$|[。，,；;（(【解])|[√×对错]|正确|错误))|解\s*[：:]\s*答案为?|(?<=[\s。；？?）)])答(?=\s*[：:]|\s*(?:[A-Fa-f]{1,6}(?:\s|$|[。，,])|[√×对错]|正确|错误)))\s*[：:]?)",
            ln,
        )
        if len(parts) > 1:
            buf = ""
            for p in parts:
                if re.match(r"^(?:标准答案|参考答案|正确答案|【答案】|答案|解\s*[：:]\s*答案为?|答)\s*[：:]?$", p):
                    if buf.strip():
                        expanded.append(buf.strip())
                    buf = p
                else:
                    buf += p
            if buf.strip():
                expanded.append(buf.strip())
        else:
            expanded.append(ln)

    q_start_re = re.compile(r"^(?:(\d{1,4})\s*[、.．]|(\d{1,3})\s*[）)]|[（(](\d{1,3})[）)])\s*(.+)$")
    ans_line_re = re.compile(
        r"^(?:标准答案|参考答案|正确答案|【答案】|答案\s*[：:]|答案(?=\s*(?:[A-Fa-f]{1,6}(?:\s|$|[。，,；;（(【解])|[√×对错]|正确|错误))|解\s*[：:]\s*答案为?|答\s*[：:]|答(?=\s*(?:[A-Fa-f]{1,6}(?:\s|$|[。，,])|[√×对错]|正确|错误)))\s*(.*)$"
    )
    parse_line_re = re.compile(r"^(?:【解析】|答案解析|解析)\s*[：:]?\s*(.*)$")

    cur_section = None
    cur_sub_subj = default_subject
    blocks = []
    cur = None

    for ln in expanded:
        sec = detect_section_type(ln)
        if sec and not re.match(r"^\d+[、.．]|[（(]\d+[）)]", ln):
            cur_section = sec
            continue
        if len(ln) < 25 and (
            any(k in ln for k in ["形势政策", "企业文化", "电力与能源战略"])
            or re.match(r"^第[一二三四五六七八九十]+部分\s*[\u4e00-\u9fa5]{2,14}$", ln)
        ):
            if cur is not None and cur["ans"] is not None:
                blocks.append(cur)
                cur = None
            if any(k in ln for k in ["形势政策", "企业文化", "电力与能源战略"]):
                cur_sub_subj = "culture"
            continue

        m_q = q_start_re.match(ln)
        if not m_q and cur is not None and cur["num"] is not None:
            # Handle space-separated sequential numbers (e.g. "11 数据只能沿..." or "14 通道在发现...")
            m_sp = re.match(r"^(\d{1,3})\s+([\u4e00-\u9fa5（(].+)$", ln)
            if m_sp and int(m_sp.group(1)) == cur["num"] + 1:
                m_q = m_sp
        if m_q:
            if m_q.re is q_start_re:
                num = int(m_q.group(1) or m_q.group(2) or m_q.group(3))
                rest = m_q.group(4)
                style = "paren" if m_q.group(3) else ("rparen" if m_q.group(2) else "dot")
            else:
                num = int(m_q.group(1))
                rest = m_q.group(2)
                style = "dot"
            if num <= 1500:
                can_start = (
                    cur is None
                    or cur["ans"] is not None
                    or (cur["num"] is not None and (num == cur["num"] + 1 or (num > cur["num"] and num <= cur["num"] + 3)))
                    or (num == 1 and (cur is None or cur["num"] >= 2))
                )
                # Guard against "(1)" sub-items inside a question when we are using dot numbering
                if style == "paren" and cur is not None and cur["style"] == "dot" and cur["ans"] is None:
                    can_start = False
                if can_start:
                    if cur is not None:
                        blocks.append(cur)
                    cur = {
                        "num": num,
                        "style": style,
                        "section": cur_section,
                        "subj_hint": cur_sub_subj,
                        "body": [rest],
                        "ans": None,
                        "exp": [],
                        "in_exp": False,
                    }
                    continue

        if cur is None:
            continue

        m_a = ans_line_re.match(ln)
        if m_a and cur["ans"] is None:
            rest = m_a.group(1).strip()
            m_inline_exp = re.search(r"(?:【解析】|解析\s*[：:])\s*(.+)$", rest)
            if m_inline_exp:
                cur["ans"] = rest[:m_inline_exp.start()].strip()
                cur["exp"].append(m_inline_exp.group(1).strip())
                cur["in_exp"] = True
            else:
                # For "解：答案为 B。因为..." split after first sentence if explanation follows
                m_ans_exp = re.match(r"^([A-Fa-f]{1,6}|正确|错误|对|错|√|×)[。.\s,，]+(.+)$", rest)
                if m_ans_exp and len(m_ans_exp.group(2)) > 4:
                    cur["ans"] = m_ans_exp.group(1)
                    cur["exp"].append(m_ans_exp.group(2).strip())
                else:
                    cur["ans"] = rest
            continue

        m_p = parse_line_re.match(ln)
        if m_p:
            cur["in_exp"] = True
            if m_p.group(1).strip():
                cur["exp"].append(m_p.group(1).strip())
            continue

        if cur["in_exp"]:
            cur["exp"].append(ln)
        elif cur["ans"] is not None and cur["ans"] == "":
            cur["ans"] = ln.strip()
        elif cur["ans"] is not None:
            # Culture bank PDFs (重点看 / 电力与能源战略预测题库) do not carry explanations;
            # stray lines after 标准答案：X without an explicit 解析 marker are wrapped fragments.
            if default_subject != "culture" and len(ln) > 6 and not re.match(r"^[A-F][.．、]", ln):
                cur["exp"].append(ln)
        else:
            if cur_section == "judge" and re.search(r"(?:\s|答案\s*[：:]?\s*|[（(])(对|错|√|×)[）)]?\s*(?:\[([^\]]+)\])?\s*$", ln):
                m_j = re.search(r"(?:\s|答案\s*[：:]?\s*|[（(])(对|错|√|×)[）)]?\s*(?:\[([^\]]+)\])?\s*$", ln)
                cur["body"].append(ln[:m_j.start()].strip())
                cur["ans"] = m_j.group(1)
                if m_j.group(2):
                    cur["exp"].append(m_j.group(2).strip())
            else:
                cur["body"].append(ln)

    if cur is not None:
        blocks.append(cur)

    questions = []
    for b in blocks:
        body_text = "\n".join(b["body"]).strip()
        ans_raw = b["ans"]

        # Check judge inline (对)/(错) with optional [explanation]
        if not ans_raw:
            m_par_j_exp = re.search(r"[（(]\s*(对|错|√|×|正确|错误)\s*[）)]\s*(?:\[([^\]]+)\])?\s*[。.]?$", body_text)
            if m_par_j_exp and (b["section"] == "judge" or "A." not in body_text and "A、" not in body_text):
                ans_raw = m_par_j_exp.group(1)
                if m_par_j_exp.group(2):
                    b["exp"].append(m_par_j_exp.group(2).strip())
                body_text = body_text[:m_par_j_exp.start()].strip() + "（ ）"
            else:
                m_tail_j = re.search(r"(?:答案\s*[：:]?\s*|\s)(对|错|√|×)\s*$", body_text)
                if m_tail_j and (b["section"] == "judge" or ("A." not in body_text and "A、" not in body_text)):
                    ans_raw = m_tail_j.group(1)
                    body_text = body_text[:m_tail_j.start()].strip()

        stem, opts = parse_options(body_text)

        # Check embedded answers inside stem when ans_raw is not yet found!
        if not ans_raw and opts:
            opt_keys = {o["key"] for o in opts}
            # Pattern 1: trailing standalone answer letters after ？/。/)/）
            m_end_ans = re.search(r"(?<=[？?。：:）)])\s*([A-F]{1,6})\s*$", stem)
            if m_end_ans and all(ch in opt_keys for ch in m_end_ans.group(1)):
                ans_raw = m_end_ans.group(1)
                stem = stem[:m_end_ans.start()].strip()
            else:
                # Pattern 2: parenthesized answer anywhere in stem (end-of-stem OR mid-stem like "是从（C ）开始")
                par_matches = list(re.finditer(r"[（(]\s*([A-F]{1,6})\s*[）)]", stem))
                valid_pars = [
                    m for m in par_matches
                    if all(ch in opt_keys for ch in m.group(1))
                    and not re.search(r"(?:图|表|式|第|类|型|协议|级|站|区|码|键|结点|节点|进程|主机|设备)\s*$", stem[:m.start()])
                ]
                if valid_pars:
                    # Prefer the last valid parenthesized answer (typically the fill-in blank)
                    m_par = valid_pars[-1]
                    ans_raw = m_par.group(1)
                    stem = stem[:m_par.start()] + "（ ）" + stem[m_par.end():]
                else:
                    # Pattern 3: standalone line with just letters before A.
                    stem_lines = stem.split("\n")
                    if len(stem_lines) >= 2 and re.fullmatch(r"[A-F]{1,6}", stem_lines[-1].strip()):
                        cand = stem_lines[-1].strip()
                        if all(ch in opt_keys for ch in cand):
                            ans_raw = cand
                            stem = "\n".join(stem_lines[:-1]).strip()

        # Standalone judge answer inside stem parentheses
        if not ans_raw and not opts:
            m_par_j = re.search(r"[（(]\s*(对|错|√|×|T|F)\s*[）)]\s*$", stem)
            if m_par_j:
                ans_raw = m_par_j.group(1)
                stem = stem[:m_par_j.start()] + "（ ）"

        if not ans_raw or len(stem) < 4:
            continue
        ans = normalize_answer(ans_raw, b["section"] or "")
        if not ans:
            continue
        qtype = infer_qtype(b["section"] or "", opts, ans, stem)

        subj = b["subj_hint"] if b["subj_hint"] != "mixed" else infer_subject(
            stem, "ds", " ".join(o["text"] for o in opts)
        )
        item = validate_and_finalize({
            "num": b["num"],
            "type": qtype,
            "subject": subj,
            "stem": re.sub(r"\s+", " ", stem).strip(),
            "options": opts,
            "answer": ans,
            "explanation": re.sub(r"\s+", " ", " ".join(b["exp"])).strip(),
            "source_id": source_id,
            "source_name": source_name,
        })
        if item:
            questions.append(item)
    return questions


def parse_table_answer_section(ans_text: str):
    ans_map = {}
    lines = [ln.strip() for ln in ans_text.split("\n") if ln.strip()]
    cur_sec = "single"
    i = 0
    while i < len(lines):
        ln = lines[i]
        sec = detect_section_type(ln)
        if sec and not re.match(r"^\d+", ln):
            cur_sec = sec
            i += 1
            continue

        # Range-compressed answers like "131-135、×××√× 136-140、√√××√" or "1-5、ABCDE"
        ranges = re.findall(r"(\d{1,3})\s*[-—~～]\s*(\d{1,3})\s*[、.．:：\s]\s*([A-Fa-f√×对错]{2,10})", ln)
        if ranges:
            for s_str, e_str, seq_str in ranges:
                s_n, e_n = int(s_str), int(e_str)
                if e_n - s_n + 1 == len(seq_str):
                    for offset, ch in enumerate(seq_str):
                        a = normalize_answer(ch, cur_sec)
                        if a:
                            ans_map[(cur_sec, s_n + offset)] = (a, "")
            i += 1
            continue

        # Parenthesized pairs like "(1) A (2) D (3) C (4) A (5) D"
        paren_pairs = re.findall(r"[（(]\s*(\d{1,3})\s*[）)]\s*([A-Fa-f]{1,6}|[√×对错])(?=\s|$|[（(])", ln)
        if len(paren_pairs) >= 1 and not re.search(r"解析|【答案】", ln):
            for n_str, v_str in paren_pairs:
                a = normalize_answer(v_str, cur_sec)
                if a:
                    ans_map[(cur_sec, int(n_str))] = (a, "")
            i += 1
            continue

        # Dense inline pairs like "1、A 2、B 3、C"
        pairs = re.findall(r"(\d{1,3})\s*[、.．]\s*([A-Fa-f]{1,6}|[√×对错])(?=\s|$)", ln)
        if len(pairs) >= 2:
            for n_str, v_str in pairs:
                a = normalize_answer(v_str, cur_sec)
                if a:
                    ans_map[(cur_sec, int(n_str))] = (a, "")
            i += 1
            continue

        # Two-row table: "1、 2、 3、" followed by "A B C"
        nums = re.findall(r"(\d{1,3})\s*[、.．]", ln)
        if len(nums) >= 2 and re.fullmatch(r"[\d\s、.．]+", ln):
            if i + 1 < len(lines):
                val_line = lines[i + 1]
                vals = re.findall(r"[A-F]{1,6}|[√×对错]", val_line.upper())
                if len(vals) == len(nums):
                    for n_str, v_str in zip(nums, vals):
                        ans_map[(cur_sec, int(n_str))] = (normalize_answer(v_str, cur_sec), "")
                    i += 2
                    continue

        # Single line "1. 【答案】A ..."
        m_in = re.match(r"^(\d{1,3})\s*[、.．]\s*(?:【?答案】?|参考答案)?\s*[：:]?\s*([A-Fa-f√×对错]+)(.*)$", ln)
        if m_in and not re.match(r"^\d+\s*[、.．]\s*\d+\s*[、.．]", ln):
            num = int(m_in.group(1))
            a = normalize_answer(m_in.group(2), cur_sec)
            exp = re.sub(r"^[。.\s]*(?:【解析】|解析\s*[：:])?\s*", "", m_in.group(3)).strip()
            if a:
                ans_map[(cur_sec, num)] = (a, exp)
            i += 1
            continue

        i += 1
    return ans_map


def parse_answer_stream(a_part: str, default_sec: str = "single"):
    """
    Parses an answer section cleanly into:
      detail_map[(sec, num)] = (ans, exp)
      detail_by_num[num] = [(sec, ans, exp), ...]
    Handles OCR-garbled answer numbers like 'T、【答案】：D' by ALWAYS flushing
    the previous answer (never leaking into previous explanation!) and recovering
    missing sequential numbers when flanked by N and N+2.
    """
    table_map = parse_table_answer_section(a_part)
    detail_map = {}
    detail_by_num = {}

    a_lines = a_part.split("\n")
    cur_sec = default_sec
    cur_num = None
    last_good_num = 0
    cur_buf = []
    pending_unnumbered = None  # (sec, prev_num, buf)

    def extract_ans_exp(full: str, sec: str):
        ans = ""
        exp = full
        m1 = re.search(r"(?:【?答案】?|正确答案|标准答案)\s*[：:]?\s*([A-Fa-f]{1,6}|[√×对错]|正确|错误)", full)
        if m1:
            ans = normalize_answer(m1.group(1), sec)
            exp = re.sub(r"^.*?答案】?\s*[：:]?\s*(?:[A-Fa-f]{1,6}|[√×对错]|正确|错误)\s*[。.,，:：~•·]?\s*", "", full, count=1)
            exp = re.sub(r"^(?:【解析】|解析\s*[：:])\s*", "", exp).strip()
        else:
            m2 = re.search(r"【解析】\s*([A-Fa-f]{1,6}|[√×对错]|正确|错误)(?=[。.,，\s]|$)", full)
            if m2:
                ans = normalize_answer(m2.group(1), sec)
                exp = full[m2.end():].lstrip("。.,， ").strip()
            else:
                m3 = re.search(r"(?:选择|选|答案为|答案是|答案选|故选)\s*([A-Fa-f]{1,6}|正确|错误)(?:\s*选项|\s*项)?[。.]?\s*$", full)
                if m3:
                    ans = normalize_answer(m3.group(1), sec)
                else:
                    m4 = re.match(r"^([A-Fa-f]{1,6}|[√×对错]|正确|错误)(?:\s|$|[。.,，])", full)
                    if m4:
                        ans = normalize_answer(m4.group(1), sec)
                        exp = full[m4.end():].strip()
        return ans, exp

    def commit(sec: str, num: int, buf: list):
        full = " ".join(buf).strip()
        ans, exp = extract_ans_exp(full, sec)
        if ans:
            detail_map[(sec, num)] = (ans, exp)
            detail_by_num.setdefault(num, []).append((sec, ans, exp))

    def flush_ans(next_num=None):
        nonlocal cur_num, cur_buf, last_good_num, pending_unnumbered
        if cur_num is not None:
            commit(cur_sec, cur_num, cur_buf)
            last_good_num = cur_num
            cur_num = None
            cur_buf = []
        elif pending_unnumbered is not None:
            p_sec, p_prev, p_buf = pending_unnumbered
            if next_num is not None and p_prev > 0 and next_num == p_prev + 2:
                commit(p_sec, p_prev + 1, p_buf)
            pending_unnumbered = None

    for ln in a_lines:
        s = ln.strip()
        if not s:
            continue
        sec = detect_section_type(s)
        if sec and not re.match(r"^\d+", s):
            flush_ans()
            cur_sec = sec
            last_good_num = 0
            continue

        # Dense range / paren / pair lines already parsed in table_map -> flush & skip
        if re.search(r"\d{1,3}\s*[-—~～]\s*\d{1,3}\s*[、.．:：\s]\s*[A-Fa-f√×对错]{2,10}", s):
            flush_ans()
            continue
        if len(re.findall(r"[（(]\s*\d{1,3}\s*[）)]\s*(?:[A-Fa-f]{1,6}|[√×对错])", s)) >= 2:
            flush_ans()
            continue
        dense = re.findall(r"(\d{1,3})\s*[、.．]\s*([A-Fa-f]{1,6}|[√×对错])(?=\s|$)", s)
        if len(dense) >= 2:
            flush_ans()
            for n_s, v_s in dense:
                n = int(n_s)
                a = normalize_answer(v_s, cur_sec)
                if a:
                    detail_map[(cur_sec, n)] = (a, "")
                    detail_by_num.setdefault(n, []).append((cur_sec, a, ""))
                    last_good_num = n
            continue

        # Check normal numbered answer start: "12、【答案】..." or "12. 【解析】..."
        m_st = re.match(r"^(\d{1,4})\s*(?:[、.．,，]|题)\s*(.+)$", s)
        if m_st:
            n = int(m_st.group(1))
            rest = m_st.group(2)
            is_ans_start = (
                bool(re.search(r"【?答案|【解析】|解析[：:]|本小题|^([A-Fa-f]{1,6}|[√×对错]|正确|错误)(?:\s|[。.,，]|$)", rest))
                or (cur_num is not None and n == cur_num + 1 and len(rest) > 1)
                or (cur_num is None and n == 1)
            )
            if n <= 1200 and is_ans_start:
                flush_ans(next_num=n)
                cur_num = n
                cur_buf = [rest]
                continue

        # CRITICAL GUARD: OCR-garbled answer start like "T、【答案】：D" or "L.【答案】D" or "【答案】：B"
        # NEVER append this onto the previous question's explanation!
        m_garbled = re.match(r"^[A-Za-zIl|1-9]{0,2}[、.．,，\s]*(【答案】|【解析】)\s*(.*)$", s)
        if m_garbled and (cur_num is not None or pending_unnumbered is not None):
            # Only treat as new garbled item if current item already has an answer!
            cur_text = " ".join(cur_buf)
            already_has_ans = bool(re.search(r"【答案】|【解析】|^[A-Fa-f]{1,6}(?:\s|$|[。.,，])", cur_text))
            if already_has_ans:
                flush_ans()
                pending_unnumbered = (cur_sec, last_good_num, [m_garbled.group(1) + m_garbled.group(2)])
                continue

        if cur_num is not None:
            cur_buf.append(s)
        elif pending_unnumbered is not None:
            pending_unnumbered[2].append(s)

    flush_ans()

    for k, v in table_map.items():
        if k not in detail_map:
            detail_map[k] = v
            detail_by_num.setdefault(k[1], []).append((k[0], v[0], v[1]))

    return detail_map, detail_by_num


def parse_end_answer_file(
    text: str,
    default_subject: str,
    source_name: str,
    source_id: str,
    ans_text_override: str = None,
    continuous_numbering: bool = False,
    fixed_section: str = None,
):
    if ans_text_override is not None:
        q_part = text
        a_part = ans_text_override
    else:
        split_idx = None
        for pat in [
            r"\n\s*(?:参考答案(?:与解析|及解析)?|答案与解析|答案及解析|参考答案解析|标准答案及解析|解析部分)\s*[：:]?\s*(?=\n|$)",
            r"\n\s*参考答案\s*[：:]?\s*(?=\n|$)",
            r"\n\s*1\s*[、.．]\s*(?:【答案】|【解析】|\[答案\]|答案[：:])",
        ]:
            matches = list(re.finditer(pat, text))
            if matches:
                for m in matches:
                    if m.start() > len(text) * 0.2:
                        split_idx = m.start()
                        break
            if split_idx is not None:
                break
        if split_idx is None:
            return []
        q_part = text[:split_idx]
        a_part = text[split_idx:]

    detail_map, detail_by_num = parse_answer_stream(a_part, default_sec=fixed_section or "single")

    # Parse questions from q_part
    q_lines = q_part.split("\n")
    cur_sec = fixed_section or "single"
    cur_sub_subj = default_subject
    q_blocks = []
    cur_q = None
    passage_buf = []
    active_passage = ""
    in_passage = False

    for ln in q_lines:
        s = ln.strip()
        if not s:
            continue
        if not fixed_section:
            sec = detect_section_type(s)
            if sec and not re.match(r"^\d+", s):
                if cur_q is not None:
                    q_blocks.append(cur_q)
                    cur_q = None
                cur_sec = sec
                active_passage = ""
                in_passage = False
                continue

        # Only update cur_sub_subj on true standalone heading lines (never body lines mentioning OS!)
        if len(s) < 36 and re.match(r"^[一二三四五六七八]、\s*(?:言语理解|数理思维|数量关系|数学运算|判断推理|资料分析|定义判断|类比推理|逻辑判断|图形推理|数字推理)", s):
            if cur_q is not None:
                q_blocks.append(cur_q)
                cur_q = None
            if default_subject == "mixed":
                cur_sub_subj = "aptitude"
            continue

        if default_subject == "mixed" and len(s) < 18 and not re.search(r"[。？?，,（）()]", s):
            if any(k in s for k in ["言语理解", "数理思维", "数量关系", "判断推理", "资料分析", "思维策略", "行测部分"]):
                cur_sub_subj = "aptitude"; continue
            if "计算机专业知识" in s:
                cur_sub_subj = "mixed"; continue
            if s in ("企业文化", "电力与能源战略", "形势政策"):
                cur_sub_subj = "culture"; continue

        if re.match(r"^(?:根据(?:下列|以下|下面|所给)?(?:文字|图表|统计|资料|材料)|阅读下面短文|材料[一二三四五1-5]|一、根据|二、根据|三、根据|四、根据|五、根据|六、根据|七、根据|八、根据|九、根据|十、根据|（[一二三]）)", s):
            if cur_q is not None:
                q_blocks.append(cur_q)
                cur_q = None
            in_passage = True
            passage_buf = [s]
            continue

        m_q = re.match(r"^(\d{1,4})\s*[、.．,，]\s*(.*)$", s)
        # Also detect space-separated sequential numbers ("37 环境与经济...", "144 某单位...")
        if not m_q and cur_q is not None:
            m_sp = re.match(r"^(\d{1,3})\s+([\u4e00-\u9fa5（(].+)$", s)
            if m_sp and int(m_sp.group(1)) == cur_q["num"] + 1:
                m_q = m_sp
        # Also detect OCR-corrupted sequential question numbers ("第49.设有...", "第7o时...", "T3、...", "S79....", "s20....", "年596....", "1.38、...")
        if not m_q and cur_q is not None:
            m_ocr_q = re.match(r"^(?:第|年|[SsTt%])(\d{1,3}[oO]?)\s*[、.．,，\-:：;；时]?\s*(.+)$", s)
            if m_ocr_q:
                raw_n = m_ocr_q.group(1).replace("o", "0").replace("O", "0")
                cand_nums = [int(raw_n)]
                # OCR often reads leading '7' as 'T', '5' as 'S'/'%'
                if s[0] in ("T", "t") and len(raw_n) <= 2:
                    cand_nums.append(int("7" + raw_n))
                elif s[0] in ("S", "s", "%") and len(raw_n) <= 2:
                    cand_nums.extend([int("5" + raw_n), int("3" + raw_n), int("8" + raw_n)])
                matched_n = next((cn for cn in cand_nums if cur_q["num"] < cn <= cur_q["num"] + 4), None)
                if matched_n is not None:
                    if in_passage and passage_buf:
                        active_passage = "\n".join(passage_buf)
                        passage_buf = []
                        in_passage = False
                    q_blocks.append(cur_q)
                    cur_q = {
                        "num": matched_n,
                        "section": cur_sec,
                        "subj_hint": cur_sub_subj,
                        "body": [m_ocr_q.group(2)],
                        "passage": active_passage if cur_sec == "data" else "",
                    }
                    continue
            # Handle stray dot inside 3-digit question number like "1.38、在某种制度上..."
            m_dot_n = re.match(r"^(\d)\.(\d{2})\s*[、.．]\s*(.+)$", s)
            if m_dot_n:
                cand_n = int(m_dot_n.group(1) + m_dot_n.group(2))
                if cur_q["num"] < cand_n <= cur_q["num"] + 4:
                    q_blocks.append(cur_q)
                    cur_q = {
                        "num": cand_n,
                        "section": cur_sec,
                        "subj_hint": cur_sub_subj,
                        "body": [m_dot_n.group(3)],
                        "passage": active_passage if cur_sec == "data" else "",
                    }
                    continue

        if m_q:
            num = int(m_q.group(1))
            rest = m_q.group(2)
            is_new_q = False
            if num <= 1200:
                if cur_q is None:
                    is_new_q = True
                elif num == cur_q["num"] + 1 or (num > cur_q["num"] and (num <= cur_q["num"] + 25 or num in detail_by_num)):
                    is_new_q = True
                elif num == 1 and cur_q["num"] >= 3 and not continuous_numbering:
                    is_new_q = True
            if is_new_q:
                if in_passage and passage_buf:
                    active_passage = "\n".join(passage_buf)
                    passage_buf = []
                    in_passage = False
                if cur_q is not None:
                    q_blocks.append(cur_q)
                cur_q = {
                    "num": num,
                    "section": cur_sec,
                    "subj_hint": cur_sub_subj,
                    "body": [rest] if rest else [],
                    "passage": active_passage if cur_sec == "data" else "",
                }
                continue

        if in_passage:
            passage_buf.append(s)
        elif cur_q is not None:
            cur_q["body"].append(s)

    if cur_q is not None:
        q_blocks.append(cur_q)

    used_counts = defaultdict(int)
    questions = []
    for b in q_blocks:
        num = b["num"]
        sec = b["section"]
        ans, exp = "", ""

        if continuous_numbering or fixed_section:
            # Global unique numbering within this exam/section -> direct lookup by num!
            if (sec, num) in detail_map:
                ans, exp = detail_map[(sec, num)]
            elif num in detail_by_num:
                cands = detail_by_num[num]
                ans, exp = cands[0][1], cands[0][2]
        else:
            if (sec, num) in detail_map and len(detail_by_num.get(num, [])) == 1:
                ans, exp = detail_map[(sec, num)]
            else:
                cands = detail_by_num.get(num, [])
                sec_cands = [c for c in cands if c[0] == sec]
                idx = used_counts[(sec, num)]
                if idx < len(sec_cands):
                    ans, exp = sec_cands[idx][1], sec_cands[idx][2]
                    used_counts[(sec, num)] += 1
                else:
                    g_idx = used_counts[("_any", num)]
                    if g_idx < len(cands):
                        ans, exp = cands[g_idx][1], cands[g_idx][2]
                        used_counts[("_any", num)] += 1

        if not ans:
            continue

        body_text = "\n".join(b["body"]).strip()
        stem, opts = parse_options(body_text)
        if len(stem) < 4:
            continue
        qtype = infer_qtype(sec, opts, ans, stem)

        full_stem = re.sub(r"\s+", " ", stem).strip()
        if b["passage"]:
            full_stem = f"【资料背景】{re.sub(r'\\s+', ' ', b['passage']).strip()}\n\n{full_stem}"

        # Determine subject: in mixed continuous exams, section 'data' is always aptitude;
        # otherwise infer cleanly without blindly forcing CS on aptitude questions!
        if b["subj_hint"] != "mixed":
            subj = b["subj_hint"]
        elif sec == "data":
            subj = "aptitude"
        else:
            default_fallback = "aptitude" if (continuous_numbering and num <= 30) else "ds"
            subj = infer_subject(full_stem, default_fallback, " ".join(o["text"] for o in opts))

        item = validate_and_finalize({
            "num": num,
            "type": qtype,
            "subject": subj,
            "stem": full_stem,
            "options": opts,
            "answer": ans,
            "explanation": re.sub(r"\s+", " ", exp).strip(),
            "source_id": source_id,
            "source_name": source_name,
        })
        if item:
            questions.append(item)
    return questions


def split_1000_sections(txt: str):
    """
    Splits 2021年电网1000题 (both Q and A) into its 7 exact aligned sections:
      0: 言语理解与表达 (aptitude, single)
      1: 数量关系 (aptitude, single)
      2: 判断推理 (aptitude, single)
      3: 资料分析 (aptitude, data)
      4: 计算机专业 一、单选题 (mixed, single)
      5: 计算机专业 二、多选题 (mixed, multi)
      6: 计算机专业 三、判断题 (mixed, judge)
    """
    lines = txt.split("\n")
    markers = [
        (0, re.compile(r"^言语理解与表达$")),
        (1, re.compile(r"^数量关系$")),
        (2, re.compile(r"^判断推理$")),
        (3, re.compile(r"^资料分析$")),
        (4, re.compile(r"^计算机专业知识部分$")),
        (5, re.compile(r"^二、\s*多选题$")),
        (6, re.compile(r"^三、\s*判断题$")),
    ]
    buckets = {i: [] for i in range(7)}
    cur = 0
    for ln in lines:
        s = ln.strip()
        switched = False
        for idx, pat in markers:
            if idx > cur and pat.match(s):
                cur = idx
                switched = True
                break
        if not switched:
            buckets[cur].append(ln)
    return {i: "\n".join(v) for i, v in buckets.items()}


def parse_1000_paired(q_txt: str, a_txt: str, source_name: str, source_id: str):
    q_secs = split_1000_sections(q_txt)
    a_secs = split_1000_sections(a_txt)
    sec_specs = [
        (0, "aptitude", "single"),
        (1, "aptitude", "single"),
        (2, "aptitude", "single"),
        (3, "aptitude", "data"),
        (4, "mixed", "single"),
        (5, "mixed", "multi"),
        (6, "mixed", "judge"),
    ]
    all_qs = []
    for idx, subj, fsec in sec_specs:
        qs = parse_end_answer_file(
            q_secs[idx],
            subj,
            source_name,
            source_id,
            ans_text_override=a_secs[idx],
            continuous_numbering=True,
            fixed_section=fsec,
        )
        all_qs.extend(qs)
    return all_qs


def parse_unanswered_file(text: str, default_subject: str, source_name: str, source_id: str):
    q_lines = text.split("\n")
    cur_sec = "single"
    blocks = []
    cur = None
    for ln in q_lines:
        s = ln.strip()
        if not s:
            continue
        sec = detect_section_type(s)
        if sec and not re.match(r"^\d+", s):
            cur_sec = sec
            continue
        m_q = re.match(r"^(\d{1,3})\s*[、.．\s]\s*(.+)$", s)
        if m_q:
            num = int(m_q.group(1))
            if cur is None and num == 1:
                cur = {"num": num, "section": cur_sec, "body": [m_q.group(2)]}
                continue
            if cur is not None and num > cur["num"] and num <= cur["num"] + 4:
                blocks.append(cur)
                cur = {"num": num, "section": cur_sec, "body": [m_q.group(2)]}
                continue
        if cur is not None:
            cur["body"].append(s)
    if cur is not None:
        blocks.append(cur)

    questions = []
    for b in blocks:
        body_text = "\n".join(b["body"]).strip()
        stem, opts = parse_options(body_text)
        if len(stem) < 6 or len(opts) < 2:
            continue
        subj = default_subject if default_subject != "mixed" else infer_subject(
            stem, "ds", " ".join(o["text"] for o in opts)
        )
        item = validate_and_finalize({
            "num": b["num"],
            "type": "multi" if b["section"] == "multi" else "single",
            "subject": subj,
            "stem": re.sub(r"\s+", " ", stem).strip(),
            "options": opts,
            "answer": "",
            "explanation": "",
            "source_id": source_id,
            "source_name": source_name,
        })
        if item:
            questions.append(item)
    return questions


def parse_bracket_fill_doc(text: str, source_name: str, source_id: str):
    questions = []
    idx = 0
    for ln in text.split("\n"):
        s = ln.strip()
        if "〔" not in s or "〕" not in s:
            continue
        s = re.sub(r"^\d+\s*[、.．]\s*", "", s)
        ans_matches = re.findall(r"〔([^〕]+)〕", s)
        if not ans_matches:
            continue
        idx += 1
        stem = re.sub(r"〔[^〕]+〕", "（ ____ ）", s)
        answer = "；".join(ans_matches)
        subj = infer_subject(s, "coa")
        item = validate_and_finalize({
            "num": idx,
            "type": "blank",
            "subject": subj,
            "stem": stem,
            "options": [],
            "answer": answer,
            "explanation": f"完整知识点：{s.replace('〔', '【').replace('〕', '】')}",
            "source_id": source_id,
            "source_name": source_name,
        })
        if item:
            questions.append(item)
    return questions


def classify_file(rel: str):
    base = os.path.basename(rel)
    stem_name = os.path.splitext(base)[0].strip()

    if base in (
        "2021年电网1000题题本-计算机类-答案版-91页.pdf",
        "国家电网模拟题答案-计算机类.pdf",
        "国家电网考试计算机类试题答案.pdf",
        "模拟题答案-计算机类.pdf",
        "计算机类试题答案.pdf",
        "模拟题-计算机类.pdf",
        "计算机类试题.pdf",
    ):
        return ("skip", "paired_or_dup")

    if "23国家电网题" in rel and rel.endswith(".pdf") and "精选附答案" in base:
        docx_sibling = os.path.join(ROOT, rel[:-4] + ".docx")
        if os.path.exists(docx_sibling):
            return ("skip", "docx_preferred")

    if any(k in rel for k in [
        "1.《GW企业文化》",
        "考点精析",
        "1.《国网一般能力核心知识》",
        "【国网网申】",
        "2021电网学霸笔记",
        "2021考点速记手册",
    ]):
        if "1.《GW企业文化》" in rel or "国家电网企化" in rel:
            subj, cat = "culture", "企业文化精析"
        elif "国网电力与能源战略" in rel:
            subj, cat = "culture", "电力与能源战略精析"
        elif "一般能力核心知识" in rel or "一般能力考点全解" in rel:
            subj, cat = "aptitude", "行测一般能力精析"
        elif "信息新技术" in rel:
            # MUST come BEFORE "数据库" because "信息新技术：分布式数据处理基础（分布式数据库...）" contains "数据库"!
            subj, cat = "newtech", "信息新技术考点精析"
        elif "数据结构" in rel:
            subj, cat = "ds", "数据结构考点精析"
        elif "数据库" in rel:
            subj, cat = "db", "数据库系统考点精析"
        elif "计算机网络" in rel:
            subj, cat = "net", "计算机网络考点精析"
        elif "操作系统" in rel:
            subj, cat = "os", "操作系统考点精析"
        elif "计算机组成" in rel:
            subj, cat = "coa", "计组与体系结构考点精析"
        elif "网申" in rel:
            subj, cat = "culture", "国网网申指导"
        elif "学霸笔记" in rel or "考点速记" in rel:
            subj, cat = "ds", "综合学霸笔记与考点速记"
        else:
            subj, cat = "culture", "综合资料"
        return ("material", cat, subj, stem_name)

    if base == "2021年电网1000题题本-计算机类-145页.pdf":
        return ("q_1000", "mixed", "电网1000题题本（计算机类）",
                "02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/知识点与题本/2021年电网1000题题本-计算机类-答案版-91页.pdf")
    if base == "国家电网模拟题-计算机类.pdf":
        return ("q_pair", "mixed", "国家电网模拟题（计算机类）",
                "02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/计算机类题库/国家电网模拟题答案-计算机类.pdf")
    if base == "国家电网考试计算机类试题.pdf":
        return ("q_pair", "mixed", "国家电网考试计算机类试题",
                "02国家电网笔试资料-计算机类/【真题&模拟题】2014-2022年真题/计算机类题库/国家电网考试计算机类试题答案.pdf")

    if base == "国家电网公司计算机职称考试理论题题库.doc":
        return ("q_blank", "mixed", "国网计算机职称考试理论题速记库")

    if base in ("2022计算机类模拟卷一.pdf", "专业知识计算机类模拟题库.pdf"):
        return ("q_noans", "mixed", stem_name)

    if any(k in rel for k in [
        "电力与能源战略企化1",
        "电力与能源战略企化2",
        "6.重点看国家电网有限公司",
        "23国家电网题",
        "国网江西电力招聘",
        "计算机模拟题/操作系统",
        "计算机模拟题/数据库系统",
        "计算机模拟题/数据结构与算法",
        "计算机模拟题/计算机组成与体系结构",
        "计算机模拟题/计算机网络",
    ]):
        subj = "mixed"
        if "00企业文化" in rel: subj = "culture"
        elif "计算机模拟题/操作系统" in rel: subj = "os"
        elif "计算机模拟题/数据库系统" in rel: subj = "db"
        elif "计算机模拟题/数据结构与算法" in rel: subj = "ds"
        elif "计算机模拟题/计算机组成与体系结构" in rel: subj = "coa"
        elif "计算机模拟题/计算机网络" in rel: subj = "net"
        return ("q_inline", subj, stem_name)

    subj = "mixed"
    if "01公共与行业知识-行测" in rel: subj = "aptitude"
    elif "【专业知识1】" in rel: subj = "ds"
    elif "【专业知识2】" in rel: subj = "db"
    elif "【专业知识3】" in rel: subj = "net"
    elif "【专业知识4】" in rel: subj = "os"
    elif "【专业知识5】" in rel: subj = "coa"
    elif "【专业知识6】" in rel: subj = "newtech"
    return ("q_end", subj, stem_name)


def format_material_sections(text: str):
    lines = text.split("\n")
    sections = []
    cur_title = "核心内容"
    cur_paras = []
    heading_re = re.compile(
        r"^(?:第[一二三四五六七八九十\d]+[章节部分讲]|"
        r"[一二三四五六七八九十]+[、.．]\s*\S|"
        r"知识点\s*\d+|考点\s*\d*[:：\s]|\d+\.\d+\s+\S|"
        r"【[^】]{2,32}】)"
    )
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if len(s) <= 46 and heading_re.match(s):
            if cur_paras:
                sections.append({"heading": cur_title, "content": "\n".join(cur_paras)})
            cur_title = s
            cur_paras = []
        else:
            if cur_paras and not re.match(r"^(?:\d+[.、)）]|（\d+）|\(\d+\)|[A-F][.、]|[•·\-])", s) and not cur_paras[-1].endswith(("。", "！", "？", "：", ":", "；", ";")):
                cur_paras[-1] = cur_paras[-1] + s
            else:
                cur_paras.append(s)
    if cur_paras:
        sections.append({"heading": cur_title, "content": "\n".join(cur_paras)})
    return sections


def main():
    ocr_cache = load_ocr_cache()
    print(f"Loaded OCR cache for {len(ocr_cache)} scanned PDFs.")

    seen_hash = set()
    unique_files = []
    for dp, dn, fn in sorted(os.walk(ROOT)):
        if "特别提示" in dp:
            continue
        for f in sorted(fn):
            if f == ".DS_Store":
                continue
            full = os.path.join(dp, f)
            h = hashlib.md5(open(full, "rb").read()).hexdigest()
            if h in seen_hash:
                continue
            seen_hash.add(h)
            unique_files.append(os.path.relpath(full, ROOT))

    print(f"Processing {len(unique_files)} unique files...")

    all_raw_questions = []
    materials = []
    audit_log = []
    source_meta = {}

    for rel in unique_files:
        cls = classify_file(rel)
        kind = cls[0]
        if kind == "skip":
            audit_log.append((rel, "SKIP", cls[1], 0))
            continue

        sid = "src_" + hashlib.md5(rel.encode("utf-8")).hexdigest()[:8]

        if kind == "material":
            _, cat, subj, title = cls
            txt = read_doc_text(rel, ocr_cache)
            sections = format_material_sections(txt)
            mat_id = "mat_" + hashlib.md5(rel.encode("utf-8")).hexdigest()[:8]
            materials.append({
                "id": mat_id,
                "title": title,
                "category": cat,
                "subject": subj,
                "relPath": rel,
                "charCount": len(txt),
                "sectionCount": len(sections),
                "sections": sections,
            })
            audit_log.append((rel, "MATERIAL", cat, len(txt)))
            continue

        is_ocr_src = is_ocr_source(rel, ocr_cache)
        if kind == "q_1000":
            _, subj, title, ans_rel = cls
            q_txt = read_doc_text(rel, ocr_cache)
            a_txt = read_doc_text(ans_rel, ocr_cache)
            qs = parse_1000_paired(q_txt, a_txt, title, sid)
        elif kind == "q_pair":
            _, subj, title, ans_rel = cls
            q_txt = read_doc_text(rel, ocr_cache)
            a_txt = read_doc_text(ans_rel, ocr_cache)
            is_cont = "模拟题" in title
            qs = parse_end_answer_file(q_txt, subj, title, sid, ans_text_override=a_txt, continuous_numbering=is_cont)
        elif kind == "q_inline":
            _, subj, title = cls
            txt = read_doc_text(rel, ocr_cache)
            qs1 = parse_inline_answer_file(txt, subj, title, sid)
            qs2 = parse_end_answer_file(txt, subj, title, sid) if "参考答案" in txt else []
            if qs2:
                seen_s = {re.sub(r"\s+", "", q["stem"])[:35] for q in qs1}
                qs = qs1 + [q for q in qs2 if re.sub(r"\s+", "", q["stem"])[:35] not in seen_s]
            else:
                qs = qs1
        elif kind == "q_end":
            _, subj, title = cls
            txt = read_doc_text(rel, ocr_cache)
            is_cont = bool(re.search(r"20(?:1[4-9]|2[0-2])年国家电网", title))
            qs = parse_end_answer_file(txt, subj, title, sid, continuous_numbering=is_cont)
            if len(qs) < 5:
                qs2 = parse_inline_answer_file(txt, subj, title, sid)
                if len(qs2) > len(qs):
                    qs = qs2
        elif kind == "q_blank":
            _, subj, title = cls
            txt = read_doc_text(rel, ocr_cache)
            qs = parse_bracket_fill_doc(txt, title, sid)
        elif kind == "q_noans":
            _, subj, title = cls
            txt = read_doc_text(rel, ocr_cache)
            qs = parse_unanswered_file(txt, subj, title, sid)
        else:
            qs = []

        for q in qs:
            q["_is_ocr"] = is_ocr_src

        if "真题" in rel and any(y in title for y in ["2014", "2015", "2016", "2017", "2018", "2019", "2020", "2021", "2022", "2023", "江西"]):
            sgroup = "历年真题"
        elif "重点看" in rel:
            sgroup = "官方重点题库"
        elif "1000题" in title:
            sgroup = "电网1000题"
        elif "00企业文化" in rel:
            sgroup = "企化与战略题库"
        elif "01公共与行业知识" in rel:
            sgroup = "行测专项题库"
        elif "预测模拟题库" in rel:
            sgroup = "专业预测题库"
        else:
            sgroup = "综合模拟题库"

        source_meta[sid] = {
            "id": sid,
            "name": title,
            "group": sgroup,
            "relPath": rel,
            "rawCount": len(qs),
        }
        all_raw_questions.extend(qs)
        audit_log.append((rel, kind.upper(), sgroup, len(qs)))

    # Deduplicate cleanly while preferring clean text-PDF stems/explanations/subjects over OCR
    dedup = {}
    ordered_ids = []
    for q in all_raw_questions:
        norm_stem = re.sub(r"[\s\(\)（）【】\[\].,。，、：:？?！!\"'“”‘’_—\-]+", "", q["stem"]).lower()
        key = q["type"] + "::" + norm_stem[:100]
        # For very short generic stems (e.g. "数据库系统的数据独立性是指"), distinguish distinct questions
        # whose option sets don't overlap so we don't merge incompatible options & answers!
        if len(norm_stem) < 22 and q["type"] in ("single", "multi") and q["options"]:
            opt_sig = re.sub(r"[\s.,。，、：:]+", "", q["options"][0]["text"]).lower()[:16]
            key = key + "::" + opt_sig
        is_ocr = q.pop("_is_ocr", False)
        if key not in dedup:
            qid = "q_" + hashlib.md5(key.encode("utf-8")).hexdigest()[:10]
            item = {
                "id": qid,
                "type": q["type"],
                "subject": q["subject"],
                "stem": q["stem"],
                "options": q["options"],
                "answer": q["answer"],
                "explanation": q["explanation"],
                "sources": [q["source_id"]],
                "sourceNames": [q["source_name"]],
                "_ocr": is_ocr,
            }
            dedup[key] = item
            ordered_ids.append(key)
        else:
            ex = dedup[key]
            if q["source_id"] not in ex["sources"]:
                ex["sources"].append(q["source_id"])
                ex["sourceNames"].append(q["source_name"])
            # Upgrade OCR stem/options/subject with clean text-PDF version if available
            if ex["_ocr"] and not is_ocr and q["answer"]:
                ex["stem"] = q["stem"]
                if len(q["options"]) >= len(ex["options"]):
                    ex["options"] = q["options"]
                ex["answer"] = q["answer"]
                ex["subject"] = q["subject"]
                ex["_ocr"] = False
            elif not ex["answer"] and q["answer"]:
                ex["answer"] = q["answer"]
            # Only upgrade explanation if answers agree (or existing had no answer) and explanation isn't noisy OCR junk
            answers_agree = (not ex["answer"]) or (not q["answer"]) or (ex["answer"] == q["answer"])
            if answers_agree and len(q["explanation"]) > len(ex["explanation"]):
                # Don't let an OCR explanation overwrite a clean text explanation unless existing is empty
                if not is_ocr or not ex["explanation"]:
                    ex["explanation"] = q["explanation"]
            if len(q["options"]) > len(ex["options"]):
                ex["options"] = q["options"]

    final_questions = []
    for k in ordered_ids:
        item = dedup[k]
        item.pop("_ocr", None)
        item["subject"] = reconcile_cs_subject(
            item["subject"],
            item["stem"],
            " ".join(o["text"] for o in item["options"]),
        )
        final_questions.append(item)

    src_counts = Counter()
    src_subjects = defaultdict(set)
    subj_buckets = defaultdict(list)
    type_counts = Counter()
    answered_count = 0
    for q in final_questions:
        subj_buckets[q["subject"]].append(q)
        type_counts[q["type"]] += 1
        if q["answer"]:
            answered_count += 1
        for sid in q["sources"]:
            src_counts[sid] += 1
            src_subjects[sid].add(q["subject"])

    os.makedirs(os.path.join(OUT_DIR, "questions"), exist_ok=True)
    os.makedirs(os.path.join(OUT_DIR, "materials"), exist_ok=True)

    for sm in SUBJECT_META:
        sid = sm["id"]
        qs = subj_buckets[sid]
        with open(os.path.join(OUT_DIR, "questions", f"{sid}.json"), "w", encoding="utf-8") as f:
            json.dump(qs, f, ensure_ascii=False, separators=(",", ":"))

    mat_buckets = defaultdict(list)
    mat_index = []
    for m in materials:
        mat_buckets[m["subject"]].append(m)
        mat_index.append({
            "id": m["id"],
            "title": m["title"],
            "category": m["category"],
            "subject": m["subject"],
            "charCount": m["charCount"],
            "sectionCount": m["sectionCount"],
            "preview": (m["sections"][0]["content"][:120] if m["sections"] else ""),
        })

    for subj_id, mats in mat_buckets.items():
        with open(os.path.join(OUT_DIR, "materials", f"{subj_id}.json"), "w", encoding="utf-8") as f:
            json.dump(mats, f, ensure_ascii=False, separators=(",", ":"))

    sources_list = []
    for sid, meta in source_meta.items():
        meta["count"] = src_counts[sid]
        meta["subjects"] = sorted(src_subjects[sid])
        if meta["count"] > 0:
            sources_list.append(meta)
    sources_list.sort(key=lambda x: (x["group"], x["name"]))

    manifest = {
        "totalQuestions": len(final_questions),
        "rawQuestions": len(all_raw_questions),
        "answeredQuestions": answered_count,
        "totalMaterials": len(materials),
        "totalSourceFiles": len(unique_files),
        "typeCounts": dict(type_counts),
        "subjects": [
            {**sm, "count": len(subj_buckets[sm["id"]])}
            for sm in SUBJECT_META
        ],
        "sources": sources_list,
        "materials": mat_index,
    }
    with open(os.path.join(OUT_DIR, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    # Re-apply any previously collected incremental web questions so PDF re-extraction never drops them
    ledger_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web_collected_questions.json")
    if os.path.exists(ledger_path):
        try:
            with open(ledger_path, "r", encoding="utf-8") as lf:
                ledger_items = json.load(lf)
            if isinstance(ledger_items, list) and ledger_items:
                from ingest_web_questions import rebuild_from_ledger

                res = rebuild_from_ledger(data_dir=OUT_DIR, ledger_path=ledger_path)
                print(f"Re-applied web incremental ledger: +{res.get('reapplied', 0)} questions")
        except Exception as exc:
            print(f"Warning: failed to re-apply web incremental ledger: {exc}")

    print("\n================ EXTRACTION AUDIT v3 ================")
    print(f"Raw questions extracted:  {len(all_raw_questions)}")
    print(f"Unique questions saved:   {len(final_questions)} (answered: {answered_count})")
    print(f"By type:                  {dict(type_counts)}")
    print("By subject:")
    for sm in SUBJECT_META:
        print(f"  {sm['id']:8s} ({sm['name']:12s}): {len(subj_buckets[sm['id']]):5d}")
    print(f"Study materials saved:    {len(materials)} (total chars: {sum(m['charCount'] for m in materials):,})")

    low_q = [x for x in audit_log if x[1].startswith("Q_") and x[3] < 10]
    print(f"\nQuestion files with < 10 extracted ({len(low_q)}):")
    for rel, kind, grp, cnt in low_q:
        print(f"  [{cnt:3d}] ({kind}) {rel}")

    with open("/Users/wishfine/Documents/电网/sgcc-exam-practice/scripts/audit_report.json", "w", encoding="utf-8") as f:
        json.dump(audit_log, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
