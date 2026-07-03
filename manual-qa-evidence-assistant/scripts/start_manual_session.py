import argparse
import json
import sys
from pathlib import Path
from typing import Any

from qa_core import (
    ALL_STATUSES,
    calculate_progress,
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
except ModuleNotFoundError:
    class PlaywrightError(Exception):
        pass


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="啟動 Manual QA Evidence Assistant")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--new-run", action="store_true", help="建立新的測試批次")
    mode.add_argument("--resume", help="繼續既有測試批次的 run_dir")
    parser.add_argument("--run-name", help="新測試批次名稱，可搭配 --new-run 使用")
    parser.add_argument("--only", choices=sorted(ALL_STATUSES), help="只執行指定狀態的案例")
    parser.add_argument("--case", help="只執行單一 test_case_id")
    parser.add_argument("--cases", help="只執行多個 test_case_id，使用逗號分隔")
    parser.add_argument("--module", help="只執行指定 module 的案例")
    return parser.parse_args()


def print_progress_summary(results: list[dict[str, Any]]) -> None:
    progress = calculate_progress(results)
    print("目前統計：")
    for key in ("total", "not_run", "in_progress", "pass", "fail", "skipped", "blocked", "needs_retest"):
        print(f"  {key}: {progress.get(key, 0)}")


def print_mode(run_dir: Path, args: argparse.Namespace, scope_text: str, selected_count: int) -> None:
    mode_text = "建立新的測試批次" if args.new_run else "繼續既有測試批次"
    print(f"目前模式：{mode_text}")
    print(f"目標 run_dir：{run_dir}")
    print(f"本次執行範圍：{scope_text}")
    print(f"本次待執行案例數：{selected_count}")
    if args.resume and not selected_filter_names(args):
        print("未提供篩選參數，--resume 預設只執行 status = not_run 的案例。")
    if args.case or args.cases or args.module or args.only:
        print("本次結果將更新同一個 run_dir 內的 results.json / results.xlsx。")


def print_case(index: int, total: int, case: dict[str, Any]) -> None:
    line = "=" * 72
    print(f"\n{line}")
    print(f"案例 {index}/{total}")
    print(f"test_case_id   ：{case['test_case_id']}")
    print(f"module         ：{case['module']}")
    print(f"title          ：{case['title']}")
    print(f"precondition   ：\n{case['precondition']}")
    print(f"steps          ：\n{case['steps']}")
    print(f"expected_result：\n{case['expected_result']}")
    print(f"目前狀態      ：{case.get('status', 'not_run')}")
    print(f"run_count      ：{case.get('run_count', 0)}")
    print(f"need_screenshot：{case.get('need_screenshot', '')}")
    print(line)


def delete_last_screenshot(run_dir: Path, screenshots: list[str]) -> None:
    if not screenshots:
        print("目前案例尚無截圖可刪除。")
        return
    deleted = screenshots.pop()
    delete_screenshot_file(run_dir, deleted)
    print(f"已刪除截圖：{deleted}")


def list_case_screenshots(screenshots: list[str]) -> None:
    if not screenshots:
        print("目前案例尚無截圖。")
        return
    print("目前案例截圖：")
    for index, screenshot in enumerate(screenshots, start=1):
        print(f"{index}. {screenshot}")


def prompt_note(status: str) -> str:
    return input(f"請輸入 {status} 備註（可直接按 Enter 略過）：").strip()


def confirm_status_screenshot(status: str, screenshot_path: str) -> bool:
    print(f"本次截圖檔案：{screenshot_path}")
    while True:
        answer = input(f"確認以此截圖標記為 {status.upper()} 嗎？ y/n：").strip().lower()
        if answer == "y":
            return True
        if answer == "n":
            return False
        print("請輸入 y 或 n。")


