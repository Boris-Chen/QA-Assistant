# Manual QA Evidence Assistant

這是一個給人工 QA 使用的留證工具。它不是自動測試工具，而是協助 QA 在手動測試時完成截圖、結果記錄、資料夾整理與 HTML 報告產生。

## 功能

- 開啟 Playwright 瀏覽器，讓 QA 自己操作系統。
- 依 Excel 測試案例逐筆提示測試內容。
- 依 QA 指令截圖、標記 pass / fail / skipped / blocked / needs_retest。
- 每完成一筆案例就更新 `results.json`、`results.xlsx`、`progress.json`。
- 同一輪測試可分多次執行，之後用 `--resume` 繼續。
- 重測同一案例會更新同一份 results，舊結果與舊截圖會封存到 `archived/`。
- 產生累積 HTML 報告 `final_report.html`。


## 設計觀念

- 一個 `run_dir` = 一輪測試批次。
- 同一個 `run_dir` 可以多次 resume。
- QA 可以今天測一部分，明天繼續測。
- QA 可以只重測 fail、只重測單一 `test_case_id`，或只測某個 module。
- 重測會更新同一份 `results.json` / `results.xlsx`。
- 舊截圖會移到 `archived/screenshots/`，舊結果會寫入 `archived/results_history.json`。

## 安裝步驟

建議第一次直接執行：

```bat
setup.bat
```

手動安裝也可以：

```bat
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m playwright install
python scripts\create_sample_excel.py
```

## 產生範例 Excel

```bat
python scripts\create_sample_excel.py
```

會產生：

```text
data\manual_test_cases.xlsx
```

Excel 至少需要欄位：

- `test_case_id`
- `module`
- `title`
- `precondition`
- `steps`
- `expected_result`
- `start_url_key`
- `need_screenshot`

`start_url_key` 可填 `frontend_url` 或 `admin_url`，對應 `config.json` 裡的網址設定。

## 建立新的測試批次

```bat
python scripts\start_manual_session.py --new-run --run-name 論文查詢系統_UAT_v1
```

若不指定名稱：

```bat
python scripts\start_manual_session.py --new-run
```

工具會建立新的資料夾，例如：

```text
outputs\test-runs\20260623_153012_論文查詢系統_UAT_v1\
```

新資料夾中會包含 `run_meta.json`、`test_cases_snapshot.xlsx`、`results.json`、`results.xlsx`、`progress.json`、`screenshots/`、`archived/`。

## 使用 GUI 控制面板

GUI 版會開啟一個 Tkinter 控制面板，同時 Playwright 仍會開啟獨立瀏覽器。QA 還是在瀏覽器中人工操作；GUI 只負責顯示目前案例、提供按鈕截圖與記錄結果。

建立新的 GUI 測試批次：

```bat
python scripts\start_gui_session.py --new-run --run-name 論文查詢系統_UAT_v1
```

用 GUI 繼續既有測試批次：

```bat
python scripts\start_gui_session.py --resume outputs\test-runs\<run_dir>
```

GUI 也支援和 CLI 相同的篩選方式：

```bat
python scripts\start_gui_session.py --resume outputs\test-runs\<run_dir> --only fail
python scripts\start_gui_session.py --resume outputs\test-runs\<run_dir> --case SEARCH-001
python scripts\start_gui_session.py --resume outputs\test-runs\<run_dir> --module 前台查詢
```

GUI 按鈕說明：

- `開啟起始網址`：依目前案例的 `start_url_key` 開啟對應網址。
- `保留目前頁面狀態 / 不重新開啟網址`：不重新導頁，沿用目前瀏覽器狀態。
- `只截圖`：截圖並加入目前案例的暫存截圖清單，不結束案例。
- `Pass` / `Fail`：先截圖，確認後輸入 note，寫入結果並進入下一案例。
- `Skipped` / `Blocked` / `Needs Retest`：輸入 note，可選擇是否補截圖，寫入結果並進入下一案例。
- `刪除上一張截圖`：刪除目前案例暫存截圖清單最後一張圖，也會刪除實體 png。
- `重新整理截圖清單`：更新畫面上的截圖清單。
- `下一個案例`：只有目前案例已完成時才可進入下一案例。
- `結束本次 Session`：未完成的目前案例會改回 `not_run`，並儲存 results/progress。
- `產生報告`：在目前 run_dir 產生 `final_report.html`。

CLI 版 `start_manual_session.py` 仍保留，適合進階使用或 debug。

## 繼續既有測試批次

```bat
python scripts\start_manual_session.py --resume outputs\test-runs\<run_dir> --only not_run
```

若沒有提供 `--only`、`--case`、`--cases` 或 `--module`，`--resume` 預設只執行 `not_run` 案例。

## 只重測特定範圍

只重測 fail 案例：

