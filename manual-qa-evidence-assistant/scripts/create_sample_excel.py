from pathlib import Path
import sys

import pandas as pd


ROOT_DIR = Path(__file__).resolve().parents[1]
OUTPUT_PATH = ROOT_DIR / "data" / "manual_test_cases.xlsx"


def configure_console() -> None:
    # Windows 終端機編碼不一定支援中文，這裡讓提示訊息盡量正常顯示。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def build_sample_cases() -> list[dict[str, str]]:
    return [
        {
            "test_case_id": "SEARCH-001",
            "module": "前台查詢",
            "title": "進入查詢頁預設顯示簡易查詢",
            "precondition": "前台系統可正常開啟。",
            "steps": "1. 開啟前台首頁\n2. 進入查詢頁\n3. 觀察查詢區塊預設狀態",
            "expected_result": "查詢頁預設顯示簡易查詢欄位，畫面沒有錯誤訊息。",
            "start_url_key": "frontend_url",
            "need_screenshot": "Y",
        },
        {
            "test_case_id": "SEARCH-002",
            "module": "前台查詢",
            "title": "可切換至進階查詢",
            "precondition": "已進入前台查詢頁。",
            "steps": "1. 找到進階查詢入口\n2. 點擊進階查詢\n3. 觀察進階查詢欄位",
            "expected_result": "系統顯示進階查詢欄位，使用者可看到更多查詢條件。",
            "start_url_key": "frontend_url",
            "need_screenshot": "Y",
        },
        {
            "test_case_id": "SEARCH-003",
            "module": "前台查詢",
            "title": "關鍵字查詢後顯示查詢結果",
            "precondition": "前台查詢頁可正常使用，且系統中有可查詢資料。",
            "steps": "1. 輸入關鍵字\n2. 執行查詢\n3. 檢查查詢結果清單",
            "expected_result": "查詢後顯示符合條件的結果清單，清單欄位可正常閱讀。",
            "start_url_key": "frontend_url",
            "need_screenshot": "Y",
        },
        {
            "test_case_id": "ADMIN-001",
            "module": "後台登入",
            "title": "後台登入成功",
            "precondition": "測試帳號已建立，且後台系統可正常開啟。",
            "steps": "1. 開啟後台登入頁\n2. 輸入帳號與密碼\n3. 點擊登入",
            "expected_result": "登入成功後進入後台首頁或儀表板。",
            "start_url_key": "admin_url",
            "need_screenshot": "Y",
        },
        {
            "test_case_id": "ADMIN-002",
            "module": "後台資料管理",
            "title": "後台資料列表可正常顯示",
            "precondition": "已成功登入後台。",
            "steps": "1. 進入資料管理頁\n2. 檢查資料列表\n3. 檢查主要欄位與分頁狀態",
            "expected_result": "資料列表可正常顯示，主要欄位、資料列與分頁資訊沒有異常。",
            "start_url_key": "admin_url",
            "need_screenshot": "Y",
        },
    ]


def main() -> None:
    configure_console()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(build_sample_cases())
    df.to_excel(OUTPUT_PATH, index=False)
    print(f"已產生範例 Excel：{OUTPUT_PATH}")


if __name__ == "__main__":
    main()
