import json
import shutil
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


ROOT_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT_DIR / "config.json"
RESULT_COLUMNS = [
    "test_case_id",
    "module",
    "title",
    "precondition",
    "steps",
    "expected_result",
    "start_url_key",
    "need_screenshot",
    "status",
    "note",
    "actual_url",
    "started_at",
    "ended_at",
    "screenshots",
    "run_count",
    "last_updated_at",
]
REQUIRED_COLUMNS = {
    "test_case_id",
    "module",
    "title",
    "precondition",
    "steps",
    "expected_result",
    "start_url_key",
    "need_screenshot",
}
FINAL_STATUSES = {"pass", "fail", "skipped", "blocked", "needs_retest"}
ALL_STATUSES = {"not_run", "in_progress", *FINAL_STATUSES}


def configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def safe_filename(value: str) -> str:
    invalid_chars = '<>:"/\\|?*'
    cleaned = "".join("_" if char in invalid_chars else char for char in str(value))
    return cleaned.strip().replace(" ", "_") or "manual_qa_run"


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"找不到 config.json，請確認檔案存在於專案根目錄：{CONFIG_PATH}")
    with CONFIG_PATH.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def resolve_project_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT_DIR / path


def load_test_cases_from_excel(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(
            f"找不到測試案例 Excel：{path}\n請先執行：python scripts/create_sample_excel.py"
        )
    df = pd.read_excel(path).fillna("")
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Excel 缺少必要欄位：{'、'.join(sorted(missing))}")
    return df


def case_record_from_row(row: dict[str, Any]) -> dict[str, Any]:
    record = {column: str(row.get(column, "")) for column in REQUIRED_COLUMNS}
    record.update(
        {
            "status": "not_run",
            "note": "",
            "actual_url": "",
            "started_at": "",
            "ended_at": "",
            "screenshots": "",
            "run_count": 0,
            "last_updated_at": "",
        }
    )
    return {column: record.get(column, "") for column in RESULT_COLUMNS}


def ensure_run_dirs(run_dir: Path) -> None:
    (run_dir / "screenshots").mkdir(parents=True, exist_ok=True)
    (run_dir / "archived" / "screenshots").mkdir(parents=True, exist_ok=True)


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


def normalize_result(item: dict[str, Any]) -> dict[str, Any]:
    normalized = {column: item.get(column, "") for column in RESULT_COLUMNS}
    normalized["run_count"] = int(normalized.get("run_count") or 0)
    normalized["status"] = str(normalized.get("status") or "not_run")
    return normalized


def load_results(run_dir: Path) -> list[dict[str, Any]]:
    results_path = run_dir / "results.json"
    if not results_path.exists():
        raise FileNotFoundError(f"找不到 results.json：{results_path}")
    data = read_json(results_path)
    if not isinstance(data, list):
        raise ValueError("results.json 格式不正確，最外層應該是陣列。")
    return [normalize_result(item) for item in data]


def save_results(run_dir: Path, results: list[dict[str, Any]]) -> None:
    ordered = [{column: item.get(column, "") for column in RESULT_COLUMNS} for item in results]
    write_json(run_dir / "results.json", ordered)
    pd.DataFrame(ordered, columns=RESULT_COLUMNS).to_excel(run_dir / "results.xlsx", index=False)


def calculate_progress(results: list[dict[str, Any]], last_case_id: str = "") -> dict[str, Any]:
    counts = Counter(str(item.get("status", "not_run")) for item in results)
    total = len(results)
    completed_count = sum(counts.get(status, 0) for status in FINAL_STATUSES)
    progress = {status: counts.get(status, 0) for status in ALL_STATUSES}
    progress.update(
        {
            "total": total,
            "completed_count": completed_count,
            "completion_rate": round(completed_count / total, 4) if total else 0,
            "last_case_id": last_case_id,
            "last_updated_at": now_text(),
        }
    )
    return progress


def update_run_meta(run_dir: Path) -> None:
    meta_path = run_dir / "run_meta.json"
    if meta_path.exists():
        meta = read_json(meta_path)
        meta["last_updated_at"] = now_text()
        write_json(meta_path, meta)


def save_workspace(run_dir: Path, results: list[dict[str, Any]], last_case_id: str = "") -> None:
    save_results(run_dir, results)
    write_json(run_dir / "progress.json", calculate_progress(results, last_case_id))
    update_run_meta(run_dir)


def create_run_dir(config: dict[str, Any], run_name: str | None) -> Path:
    name = run_name or str(config.get("project_name", "Manual_QA_Run"))
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_root = resolve_project_path(str(config.get("output_root", "outputs/test-runs")))
    run_dir = output_root / f"{timestamp}_{safe_filename(name)}"
    ensure_run_dirs(run_dir)
    return run_dir


def create_new_run(config: dict[str, Any], run_name: str | None) -> tuple[Path, list[dict[str, Any]]]:
    source_path = resolve_project_path(str(config.get("test_cases_path", "data/manual_test_cases.xlsx")))
    cases = load_test_cases_from_excel(source_path)
    run_dir = create_run_dir(config, run_name)
    shutil.copy2(source_path, run_dir / "test_cases_snapshot.xlsx")

    created_at = now_text()
    display_name = run_name or str(config.get("project_name", "Manual_QA_Run"))
    meta = {
        "project_name": str(config.get("project_name", "")),
        "run_name": display_name,
        "tester_name": str(config.get("tester_name", "")),
        "created_at": created_at,
        "last_updated_at": created_at,
        "frontend_url": str(config.get("frontend_url", "")),
        "admin_url": str(config.get("admin_url", "")),
        "browser": str(config.get("browser", "chromium")),
        "headless": bool(config.get("headless", False)),
        "test_cases_source": str(source_path),
        "run_dir": str(run_dir),
    }
    write_json(run_dir / "run_meta.json", meta)
    write_json(run_dir / "archived" / "results_history.json", [])

    results = [case_record_from_row(row) for row in cases.to_dict("records")]
    save_workspace(run_dir, results)
    return run_dir, results


def validate_resume_run(run_dir: Path) -> None:
    if not run_dir.exists():
        raise FileNotFoundError(f"--resume 指定的 run_dir 不存在：{run_dir}")
    required = ["run_meta.json", "test_cases_snapshot.xlsx", "results.json", "screenshots"]
    missing = [name for name in required if not (run_dir / name).exists()]
    if missing:
        raise FileNotFoundError(f"這個 run_dir 缺少必要檔案或資料夾：{'、'.join(missing)}。請確認是否指定正確的測試批次。")
    ensure_run_dirs(run_dir)
    history_path = run_dir / "archived" / "results_history.json"
    if not history_path.exists():
        write_json(history_path, [])


def reset_in_progress_cases(run_dir: Path, results: list[dict[str, Any]]) -> bool:
    in_progress_cases = [item for item in results if str(item.get("status", "")) == "in_progress"]
    if not in_progress_cases:
        return False
    for item in in_progress_cases:
        item["status"] = "not_run"
        item["started_at"] = ""
        item["ended_at"] = ""
        item["last_updated_at"] = now_text()
    save_workspace(run_dir, results)
    return True


def resume_run(run_dir_text: str, announce: bool = True) -> tuple[Path, list[dict[str, Any]]]:
    run_dir = Path(run_dir_text)
    if not run_dir.is_absolute():
        run_dir = ROOT_DIR / run_dir
    validate_resume_run(run_dir)
    load_test_cases_from_excel(run_dir / "test_cases_snapshot.xlsx")
    results = load_results(run_dir)
    reset = reset_in_progress_cases(run_dir, results)
    if reset and announce:
        print("偵測到上次未完成的 in_progress 案例。")
        print("為了避免卡住，這些案例會自動改回 not_run。")
    save_workspace(run_dir, results)
    return run_dir, results


def selected_filter_names(args: Any) -> list[str]:
    return [name for name in ("only", "case", "cases", "module") if getattr(args, name, None)]


def filter_cases(results: list[dict[str, Any]], args: Any, default_only: str = "not_run") -> tuple[list[dict[str, Any]], str]:
    names = selected_filter_names(args)
    if len(names) > 1:
        raise ValueError("--only、--case、--cases、--module 一次只能使用其中一種篩選方式。")

    if getattr(args, "case", None):
        case_id = args.case.strip()
        selected = [item for item in results if str(item.get("test_case_id")) == case_id]
        if not selected:
            raise ValueError(f"找不到指定測試案例：{case_id}，請確認 test_case_id 是否存在。")
        return selected, f"重測單一案例 {case_id}"

    if getattr(args, "cases", None):
        case_ids = [item.strip() for item in args.cases.split(",") if item.strip()]
        if not case_ids:
            raise ValueError("--cases 請至少指定一個 test_case_id。")
        by_id = {str(item.get("test_case_id")): item for item in results}
        missing = [case_id for case_id in case_ids if case_id not in by_id]
        if missing:
            raise ValueError(f"找不到指定測試案例：{'、'.join(missing)}，請確認 test_case_id 是否存在。")
        return [by_id[case_id] for case_id in case_ids], f"重測多個案例 {', '.join(case_ids)}"

    if getattr(args, "module", None):
        module_name = args.module.strip()
        selected = [item for item in results if str(item.get("module")) == module_name]
        if not selected:
            raise ValueError(f"找不到 module 為『{module_name}』的測試案例，請確認 module 欄位。")
        return selected, f"module = {module_name}"

    only = getattr(args, "only", None) or default_only
    return [item for item in results if str(item.get("status", "not_run")) == only], f"status = {only}"


def get_start_url(run_dir: Path, start_url_key: str) -> str:
    meta = read_json(run_dir / "run_meta.json")
    url = meta.get(start_url_key)
    if not url:
        raise ValueError(f"start_url_key「{start_url_key}」找不到對應網址，請檢查 config.json 或 run_meta.json。")
    return str(url)


def take_screenshot(page: Any, run_dir: Path, test_case_id: str, label: str, full_page: bool) -> str:
    timestamp = datetime.now().strftime("%H%M%S")
    filename = f"{test_case_id}_{label}_{timestamp}.png"
    relative_path = Path("screenshots") / filename
    output_path = run_dir / relative_path
    page.screenshot(path=output_path, full_page=full_page)
    return relative_path.as_posix()


def delete_screenshot_file(run_dir: Path, relative_path: str) -> None:
    screenshot_path = run_dir / relative_path
    if screenshot_path.exists():
        screenshot_path.unlink()


def split_screenshots(value: str) -> list[str]:
    return [item.strip() for item in str(value or "").split(";") if item.strip()]


def archive_old_result_if_rerun(run_dir: Path, old_result: dict[str, Any]) -> None:
    if int(old_result.get("run_count") or 0) <= 0 and not old_result.get("screenshots"):
        return

    history_path = run_dir / "archived" / "results_history.json"
    history = read_json(history_path) if history_path.exists() else []
    history.append({"archived_at": now_text(), "test_case_id": old_result.get("test_case_id", ""), "old_result": old_result})
    write_json(history_path, history)

    for relative_path in split_screenshots(str(old_result.get("screenshots", ""))):
        source = run_dir / relative_path
        if not source.exists():
            print(f"提醒：舊截圖不存在，略過封存：{relative_path}")
            continue
        target = run_dir / "archived" / "screenshots" / source.name
        if target.exists():
            target = target.with_name(f"{target.stem}_{datetime.now().strftime('%H%M%S')}{target.suffix}")
        shutil.move(str(source), str(target))


def append_retest_note(note: str) -> str:
    marker = f"[重測更新] 此案例於 {now_text()} 重新執行並更新原測試結果。"
    return f"{note}\n{marker}".strip() if note else marker


def build_case_result(
    case: dict[str, Any],
    status: str,
    note: str,
    actual_url: str,
    started_at: str,
    screenshots: list[str],
) -> dict[str, Any]:
    result = {column: case.get(column, "") for column in RESULT_COLUMNS}
    result.update(
        {
            "status": status,
            "note": note,
            "actual_url": actual_url,
            "started_at": started_at,
            "ended_at": now_text(),
            "screenshots": ";".join(screenshots),
        }
    )
    return result


def update_result_for_case(
    run_dir: Path,
    results: list[dict[str, Any]],
    old_case: dict[str, Any],
    new_result: dict[str, Any],
) -> None:
    case_id = str(old_case.get("test_case_id"))
    is_retest = int(old_case.get("run_count") or 0) > 0 or str(old_case.get("status")) in FINAL_STATUSES
    if is_retest:
        archive_old_result_if_rerun(run_dir, dict(old_case))
        new_result["note"] = append_retest_note(str(new_result.get("note", "")))
    new_result["run_count"] = int(old_case.get("run_count") or 0) + 1
    new_result["last_updated_at"] = now_text()

    for index, item in enumerate(results):
        if str(item.get("test_case_id")) == case_id:
            results[index] = {column: new_result.get(column, "") for column in RESULT_COLUMNS}
            return
    results.append({column: new_result.get(column, "") for column in RESULT_COLUMNS})


def mark_case_in_progress(run_dir: Path, results: list[dict[str, Any]], case: dict[str, Any]) -> dict[str, Any]:
    if str(case.get("status", "not_run")) != "not_run":
        return case
    updated = dict(case)
    updated["status"] = "in_progress"
    updated["started_at"] = now_text()
    updated["last_updated_at"] = now_text()
    for index, item in enumerate(results):
        if str(item.get("test_case_id")) == str(case.get("test_case_id")):
            results[index] = updated
            break
    save_workspace(run_dir, results, str(case.get("test_case_id", "")))
    return updated


def restore_case_after_quit(run_dir: Path, results: list[dict[str, Any]], original_case: dict[str, Any]) -> None:
    case_id = str(original_case.get("test_case_id"))
    restored = {column: original_case.get(column, "") for column in RESULT_COLUMNS}
    if str(restored.get("status", "not_run")) == "in_progress":
        restored["status"] = "not_run"
        restored["started_at"] = ""
        restored["ended_at"] = ""
    restored["last_updated_at"] = now_text()
    for index, item in enumerate(results):
        if str(item.get("test_case_id")) == case_id:
            results[index] = restored
            break
    save_workspace(run_dir, results, case_id)


def mark_case_result(
    run_dir: Path,
    results: list[dict[str, Any]],
    old_case: dict[str, Any],
    status: str,
    note: str,
    actual_url: str,
    started_at: str,
    screenshots: list[str],
) -> dict[str, Any]:
    new_result = build_case_result(old_case, status, note, actual_url, started_at, screenshots)
    update_result_for_case(run_dir, results, old_case, new_result)
    save_workspace(run_dir, results, str(old_case.get("test_case_id", "")))
    return new_result


def is_browser_closed_error(exc: Exception) -> bool:
    message = str(exc).lower()
    closed_patterns = [
        "target page",
        "target browser",
        "target context",
        "page closed",
        "browser has been closed",
        "context has been closed",
    ]
    return "closed" in message and any(pattern in message for pattern in closed_patterns)