```bat
python scripts\start_manual_session.py --resume outputs\test-runs\<run_dir> --only fail
```

只重測單一案例：

```bat
python scripts\start_manual_session.py --resume outputs\test-runs\<run_dir> --case SEARCH-001
```

只重測多個案例：

```bat
python scripts\start_manual_session.py --resume outputs\test-runs\<run_dir> --cases SEARCH-001,SEARCH-003,ADMIN-001
```

只測某個 module：

```bat
python scripts\start_manual_session.py --resume outputs\test-runs\<run_dir> --module 前台查詢
```

`--only`、`--case`、`--cases`、`--module` 一次只能使用其中一種。

## QA 測試指令

每個案例開始時，終端機會顯示案例內容。瀏覽器開啟後，請在瀏覽器中人工操作，再回到終端機輸入指令。

- `s`：只截圖，不結束目前案例。
- `p`：截圖並準備標記為 pass，確認後才寫入結果。
- `f`：截圖並準備標記為 fail，確認後才寫入結果。
- `n`：標記為 skipped。
- `b`：標記為 blocked。
- `r`：標記為 needs_retest。
- `d`：刪除目前案例最後一張尚未寫入結果的截圖。
- `l`：列出目前案例已截圖檔案。
- `q`：結束本次 session，不代表整個 run 完成。

輸入 `p` 或 `f` 後，工具會顯示本次截圖檔名並詢問是否確認。輸入 `y` 才會寫入結果；輸入 `n` 會刪除此張截圖並回到目前案例指令輸入。

## 產生報告

指定測試批次：

```bat
python scripts\generate_report.py outputs\test-runs\<run_dir>
```

不指定時會使用最新的 run_dir：

```bat
python scripts\generate_report.py
```

報告會輸出到：

```text
outputs\test-runs\<run_dir>\final_report.html
```

## 使用 start_manual_test.bat

雙擊：

```text
start_manual_test.bat
```

選單提供：

1. 建立新的測試批次
2. 繼續最新的測試批次
3. 只產生最新測試批次報告
4. 離開

需要只重測單一案例、只重測 fail 或指定 module 時，請使用命令列執行 `start_manual_session.py`。

## 輸出檔案說明

每個 run_dir 代表一輪測試批次，內容包括：

- `run_meta.json`：測試批次名稱、測試人員、網址、瀏覽器設定。
- `test_cases_snapshot.xlsx`：建立此批次時的測試案例快照。
- `results.json`：目前每個 test case 的最新結果。
- `results.xlsx`：和 `results.json` 對應的 Excel。
- `progress.json`：目前進度統計。
- `screenshots/`：最新結果使用的截圖。
- `archived/screenshots/`：重測時被封存的舊截圖。
- `archived/results_history.json`：重測前的舊結果紀錄。
- `final_report.html`：HTML 測試報告。

## 設定檔

主要設定在 `config.json`：

```json
{
  "project_name": "人工測試留證工具PoC",
  "tester_name": "QA",
  "frontend_url": "http://localhost:3000",
  "admin_url": "http://localhost:3000/admin",
  "browser": "chromium",
  "headless": false,
  "test_cases_path": "data/manual_test_cases.xlsx",
  "output_root": "outputs/test-runs",
  "screenshot_full_page": true
}
```

請依實際測試環境修改 `frontend_url` 和 `admin_url`。

## 常見問題

### .venv 不存在怎麼辦

請執行：

```bat
setup.bat
```

或手動建立虛擬環境並安裝套件。

### Playwright 瀏覽器尚未安裝怎麼辦

請執行：

```bat
python -m playwright install
```

### Excel 欄位缺少怎麼辦

工具會列出缺少哪些欄位。請打開 `data\manual_test_cases.xlsx`，補齊錯誤訊息中列出的欄位名稱。

### 瀏覽器一開始是 blank 是否正常

正常。工具會先開啟空白頁，等你回到終端機按 Enter 後，才會開啟目前案例的起始網址。

### 截圖截錯怎麼辦

如果案例尚未確認寫入，輸入 `d` 可刪除最後一張截圖。若是 `p` / `f` 後發現截錯，請在確認問題輸入 `n`，工具會刪除此張截圖並回到指令狀態。

### 測到一半可以關掉嗎

可以。請在終端機輸入 `q` 結束本次 session。之後用 `--resume <run_dir>` 繼續同一輪測試。

### 明天如何繼續測

```bat
python scripts\start_manual_session.py --resume outputs\test-runs\<run_dir> --only not_run
```

### 如何只重測某一案

```bat
python scripts\start_manual_session.py --resume outputs\test-runs\<run_dir> --case SEARCH-001
```

### 如何重新產生報告

```bat
python scripts\generate_report.py outputs\test-runs\<run_dir>
```