def run_one_case(
    page: Any,
    run_dir: Path,
    config: dict[str, Any],
    case: dict[str, Any],
) -> tuple[dict[str, Any] | None, bool]:
    screenshots: list[str] = []
    started_at = now_text()
    screenshot_index = 1
    full_page = bool(config.get("screenshot_full_page", True))
    test_case_id = str(case["test_case_id"])

    print("瀏覽器已開啟，目前空白頁是正常的，請不要關閉瀏覽器。")
    print("回到終端機按 Enter 後，才會開啟目前測試案例的起始網址。")

    start_url = get_start_url(run_dir, str(case["start_url_key"]).strip())
    answer = input("按 Enter 開啟起始網址；輸入 n 則保留目前頁面狀態：").strip().lower()
    if answer != "n":
        print(f"即將開啟網址：{start_url}")
        page.goto(start_url)
    else:
        print("保留目前頁面狀態，請繼續在瀏覽器中人工操作。")

    while True:
        command = input(
            "請輸入指令 [s 截圖 / d 刪除最後截圖 / l 列出截圖 / p pass / f fail / n skipped / b blocked / r needs_retest / q 結束 session]："
        ).strip().lower()

        if command == "s":
            label = f"{screenshot_index:02d}"
            screenshot = take_screenshot(page, run_dir, test_case_id, label, full_page)
            screenshots.append(screenshot)
            print(f"已截圖：{screenshot}")
            screenshot_index += 1
            continue

        if command == "d":
            delete_last_screenshot(run_dir, screenshots)
            continue

        if command == "l":
            list_case_screenshots(screenshots)
            continue

        if command in {"p", "f"}:
            status = "pass" if command == "p" else "fail"
            screenshot_path = take_screenshot(page, run_dir, test_case_id, status.upper(), full_page)
            screenshots.append(screenshot_path)
            print(f"已截圖：{screenshot_path}")
            if not confirm_status_screenshot(status, screenshot_path):
                delete_last_screenshot(run_dir, screenshots)
                continue
            note = prompt_note(status)
            return {
                "status": status,
                "note": note,
                "actual_url": page.url,
                "started_at": started_at,
                "screenshots": screenshots,
            }, False

        if command in {"n", "b", "r"}:
            status_map = {"n": "skipped", "b": "blocked", "r": "needs_retest"}
            status = status_map[command]
            note = prompt_note(status)
            return {
                "status": status,
                "note": note,
                "actual_url": page.url,
                "started_at": started_at,
                "screenshots": screenshots,
            }, False

        if command == "q":
            print("收到結束指令，將儲存目前已完成結果。")
            return None, True

        print("未知指令，請重新輸入 s、d、l、p、f、n、b、r 或 q。")


def run_manual_session(
    run_dir: Path,
    config: dict[str, Any],
    results: list[dict[str, Any]],
    selected_cases: list[dict[str, Any]],
) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ModuleNotFoundError as exc:
        raise RuntimeError("找不到 Playwright 套件。請先執行：pip install -r requirements.txt") from exc

    if not selected_cases:
        print("本次範圍沒有待執行案例。")
        return

    meta = read_json(run_dir / "run_meta.json")
    browser_name = str(meta.get("browser", config.get("browser", "chromium"))).lower()
    headless = bool(meta.get("headless", config.get("headless", False)))

    print(f"\n本次測試資料夾：{run_dir}")
    print("瀏覽器即將開啟。測試中請保留這個終端機視窗。")

    with sync_playwright() as playwright:
        if not hasattr(playwright, browser_name):
            raise ValueError(f"不支援的 browser 設定：{browser_name}")

        browser = getattr(playwright, browser_name).launch(headless=headless)
        context = browser.new_context()
        page = context.new_page()

        try:
            total = len(selected_cases)
            for index, case in enumerate(selected_cases, start=1):
                original_case = dict(case)
                case = mark_case_in_progress(run_dir, results, case)
                print_case(index, total, case)
                try:
                    action, should_quit = run_one_case(page, run_dir, config, case)
                except PlaywrightError as exc:
                    if is_browser_closed_error(exc):
                        raise RuntimeError(
                            "瀏覽器已被關閉，無法繼續測試。請重新執行 start_manual_session.py 並使用 --resume 繼續同一個測試批次。"
                        ) from exc
                    raise

                if action:
                    mark_case_result(
                        run_dir,
                        results,
                        case,
                        action["status"],
                        action["note"],
                        action["actual_url"],
                        action["started_at"],
                        action["screenshots"],
                    )
                    print("已更新 results.json、results.xlsx、progress.json。")

                if should_quit:
                    restore_case_after_quit(run_dir, results, original_case)
                    break
        finally:
            save_workspace(run_dir, results)
            try:
                context.close()
            except PlaywrightError:
                pass
            try:
                browser.close()
            except PlaywrightError:
                pass
            print(f"\n本次 session 結束，結果已儲存於：{run_dir}")


def main() -> int:
    configure_console()
    try:
        args = parse_args()
        config = load_config()
        if args.run_name and not args.new_run:
            raise ValueError("--run-name 只能搭配 --new-run 使用。")
        if len(selected_filter_names(args)) > 1:
            raise ValueError("--only、--case、--cases、--module 一次只能使用其中一種篩選方式。")

        if args.new_run:
            run_dir, results = create_new_run(config, args.run_name)
            default_only = "not_run"
        else:
            run_dir, results = resume_run(args.resume)
            default_only = "not_run"
            print_progress_summary(results)

        selected_cases, scope_text = filter_cases(results, args, default_only)
        print_mode(run_dir, args, scope_text, len(selected_cases))
        run_manual_session(run_dir, config, results, selected_cases)
        return 0
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"\n錯誤：{exc}", file=sys.stderr)
        return 1
    except PlaywrightError as exc:
        if is_browser_closed_error(exc):
            print(
                "\n瀏覽器已被關閉，無法繼續測試。請重新執行 start_manual_session.py 並使用 --resume 繼續同一個測試批次。",
                file=sys.stderr,
            )
            return 1
        print(
            "\nPlaywright 執行失敗。請確認已安裝瀏覽器：python -m playwright install\n"
            f"詳細訊息：{exc}",
            file=sys.stderr,
        )
        return 1
    except RuntimeError as exc:
        print(f"\n錯誤：{exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\n使用者中斷本次 session。")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
