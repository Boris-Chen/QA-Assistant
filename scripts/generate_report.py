import argparse
import json
import sys
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
OUTPUT_ROOT = ROOT_DIR / "outputs" / "test-runs"
STATUSES = ["not_run", "in_progress", "pass", "fail", "skipped", "blocked", "needs_retest"]


def configure_console() -> None:
    # 讓 Windows 終端機盡量正常顯示中文提示。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def find_latest_run_dir() -> Path:
    if not OUTPUT_ROOT.exists():
        raise FileNotFoundError(f"找不到測試輸出資料夾：{OUTPUT_ROOT}")
    run_dirs = [path for path in OUTPUT_ROOT.iterdir() if path.is_dir()]
    if not run_dirs:
        raise FileNotFoundError("outputs/test-runs 底下沒有任何測試批次資料夾。")
    latest = max(run_dirs, key=lambda path: path.stat().st_mtime)
    print(f"未指定 run_dir，目前使用最新測試批次：{latest}")
    return latest


def validate_run_dir(run_dir: Path) -> None:
    required = ["run_meta.json", "results.json", "progress.json", "screenshots"]
    missing = [name for name in required if not (run_dir / name).exists()]
    if missing:
        raise FileNotFoundError(f"指定 run_dir 缺少必要檔案或資料夾：{'、'.join(missing)}")


def load_run_data(run_dir: Path) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    validate_run_dir(run_dir)
    meta = read_json(run_dir / "run_meta.json")
    results = read_json(run_dir / "results.json")
    progress = read_json(run_dir / "progress.json")
    if not isinstance(results, list):
        raise ValueError("results.json 格式不正確，最外層應該是陣列。")
    if not isinstance(progress, dict):
        raise ValueError("progress.json 格式不正確，最外層應該是物件。")
    return meta, results, progress


def split_screenshots(value: str) -> list[str]:
    return [item.strip() for item in str(value or "").split(";") if item.strip()]


def normalize_screenshot_path(screenshot: str) -> str:
    return screenshot.strip().replace("\\", "/")


def render_screenshot_links(run_dir: Path, screenshots: str) -> str:
    parts = []
    for screenshot in split_screenshots(screenshots):
        relative_path = normalize_screenshot_path(screenshot)
        safe_path = escape(relative_path, quote=True)
        screenshot_file = run_dir / Path(relative_path)
        if not screenshot_file.exists():
            parts.append(f'<div class="missing-shot">找不到截圖：{safe_path}</div>')
            continue

        alt = escape(Path(relative_path).name, quote=True)
        parts.append(
            f'<a class="screenshot-link" href="{safe_path}" target="_blank" rel="noopener">'
            f'<img src="{safe_path}" class="screenshot-thumb" alt="{alt}"></a>'
        )
    return "".join(parts) if parts else '<span class="muted">無</span>'


def render_status_badge(status: str) -> str:
    safe_status = escape(status)
    class_name = safe_status.replace("_", "-")
    return f'<span class="badge {class_name}">{safe_status}</span>'


def render_retest(run_count: Any) -> str:
    count = int(run_count or 0)
    if count > 1:
        return f'<div class="retest">已重測 {count} 次</div>'
    return ""


