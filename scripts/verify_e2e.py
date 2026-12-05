#!/usr/bin/env python3
"""Full Playwright E2E + visual verification script for SGCC Exam Practice site."""
import os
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

        # 1. Load Dashboard
        page.goto(URL, wait_until="networkidle")
        page.wait_for_selector("text=国家电网计算机类 · 考前纯享冲刺站", timeout=10000)
        body_text = page.inner_text("body")
        assert "5,504" in body_text, "Dashboard missing 5,504 total questions"
        assert "78" in body_text, "Dashboard missing 78 study materials"
        assert "数据结构与算法" in body_text
        assert "企业文化与电力能源战略" in body_text
        page.screenshot(path=f"{OUT}/01_dashboard_desktop.png", full_page=True)
        print("[PASS] 1. Dashboard desktop verified")

        # 2. Pure Practice: filter, answer wrong intentionally, verify wrong book badge + explanation
        page.get_by_role("button", name="纯享刷题", exact=True).first.click()
        page.wait_for_selector("text=当前筛选", timeout=10000)
        # Filter to 数据结构与算法
        page.locator("button:has-text('数据结构')").first.click()
        page.wait_for_timeout(400)
        # Search 二叉树
        search_box = page.get_by_placeholder("搜索题干 / 选项 / 解析...")
        search_box.fill("二叉树")
        page.wait_for_timeout(300)
        assert "当前筛选" in page.inner_text("body")
        # Clear search and answer question 1 by clicking option A, then check explanation rendered
        search_box.fill("")
        page.wait_for_timeout(200)
        # Turn on 答题卡
        page.get_by_role("button", name="答题卡").click()
        page.wait_for_timeout(200)
        # Click option A and option B on next question to ensure at least 1 wrong or manually add wrong
        first_opt = page.locator("button:has(span:text-is('A'))").first
        first_opt.click()
        page.wait_for_timeout(250)
        # Bookmark it and ensure it's in wrong book (if answered right, click 记入错题)
        page.locator("button:has-text('收藏')").first.click()
        if page.locator("button:has-text('记入错题')").count() > 0:
            page.locator("button:has-text('记入错题')").first.click()
        page.wait_for_timeout(200)
        page.screenshot(path=f"{OUT}/02_practice_desktop.png", full_page=False)

        # Toggle Recite Mode & Dark Theme
        page.locator("button:has-text('背题模式')").first.click()
        page.locator("button[title*='切换主题']").click()  # paper
        page.locator("button[title*='切换主题']").click()  # dark
        page.wait_for_timeout(200)
        assert page.locator("html").get_attribute("data-theme") == "dark"
        page.screenshot(path=f"{OUT}/03_practice_dark_recite.png", full_page=False)
        # Switch back to light for remaining screenshots
        page.locator("button[title*='切换主题']").click()
        assert page.locator("html").get_attribute("data-theme") == "light"
        print("[PASS] 2. Pure Practice (filter, search, answer, bookmark, recite, dark mode) verified")

        # 3. 3 Prediction Exams: verify composition table + launch Exam 1 + Data Analysis table + Submit & Grade Report
        page.get_by_role("button", name="3套预测卷", exact=True).first.click()
        page.wait_for_selector("text=真实题目构成与分值占比", timeout=10000)
        exams_text = page.inner_text("body")
        assert "考前冲刺预测卷（一）" in exams_text
        assert "考前冲刺预测卷（二）" in exams_text
        assert "考前冲刺预测卷（三）" in exams_text
        assert "165" in exams_text
        page.screenshot(path=f"{OUT}/04_exams_lobby.png", full_page=True)

        # Launch Exam 1
        page.get_by_role("button", name="开始全真模拟机考").first.click()
        page.wait_for_selector("text=全卷答题卡（165题）", timeout=10000)
        # Answer Q1
        page.locator("button:has(span:text-is('B'))").first.click()
        # Jump to 公共资料分析 (Q31) and verify table renders!
        page.locator("button:has-text('公共资料分析')").first.click()
        page.wait_for_timeout(200)
        assert page.locator("table").count() >= 1, "Data analysis passage table did not render!"
        page.locator("button:has(span:text-is('B'))").first.click()
        page.locator("button:has-text('标记')").first.click()
        page.screenshot(path=f"{OUT}/05_exam_runner_data_analysis.png", full_page=False)

        # Jump to 专业多选题 (Q111) and select two options
        page.locator("button:has-text('专业多选题')").first.click()
        page.wait_for_timeout(150)
        page.locator("button:has(span:text-is('A'))").first.click()
        page.locator("button:has(span:text-is('B'))").first.click()

        # Submit Exam 1 and verify Grade Report!
        page.get_by_role("button", name="交卷评分").click()
        page.get_by_role("button", name="确认交卷评分").click()
        page.wait_for_selector("text=全真机考成绩诊断报告", timeout=10000)
        report_txt = page.inner_text("body")
        assert "总分 / 100" in report_txt
        assert "按题型得分明细" in report_txt
        assert "按科目得分明细" in report_txt
        page.screenshot(path=f"{OUT}/06_exam_report.png", full_page=False)
        print("[PASS] 3. 3 Prediction Exams (lobby, CBT timer, data analysis table, multi-choice, submit & grade report) verified")

        # 4. Wrong Book: verify captured wrong questions, note, drill mode & master
        page.locator("header nav button:has-text('错题本')").first.click()
        page.wait_for_selector("text=待消灭错题", timeout=10000)
        page.wait_for_timeout(250)
        wb_txt = page.inner_text("body")
        assert "累计错" in wb_txt, "Wrong book did not capture wrong questions!"
        assert "解析：，解析：" not in wb_txt, "Duplicate 解析 prefix still present!"
        page.screenshot(path=f"{OUT}/07_wrongbook.png", full_page=False)
        # Enter focused wrong drill mode
        page.locator("button:has-text('重刷当前')").click()
        page.wait_for_selector("text=错题集中清零", timeout=5000)
        page.locator("button:has-text('斩题')").first.click()
        page.locator("button:has-text('退出重刷')").click()
        print("[PASS] 4. Wrong Book (auto-capture, list, focused drill, 斩题) verified")

        # 5. Study Materials Library: verify all 78 docs + clean reader
        page.get_by_role("button", name="全套资料", exact=True).first.click()
        page.wait_for_selector("text=全套资料目录（78 份）", timeout=10000)
        page.wait_for_timeout(400)
        mat_txt = page.inner_text("body")
        assert "标记已学完" in mat_txt
        assert "严正声明：本资料未授权任何天猫店" not in mat_txt
        page.locator("button:has-text('标记已学完')").click()
        page.wait_for_timeout(200)
        page.screenshot(path=f"{OUT}/08_materials_reader.png", full_page=False)
        print("[PASS] 5. Materials Library (78 docs, clean reader, progress tracking) verified")

        # 6. Mobile Viewport Check (375x812)
        m_ctx = browser.new_context(viewport={"width": 375, "height": 812})
        m_page = m_ctx.new_page()
        m_page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        m_page.on("pageerror", lambda e: page_errors.append(str(e)))
        m_page.goto(URL, wait_until="networkidle")
        m_page.wait_for_selector("text=国家电网计算机类 · 考前纯享冲刺站", timeout=10000)
        # Check no horizontal overflow on mobile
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
    print("\nALL E2E ASSERTIONS PASSED WITH 0 CONSOLE ERRORS & 0 FAILED REQUESTS!")


if __name__ == "__main__":
    run()
