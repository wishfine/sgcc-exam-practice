#!/usr/bin/env python3
"""
Master extractor v2 for ALL SGCC Computer Science exam materials & question banks.
Handles all 215 unique files (text PDFs, Apple Vision OCR'd scanned PDFs, DOC/DOCX),
joins split pypdf tokens, fixes common OCR typos in answer markers, parses all 7 formats,
audits every file, deduplicates cleanly while keeping all source memberships,
and outputs sharded JSON to public/data/.
"""
import os
import re
import json
import hashlib
import subprocess
from collections import defaultdict, Counter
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

WATERMARK_PATTERNS = [
    r"严正声明[:：].*",
    r"在淘宝天猫和京东等平台购买本资料.*",
    r"微信下单\s*分钟拿到.*",
    r"拿资料.*?微信号?.*",
    r"拿更多真题.*",
    r"快加微信公众号.*",
    r"获取更多权威大学生招聘.*",
    r"国家版权局注册.*",
    r"版权所有\s*翻印必究.*",
    r"盗用必究",
    r"中公[·•]?国企.*",
    r"中公金融人.*",
    r"师说教育集团.*",
    r"师说教育考试教学团队.*",
    r"预祝国网考生\s*旗开得胜[！!]?",
    r"内部资料\s*免费交流.*",
    r"报名专线.*",
    r"免费资料\s*[qQ9a]{2}\s*群.*",
    r"[兔免]?[贵费]资料\s*[qQ9a]{2}\s*群.*",
    r"关注免费领密卷.*",
    r"时政通网.*",
    r"获取最新资料.*扫码入群.*",
    r"手机\s*qq.*入群.*",
    r"第一考试网.*diyikaoshi.*",
    r"公考事业资料下载.*",
    r"关注\s*公众号\s*teyilai.*",
    r"【大学生求职考试网/微信平台】.*",
    r"银行农信社群[:：].*",
    r"国家电网南网群[:：].*",
    r"事业单位招考群[:：].*",
    r"公务员招考群[:：].*",
    r"国企招考群[:：].*",
    r"【官方客服.*",
    r"iqzksw",
    r"cntop[456]00",
    r"470709898|1165617788",
]
WM_RE = re.compile("|".join(WATERMARK_PATTERNS), re.IGNORECASE)
PAGE_NUM_RE = re.compile(r"^\s*(?:-\s*\d+\s*-|第\s*\d+\s*页(?:\s*共\s*\d+\s*页)?)\s*$")
MARGIN_NOISE_RE = re.compile(r"^\s*[线封密装订姓名字号准考证]{1,3}\s*$")


def load_ocr_cache():
    cache = {}
    if not os.path.isdir(OCR_CACHE):
        return cache
    for fn in os.listdir(OCR_CACHE):
        if fn.endswith(".json"):
            d = json.load(open(os.path.join(OCR_CACHE, fn), encoding="utf-8"))
            cache[d["rel_path"]] = d["pages"]
    return cache


