import argparse
import json
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, scrolledtext
from typing import Any

from qa_core import (
    ALL_STATUSES,
    configure_console,
    create_new_run,
    delete_screenshot_file,
    filter_cases,
    get_start_url,
    is_browser_closed_error,
    load_config,
    mark_case_in_progress,
    mark_case_result,
    now_text,
    read_json,
    restore_case_after_quit,
    resume_run,
    save_workspace,
    selected_filter_names,
    take_screenshot,
)

try:
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright
except ModuleNotFoundError:
    PlaywrightError = RuntimeError
    sync_playwright = None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="啟動 Manual QA Evidence Assistant GUI")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--new-run", action="store_true", help="建立新的測試批次")
    mode.add_argument("--resume", help="繼續既有測試批次的 run_dir")
    parser.add_argument("--run-name", help="新測試批次名稱，可搭配 --new-run 使用")
    parser.add_argument("--only", choices=sorted(ALL_STATUSES), help="只執行指定狀態的案例")
    parser.add_argument("--case", help="只執行單一 test_case_id")
    parser.add_argument("--cases", help="只執行多個 test_case_id，使用逗號分隔")
    parser.add_argument("--module", help="只執行指定 module 的案例")
    return parser.parse_args()


def prepare_session(args: argparse.Namespace) -> tuple[dict[str, Any], Path, list[dict[str, Any]], list[dict[str, Any]], str]:
    config = load_config()
    if args.run_name and not args.new_run:
        raise ValueError("--run-name 只能搭配 --new-run 使用。")
    if len(selected_filter_names(args)) > 1:
        raise ValueError("--only、--case、--cases、--module 一次只能使用其中一種篩選方式。")

    if args.new_run:
        run_dir, results = create_new_run(config, args.run_name)
    else:
        run_dir, results = resume_run(args.resume, announce=False)

    selected_cases, scope_text = filter_cases(results, args, "not_run")
    return config, run_dir, results, selected_cases, scope_text


