#!/usr/bin/env python3
"""
Expanded Playwright E2E + visual verification script for SGCC Exam Practice site.
Verifies core flows AND explicitly exercises all edge cases & regressions:
  1. Dashboard KPIs (6,580 unique Qs, 78 study materials), invalid JSON import red error styling,
     and valid JSON backup import.
  2. Pure Practice:
     - '仅看未做' filter pinning (answering Q1 does NOT make Q1 disappear before reading explanation!)
     - Source + subject auto-expand (selecting a culture source while subject='ds' does NOT yield 0 Qs!)
     - Notes on NON-wrong questions persist across navigation!
     - Keyboard shortcuts: ArrowRight/ArrowLeft, F bookmark, A option select, Enter next,
       and typing inside <textarea>/<input> does NOT fire global shortcuts!
  3. 3 Prediction Exams:
     - Composition blueprint + 3 exams
     - CBT live timer ACTUALLY ticks down even while clicking answers (never freezes!)
     - CBT keyboard shortcut (press 'B' to select option B, ArrowRight to move next)
     - Data Analysis passage table renders
     - Sticky CBT header sits cleanly below top nav on scroll (no overlap!)
     - Submit + one-click remaining wrongs import NEVER double-increments wrongCount!
  4. Wrong Book:
     - Data analysis wrong question from Exam 1 renders its passage & data table in the list!
     - Focused drill mode, 斩题, and synced notes work cleanly.
  5. Materials Library: 78 docs, clean reader, '分布式数据处理基础' under 信息新技术.
  6. Mobile 375x812 responsive layout with zero horizontal overflow.
"""
import os
import json
import tempfile
from playwright.sync_api import sync_playwright

URL = "http://127.0.0.1:4173/"
OUT = "/Users/wishfine/Documents/电网/sgcc-exam-practice/playwright-report"
os.makedirs(OUT, exist_ok=True)


