@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0ashare_monitor.pyw"
) else (
    start "" python "%~dp0ashare_monitor.pyw"
)