class ManualQAGui:
    def __init__(
        self,
        root: tk.Tk,
        config: dict[str, Any],
        run_dir: Path,
        results: list[dict[str, Any]],
        selected_cases: list[dict[str, Any]],
        scope_text: str,
    ) -> None:
        self.root = root
        self.config = config
        self.run_dir = run_dir
        self.results = results
        self.selected_cases = selected_cases
        self.scope_text = scope_text
        self.case_index = -1
        self.current_case: dict[str, Any] | None = None
        self.original_case: dict[str, Any] | None = None
        self.current_screenshots: list[str] = []
        self.current_completed = False
        self.started_at = ""
        self.open_decided = False

        self.playwright = None
        self.browser = None
        self.context = None
        self.page = None

        self.root.title("Manual QA Evidence Assistant")
        self.root.geometry("980x760")
        self.root.protocol("WM_DELETE_WINDOW", self.end_session)

        self._build_ui()
        self._start_browser()

        if not self.selected_cases:
            self.status_var.set("目前沒有符合條件的待測案例。")
            messagebox.showinfo("沒有待測案例", "目前沒有符合條件的待測案例。")
            self._set_case_buttons(False)
        else:
            self.next_case(force=True)

    def _build_ui(self) -> None:
        meta = read_json(self.run_dir / "run_meta.json")
        top = tk.Frame(self.root, padx=10, pady=8)
        top.pack(fill="x")

        self.info_var = tk.StringVar(
            value=(
                f"run_name: {meta.get('run_name', '')}\n"
                f"run_dir: {self.run_dir}\n"
                f"scope: {self.scope_text}"
            )
        )
        tk.Label(top, textvariable=self.info_var, justify="left", anchor="w").pack(fill="x")

        self.status_var = tk.StringVar(value="")
        tk.Label(top, textvariable=self.status_var, justify="left", anchor="w", fg="#1d4ed8").pack(fill="x", pady=(6, 0))

        main = tk.Frame(self.root, padx=10)
        main.pack(fill="both", expand=True)

        left = tk.Frame(main)
        left.pack(side="left", fill="both", expand=True)

        self.case_text = scrolledtext.ScrolledText(left, wrap="word", height=24)
        self.case_text.pack(fill="both", expand=True)
        self.case_text.configure(state="disabled")

        tk.Label(left, text="目前案例截圖清單").pack(anchor="w", pady=(8, 0))
        self.screenshot_list = tk.Listbox(left, height=7)
        self.screenshot_list.pack(fill="both", expand=False)

        right = tk.Frame(main, padx=10)
        right.pack(side="right", fill="y")

        buttons = [
            ("開啟起始網址", self.open_start_url),
            ("保留目前頁面狀態 / 不重新開啟網址", self.keep_current_page),
            ("只截圖", self.capture_only),
            ("Pass", lambda: self.finish_with_screenshot("pass")),
            ("Fail", lambda: self.finish_with_screenshot("fail")),
            ("Skipped", lambda: self.finish_without_required_screenshot("skipped")),
            ("Blocked", lambda: self.finish_without_required_screenshot("blocked")),
            ("Needs Retest", lambda: self.finish_without_required_screenshot("needs_retest")),
            ("刪除上一張截圖", self.delete_last_screenshot),
            ("重新整理截圖清單", self.refresh_screenshot_list),
            ("下一個案例", self.next_case),
            ("產生報告", self.generate_report),
            ("結束本次 Session", self.end_session),
        ]

        self.action_buttons: list[tk.Button] = []
        for label, command in buttons:
            button = tk.Button(right, text=label, command=command, width=28)
            button.pack(fill="x", pady=3)
            self.action_buttons.append(button)

    def _set_case_buttons(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        for button in self.action_buttons[:-2]:
            button.configure(state=state)

    def _start_browser(self) -> None:
        if sync_playwright is None:
            raise RuntimeError("找不到 Playwright 套件。請先執行：pip install -r requirements.txt")

        meta = read_json(self.run_dir / "run_meta.json")
        browser_name = str(meta.get("browser", self.config.get("browser", "chromium"))).lower()
        headless = bool(meta.get("headless", self.config.get("headless", False)))

        self.playwright = sync_playwright().start()
        if not hasattr(self.playwright, browser_name):
            raise ValueError(f"不支援的 browser 設定：{browser_name}")

        self.browser = getattr(self.playwright, browser_name).launch(headless=headless)
        self.context = self.browser.new_context()
        self.page = self.context.new_page()

    def current_page_url(self) -> str:
        try:
            return self.page.url if self.page else ""
        except PlaywrightError:
            self.show_browser_closed()
            return ""

    def show_browser_closed(self) -> None:
        messagebox.showerror("瀏覽器已關閉", "瀏覽器已被關閉，無法繼續測試。請重新執行 GUI 並使用 --resume 繼續同一個測試批次。")

    def next_case(self, force: bool = False) -> None:
        if not force and self.current_case and not self.current_completed:
            messagebox.showwarning("案例尚未完成", "目前案例仍是 in_progress 或 not_run，請先標記結果或結束 session。")
            return

        self.case_index += 1
        if self.case_index >= len(self.selected_cases):
            self.current_case = None
            self.case_text.configure(state="normal")
            self.case_text.delete("1.0", "end")
            self.case_text.insert("end", "本次範圍的案例已全部處理完畢。\n")
            self.case_text.configure(state="disabled")
            self.status_var.set("本次範圍的案例已全部處理完畢。")
            self._set_case_buttons(False)
            return

        case = self.selected_cases[self.case_index]
        self.original_case = dict(case)
        self.current_case = mark_case_in_progress(self.run_dir, self.results, case)
        self.selected_cases[self.case_index] = self.current_case
        self.current_screenshots = []
        self.current_completed = False
        self.started_at = now_text()
        self.open_decided = False
        self._set_case_buttons(True)
        self.render_case()

    def render_case(self) -> None:
        case = self.current_case or {}
        text = (
            f"目前案例進度：{self.case_index + 1} / {len(self.selected_cases)}\n"
            f"test_case_id: {case.get('test_case_id', '')}\n"
            f"module: {case.get('module', '')}\n"
            f"title: {case.get('title', '')}\n"
            f"status: {case.get('status', '')}\n"
            f"run_count: {case.get('run_count', 0)}\n"
            f"need_screenshot: {case.get('need_screenshot', '')}\n"
            f"actual_url: {self.current_page_url()}\n\n"
            f"precondition:\n{case.get('precondition', '')}\n\n"
            f"steps:\n{case.get('steps', '')}\n\n"
            f"expected_result:\n{case.get('expected_result', '')}\n"
        )
        self.case_text.configure(state="normal")
        self.case_text.delete("1.0", "end")
        self.case_text.insert("end", text)
        self.case_text.configure(state="disabled")
        self.refresh_screenshot_list()
        self.status_var.set("瀏覽器已開啟。可按「開啟起始網址」，或按「保留目前頁面狀態」。")

    def open_start_url(self) -> None:
        if not self.current_case:
            return
        try:
            url = get_start_url(self.run_dir, str(self.current_case["start_url_key"]).strip())
            self.page.goto(url)
            self.open_decided = True
            self.status_var.set(f"已開啟網址：{url}")
            self.render_case()
        except PlaywrightError as exc:
            if is_browser_closed_error(exc):
                self.show_browser_closed()
            else:
                messagebox.showerror("開啟網址失敗", str(exc))
        except Exception as exc:
            messagebox.showerror("開啟網址失敗", str(exc))

    def keep_current_page(self) -> None:
        self.open_decided = True
        self.status_var.set("已選擇保留目前頁面狀態。")
        self.render_case()

    def capture_only(self) -> str | None:
        if not self.current_case:
            return None
        try:
            label = f"{len(self.current_screenshots) + 1:02d}"
            screenshot = take_screenshot(
                self.page,
                self.run_dir,
                str(self.current_case["test_case_id"]),
                label,
                bool(self.config.get("screenshot_full_page", True)),
            )
            self.current_screenshots.append(screenshot)
            self.refresh_screenshot_list()
            self.status_var.set(f"已截圖：{screenshot}")
            return screenshot
        except PlaywrightError as exc:
            if is_browser_closed_error(exc):
                self.show_browser_closed()
            else:
                messagebox.showerror("截圖失敗", str(exc))
        except Exception as exc:
            messagebox.showerror("截圖失敗", str(exc))
        return None

    def finish_with_screenshot(self, status: str) -> None:
        if not self.current_case:
            return
        try:
            screenshot = take_screenshot(
                self.page,
                self.run_dir,
                str(self.current_case["test_case_id"]),
                status.upper(),
                bool(self.config.get("screenshot_full_page", True)),
            )
            self.current_screenshots.append(screenshot)
            self.refresh_screenshot_list()
            if not messagebox.askyesno("確認結果", f"確認以此截圖標記為 {status.upper()} 嗎？"):
                self.current_screenshots.pop()
                delete_screenshot_file(self.run_dir, screenshot)
                self.refresh_screenshot_list()
                return
            note = simpledialog.askstring("備註", f"請輸入 {status} 備註（可空白）：", parent=self.root) or ""
            self.commit_current_case(status, note)
        except PlaywrightError as exc:
            if is_browser_closed_error(exc):
                self.show_browser_closed()
            else:
                messagebox.showerror("標記結果失敗", str(exc))
        except Exception as exc:
            messagebox.showerror("標記結果失敗", str(exc))

    def finish_without_required_screenshot(self, status: str) -> None:
        if not self.current_case:
            return
        note = simpledialog.askstring("備註", f"請輸入 {status} 備註（可空白）：", parent=self.root) or ""
        if messagebox.askyesno("是否截圖", f"是否要先為 {status} 補一張截圖？"):
            screenshot = self.capture_only()
            if screenshot is None:
                return
        self.commit_current_case(status, note)

    def commit_current_case(self, status: str, note: str) -> None:
        if not self.current_case:
            return
        mark_case_result(
            self.run_dir,
            self.results,
            self.current_case,
            status,
            note,
            self.current_page_url(),
            self.started_at,
            self.current_screenshots,
        )
        self.current_completed = True
        self.current_case["status"] = status
        self.status_var.set(f"已標記 {self.current_case.get('test_case_id')} 為 {status}。")
        self.render_case()
        self.next_case(force=True)

    def delete_last_screenshot(self) -> None:
        if not self.current_screenshots:
            messagebox.showinfo("沒有截圖", "目前案例尚無截圖可刪除。")
            return
        deleted = self.current_screenshots.pop()
        delete_screenshot_file(self.run_dir, deleted)
        self.refresh_screenshot_list()
        self.status_var.set(f"已刪除截圖：{deleted}")

    def refresh_screenshot_list(self) -> None:
        self.screenshot_list.delete(0, "end")
        for screenshot in self.current_screenshots:
            self.screenshot_list.insert("end", screenshot)

    def generate_report(self) -> None:
        try:
            import generate_report

            meta, results, progress = generate_report.load_run_data(self.run_dir)
            html = generate_report.build_html(self.run_dir, meta, results, progress)
            output_path = self.run_dir / "final_report.html"
            output_path.write_text(html, encoding="utf-8")
            messagebox.showinfo("報告已產生", f"已產生報告：\n{output_path}")
        except Exception as exc:
            messagebox.showerror("產生報告失敗", str(exc))

    def end_session(self) -> None:
        if self.current_case and not self.current_completed and self.original_case:
            restore_case_after_quit(self.run_dir, self.results, self.original_case)
        else:
            save_workspace(self.run_dir, self.results)

        try:
            if self.context:
                self.context.close()
        except PlaywrightError:
            pass
        try:
            if self.browser:
                self.browser.close()
        except PlaywrightError:
            pass
        try:
            if self.playwright:
                self.playwright.stop()
        except PlaywrightError:
            pass
        self.root.destroy()


def main() -> int:
    configure_console()
    try:
        args = parse_args()
        config, run_dir, results, selected_cases, scope_text = prepare_session(args)
        root = tk.Tk()
        ManualQAGui(root, config, run_dir, results, selected_cases, scope_text)
        root.mainloop()
        return 0
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        messagebox.showerror("啟動失敗", str(exc))
        return 1
    except PlaywrightError as exc:
        if is_browser_closed_error(exc):
            messagebox.showerror("瀏覽器已關閉", "瀏覽器已被關閉，無法繼續測試。請重新執行 GUI 並使用 --resume 繼續同一個測試批次。")
        else:
            messagebox.showerror("Playwright 執行失敗", f"請確認已安裝瀏覽器：python -m playwright install\n\n{exc}")
        return 1
    except Exception as exc:
        messagebox.showerror("啟動失敗", str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
