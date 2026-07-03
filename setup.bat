@echo off
chcp 65001 >nul
setlocal

cd /d "%~dp0"

echo Manual QA Evidence Assistant setup
echo =================================

if not exist ".venv" (
  echo 建立虛擬環境...
  python -m venv .venv
  if errorlevel 1 goto ERROR
)

call ".venv\Scripts\activate.bat"
if errorlevel 1 goto ERROR

echo 安裝 Python 套件...
pip install -r requirements.txt
if errorlevel 1 goto ERROR

echo 安裝 Playwright 瀏覽器...
python -m playwright install
if errorlevel 1 goto ERROR

echo 產生範例 Excel...
python scripts\create_sample_excel.py
if errorlevel 1 goto ERROR

echo.
echo 安裝完成。之後可以雙擊 start_manual_test.bat 開始測試。
pause
exit /b 0

:ERROR
echo.
echo 安裝過程發生錯誤，請查看上方訊息後再重新執行 setup.bat。
pause
exit /b 1
