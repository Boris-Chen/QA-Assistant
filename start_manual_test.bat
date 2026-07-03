@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion

cd /d "%~dp0"

if not exist ".venv\Scripts\activate.bat" (
  echo 找不到 .venv，請先執行 setup.bat 完成環境安裝。
  pause
  exit /b 1
)

call ".venv\Scripts\activate.bat"

:MENU
echo.
echo Manual QA Evidence Assistant
echo ============================
echo 1. 建立新的測試批次
echo 2. 繼續最新的測試批次
echo 3. 只產生最新測試批次報告
echo 4. 離開
echo.
set /p CHOICE=請輸入選項 1-4：

if "%CHOICE%"=="1" goto NEW_RUN
if "%CHOICE%"=="2" goto RESUME_LATEST
if "%CHOICE%"=="3" goto REPORT_LATEST
if "%CHOICE%"=="4" goto END

echo 未知選項，請重新輸入。
goto MENU

:NEW_RUN
set /p RUN_NAME=請輸入 run_name，可直接按 Enter 使用預設名稱：
if "%RUN_NAME%"=="" (
  python scripts\start_manual_session.py --new-run
) else (
  python scripts\start_manual_session.py --new-run --run-name "%RUN_NAME%"
)
set SESSION_EXIT=%ERRORLEVEL%
if not "%SESSION_EXIT%"=="0" (
  echo.
  echo 測試 session 未正常完成，請檢查上方錯誤訊息。
  pause
  exit /b %SESSION_EXIT%
)
goto ASK_REPORT

:RESUME_LATEST
call :FIND_LATEST_RUN
if "%LATEST_RUN%"=="" (
  echo 找不到任何測試批次，請先建立新的測試批次。
  pause
  goto MENU
)
python scripts\start_manual_session.py --resume "%LATEST_RUN%" --only not_run
set SESSION_EXIT=%ERRORLEVEL%
if not "%SESSION_EXIT%"=="0" (
  echo.
  echo 測試 session 未正常完成，請檢查上方錯誤訊息。
  pause
  exit /b %SESSION_EXIT%
)
goto ASK_REPORT

:REPORT_LATEST
call :FIND_LATEST_RUN
if "%LATEST_RUN%"=="" (
  echo 找不到任何測試批次，請先建立新的測試批次。
  pause
  goto MENU
)
python scripts\generate_report.py "%LATEST_RUN%"
pause
goto MENU

:ASK_REPORT
echo.
set /p MAKE_REPORT=是否產生 HTML 報告？ y/n：
if /i "%MAKE_REPORT%"=="y" (
  call :FIND_LATEST_RUN
  if not "%LATEST_RUN%"=="" (
    python scripts\generate_report.py "%LATEST_RUN%"
  )
)
pause
goto MENU

:FIND_LATEST_RUN
set "LATEST_RUN="
for /f "delims=" %%D in ('powershell -NoProfile -Command "if (Test-Path 'outputs\test-runs') { Get-ChildItem 'outputs\test-runs' -Directory | Sort-Object LastWriteTime -Descending | Select-Object -First 1 -ExpandProperty FullName }"') do set "LATEST_RUN=%%D"
exit /b 0

:END
exit /b 0