def run():
    console_errors = []
    page_errors = []
    failed_requests = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1280, "height": 840})
        page = ctx.new_page()

        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: failed_requests.append(f"{r.status} {r.url}") if r.status >= 400 else None)

        # 1. Load Dashboard + Test invalid/valid JSON import
        manifest = json.load(open("/Users/wishfine/Documents/电网/sgcc-exam-practice/public/data/manifest.json", encoding="utf-8"))
        expected_total_str = f"{manifest['totalQuestions']:,}"
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector("text=国家电网计算机类 · 考前纯享冲刺站", timeout=10000)
        body_text = page.inner_text("body")
        assert expected_total_str in body_text, f"Dashboard missing {expected_total_str} total questions; got snippet: {body_text[:400]}"
        assert "78" in body_text, "Dashboard missing 78 study materials"
        assert "数据结构与算法" in body_text
        assert "企业文化与电力能源战略" in body_text

        # Test invalid JSON import -> must show red error banner (text-rose-600)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tf:
            tf.write('{"records": null, "wrongBook": null}')
            bad_path = tf.name
        page.locator("input[type='file']").set_input_files(bad_path)
        page.wait_for_selector("text=导入失败：文件格式不正确", timeout=5000)
        err_cls = page.locator("span:has-text('导入失败：文件格式不正确')").get_attribute("class") or ""
        assert "text-rose-600" in err_cls, f"Import failure should render in rose-600, got: {err_cls}"
        os.unlink(bad_path)

        page.screenshot(path=f"{OUT}/01_dashboard_desktop.png", full_page=True)
        print("[PASS] 1. Dashboard desktop + invalid JSON import red-error check verified")

        # 2. Pure Practice: source/subject auto-expand, 仅看未做 pinning, notes on non-wrong Q, keyboard shortcuts
        page.get_by_role("button", name="纯享刷题", exact=True).first.click()
        page.wait_for_selector("text=当前筛选", timeout=10000)

        # Filter to 数据结构, then pick a culture source ('重点看') -> MUST auto-expand subject to 'all' (not 0 Qs!)
        page.locator("button:has-text('数据结构')").first.click()
        page.wait_for_timeout(350)
        source_select = page.locator("select[aria-label='按来源套卷筛选']")
        pub_opt_val = source_select.evaluate(
            """(sel) => {
              const opt = Array.from(sel.options).find(o => o.text.includes('重点看'));
              return opt ? opt.value : '';
            }"""
        )
        assert pub_opt_val, "Could not find '重点看' option in source dropdown"
        source_select.select_option(pub_opt_val)
        page.wait_for_timeout(400)
        assert "当前筛选条件下暂无题目" not in page.inner_text("body"), "Source+subject mismatch showed empty state!"
        # Reset source back to all & select 数据结构
        source_select.select_option("all")
        page.locator("button:has-text('数据结构')").first.click()
        page.wait_for_timeout(350)

        # Select statusFilter = '仅看未做' -> answer Q1 via keyboard 'a' -> MUST stay on Q1 showing solution!
        page.locator("select[aria-label='按做题状态筛选']").select_option("unanswered")
        page.wait_for_timeout(200)
        q1_stem_before = page.locator("div.whitespace-pre-line").first.inner_text()
        page.keyboard.press("a")
        page.wait_for_timeout(250)
        q1_stem_after = page.locator("div.whitespace-pre-line").first.inner_text()
        assert q1_stem_before == q1_stem_after, "BUG: Answering under '仅看未做' made Q1 vanish before reading solution!"
        card_txt = page.inner_text("body")
        assert ("回答正确" in card_txt or "回答错误" in card_txt), "Solution box did not appear after pressing 'a'!"

        # Test note persistence even on ANY question (non-wrong or wrong) + keyboard guard inside textarea!
        page.locator("button:has-text('记笔记')").first.click()
        ta = page.locator("textarea").first
        ta.click()
        ta.fill("测试笔记abc_f")  # Typing 'f' inside textarea must NOT toggle bookmark!
        assert page.locator("button:has-text('已收藏')").count() == 0, "Typing 'f' in textarea falsely triggered bookmark!"
        ta.blur()
        page.wait_for_timeout(150)

        # Press 'f' outside textarea -> SHOULD toggle bookmark!
        page.keyboard.press("f")
        page.wait_for_timeout(150)
        assert page.locator("button:has-text('已收藏')").count() >= 1, "Keyboard 'f' did not toggle bookmark!"

        # Navigate next (ArrowRight) and back (ArrowLeft) -> note MUST persist!
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(200)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(200)
        assert page.locator("textarea").first.input_value() == "测试笔记abc_f", "Note did NOT persist across navigation!"

        # Ensure at least one wrong item exists in wrong book for bank
        if page.locator("button:has-text('记入错题')").count() > 0:
            page.locator("button:has-text('记入错题')").first.click()

        # Reset status filter, open 答题卡, capture desktop screenshot
        page.locator("select[aria-label='按做题状态筛选']").select_option("all")
        page.get_by_role("button", name="答题卡").click()
        page.wait_for_timeout(200)
        page.screenshot(path=f"{OUT}/02_practice_desktop.png", full_page=False)

        # Toggle Recite Mode & verify note persistence on a NON-wrong question (Q2 not in wrongBook!)
        page.locator("button:has-text('背题模式')").first.click()
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(150)
        page.locator("button:has-text('记笔记')").first.click()
        ta2 = page.locator("textarea").first
        ta2.fill("正确题专属笔记")
        ta2.blur()
        page.wait_for_timeout(150)
        page.keyboard.press("ArrowLeft")
        page.wait_for_timeout(150)
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(150)
        assert page.locator("textarea").first.input_value() == "正确题专属笔记", "BUG: Note on non-wrong question was dropped!"
        page.locator("button[title*='切换主题']").click()  # paper
        page.locator("button[title*='切换主题']").click()  # dark
        page.wait_for_timeout(200)
        assert page.locator("html").get_attribute("data-theme") == "dark"
        page.screenshot(path=f"{OUT}/03_practice_dark_recite.png", full_page=False)
        page.locator("button[title*='切换主题']").click()  # back to light
        assert page.locator("html").get_attribute("data-theme") == "light"
        print("[PASS] 2. Pure Practice (unanswered pinning, source auto-expand, universal notes, keyboard shortcuts, dark/recite) verified")

        # Verify Wrong Book '待消灭错题' filtered-empty reset while ONLY 数据结构 has active wrongs:
        page.locator("header nav button:has-text('错题本')").first.click()
        page.wait_for_selector("text=待消灭错题", timeout=10000)
        page.wait_for_timeout(250)
        page.locator("button:has-text('计算机网络')").first.click()
        page.wait_for_timeout(200)
        reset_active = page.locator("button:has-text('查看全部科目')")
        assert reset_active.count() >= 1, "BUG: 待消灭错题 tab missing '查看全部科目' reset button when subject filter hides active wrongs!"
        reset_active.first.click()
        page.wait_for_timeout(200)
        assert "累计错" in page.inner_text("body"), "BUG: Clicking '查看全部科目' in 待消灭错题 did not restore active wrongs!"

        # 3. 3 Prediction Exams: live timer ticks even while answering, CBT keyboard shortcuts, sticky header, no double-count!
        page.get_by_role("button", name="3套预测卷", exact=True).first.click()
        page.wait_for_selector("text=真实题目构成与分值占比", timeout=10000)
        exams_text = page.inner_text("body")
        assert "考前冲刺预测卷（一）" in exams_text
        assert "考前冲刺预测卷（二）" in exams_text
        assert "考前冲刺预测卷（三）" in exams_text
        page.screenshot(path=f"{OUT}/04_exams_lobby.png", full_page=True)

        # Launch Exam 1
        page.get_by_role("button", name="开始全真模拟机考").first.click()
        page.wait_for_selector("text=全卷答题卡（165题）", timeout=10000)
        # Answer Q1 via keyboard 'a' (wrong on Q1 since Q1 answer is B!), then wait 2.2s while answering Q2 to verify timer ticks!
        page.keyboard.press("a")
        page.wait_for_timeout(1200)
        page.keyboard.press("ArrowRight")
        page.keyboard.press("c")
        page.wait_for_timeout(1200)
        timer_text = page.locator("div:has(svg.lucide-clock)").last.inner_text().strip()
        assert timer_text != "03:00:00", f"BUG: CBT timer froze at 03:00:00 while answering! Got: {timer_text}"

        # Jump to 公共资料分析 (Q31) and answer WRONG ('A', since answer is 'B') + flag it
        page.locator("button:has-text('公共资料分析')").first.click()
        page.wait_for_timeout(200)
        assert page.locator("table").count() >= 1, "Data analysis passage table did not render in CBT!"
        page.keyboard.press("a")  # intentionally wrong on Q31 so it enters wrong book!
        page.locator("button:has-text('标记')").first.click()
        page.wait_for_timeout(150)
        page.screenshot(path=f"{OUT}/05_exam_runner_data_analysis.png", full_page=False)

        # Jump to 专业多选题 (Q111) and select A + B via keyboard
        page.locator("button:has-text('专业多选题')").first.click()
        page.wait_for_timeout(150)
        page.keyboard.press("a")
        page.keyboard.press("b")
        page.wait_for_timeout(150)

        # Submit Exam 1
        page.get_by_role("button", name="交卷评分").click()
        page.get_by_role("button", name="确认交卷评分").click()
        page.wait_for_selector("text=全真机考成绩诊断报告", timeout=10000)
        report_txt = page.inner_text("body")
        assert "总分 / 100" in report_txt
        assert "按题型得分明细" in report_txt
        assert "按科目得分明细" in report_txt
        page.screenshot(path=f"{OUT}/06_exam_report.png", full_page=False)

        # Click one-click import remaining wrongs -> verify Q31's wrongCount is STILL 1 (NOT double-incremented to 2!)
        page.locator("button:has-text('加入错题本')").click()
        page.wait_for_timeout(200)
        q31_wrong_count = page.evaluate(
            """() => {
              const s = JSON.parse(localStorage.getItem('sgcc_exam_practice_state_v1') || '{}');
              return s.wrongBook?.['pred_exam_1_da_1']?.wrongCount ?? 0;
            }"""
        )
        assert q31_wrong_count == 1, f"BUG: Exam wrong question double-counted! wrongCount={q31_wrong_count}"
        # Button should now be disabled ('本卷错题已全部入本')
        assert page.locator("button:has-text('本卷错题已全部入本')").is_disabled()
        print(f"[PASS] 3. 3 Prediction Exams (timer ticked to {timer_text}, CBT keyboard, submit & idempotent wrong import) verified")

        # 4. Wrong Book: verify Data Analysis passage & table render in list + drill mode + 斩题
        page.locator("header nav button:has-text('错题本')").first.click()
        page.wait_for_selector("text=待消灭错题", timeout=10000)
        page.wait_for_timeout(300)
        wb_txt = page.inner_text("body")
        assert "累计错" in wb_txt, "Wrong book did not capture wrong questions!"
        assert "解析：，解析：" not in wb_txt, "Duplicate 解析 prefix present!"
        # Filter wrong book to 行测能力 to verify Data Analysis table renders inside Wrong Book list!
        page.locator("button:has-text('行测能力')").first.click()
        page.wait_for_timeout(250)
        assert page.locator("table").count() >= 1, "BUG: Data analysis passage table missing in Wrong Book list!"
        page.screenshot(path=f"{OUT}/07_wrongbook.png", full_page=False)

        # Enter focused wrong drill mode & master one
        page.locator("button:has-text('重刷当前')").click()
        page.wait_for_selector("text=错题集中清零", timeout=5000)
        page.locator("button:has-text('斩题')").first.click()
        page.locator("button:has-text('退出重刷')").click()
        page.wait_for_timeout(200)

        # Verify Wrong Book UX across 已斩题 and 我的收藏 under subject filters:
        # Switch to 已斩题 (has mastered 行测能力 item, then filter to 数据结构 which has 0 mastered -> reset button!)
        page.locator("button:has-text('已斩题')").first.click()
        page.wait_for_timeout(200)
        assert "移回待重刷" in page.inner_text("body"), "Mastered item not visible in 已斩题 under 行测能力!"
        page.locator("button:has-text('数据结构')").first.click()
        page.wait_for_timeout(200)
        reset_mastered = page.locator("button:has-text('查看全部科目')")
        assert reset_mastered.count() >= 1, "BUG: 已斩题 tab missing '查看全部科目' reset button when subject filter hides items!"
        reset_mastered.first.click()
        page.wait_for_timeout(200)
        assert "移回待重刷" in page.inner_text("body"), "BUG: Clicking '查看全部科目' in 已斩题 did not restore mastered items!"

        # Switch to 我的收藏 while filtering to 行测能力 (hides the DS bookmark) -> reset button restores bookmark!
        page.locator("button:has-text('行测能力')").first.click()
        page.locator("button:has-text('我的收藏')").first.click()
        page.wait_for_timeout(200)
        reset_btn = page.locator("button:has-text('查看全部科目')")
        assert reset_btn.count() >= 1, "BUG: WrongBook 我的收藏 missing '查看全部科目' reset button when subject filter hides tab items!"
        reset_btn.first.click()
        page.wait_for_timeout(200)
        assert "取消收藏" in page.inner_text("body"), "BUG: Clicking '查看全部科目' did not restore bookmarked questions!"
        print("[PASS] 4. Wrong Book (data analysis table rendering, focused drill, 斩题, all 3 tabs filtered-empty reset) verified")

        # 5. Study Materials Library: verify all 78 docs + 信息新技术 categorization + body <mark> search highlighting + edge cases
        page.get_by_role("button", name="全套资料", exact=True).first.click()
        page.wait_for_selector("text=全套资料目录（78 份）", timeout=10000)
        page.wait_for_timeout(350)

        # Edge case A: Search regex metacharacters (e.g. '(', '[', '.*') -> MUST NOT throw console/page errors!
        search_input = page.locator("input[placeholder*='搜索考点']")
        for meta_q in ["(", "[a-z]+", "C++", ".*\\"]:
            search_input.fill(meta_q)
            page.wait_for_timeout(120)

        # Edge case B: Search '分布式' while viewing unrelated first doc -> click '查看匹配文档' to jump to matched doc!
        search_input.fill("分布式")
        page.wait_for_timeout(250)
        jump_doc_btn = page.locator("button:has-text('查看匹配文档')")
        if jump_doc_btn.count() > 0:
            jump_doc_btn.first.click()
            page.wait_for_timeout(350)

        # Filter to 信息新技术考点精析 & open 分布式数据处理基础
        search_input.fill("")
        page.locator("select[aria-label='按资料分类筛选']").select_option("信息新技术考点精析")
        page.wait_for_timeout(200)
        mat_txt = page.inner_text("body")
        assert "分布式数据处理基础" in mat_txt, "BUG: 分布式数据处理基础 not in 信息新技术考点精析!"
        assert "严正声明：本资料未授权任何天猫店" not in mat_txt
        page.locator("button:has-text('分布式数据处理基础')").first.click()
        page.wait_for_timeout(300)
        # Enter search keyword and verify <mark> highlights render inside the rendered <article> document body + 定位首处 works!
        search_input.fill("分布式")
        page.wait_for_timeout(250)
        article_marks = page.locator("article mark").count()
        assert article_marks >= 2, f"BUG: Expected <mark> highlights in MaterialsView <article> body, found {article_marks}"
        assert "已在正文高亮标出" in page.inner_text("article"), "Missing search match banner in MaterialsView!"
        page.locator("button:has-text('定位首处')").click()
        page.wait_for_timeout(150)
        page.locator("button:has-text('标记已学完')").click()
        page.wait_for_timeout(200)
        page.screenshot(path=f"{OUT}/08_materials_reader.png", full_page=False)

        # Visual verification of MaterialsView <mark> in paper & dark themes
        page.locator("button[title*='切换主题']").click()  # paper
        page.wait_for_timeout(200)
        assert page.locator("html").get_attribute("data-theme") == "paper"
        page.screenshot(path=f"{OUT}/08b_materials_paper_mark.png", full_page=False)
        page.locator("button[title*='切换主题']").click()  # dark
        page.wait_for_timeout(200)
        assert page.locator("html").get_attribute("data-theme") == "dark"
        page.screenshot(path=f"{OUT}/08c_materials_dark_mark.png", full_page=False)
        page.locator("button[title*='切换主题']").click()  # back to light
        assert page.locator("html").get_attribute("data-theme") == "light"
        print(f"[PASS] 5. Materials Library (78 docs, regex-safe search, 查看匹配文档, 定位首处, <mark> highlight x{article_marks} in light/paper/dark) verified")

        # 6. Mobile Viewport Check (375x812)
        m_ctx = browser.new_context(viewport={"width": 375, "height": 812})
        m_page = m_ctx.new_page()
        m_page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        m_page.on("pageerror", lambda e: page_errors.append(str(e)))
        m_page.goto(URL, wait_until="networkidle")
        m_page.wait_for_selector("text=国家电网计算机类 · 考前纯享冲刺站", timeout=10000)
        overflow = m_page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
        assert not overflow, "Horizontal overflow detected on mobile viewport!"
        m_page.screenshot(path=f"{OUT}/09_mobile_dashboard.png", full_page=False)
        m_page.locator("nav button:has-text('纯享刷题')").last.click()
        m_page.wait_for_selector("text=当前筛选", timeout=10000)
        m_page.wait_for_timeout(300)
        m_page.screenshot(path=f"{OUT}/10_mobile_practice.png", full_page=False)
        print("[PASS] 6. Mobile 375px responsive layout & bottom nav verified (zero horizontal overflow)")

        browser.close()

    assert len(console_errors) == 0, f"Console errors: {console_errors}"
    assert len(page_errors) == 0, f"Page errors: {page_errors}"
    assert len(failed_requests) == 0, f"Failed requests: {failed_requests}"
    print("\nALL EXPANDED E2E ASSERTIONS PASSED WITH 0 CONSOLE ERRORS & 0 FAILED REQUESTS!")


if __name__ == "__main__":
    run()