def render_rows(run_dir: Path, results: list[dict[str, Any]]) -> str:
    rows = []
    for item in results:
        status = str(item.get("status", ""))
        rows.append(
            "<tr>"
            f"<td>{escape(str(item.get('test_case_id', '')))}{render_retest(item.get('run_count', 0))}</td>"
            f"<td>{escape(str(item.get('module', '')))}</td>"
            f"<td>{escape(str(item.get('title', '')))}</td>"
            f"<td>{render_status_badge(status)}</td>"
            f"<td>{escape(str(item.get('expected_result', '')))}</td>"
            f"<td>{escape(str(item.get('note', '')))}</td>"
            f"<td>{escape(str(item.get('actual_url', '')))}</td>"
            f"<td>{escape(str(item.get('ended_at', '')))}</td>"
            f"<td>{escape(str(item.get('run_count', '')))}</td>"
            f"<td>{render_screenshot_links(run_dir, str(item.get('screenshots', '')))}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def render_summary(progress: dict[str, Any]) -> str:
    items = [
        ("total", "總案例"),
        ("not_run", "Not Run"),
        ("pass", "Pass"),
        ("fail", "Fail"),
        ("skipped", "Skipped"),
        ("blocked", "Blocked"),
        ("needs_retest", "Needs Retest"),
        ("completed_count", "已完成"),
    ]
    blocks = []
    for key, label in items:
        blocks.append(
            f'<div class="summary-item"><span>{escape(label)}</span><strong>{escape(str(progress.get(key, 0)))}</strong></div>'
        )
    rate = float(progress.get("completion_rate", 0) or 0) * 100
    blocks.append(f'<div class="summary-item"><span>完成率</span><strong>{rate:.1f}%</strong></div>')
    return "\n".join(blocks)


def build_html(run_dir: Path, meta: dict[str, Any], results: list[dict[str, Any]], progress: dict[str, Any]) -> str:
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = render_rows(run_dir, results)
    not_run = int(progress.get("not_run", 0) or 0)
    warning = ""
    if not_run:
        warning = f'<div class="warning">本報告尚非完整測試報告，仍有 {not_run} 個案例未執行。</div>'

    return f"""<!doctype html>
<html lang="zh-Hant">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Manual QA Evidence Report</title>
  <style>
    body {{
      margin: 0;
      font-family: "Microsoft JhengHei", "Segoe UI", Arial, sans-serif;
      color: #1f2937;
      background: #f6f7f9;
    }}
    header {{
      padding: 28px 36px;
      background: #ffffff;
      border-bottom: 1px solid #d8dee8;
    }}
    h1 {{ margin: 0 0 12px; font-size: 28px; }}
    main {{ padding: 24px 36px 40px; }}
    .meta {{ color: #4b5563; line-height: 1.7; }}
    .warning {{
      margin: 0 0 18px;
      padding: 12px 14px;
      border: 1px solid #f59e0b;
      background: #fffbeb;
      color: #92400e;
      font-weight: 700;
    }}
    .summary {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
      gap: 12px;
      margin: 22px 0;
    }}
    .summary-item {{
      background: #ffffff;
      border: 1px solid #d8dee8;
      border-radius: 8px;
      padding: 14px 16px;
    }}
    .summary-item span {{ color: #4b5563; }}
    .summary-item strong {{ display: block; font-size: 24px; margin-top: 6px; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      background: #ffffff;
      border: 1px solid #d8dee8;
    }}
    th, td {{
      border-bottom: 1px solid #e5e7eb;
      padding: 10px;
      text-align: left;
      vertical-align: top;
      font-size: 14px;
      line-height: 1.5;
    }}
    th {{ background: #eef2f7; white-space: nowrap; }}
    .badge {{
      display: inline-block;
      min-width: 88px;
      padding: 4px 8px;
      border-radius: 999px;
      text-align: center;
      font-weight: 700;
      text-transform: uppercase;
    }}
    .badge.pass {{ color: #0f5132; background: #d1e7dd; }}
    .badge.fail {{ color: #842029; background: #f8d7da; }}
    .badge.skipped {{ color: #664d03; background: #fff3cd; }}
    .badge.blocked {{ color: #374151; background: #e5e7eb; }}
    .badge.needs-retest {{ color: #1d4ed8; background: #dbeafe; }}
    .badge.not-run {{ color: #6b7280; background: #f3f4f6; }}
    .badge.in-progress {{ color: #7c2d12; background: #ffedd5; }}
    .retest {{ margin-top: 6px; color: #1d4ed8; font-weight: 700; }}
    .screenshot-link {{
      display: inline-block;
      margin: 0 8px 8px 0;
      vertical-align: top;
    }}
    .screenshot-thumb {{
      width: 180px;
      max-height: 120px;
      object-fit: contain;
      border: 1px solid #cbd5e1;
      border-radius: 6px;
      background: #ffffff;
      margin: 0 8px 8px 0;
    }}
    .missing-shot {{
      margin: 0 0 8px;
      color: #842029;
      background: #f8d7da;
      border: 1px solid #f1aeb5;
      border-radius: 6px;
      padding: 6px 8px;
    }}
    .muted {{ color: #6b7280; }}
  </style>
</head>
<body>
  <header>
    <h1>Manual QA Evidence Report</h1>
    <div class="meta">
      測試批次名稱：{escape(str(meta.get("run_name", "")))}<br>
      報告產生時間：{escape(generated_at)}<br>
      測試資料夾：{escape(str(run_dir))}<br>
      測試人員：{escape(str(meta.get("tester_name", "")))}<br>
      frontend_url：{escape(str(meta.get("frontend_url", "")))}<br>
      admin_url：{escape(str(meta.get("admin_url", "")))}
    </div>
  </header>
  <main>
    {warning}
    <section class="summary">
      {render_summary(progress)}
    </section>
    <table>
      <thead>
        <tr>
          <th>test_case_id</th>
          <th>module</th>
          <th>title</th>
          <th>status</th>
          <th>expected_result</th>
          <th>note</th>
          <th>actual_url</th>
          <th>ended_at</th>
          <th>run_count</th>
          <th>screenshots</th>
        </tr>
      </thead>
      <tbody>
        {rows}
      </tbody>
    </table>
  </main>
</body>
</html>
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="產生 Manual QA Evidence HTML 報告")
    parser.add_argument("run_dir", nargs="?", help="指定測試批次資料夾；未指定時使用最新一個 run_dir")
    return parser.parse_args()


def main() -> int:
    configure_console()
    try:
        args = parse_args()
        run_dir = Path(args.run_dir) if args.run_dir else find_latest_run_dir()
        if not run_dir.is_absolute():
            run_dir = ROOT_DIR / run_dir
        meta, results, progress = load_run_data(run_dir)
        html = build_html(run_dir, meta, results, progress)
        output_path = run_dir / "final_report.html"
        output_path.write_text(html, encoding="utf-8")
        print(f"已產生報告：{output_path}")
        return 0
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"錯誤：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