def rejoin_broken_pypdf(raw: str) -> str:
    """
    Only rejoin broken-token PDFs (e.g. 师说教育 & 2023真题PDF) where pypdf splits
    question numbers / option letters / punctuation onto separate lines.
    Do NOT alter normal PDFs whose answer tables have '1、 2、 3、\nA B C'.
    """
    s = raw.replace("\r\n", "\n").replace("\r", "\n")
    is_broken = bool(
        "师说教育" in s
        or re.search(r"(?:^|\n)\s*\d{1,3}\s*\n\s*[、.．]", s)
        or re.search(r"(?:^|\n)\s*[A-F]\s*\n\s*[、.．]", s)
        or re.search(r"【答案\s*\n\s*】", s)
        or "国家电网计算机类模拟题库" in s
    )
    if not is_broken:
        return s

    s = re.sub(r"(?:^|\n)\s*\d{1,3}\s*\n\s*国家版权局注册", "\n国家版权局注册", s)
    s = re.sub(r"【\s*答案\s*\n\s*】", "【答案】", s)
    s = re.sub(r"【\s*解析\s*\n\s*】", "【解析】", s)
    s = re.sub(r"[（(]\s*\n\s*(\d{1,3}|[A-F]|对|错)\s*\n\s*[）)]", r"（\1）", s)
    s = re.sub(r"(?:^|\n)\s*(\d{1,4})\s*\n\s*([、.．])", r"\n\1\2", s)
    s = re.sub(r"(?:^|\n)\s*([A-F])\s*\n\s*([、.．])\s*\n?\s*", r"\n\1. ", s)
    s = re.sub(r"(?:^|\n)\s*([A-F][.．、])\s*\n\s*(?![A-F][.．、])", r"\n\1 ", s)
    # Rejoin （A）\n文本 -> A. 文本
    s = re.sub(r"(?:^|\n)\s*[（(]([A-F])[）)]\s*\n?\s*", r"\n\1. ", s)
    # Rejoin (1)\nA  / 1、\nA in 参考答案 section
    s = re.sub(r"(?:^|\n)\s*[（(](\d{1,3})[）)]\s*\n\s*([A-F]{1,6}|[√×对错])(?=\n|$)", r"\n\1. \2", s)
    s = re.sub(r"(?:^|\n)\s*(\d{1,3}[、.．])\s*\n\s*([A-F]{1,6}|[√×对错])(?=\n|$)", r"\n\1 \2", s)
    s = re.sub(
        r"(?:^|\n)\s*(标准答案|参考答案|正确答案|【[答客][案素泰]】|答案|答)\s*([：:]?)\s*\n\s*([（(]?[A-Fa-f√×对错,\s，、]{1,15}[）)]?)(?=\n|$)",
        lambda m: f"\n{m.group(1)}：{m.group(3).strip()}",
        s,
    )
    lines = s.split("\n")
    merged = []
    i = 0
    while i < len(lines):
        cur = lines[i].strip()
        if re.fullmatch(r"\d{1,3}", cur) and i + 1 < len(lines):
            nxt = lines[i + 1].strip()
            if (
                len(nxt) >= 4
                and not WM_RE.search(nxt)
                and not re.match(r"^[A-F][.．、]|^\d{1,3}$|^第\s*\d+\s*页|^国家电网|^一、|^二、|^三、", nxt)
            ):
                merged.append(f"{cur}. {nxt}")
                i += 2
                continue
            else:
                i += 1
                continue
        if merged and cur and not re.match(
            r"^(?:\d{1,4}\s*[、.．]|[（(]\d{1,3}[）)]|[A-F]\s*[.．、]|[一二三四五六七八九十]+[、.．]|第[一二三四五]|标准答案|参考答案|正确答案|【[答客][案素泰]|【解析】|答案|答[：:]|解析[：:]|单选题|多选题|判断题|资料分析)",
            cur,
        ):
            prev = merged[-1]
            if (prev and len(cur) <= 18
                and not prev.endswith(("。", "？", "?", "！", "!", "）", ")"))
                and not re.match(r"^(?:标准答案|参考答案|正确答案|【[答客][案素泰]|答案|答[：:])", prev)
                and not re.fullmatch(r"[\d\s、.．]+", prev)
                and not re.fullmatch(r"[A-F\s√×对错]+", cur)):
                sep = " " if (prev[-1].isascii() and prev[-1].isalnum() and cur[0].isascii() and cur[0].isalnum()) else ""
                merged[-1] = prev + sep + cur
                i += 1
                continue
        merged.append(cur)
        i += 1
    return "\n".join(merged)


def clean_text(raw: str, is_ocr: bool = False) -> str:
    if not is_ocr:
        raw = rejoin_broken_pypdf(raw)
    lines = raw.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    out = []
    for ln in lines:
        s = ln.strip()
        if not s:
            continue
        if WM_RE.search(s):
            cleaned = WM_RE.sub("", s).strip()
            if len(cleaned) < 4:
                continue
            s = cleaned
        if PAGE_NUM_RE.match(s) or MARGIN_NOISE_RE.match(s):
            continue
        # Remove leading OCR seal artifacts
        s = re.sub(r"^[线封密装订准考证号姓名]{1,4}\s*[:：]?\s+(?=\d+[、.．]|[A-Fa-f][、.．\s]|一、|二、|三、|四、|五、|【)", "", s)
        # Normalize OCR typos in answer brackets
        s = re.sub(r"[【\[1]([答客][案素泰])[】\]]", "【答案】", s)
        s = re.sub(r"A\s*[.．、]?\s*正确\s*B\s*[.．、]?\s*错误", "A. 正确\nB. 错误", s)
        out.append(s)
    return "\n".join(out)


def read_doc_text(rel_path: str, ocr_cache: dict) -> str:
    if rel_path in ocr_cache:
        return clean_text("\n".join(ocr_cache[rel_path]), is_ocr=True)
    full = os.path.join(ROOT, rel_path)
    ext = os.path.splitext(rel_path)[1].lower()
    if ext == ".pdf":
        r = PdfReader(full)
        raw = "\n".join((p.extract_text() or "") for p in r.pages)
        return clean_text(raw, is_ocr=False)
    elif ext in (".doc", ".docx"):
        raw = subprocess.check_output(["textutil", "-convert", "txt", "-stdout", full]).decode("utf-8", errors="replace")
        return clean_text(raw, is_ocr=False)
    return ""


SUBJECT_KEYWORDS = {
    "culture": [
        "国家电网", "电网公司", "习近平", "社会主义", "党的二十大", "党的十九大", "党支部", "碳达峰", "碳中和",
        "特高压", "能源互联网", "一体四翼", "智能电网", "新能源", "抽水蓄能", "全球能源互联网", "清洁能源",
        "坚强智能电网", "电力市场", "供电服务", "十个不准", "十项承诺", "社会责任", "新型电力系统",
        "电力系统", "电网企业", "双碳", "国资委", "十四五", "十五五", "一带一路", "能源安全", "电化学储能",
        "充换电", "分布式电源", "配电网", "无功补偿", "电能替代", "以电代煤", "以电代油", "两个确立",
        "中国式现代化", "高质量发展", "人民电业为人民", "顶梁柱", "顶得住", "三型两网", "具有中国特色国际领先",
        "国家电网有限公司", "电力体制", "电网规划",
    ],
    "ds": [
        "二叉树", "链表", "栈", "队列", "哈希", "散列表", "时间复杂度", "空间复杂度", "排序", "快速排序",
        "归并排序", "堆排序", "冒泡排序", "插入排序", "希尔排序", "拓扑排序", "最短路径", "Dijkstra",
        "最小生成树", "Prim", "Kruskal", "哈夫曼", "赫夫曼", "邻接矩阵", "邻接表", "广度优先", "深度优先",
        "BFS", "DFS", "线性表", "顺序表", "循环链表", "循环队列", "广义表", "B树", "B+树", "平衡二叉树",
        "AVL", "红黑树", "二叉排序树", "折半查找", "二分查找", "KMP", "稀疏矩阵", "森林", "叶子结点",
        "中序遍历", "先序遍历", "后序遍历", "层次遍历", "线索二叉树", "出栈", "入栈", "连通图", "逻辑结构",
        "存储结构", "数据结构",
    ],
    "net": [
        "TCP", "UDP", "IP", "HTTP", "HTTPS", "DNS", "DHCP", "ARP", "RARP", "ICMP", "IGMP", "OSPF", "RIP",
        "BGP", "FTP", "SMTP", "POP3", "IMAP", "SNMP", "SSH", "Telnet", "VLAN", "NAT", "PAT", "CIDR",
        "子网掩码", "路由", "交换机", "网桥", "集线器", "中继器", "网卡", "物理层", "数据链路层", "网络层",
        "传输层", "应用层", "会话层", "表示层", "OSI", "CSMA/CD", "CSMA/CA", "滑动窗口", "拥塞控制",
        "流量控制", "三次握手", "四次挥手", "端口号", "MAC地址", "以太网", "局域网", "广域网", "防火墙",
        "加密", "公钥", "私钥", "数字签名", "RSA", "AES", "DES", "VPN", "IPv4", "IPv6", "后退N帧", "GBN",
        "选择重传", "曼彻斯特", "香农", "奈奎斯特", "信道容量", "报文", "分组交换", "电路交换", "无线局域网",
        "802.11", "netstat", "tracert", "ping", "MIME", "子网", "光纤", "双绞线",
    ],
    "os": [
        "进程", "线程", "死锁", "临界区", "临界资源", "信号量", "PV操作", "管程", "调度算法", "先来先服务",
        "短作业优先", "时间片轮转", "最高响应比", "多级反馈队列", "银行家算法", "虚拟存储", "虚拟内存",
        "分页", "分段", "段页式", "页面置换", "LRU", "FIFO", "OPT", "缺页", "抖动", "快表", "TLB", "页表",
        "文件系统", "索引节点", "inode", "磁盘调度", "电梯算法", "SCAN", "FCFS", "SSTF", "SPOOLing",
        "假脱机", "设备管理", "缓冲", "通道", "系统调用", "原语", "PCB", "作业", "批处理", "分时",
        "实时操作系统", "并发", "互斥", "同步", "内存碎片", "首次适应", "最佳适应", "操作系统", "Linux", "UNIX",
    ],
    "coa": [
        "CPU", "Cache", "高速缓存", "主存", "辅存", "ROM", "RAM", "SRAM", "DRAM", "EPROM", "闪存", "补码", "原码",
        "反码", "移码", "浮点数", "IEEE754", "定点数", "溢出", "ALU", "运算器", "控制器", "微程序", "硬布线",
        "组合逻辑", "指令系统", "寻址方式", "直接寻址", "间接寻址", "相对寻址", "变址寻址", "RISC", "CISC",
        "流水线", "吞吐率", "加速比", "总线", "PCI", "DMA", "程序查询", "时钟周期", "机器周期", "指令周期",
        "主频", "CPI", "MIPS", "MFLOPS", "字长", "机器字长", "存储字长", "全相联", "直接映射", "组相联",
        "写回法", "写直达", "海明码", "奇偶校验", "CRC", "交叉存储器", "中断向量", "寄存器", "程序计数器",
        "PC", "IR", "MAR", "MDR", "PSW", "冯·诺依曼", "多核", "GPU", "二进制", "十六进制", "八进制",
    ],
    "db": [
        "数据库", "DBMS", "SQL", "SELECT", "INSERT", "UPDATE", "DELETE", "CREATE", "DROP", "ALTER", "GRANT",
        "REVOKE", "COMMIT", "ROLLBACK", "WHERE", "GROUP BY", "HAVING", "JOIN", "关系模式", "关系代数",
        "自然连接", "等值连接", "笛卡尔积", "投影", "范式", "1NF", "2NF", "3NF", "BCNF", "函数依赖",
        "传递依赖", "候选码", "主码", "外码", "主键", "外键", "实体完整性", "参照完整性", "用户定义完整性",
        "三级模式", "外模式", "内模式", "概念模式", "视图", "索引", "触发器", "存储过程", "事务", "ACID",
        "原子性", "一致性", "隔离性", "持久性", "并发控制", "封锁", "两段锁", "2PL", "排他锁", "共享锁",
        "脏读", "不可重复读", "幻读", "丢失修改", "日志文件", "检查点", "E-R图", "ER图", "数据独立性", "数据冗余",
        "数据模型", "元组", "属性", "Access",
    ],
    "newtech": [
        "云计算", "虚拟化", "IaaS", "PaaS", "SaaS", "大数据", "Hadoop", "HDFS", "MapReduce", "Spark",
        "Hive", "HBase", "NoSQL", "物联网", "IoT", "RFID", "传感器", "ZigBee", "MQTT", "边缘计算", "5G",
        "人工智能", "机器学习", "深度学习", "神经网络", "CNN", "RNN", "Transformer", "大模型", "自然语言处理",
        "聚类", "支持向量机", "SVM", "决策树", "区块链", "共识机制", "分布式文件系统", "分布式数据库", "CAP",
        "微服务", "Docker", "Kubernetes", "数据挖掘", "数据预处理", "软件工程", "软件生命周期", "瀑布模型",
        "敏捷开发", "面向对象", "UML", "黑盒测试", "白盒测试", "内聚", "耦合", "CMMI", "数字孪生", "车联网",
        "泛在电力物联网",
    ],
}


def infer_subject(text: str, default: str = "aptitude") -> str:
    scores = Counter()
    low = text.lower()
    for subj, kws in SUBJECT_KEYWORDS.items():
        for kw in kws:
            if kw.isascii():
                if len(kw) <= 3:
                    if re.search(r"(?<![a-zA-Z0-9])" + re.escape(kw.lower()) + r"(?![a-zA-Z0-9])", low):
                        scores[subj] += 2
                else:
                    if kw.lower() in low:
                        scores[subj] += 2
            else:
                if kw in text:
                    scores[subj] += 2
    if scores:
        best, val = scores.most_common(1)[0]
        if val >= 2:
            return best
    apt_clues = ["填入画横线", "填入划横线", "最恰当的一项", "主旨概括", "意在强调", "语病", "数列", "同比",
                 "增长率", "环比", "百分点", "比重", "平均每", "资料分析", "削弱", "加强", "前提", "语序",
                 "复述这段话", "这段文字", "根据上述资料", "某公司", "甲、乙", "概率为"]
    for c in apt_clues:
        if c in text:
            return "aptitude"
    return default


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


def parse_options(block: str):
    lines = block.split("\n")
    norm_lines = []
    for ln in lines:
        s = ln.strip()
        s = re.sub(r"^([a-f])\s*[.．、:：]\s*", lambda m: m.group(1).upper() + ". ", s)
        norm_lines.append(s)
    text = "\n".join(norm_lines)

    opt_re = re.compile(r"(?:^|(?<=[\s。；？?）)!！]))([A-F])\s*[.．、:：]\s*", re.MULTILINE)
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
                    opts = [("A", text[fa.end():m.start()].strip())]
                    seq = [m]
                    expected_ord = ord("C")
                    for j in range(i + 1, len(matches)):
                        if ord(matches[j].group(1)) == expected_ord:
                            seq.append(matches[j])
                            expected_ord += 1
                    for k, cur_m in enumerate(seq):
                        end_pos = seq[k + 1].start() if k + 1 < len(seq) else len(text)
                        opts.append((cur_m.group(1), text[cur_m.end():end_pos].strip()))
                    return stem, [{"key": k, "text": re.sub(r"\s+", " ", v).strip()} for k, v in opts if v]
                return text.strip(), []
        return text.strip(), []

    seq = [matches[start_idx]]
    expected_ord = ord("B")
    for j in range(start_idx + 1, len(matches)):
        ch = matches[j].group(1)
        if ord(ch) == expected_ord:
            seq.append(matches[j])
            expected_ord += 1
        elif ord(ch) == expected_ord + 1 and expected_ord <= ord("D"):
            seq.append(matches[j])
            expected_ord = ord(ch) + 1

    if len(seq) < 2:
        return text.strip(), []

    stem = text[:seq[0].start()].strip()
    opts = []
    for k, cur_m in enumerate(seq):
        end_pos = seq[k + 1].start() if k + 1 < len(seq) else len(text)
        val = re.sub(r"\s+", " ", text[cur_m.end():end_pos]).strip()
        opts.append({"key": cur_m.group(1), "text": val})
    return stem, opts


def infer_qtype(section_hint: str, opts: list, answer: str, stem: str) -> str:
    if len(answer) > 1 and re.fullmatch(r"[A-F]+", answer):
        return "multi"
    if answer in ("√", "×") or section_hint == "judge":
        return "judge"
    if len(opts) == 2 and any("正确" in o["text"] for o in opts) and any("错误" in o["text"] for o in opts):
        return "judge"
    if section_hint in ("single", "multi", "blank"):
        return section_hint
    if section_hint == "data":
        return "single"
    if "（多选）" in stem or "【多选】" in stem or "多选题" in stem or "哪几" in stem:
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


def parse_inline_answer_file(text: str, default_subject: str, source_name: str, source_id: str):
    """
    Handles inline answer formats:
      - 标准答案：D / 答案：B / 【答案】A / 答：C
      - Judge trailing 对/错
      - Stem-end answer letter before A. (e.g. "（1）主机IP地址...是多少？ C\nA. ...")
      - Parenthetical numbering （1） / (1) as well as 1. / 1、
    """
    lines = text.split("\n")
    expanded = []
    for ln in lines:
        parts = re.split(r"((?:标准答案|参考答案|正确答案|【答案】|答案|(?<=[\s。；])答)\s*[：:]?)", ln)
        if len(parts) > 1:
            buf = ""
            for p in parts:
                if re.match(r"^(?:标准答案|参考答案|正确答案|【答案】|答案|答)\s*[：:]?$", p):
                    if buf.strip():
                        expanded.append(buf.strip())
                    buf = p
                else:
                    buf += p
            if buf.strip():
                expanded.append(buf.strip())
        else:
            expanded.append(ln)

    q_start_re = re.compile(r"^(?:(\d{1,4})\s*[、.．]|[（(](\d{1,3})[）)])\s*(.+)$")
    ans_line_re = re.compile(r"^(?:标准答案|参考答案|正确答案|【答案】|答案|答)\s*[：:]?\s*(.*)$")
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
        if len(ln) < 25 and any(k in ln for k in ["形势政策", "企业文化", "电力与能源战略"]):
            cur_sub_subj = "culture"
            continue

        m_q = q_start_re.match(ln)
        if m_q:
            num = int(m_q.group(1) or m_q.group(2))
            rest = m_q.group(3)
            if num <= 1500:
                can_start = (
                    cur is None
                    or cur["ans"] is not None
                    or (cur["num"] is not None and (num == cur["num"] + 1 or (num > cur["num"] and num <= cur["num"] + 3)))
                    or (num == 1 and (cur is None or cur["num"] >= 3))
                )
                # Guard against "(1)" sub-items inside a question when we are using 1. numbering
                if m_q.group(2) and cur is not None and cur["style"] == "dot" and cur["ans"] is None:
                    can_start = False
                if can_start:
                    if cur is not None:
                        blocks.append(cur)
                    cur = {
                        "num": num,
                        "style": "paren" if m_q.group(2) else "dot",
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
            if len(ln) > 6 and not re.match(r"^[A-F][.．、]", ln):
                cur["exp"].append(ln)
        else:
            if cur_section == "judge" and re.search(r"(?:\s|答案\s*[：:]?\s*)(对|错|√|×)\s*$", ln):
                m_j = re.search(r"(?:\s|答案\s*[：:]?\s*)(对|错|√|×)\s*$", ln)
                cur["body"].append(ln[:m_j.start()].strip())
                cur["ans"] = m_j.group(1)
            else:
                cur["body"].append(ln)

    if cur is not None:
        blocks.append(cur)

    questions = []
    for b in blocks:
        body_text = "\n".join(b["body"]).strip()
        ans_raw = b["ans"]

        # Check judge trailing 对/错 at end of body
        if not ans_raw:
            m_tail_j = re.search(r"(?:答案\s*[：:]?\s*|\s)(对|错|√|×)\s*$", body_text)
            if m_tail_j and (b["section"] == "judge" or "A." not in body_text):
                ans_raw = m_tail_j.group(1)
                body_text = body_text[:m_tail_j.start()].strip()

        stem, opts = parse_options(body_text)

        # Check stem-end embedded answer like "...是多少？ C" or "...为（C）" (common in 师说教育 模拟题库!)
        if not ans_raw and opts:
            # Pattern 1: trailing standalone answer letters at end of stem after ？/。/)/）
            m_end_ans = re.search(r"(?<=[？?。：:）)])\s*([A-F]{1,6})\s*$", stem)
            if m_end_ans:
                ans_raw = m_end_ans.group(1)
                stem = stem[:m_end_ans.start()].strip()
            else:
                # Pattern 2: answer inside parentheses at end of stem （ C ） or (AB)
                m_par_ans = re.search(r"[（(]\s*([A-F]{1,6})\s*[）)]\s*[。？?.,]?$", stem)
                if m_par_ans:
                    ans_raw = m_par_ans.group(1)
                    stem = stem[:m_par_ans.start()] + "（ ）"
                else:
                    # Pattern 3: standalone line with just letters before A.
                    stem_lines = stem.split("\n")
                    if len(stem_lines) >= 2 and re.fullmatch(r"[A-F]{1,6}", stem_lines[-1].strip()):
                        ans_raw = stem_lines[-1].strip()
                        stem = "\n".join(stem_lines[:-1]).strip()

        # Check standalone letter inside parentheses in stem for judge questions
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
        if qtype == "judge":
            if ans == "A":
                ans = "√"
            elif ans == "B":
                ans = "×"
            opts = [{"key": "√", "text": "正确"}, {"key": "×", "text": "错误"}]
        elif len(opts) < 2:
            continue

        subj = b["subj_hint"] if b["subj_hint"] != "mixed" else infer_subject(
            stem + " " + " ".join(o["text"] for o in opts), "ds"
        )
        questions.append({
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

        m_in = re.match(r"^(\d{1,3})\s*[、.．]\s*(?:【?答案】?|参考答案)?\s*[：:]?\s*([A-Fa-f√×对错]+)(.*)$", ln)
        if m_in and not re.match(r"^\d+\s*[、.．]\s*\d+\s*[、.．]", ln):
            num = int(m_in.group(1))
            a = normalize_answer(m_in.group(2), cur_sec)
            exp = re.sub(r"^[。.\s]*(?:【解析】|解析\s*[：:])?\s*", "", m_in.group(3)).strip()
            if a:
                ans_map[(cur_sec, num)] = (a, exp)
            i += 1
            continue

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

        pairs = re.findall(r"(\d{1,3})\s*[、.．]\s*([A-Fa-f]{1,6}|[√×对错])(?=\s|$)", ln)
        if len(pairs) >= 2:
            for n_str, v_str in pairs:
                ans_map[(cur_sec, int(n_str))] = (normalize_answer(v_str, cur_sec), "")
            i += 1
            continue
        i += 1
    return ans_map


def parse_end_answer_file(text: str, default_subject: str, source_name: str, source_id: str, ans_text_override: str = None):
    if ans_text_override is not None:
        q_part = text
        a_part = ans_text_override
    else:
        split_idx = None
        for pat in [
            r"\n\s*(?:参考答案(?:与解析|及解析)?|答案与解析|答案及解析|参考答案解析|标准答案及解析|解析部分)\s*\n",
            r"\n\s*参考答案\s*(?=\n|$)",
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

    table_map = parse_table_answer_section(a_part)

    detail_map = {}
    detail_by_num = {}
    a_lines = a_part.split("\n")
    cur_sec = "single"
    cur_num = None
    cur_buf = []

    def flush_ans():
        nonlocal cur_num, cur_buf
        if cur_num is None:
            return
        full = " ".join(cur_buf).strip()
        ans = ""
        exp = full
        m1 = re.search(r"(?:【?答案】?|正确答案|标准答案)\s*[：:]?\s*([A-Fa-f]{1,6}|[√×对错]|正确|错误)", full)
        if m1:
            ans = normalize_answer(m1.group(1), cur_sec)
            exp = re.sub(r"^.*?答案】?\s*[：:]?\s*(?:[A-Fa-f]{1,6}|[√×对错]|正确|错误)\s*[。.,:：~]?\s*", "", full, count=1)
            exp = re.sub(r"^(?:【解析】|解析\s*[：:])\s*", "", exp).strip()
        else:
            m2 = re.search(r"【解析】\s*([A-Fa-f]{1,6}|[√×对错]|正确|错误)(?=[。.,，\s]|$)", full)
            if m2:
                ans = normalize_answer(m2.group(1), cur_sec)
                exp = full[m2.end():].lstrip("。.,， ").strip()
            else:
                m3 = re.search(r"(?:选择|选|答案为|答案是|答案选|故选)\s*([A-Fa-f]{1,6}|正确|错误)(?:\s*选项|\s*项)?[。.]?\s*$", full)
                if m3:
                    ans = normalize_answer(m3.group(1), cur_sec)
                else:
                    m4 = re.match(r"^([A-Fa-f]{1,6}|[√×对错]|正确|错误)(?:\s|$|[。.,])", full)
                    if m4:
                        ans = normalize_answer(m4.group(1), cur_sec)
                        exp = full[m4.end():].strip()
        if ans:
            detail_map[(cur_sec, cur_num)] = (ans, exp)
            detail_by_num.setdefault(cur_num, []).append((cur_sec, ans, exp))
        cur_num = None
        cur_buf = []

    for ln in a_lines:
        s = ln.strip()
        if not s:
            continue
        sec = detect_section_type(s)
        if sec and not re.match(r"^\d+", s):
            flush_ans()
            cur_sec = sec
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
            continue

        m_st = re.match(r"^(\d{1,4})\s*(?:[、.．]|题)\s*(.+)$", s)
        if m_st:
            n = int(m_st.group(1))
            rest = m_st.group(2)
            is_ans_start = (
                bool(re.search(r"【?答案|【解析】|解析[：:]|本小题|^([A-Fa-f]{1,6}|[√×对错]|正确|错误)(?:\s|[。.,]|$)", rest))
                or (cur_num is not None and n == cur_num + 1 and len(rest) > 1)
                or (cur_num is None and n == 1)
            )
            if n <= 1200 and is_ans_start:
                flush_ans()
                cur_num = n
                cur_buf = [rest]
                continue
        if cur_num is not None:
            cur_buf.append(s)
    flush_ans()

    for k, v in table_map.items():
        if k not in detail_map:
            detail_map[k] = v
            detail_by_num.setdefault(k[1], []).append((k[0], v[0], v[1]))

    # Parse questions from q_part
    q_lines = q_part.split("\n")
    cur_sec = "single"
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
        sec = detect_section_type(s)
        if sec and not re.match(r"^\d+", s):
            if cur_q is not None:
                q_blocks.append(cur_q)
                cur_q = None
            cur_sec = sec
            active_passage = ""
            in_passage = False
            continue

        if len(s) < 24:
            if any(k in s for k in ["言语理解", "数理思维", "数量关系", "判断推理", "资料分析", "思维策略", "行测部分"]):
                cur_sub_subj = "aptitude"; continue
            if "数据结构" in s: cur_sub_subj = "ds"; continue
            if "计算机网络" in s: cur_sub_subj = "net"; continue
            if "操作系统" in s: cur_sub_subj = "os"; continue
            if "计算机组成" in s or "体系结构" in s: cur_sub_subj = "coa"; continue
            if "数据库" in s: cur_sub_subj = "db"; continue
            if "信息新技术" in s: cur_sub_subj = "newtech"; continue
            if "企业文化" in s or "能源战略" in s: cur_sub_subj = "culture"; continue

        if re.match(r"^(?:根据(?:下列|以下|下面|所给)?(?:文字|图表|统计|资料|材料)|材料[一二三四五1-5]|一、根据|二、根据|（[一二三]）)", s):
            if cur_q is not None:
                q_blocks.append(cur_q)
                cur_q = None
            in_passage = True
            passage_buf = [s]
            continue

        m_q = re.match(r"^(\d{1,4})\s*[、.．,，]\s*(.+)$", s)
        if m_q:
            num = int(m_q.group(1))
            rest = m_q.group(2)
            is_new_q = False
            if num <= 1200:
                if cur_q is None:
                    is_new_q = True
                elif num == cur_q["num"] + 1 or (num > cur_q["num"] and num <= cur_q["num"] + 8):
                    is_new_q = True
                elif num == 1 and cur_q["num"] >= 3:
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
                    "body": [rest],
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
        if qtype == "judge":
            if ans == "A":
                ans = "√"
            elif ans == "B":
                ans = "×"
            opts = [{"key": "√", "text": "正确"}, {"key": "×", "text": "错误"}]
        elif len(opts) < 2:
            continue

        full_stem = re.sub(r"\s+", " ", stem).strip()
        if b["passage"]:
            full_stem = f"【资料背景】{re.sub(r'\\s+', ' ', b['passage']).strip()}\n\n{full_stem}"

        subj = b["subj_hint"] if b["subj_hint"] != "mixed" else infer_subject(
            full_stem + " " + " ".join(o["text"] for o in opts),
            "aptitude" if sec == "data" else "ds",
        )
        questions.append({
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
    return questions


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
            stem + " " + " ".join(o["text"] for o in opts), "ds"
        )
        questions.append({
            "num": b["num"],
            "type": "multi" if b["section"] == "multi" else "single",
            "subject": subj,
            "stem": re.sub(r"\s+", " ", stem).strip(),
            "options": opts,
            "answer": "",
            "explanation": "原资料未附标准答案，可结合对应科目考点精析进行自测巩固。",
            "source_id": source_id,
            "source_name": source_name,
        })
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
        questions.append({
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
        elif "信息新技术" in rel:
            subj, cat = "newtech", "信息新技术考点精析"
        elif "网申" in rel:
            subj, cat = "culture", "国网网申指导"
        elif "学霸笔记" in rel or "考点速记" in rel:
            subj, cat = "ds", "综合学霸笔记与考点速记"
        else:
            subj, cat = "culture", "综合资料"
        return ("material", cat, subj, stem_name)

    if base == "2021年电网1000题题本-计算机类-145页.pdf":
        return ("q_pair", "mixed", "电网1000题题本（计算机类）",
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

        if kind == "q_pair":
            _, subj, title, ans_rel = cls
            q_txt = read_doc_text(rel, ocr_cache)
            a_txt = read_doc_text(ans_rel, ocr_cache)
            qs = parse_end_answer_file(q_txt, subj, title, sid, ans_text_override=a_txt)
        elif kind == "q_inline":
            _, subj, title = cls
            txt = read_doc_text(rel, ocr_cache)
            qs1 = parse_inline_answer_file(txt, subj, title, sid)
            qs2 = parse_end_answer_file(txt, subj, title, sid) if "参考答案" in txt else []
            # Merge both if hybrid file (like 师说教育 计算机模拟题 with part inline + part 参考答案)
            if qs2:
                seen_s = {q["stem"][:40] for q in qs1}
                qs = qs1 + [q for q in qs2 if q["stem"][:40] not in seen_s]
            else:
                qs = qs1
        elif kind == "q_end":
            _, subj, title = cls
            txt = read_doc_text(rel, ocr_cache)
            qs = parse_end_answer_file(txt, subj, title, sid)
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

    dedup = {}
    ordered_ids = []
    for q in all_raw_questions:
        norm_stem = re.sub(r"[\s\(\)（）【】\[\].,。，、：:？?！!\"'“”‘’_—\-]+", "", q["stem"]).lower()
        key = q["type"] + "::" + norm_stem[:100]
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
            }
            dedup[key] = item
            ordered_ids.append(key)
        else:
            ex = dedup[key]
            if q["source_id"] not in ex["sources"]:
                ex["sources"].append(q["source_id"])
                ex["sourceNames"].append(q["source_name"])
            if not ex["answer"] and q["answer"]:
                ex["answer"] = q["answer"]
            if len(q["explanation"]) > len(ex["explanation"]):
                ex["explanation"] = q["explanation"]
            if len(q["options"]) > len(ex["options"]):
                ex["options"] = q["options"]

    final_questions = [dedup[k] for k in ordered_ids]

    src_counts = Counter()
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

    print("\n================ EXTRACTION AUDIT v2 ================")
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
